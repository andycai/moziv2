# snax（遗留框架）

读它的时机：维护一个已经在用 snax 的老服务，或读到了 `snax.newservice` / `gateserver` / `loginserver` 这类模块。

上游对 snax 的态度是明确的：**不建议继续使用**，只为兼容而保留。新服务直接用 [skynet API](service/index.md) 手写 dispatch，少一层框架、少一处不懂的行为。

## 它是什么

snax 在服务之上加了三样东西：

- **接口（interface）**：一个服务可以被多个接口复用，接口名决定服务类型。
- **`accept` / `response` 协议**：`accept.xxx(...)` 是"发出去不等回应"，`response.xxx(...)` 是"等回应"。
- **热更（hotfix）**：snax 提供了比裸 skynet 更强的热替换支持。

```lua
local snax = require "skynet.snax"

local obj = snax.newservice("room", "room_interface", room_id)   -- 新建
local obj2 = snax.uniqueservice("player_mgr")                    -- 唯一
obj:accept.enter(uid)
local ok = obj:response.leave(uid)
```

## 用老代码时必须知道的

- `accept` 失败不会抛错；`response` 走 `call` 语义，对方挂掉会抛错。
- snax 服务在 `cluster` 里用另一套寻址：`cluster.snax(node, name)`，与 `cluster.call` 不通用。
- `snax.gateserver` / `snax.loginserver` / `snax.msgserver` 是成熟的接入模板，即便不用 snax 做业务，也值得读一遍它们的 socket 处理方式（见 [socket/index.md](socket/index.md)）。
- `snax.hotfix` 的替换边界比裸 `inject` 清楚，但同样不能替换正在执行中的协程。

## 迁移到裸 skynet 的最小步

1. 把 interface 里的函数改成 `CMD` 表的命令，参数显式传递。
2. `accept.x(a)` → `skynet.send(addr, "lua", "x", a)`；`response.x(a)` → `skynet.call(addr, "lua", "x", a)`。
3. 启动处 `snax.newservice` → `skynet.newservice` / `skynet.uniqueservice`。
4. 逐服务迁移，不要一次全换：snax 与裸服务可以在同一节点共存，靠消息互通。

## 决策规则

- 新功能：不引入 snax。
- 老代码要改：先判断是"在 snax 上改一行"还是"顺手迁出去"。一次改动里只做一件事（见 [best-practices.md](best-practices.md) 的切片原则）。
