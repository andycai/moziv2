# 启动、退出与热更新

读它的时机：服务起不来、初始化顺序不对、要下线或替换一个正在跑的服务。

## 启动链

```text
skynet <config>
  └─ bootstrap（config.bootstrap，默认 "snlua bootstrap"）
       └─ launcher / service_mgr / datacenterd …
            └─ start 脚本（config.start）
                 └─ skynet.newservice("xxx")  → 被启服务的 skynet.start(f)
```

- `config.start` 指向的脚本只在启动时跑一遍，它通常只负责拉起常驻服务，然后 `skynet.exit()` 退出自己。
- 别在主启动脚本里留业务逻辑：它退出后就没有"主服务"这个概念了。
- `skynet.init(f)` 注册的初始化函数在服务处理任何消息之前执行，且只会执行一次；模块级副作用放这里比放 `require` 顶层安全。

## 被启服务的入口

```lua
local skynet = require "skynet"
local mode = ...            -- newservice(name, ...) 传进来的参数

skynet.start(function()
	if mode ~= "agent" then
		skynet.error("unexpected mode", tostring(mode))
		skynet.exit()
		return
	end
	skynet.dispatch("lua", dispatch)
end)
```

- `skynet.start` 的函数体在服务就绪后执行一次；在它之前注册 dispatch 也可以，注册动作本身不依赖顺序。
- 同一个脚本被多次 `newservice` 会跑出多个独立服务，参数用来自区分。

## 退出

- `skynet.exit()` 结束当前服务。**先注销名字**（`skynet.uniqueservice` 出来的服务若不注销，名字会一直指向已死的地址）。
- 主动杀别的服务：`skynet.kill(addr_or_name)`（来自 `skynet.manager`）；它不走优雅关闭，别用来保存状态。
- `skynet.abort()` 直接结束整个节点，任何清理都不会跑。它只应该出现在启动阶段的致命错误里。
- 服务退出时，未完成的 `call` 会在调用方拿到 `call failed`；`send` 的消息直接消失。上游要么重试、要么把状态放在能重启的服务里。

## 重启与状态

服务是不可恢复的：地址变了，进程内不共享任何东西。所以"重启服务"等于"重新初始化 + 从数据库/共享表读回状态"。设计时先问：这个服务丢掉内存状态后，能不能不丢业务数据地重新起来？

## 热代码更新

skynet 没有可靠的服务级热替换。可用的手段按风险排序：

1. **`debug_console` 的 `inject addr file`**：在目标服务里执行一段脚本，适合替换一张 `CMD` 表或改一个常量的值。改完的代码只影响之后进来的消息。
2. **`clearcache`**：清掉 `require` 缓存，让下次 `require` 重新加载。已有的闭包不会更新。
3. **重启服务**：唯一能保证"新代码完整生效"的做法。前提是有持久化状态或可重放日志。

约束：`inject` 期间正在处理的消息跑的是旧协程；热更的模块如果持有上一条消息留下的局部状态，注入后两边会不一致。所以热更新只用于紧急止血，改完要排一次真正的重启。

## 下一步

- 启动参数与配置项 → [../config/index.md](../config/index.md)
- 退出时的数据落盘 → [../db/index.md](../db/index.md)
