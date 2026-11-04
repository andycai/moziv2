# 协议与序列化

读它的时机：定客户端/服务端消息格式、加新消息、或排查"发出去的字段收不到"。

skynet 只提供载荷搬运，序列化格式由项目自己选。两种主流选择：

- **sproto**：框架自带（`lualib/sproto.lua`、`sprotoparser.lua`、`sprotoloader.lua`），按 schema 编解码，体积小，适合长连接游戏协议。
- **`skynet.pack`**：框架内的通用序列化，仅用于服务之间（Lua↔Lua）。**不要拿它当客户端协议**：它的格式是框架内部约定，跨语言没有稳定实现。

## sproto 三件套

```lua
-- 1. schema 文本（项目里保存为 proto 文件）
local sprotoparser = require "sprotoparser"
local sprotoloader = require "sprotoloader"

sprotoloader.save(sprotoparser.parse(schema_c2s), 1)   -- 槽位 1：客户端 → 服务端
sprotoloader.save(sprotoparser.parse(schema_s2c), 2)   -- 槽位 2：服务端 → 客户端
```

```lua
-- 2. 每连接一个 host 做请求分派
local host = sprotoloader.load(1):host "package"
local send_request = host:attach(sprotoloader.load(2))

local type, name, args, response = host:dispatch(packet)   -- "REQUEST" | "RESPONSE"
```

- 槽位编号是全局约定，两个方向各占一个；加载必须由一个常驻服务做（例子里是 `protoloader`），且**该服务不能 `skynet.exit()`**，否则 sproto core 被卸载、全局槽位失效。
- `host:attach(resp_proto)` 生成 `send_request(name, args)`，它返回已编码好的包（再自己加 2 字节长度头发出）。
- `host:dispatch` 是字节级解析，配合 [netpack](../socket/index.md) 的分包使用：先按长度头切包，再 `dispatch`。

## 协议设计约束

- **schema 是契约**：新增字段用可选字段（默认值），不要改已有字段的类型或编号含义。删字段等于破坏兼容。
- **命令名即协议名**：`CMD.foo` 改成 `CMD.bar` 是一次协议变更，客户端不更新就收不到回应。改名要走版本化（新旧并存一段时间）。
- **回包结构固定**：客户端按 schema 解，多一个字段是兼容的，少一个必填字段不是。
- **错误用字段表达**：在回包里放 `err`/`code`，不要靠断开连接表达业务失败。
- 大 payload 不要塞一个字段里；先考虑改成"请求 → 分批拉取"。

## 跨节点协议

节点之间的 `call` 用的是 `lua` 协议（`skynet.pack`），只有在混合语言（C 服务、外部进程）时才需要自己注册协议：

```lua
skynet.register_protocol {
	name = "client",
	id = skynet.PTYPE_CLIENT,
	unpack = function(msg, sz) return host:dispatch(msg, sz) end,
	dispatch = function(fd, _, type, ...) ... end,
}
```

- 自定义协议的 `dispatch` 首个参数是来源，第二个是 session；`PTYPE_CLIENT` 等常量定义在 `skynet.h`/`skynet.lua`。
- 协议 id 在全节点唯一，自定义避开框架已用的编号。

## 排查顺序

1. 包有没有被正确分包（打印长度头与包长）。
2. schema 版本和客户端是否一致（最常见原因）。
3. `host:dispatch` 返回的 `type` 是 `REQUEST` 还是 `RESPONSE`，方向搞反会静默丢弃。
4. 字段是否真的进了 `args`（在服务端 dump `args`）。

## 下一步

- 接入层实现 → [../socket/index.md](../socket/index.md)
- 自检 → [protocol-check.md](protocol-check.md)
