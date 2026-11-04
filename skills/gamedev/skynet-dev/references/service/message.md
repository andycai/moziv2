# 消息与回应

读它的时机：写 dispatch、选 `send` 还是 `call`、或排查"调用方一直不返回"。

## 两种发送

| API | 语义 | session |
| --- | --- | --- |
| `skynet.send(addr, typename, ...)` | 投递后立刻返回，不等回应 | 0 |
| `skynet.call(addr, typename, ...)` | 挂起当前协程，等对方回应 | 非 0 |
| `skynet.redirect(dest, source, typename, ...)` | 把消息转投给 dest，但把 source 当作来源 | 由协议决定 |
| `skynet.rawsend` / `skynet.rawcall` | 不经过 pack，直接传 `msg, sz` | 同上 |

`send` 的语义是"尽力投递"：对方处理出错、退出、消息被丢弃，发起方都收不到通知。需要确认的路径一律用 `call`。

## 接收端

```lua
skynet.dispatch("lua", function(session, source, cmd, ...)
	local f = CMD[cmd]
	if not f then
		error("unknown cmd " .. tostring(cmd))
	end
	f(source, ...)
end)
```

- 参数布局固定：`session`（回应会话号）、`source`（来源地址）、之后是发送方 `pack` 进来的值。
- `session == 0` 表示这是 `send`，没有人在等回应；此时 `skynet.ret` 是空操作。
- 同一服务内多条消息各自跑在独立协程里，但同一时刻只有一个在跑（除非它挂起）。

## 回应

```lua
skynet.ret(skynet.pack(a, b))   -- 显式
skynet.retpack(a, b)            -- 等价写法
```

需要"稍后回"或"可能不回"时用 `skynet.response`——它把回应动作变成一个函数，且只能调用一次：

```lua
local response = skynet.response()
skynet.fork(function()
	local ok = do_work()
	response(ok, result)      -- ok 为 false 时向调用方回 PTYPE_ERROR
end)
```

- `response("TEST")` 返回是否还没回应过，用于"先回错、后回结果"的分支判断。
- 不回应的路径必须显式 `skynet.ignoreret()`，否则会话号会挂在服务里。

## 错误如何传播

- dispatch 里抛出的 error → 节点级崩溃（见 [index.md](index.md) 第 5 条）。要隔离就把业务包在 `pcall` 里，用 `response(false)` 回错。
- 回应是 `PTYPE_ERROR`（`response(false)`，或来源服务在处理途中退出）→ 发起方 `skynet.call` 抛 `call failed`。
- 目标地址已失效 → `skynet.call` 抛 `call to invalid address`。
- `send` 触发的一切错误只在日志里出现，发起方永远成功。

## 载荷

- `skynet.pack(...)` 生成 `msg, sz`，`skynet.unpack(msg, sz)` 还原；`skynet.packstring` 用于需要字符串的场合，`skynet.tostring` 转成文本而不解析。
- 大包会失败：`call` 的 `pack` 返回 nil 时框架会改发 `PTYPE_ERROR`，不要假定任意大的 table 都能传。
- 跨服务传的是副本，别用 `pack` 传函数、userdata、coroutine；需要共享句柄就传 id 并在接收端查表。

## 命令分派约定

- 用一张 `CMD` 表做白名单，未知命令直接报错；`assert(CMD[cmd])` 比静默返回 nil 好排查。
- 命令名字符串是有线协议的一部分，改名等于改协议，至少要同时改所有调用方（含跨节点）。
- 需要在 dump 里看懂的入口加一层 `skynet.error` 或 [profile](../debug/index.md)。

## 下一步

- 挂起之后状态被别人改了怎么办 → [concurrency.md](concurrency.md)
- 跨节点调用 → [../cluster/index.md](../cluster/index.md)
