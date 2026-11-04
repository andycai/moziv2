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

- `response("TEST")` 返回是否还没回应过（未回时 `true`，回完变 `false`），用于"先回错、后回结果"的分支判断。
- 不回应的路径必须显式 `skynet.ignoreret()`，否则会话号挂在服务里，框架会打 `Maybe forgot response session N from :ADDR`。

## 错误如何传播

两条路径的行为不同，分清楚就能直接定位：

| 服务端发生什么 | 调用方（`call`）看到 | 日志 | 节点 |
| --- | --- | --- | --- |
| 抛了 error | `call failed` | `lua call [.. to .. : N msgsz = M] error : ...` | 继续跑 |
| 正常返回但没 `ret` | **永久挂起** | `Maybe forgot response session N from :ADDR` | 继续跑 |
| `response(false)` | `call failed` | — | 继续跑 |
| 服务在处理中退出 | `call failed` | — | 继续跑 |
| 目标地址已失效 | `call to invalid address` | — | 继续跑 |

以上均实测于 skynet master（单节点、`harbor = 0`）。要点：

- **节点不会因为 dispatch 报错而退出**。C 侧 `lua_pcall` 接住、打日志、销毁那条协程，服务继续处理后续消息。
- 对 `send` 进来的消息，上表第三列之外无人知晓：发方永远"成功"，错误只存在日志里。
- 真正难查的是第二行：没有任何 error，只有一条 `Maybe forgot response` 警告（而且只在会话泄漏时打），对端就那样挂着。排查时先 `grep 'Maybe forgot response'`。

## 载荷

- `skynet.pack(...)` 生成 `msg, sz`，`skynet.unpack(msg, sz)` 还原；`skynet.packstring` 用于需要字符串的场合，`skynet.tostring` 转成文本而不解析。
- 没有实际的消息大小上限（`MESSAGE_TYPE_MASK` 是 `SIZE_MAX >> 8`，64 位下可达 2^56 字节）；实测 4MB 字符串往返正常。真正的限制是内存与序列化开销，不是一段硬阈值。
- 跨服务传的是副本，别用 `pack` 传函数、userdata、coroutine；需要共享句柄就传 id 并在接收端查表。

## 命令分派约定

- 用一张 `CMD` 表做白名单，未知命令直接报错；`assert(CMD[cmd])` 比静默返回 nil 好排查。
- 命令名字符串是有线协议的一部分，改名等于改协议，至少要同时改所有调用方（含跨节点）。
- 需要在 dump 里看懂的入口加一层 `skynet.error` 或 [profile](../debug/index.md)。

## 下一步

- 挂起之后状态被别人改了怎么办 → [concurrency.md](concurrency.md)
- 跨节点调用 → [../cluster/index.md](../cluster/index.md)
