# HTTP 服务与客户端

读它的时机：要对外提供 HTTP 接口、或在 skynet 里调外部 HTTP API。

框架只提供协议解析库（`lualib/http/`），不提供 Web 框架：路由、中间件、JSON 都由你决定。

## 服务端

`httpd` 只解析/生成报文，socket 读写由你注入（`sockethelper` 把 skynet socket API 包成阻塞读写）：

```lua
local httpd = require "http.httpd"
local sockethelper = require "http.sockethelper"
local urllib = require "http.url"

local function response(id, ...)
	local ok, err = httpd.write_response(sockethelper.writefunc(id), ...)
	if not ok then skynet.error("httpd response", err) end
end

local code, url, method, header, body = httpd.read_request(sockethelper.readfunc(id), 8192)
```

- `read_request` 的第二个参数是请求体上限（防止被大 body 打爆），不传则不限制。
- `code ~= 200` 表示报文本身有问题，回对应错误码即可。
- `sockethelper.socket_error` 表示客户端断连，不算异常。
- 常见的"一服务处理全部请求"结构：主服务 `socket.listen`，accept 后把 fd 分给一批 agent 服务（轮询或按负载），每个 agent 自己读写并 `socket.close`。
- 慢接口（访问 DB / 外部 API）必须拆到独立服务或加并发上限，否则一个慢请求会阻塞同服务的其它请求。

## 客户端

```lua
local httpc = require "http.httpc"

httpc.timeout = 300                          -- 连接超时，单位 cs；**默认 nil，即不设超时**

local recvheader = {}                        -- 响应头写进这张表（第 4 个参数）
local status, body = httpc.get("example.com", "/api/x?y=1", recvheader)
local status2, body2 = httpc.post("example.com", "/api/x", { y = 1 })
local s3, b3 = httpc.request("PUT", host, url, recvheader, requestheader, content)
```

**返回值只有两个：`status, body`。** 响应头不是返回值，而是你传进去的 `recvheader` 表被就地填充，**键已小写化**（`X-Probe` 要取 `recvheader["x-probe"]`）。失败**不返回 nil，而是直接 `error(...)`**。实测：连一个没人监听的端口，`pcall` 拿到 `false, "[Socket Error] : connect failed host = 127.0.0.1 port = 80 timeout = nil err = ..."`——注意 `timeout = nil`，它默认根本没设超时，必须自己赋 `httpc.timeout`。

实测的成功路径（对本地 `http.server` 请求一个不存在的路径）：`pcall(httpc.get, "127.0.0.1:18899", "/x", recvheader)` → `ok=true status=404 bodylen=460`，`recvheader` 里是 `connection/content-length/content-type/date/server` 全部小写键。
- 默认没有连接复用（每次 request 新建连接、关闭），高频调用会累积 TIME_WAIT；批量场景自己维持 channel 或换成长期连接协议。
- 需要限制响应大小时用 `httpc.request_stream` 自己读 body。
- HTTPS 走 `lualib/http/tlshelper.lua`，依赖编译时带 TLS 支持。
- 外部 API 调用一律带超时（见 [concurrency.md](service/concurrency.md) 的 `timeout_call`），并放在独立服务里，避免拖住业务服务。

## WebSocket

`lualib/http/websocket.lua` 提供握手与帧编解码，事件循环仍由你接 socket。给游戏客户端用 WS 时，注意帧与 2 字节长度头是两套封装，别混用。

## 安全与运维

- 监听地址显式写 `0.0.0.0` 或具体网卡，不要依赖默认值。
- 请求体上限、header 数量上限都设一个；`httpd` 已有 header 行数与大小的内部上限，但 body 要自己限。
- 慢请求/慢连接需要自己的超时：`httpd` 是阻塞读，一个不说话的客户端会占住一个协程。
- 不要把 debug_console 和 HTTP 服务放同一端口/同一服务。

## 下一步

- 接入层分包 → [index.md](socket/index.md)
- 自检 → [http-check.md](http-check.md)
