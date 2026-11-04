# 服务模型

读它的时机：新建服务、决定服务边界、或搞不清"地址"与"名字"的区别。

## 一句话模型

一个 skynet 节点是一个操作系统进程；服务是进程里的一个 Lua VM；服务之间只通过消息通信，没有共享内存。框架把消息串行投递给同一个服务，所以服务的内部状态通常不需要锁——前提是不在消息处理中途让出执行权（见 [concurrency.md](concurrency.md)）。

## 最短骨架

```lua
local skynet = require "skynet"

local CMD = {}

function CMD.echo(what)
	return "hello " .. what
end

skynet.start(function()
	skynet.dispatch("lua", function(session, source, cmd, ...)
		local f = assert(CMD[cmd], "unknown cmd: " .. tostring(cmd))
		skynet.ret(skynet.pack(f(...)))
	end)
end)
```

启动脚本里 `local addr = skynet.newservice("my_service")`，之后 `skynet.call(addr, "lua", "echo", "x")`。

## 何时该拆服务

拆：有独立的失败域或扩缩需求、要独占阻塞资源（数据库连接、文件句柄）、外部连接的唯一所有者、能单独重启或单独观测。

不拆：只是"代码太长"。两个服务之间靠 `call` 串起来，等于把一次函数调用换成一次挂起 + 一次调度；拆错的代价是每加一个功能就多一条消息链，且事务边界被切碎。

## 地址与名字

- 地址是数字句柄；`skynet.self()` 取自己。地址只在服务存活期间有效，服务退出后对它的 `call` 会报 `call to invalid address` 或 `call failed`。
- 名字是节点内的注册表：`skynet.register("X")` 注册自己，`skynet.name("X", addr)` 给别的地址起名，`skynet.localname("X")` 查回来。
- `skynet.send` / `skynet.call` 的首参既可以是地址，也可以是已注册的字符串名。
- 三种启动方式要分清：
  - `skynet.newservice(name, ...)` 每次调用新建一个实例；
  - `skynet.uniqueservice(name, ...)` 已存在就返回它的地址，**不会重启**；
  - `skynet.queryservice(name, ...)` 只查询唯一服务，不存在则报错（不要用它做"没有就创建"）。
- 服务启动参数经 `newservice` 传入，在被启服务里用 `local mode = ...` 取到。

## 五条硬规则

1. **时间单位**：`skynet.sleep(ti)` / `skynet.timeout(ti, f)` / `skynet.now()` 是 **1/100 秒（centisecond）**；`skynet.time()` 例外，它返回**秒**级的 UTC 时间。把毫秒直接填进去会得到 1/10 的时长。
2. **`call` 必须被回应恰好一次**。抛 error 会被告知（调用方拿到 `call failed`），但**正常返回而忘了 `ret`** 只会让框架打一条 `Maybe forgot response session N from :ADDR` 日志，调用方永久挂起。多了会报 `Can't response more than once`。
3. **服务之间不共享可变 table**；跨服务传的是消息序列化后的副本。要共享只读大表用 [sharedata](../state/index.md)。
4. **单服务是单点**。同一条消息处理链上卡住的服务会让上游 `mqlen` 单调增长，这就是线上"卡顿"的常见形态。
5. **dispatch 里的 error 不杀节点，也不挂调用方**。C 侧 `lua_pcall` 接住它、打一条 `lua call [.. to .. : N msgsz = M] error : ...` 日志，那条协程销毁，节点继续跑；若是 `call` 进来的，调用方拿到 `call failed`；若是 `send` 进来的，发方毫无感知。真正会挂住的是"正常返回却没 `ret`"。

## 下一步

- 发消息、回应、错误传播 → [message.md](message.md)
- 启动顺序、退出、热更新 → [lifecycle.md](lifecycle.md)
- 挂起、伪并发、定时器 → [concurrency.md](concurrency.md)
- 写完自检 → [service-check.md](service-check.md)
