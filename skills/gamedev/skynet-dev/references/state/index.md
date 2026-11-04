# 共享数据与数据中心

读它的时机：要在大批服务间共享只读配置表，或要在服务之间传"全局小状态"。

## 选型

| 需求 | 用什么 |
| --- | --- |
| 大块只读配置（配表、地图、掉落表） | `sharedata`（共享一份，不复制） |
| 需要跨节点、可按版本热更的只读表 | `datacenter` + `sharetable` |
| 少量可变全局值（开关、时间戳、版本号） | `datacenter.set` / `get` / `wait` |
| 每个服务自己的状态 | 服务内局部变量，别共享 |

反例：把玩家数据放进 `sharedata`。它共享的是只读数据，`query` 回来的代理**禁止改写**；可变数据归某个单一服务所有。

## sharedata

```lua
local sharedata = require "skynet.sharedata"

skynet.start(function()
	sharedata.new("config_item", big_table)      -- 发布（需要一个 owner 服务，通常 uniqueservice）
	local cfg = sharedata.query("config_item")   -- 任何服务里取到同一份
end)
```

- 发布方通过 `skynet.uniqueservice` 保证唯一；同名对象用 `update` 更新，不要重复 `new`。
- 热更：`sharedata.update(name, new_table)`。持有者会**懒更新**——更新后第一次访问才看到新版本，同一条消息处理过程内看到的版本一致。
- `sharedata.flush()` 不是"刷新到新版本"，它只是让本服务丢掉仍持有的老版本访问器；频繁更新时要调它回收内存。
- `query` 返回的是只读代理，赋值会失败；分支可以赋值给 local 安全持有，但把叶子值取出来后就再也跟不上下一次 `update`——所以要持有至少一级表再逐次索引。
- `sharedata.deepcopy(name)` 拿可写副本，只在真需要改的场合用（代价是整表复制）。

## datacenter

中心化的键值表，由引导阶段启动的 `datacenterd` 持有：

```lua
local datacenter = require "skynet.datacenter"

datacenter.set("my_service", "version", 3)     -- 第一个参数是归属者名
local v = datacenter.get("my_service", "version")
datacenter.wait("my_service", "ready")         -- 阻塞直到被 set 过
```

- 语义是"进程内全局变量 + 变更通知"，**不是数据库**：节点重启即清空。
- 键的第一个参数（归属者）是命名空间，不同服务用不同名字避免撞车。
- `wait` 会挂起当前协程，用在启动同步上；不要在消息处理的中途 `wait` 一个可能永远不来的值。

## sharetable

`sharetable` 把一份 Lua 表/文件加载进共享内存，跨服务只读、支持 `update` 与版本通知，常用于跨节点配表分发：

```lua
local sharetable = require "skynet.sharetable"

local cfg = sharetable.loadfile("config/item")   -- 通常由唯一的 config 服务加载
local same = sharetable.query("config/item")     -- 其它服务取
```

- 只有 `loadtable`/`loadfile` 的执行者能改；其它服务 `query` 到的是只读视图，要看到更新得自己调 `sharetable.update`。
- **只支持节点内共享**：跨节点没有内置同步，靠每个节点各自加载同一份源文件，或自己写分发逻辑。
- 大表用 `queryall(filenamelist)` 一次取多个，减少多次跨服务调用。

## 复审要点

- 只读表确实没有被写入：`sharedata` 的代理禁止改写，`sharetable` 要经 `update` 才换版本。
- 版本号/开关类状态只放一处，别一半在 datacenter、一半在配置表。
- 热更路径有回滚手段：发布新表前保留旧表，`update` 失败能回退。
- 启动顺序明确：读方在 owner 发布之后才 `query`，否则拿到 nil。

## 下一步

- 启动顺序与 `skynet.init` → [../service/lifecycle.md](../service/lifecycle.md)
- 自检 → [state-check.md](state-check.md)
