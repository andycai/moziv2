# 挂起、伪并发与定时器

读它的时机：要在消息处理里做异步、出现时序错乱/状态被改、或要写定时逻辑。

## 时间 API

两个容易搞混的时间接口：

```lua
skynet.sleep(100)                    -- 睡 1 秒（ti 单位 = 1/100 秒）
skynet.timeout(50, function() end)   -- 50cs 后执行
skynet.now()                         -- 节点启动至今的 cs 数
skynet.time()                        -- 当前的 UTC 时间，单位是秒（= now/100 + starttime）
skynet.starttime()                   -- 节点启动时刻（秒）
```

**`sleep`/`timeout`/`now` 是 centisecond，`time` 是秒。** 三者混用是"定时器快了 100 倍"的典型来源，需要绝对时间就用 `skynet.time()`，算间隔用 `skynet.now()`。

## 挂起即让出

```lua
local co = coroutine.running()
skynet.sleep(10)          -- 挂起 10cs
skynet.call(addr, ...)    -- 挂起直到对方回应
skynet.wait()             -- 挂起直到 skynet.wakeup(token)
skynet.fork(f, ...)       -- 另起一个协程跑 f，不阻塞当前流程
```

**伪并发**：服务在挂起期间会继续处理别的消息。于是"先到的消息先处理完"不成立，且每个挂起点之后，服务的内部状态都可能已被别的消息改过。

```lua
-- 反例：两次读之间，别的消息可能改了 balance
local a = state.balance
local r = skynet.call(bank, "lua", "withdraw", 100)
state.balance = a - 100          -- 用的是过期快照
```

规则：任何 `call`/`sleep`/`wait` 之后，先重新读状态，或者把整段逻辑放进临界区。

## 临界区

`skynet.queue` 把一段逻辑串行化，即使中间有阻塞调用：

```lua
local queue = require "skynet.queue"
local cs = queue()                 -- 每个服务一个

function CMD.withdraw(...)
	cs(function()                   -- 同一队列内的调用依次执行
		-- 这里可以安全地 call + 改状态
	end)
end
```

- 队列只保护经由它的路径；不经过 `cs` 的代码照样能插进来。
- 在 `cs` 内再调 `cs` 是合法的（可重入），不会死锁。
- 队列不解决吞吐：一条慢消息会把它后面的全部排住，长期阻塞的调用不要放进共享队列。

## 定时器与超时

- `skynet.timeout(ti, f)` 由框架的定时器线程触发，`f` 在新的协程里跑，不串行于当前消息。
- 定时器回调里再次 `timeout` 就得到周期循环；服务退出后仍在排队的定时器不会再触发。
- 精度不保证：`sleep` 只保证"不早于"，定时器密集时会晚。
- 超时调用没有内置 API，用下面的形状（`skynet.fork` + `sleep` + `wakeup`）：

```lua
local function timeout_call(ti, ...)
	local co = coroutine.running()
	local ret
	skynet.fork(function(...)
		ret = table.pack(pcall(skynet.call, ...))
		if co then skynet.wakeup(co) end
	end, ...)
	skynet.sleep(ti)
	co = nil                       -- 超时后不再唤醒
	if ret then
		if ret[1] then return table.unpack(ret, 1, ret.n) end
		error(ret[2])
	end
	return false                   -- 超时
end
```

## 不要阻塞 worker 线程

`skynet.sleep` / `call` 挂起的是协程，代价很低；纯 Lua 的长循环（几十万次以上）是真的占住一个 worker 线程，会拖慢同节点所有服务。把长计算切成片，用 `skynet.fork` + 周期性 `sleep` 让出，或者挪到独立服务里限制并发数。

## 下一步

- 观测 `mqlen`、单个消息耗时 → [../debug/index.md](../debug/index.md)
- 跨节点调用也是挂起 → [../cluster/index.md](../cluster/index.md)
