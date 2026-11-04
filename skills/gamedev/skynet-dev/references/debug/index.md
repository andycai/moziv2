# 调试、观测与故障定位

读它的时机：服务行为不对、卡住、或要在线上看一个服务的内部状态。

skynet 的主要观测口是 **debug console**（`service/debug_console.lua`），一个监听 TCP 的文本控制台。启动脚本里 `skynet.newservice("debug_console", 8000)` 打开它。

## 控制台命令

| 命令 | 作用 |
| --- | --- |
| `list` | 列出所有服务（地址 + 名字），第一个怀疑点先看它 |
| `stat <addr>` / `stat` | 服务消息队列长度、CPU、消息条数（`skynet.stat`） |
| `info <addr>` | 调用该服务通过 `skynet.info_func` 注册的取数函数 |
| `mem <addr>` / `jmem` / `cmem` | Lua 内存 / LuaJIT 内存 / C 内存 |
| `gc <addr>` | 强制 GC，排查内存是否可回收 |
| `service` / `task <addr>` | 查看服务里未完成的协程堆栈（定位"卡在哪"） |
| `inject <addr> <file>` | 在服务里执行脚本（热更/临时调试） |
| `signal <addr> <sig>` | 向服务发信号（如 `KILL`） |
| `logon` / `logoff <addr>` | 打开/关闭该服务的消息日志 |
| `trace <addr> <proto> <flag>` | 打开消息跟踪 |
| `netstat` | 连接统计 |
| `ping <addr>` | 探测服务活着 |
| `exit` / `kill <addr>` | 退出服务 |

`stat` 与 `task` 是排障主力：

- `mqlen` 持续增长 = 该服务消费不过来（或卡在某个挂起点上）。
- `task <addr>` 能看到每个未完成协程卡在哪一行——"调用方永远不返回"基本都靠它定位。

## 服务内部

```lua
skynet.error("...")                              -- 写日志（目的地由 config.logger 决定）
skynet.info_func(function() return my_stats end) -- 供 console 的 info 命令取数
local n = skynet.stat("mqlen")                   -- 自己也会过载
skynet.trace()                                   -- 打开本消息流程的跟踪，生成唯一 tag
```

- `skynet.error` 是唯一推荐的日志出口；`print` 在 daemon 模式下会丢。
- `skynet.trace()` 打开后，整条跨服务调用链（含 `call` 到的其它服务）都进同一份跟踪日志，排查"这条请求去哪了"最有效。

## 性能定位

```lua
local profile = require "skynet.profile"
local ti = {}   -- 按命令累计

local function dispatch(cmd, ...)
	profile.start()
	local ok, err = pcall(COMMAND[cmd], ...)
	local t = profile.stop()
	local p = ti[cmd] or { n = 0, ti = 0 }
	ti[cmd] = p
	p.n, p.ti = p.n + 1, p.ti + t
end
```

- `profile.start/stop` 返回秒，且会剔除挂起时间，因此量的是"真占 CPU 的部分"。
- 在 `skynet.coroutine` 里调用时要传 `skynet.coroutine.thread()` 得到的线程对象。
- 配合 `skynet.info_func` 注册上去，线上用 `info <addr>` 取。

## 排查顺序（按命中率）

1. **是不是卡在 `call`**：`task <addr>` 看协程堆栈。
2. **是不是过载**：`stat <addr>` 的 `mqlen` 与 CPU。
3. **是不是服务已经不在了**：`list` 里有没有它，调用方是不是拿到了 `call to invalid address`。
4. **是不是整个节点崩了**：日志最后一条 error（未捕获的 error 会带走节点）。
5. **是不是内存**：`mem`/`cmem` 反复 `gc` 后是否回落；不回落多半是 C 指针没释放（见 [../socket/index.md](../socket/index.md)）。
6. **是不是某条消息特别慢**：`trace` + `profile`。

## 线上纪律

- debug console 不要暴露到公网；只监听内网地址，或在跳板机上转发。
- `inject` 是代码执行入口，等同于 root；用完关掉或下线 console。
- 任何"临时改一下"的 inject 都要记录并在下一次重启前排掉，否则重启即回滚、现场再也复现不了。

## 下一步

- 自检 → [debug-check.md](debug-check.md)
- 并发问题 → [../service/concurrency.md](../service/concurrency.md)
