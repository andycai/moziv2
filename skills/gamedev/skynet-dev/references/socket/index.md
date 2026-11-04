# 网络接入与网关

读它的时机：写接入层、切分包、决定 fd 归谁管、排查"包被粘在一起"。

## 基本形状

TCP 是字节流，框架只负责把字节搬给你，**分包是应用层的责任**。skynet 的默认网关约定是 2 字节大端长度头：

```text
+--------+------------------+
| len(2) |   payload(len)   |
+--------+------------------+
```

单包上限因此是 65535 字节；更大的业务块必须在应用协议里自己切。

## socket API 要点

```lua
local socket = require "skynet.socket"

local fd = socket.listen("0.0.0.0", 8888)
socket.start(fd, function(id, addr) end)   -- accept 回调
socket.start(client_fd)                    -- 让该 fd 的消息进入本服务
local data = socket.read(client_fd, sz)    -- 阻塞读（挂起协程）
local line = socket.readline(client_fd, "\n")
socket.write(client_fd, packet)
socket.close(client_fd)
socket.pause(client_fd)                    -- 暂停接收
```

- `socket.read(fd, sz)` 是挂起式阻塞读：**断线时返回 `false, 残余数据`，不抛错**。没检查 `false` 就会把半个包当成完整包处理。需要“断线即异常”的语义用 `http.sockethelper`（它把读失败包装成 throw）。
- `socket.limit(fd, n)` 限制接收缓冲上限；`socket.warning(fd, cb)` 在发送缓冲堆积时回调。对端不收时，你这边内存会涨，两者至少用一个。
- 一个 fd 同时只该有一个服务在读写。转交时用 `skynet.redirect`，别两个服务各读一半。

## 网关（gate / gateserver）

```lua
local gateserver = require "snax.gateserver"

local handler = {}

function handler.connect(fd, ipaddr)
	gateserver.openclient(fd)     -- 不调用则该连接收不到消息
end

function handler.message(fd, msg, sz)
	local data = netpack.tostring(msg, sz)   -- 这一步负责释放 C 内存
	-- 处理或 redirect 给别的服务
end

function handler.disconnect(fd) end

gateserver.start(handler)
```

- `lualib/snax/gateserver.lua` 提供事件回调 + 分包（底层 `skynet.netpack`）；`service/gate.lua` 是完整实现，可按需裁剪。
- `handler.message` 收到的 `msg` 是 C 指针：要么 `netpack.tostring` 转走并释放，要么 `skynet.redirect` 转给别人，**两条路都不要漏**，否则内存泄漏。
- `gateserver.openclient(fd)` 是显式放行：新连接默认只能建立、不能发消息。需要把连接的控制权先转交给 agent 服务时，正是靠这一点。
- 不要自己上 `netpack`，除非你清楚粘包缓冲与 C 内存归属。

## 接入层的典型结构

```text
gate（管 fd、分包、不含业务）
  └─ redirect 给 agent（每客户端一个，或从 agent 池里取）
       └─ call 给逻辑服务（单点权威，持玩家状态）
```

- 连接数上限（`maxclient`）在 gate 上做，别在业务层做。
- 心跳/超时放在 agent 层：gate 只做搬运，定时器在 gate 里会让它变成伪并发热点。
- 掉线清理：`handler.disconnect` 里通知 agent 释放玩家资源，别指望 GC。

## 其他协议

- HTTP 服务端 → [../http.md](../http.md)；对外 HTTP 客户端用 `http.httpc`。
- WebSocket：`lualib/http/websocket.lua` 负责握手与帧，仍需要自己接 socket 事件。
- 长连接自定义协议在分包之上再做一层 `sproto` 序列化 → [../protocol/index.md](../protocol/index.md)。

## 下一步

- 复审清单 → [socket-check.md](socket-check.md)
