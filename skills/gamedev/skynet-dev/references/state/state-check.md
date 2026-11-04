# 共享数据复审清单

读它的时机：新增或改动 `sharedata` / `sharetable` / `datacenter` 的用法之后。

- [ ] 只读数据用 `sharedata`/`sharetable`，可变数据归单一服务所有。
- [ ] 只读表没有任何写入路径（`sharedata` 的代理禁止改写，不要在里面存可变量）。
- [ ] owner 服务是 `uniqueservice`；热更走 `update`，不是重复 `new`。
- [ ] 读方在 owner 发布之后才取数据；启动顺序有依赖就跑 `datacenter.wait`。
- [ ] `datacenter` 只存节点内小状态，没有把它当持久化用。
- [ ] `datacenter` 的键带归属者命名空间，不同服务不撞名。
- [ ] 热更有版本号或旧表保留，可回滚。
- [ ] 大表一次性 `queryall`，不是循环里逐表 `query`。
