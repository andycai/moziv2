# 集群与跨节点调用

读它的时机：单机核数不够、要按区服/场景拆节点、或排查"跨节点调用收不到回应"。

先算一笔账：同一台机器上多开线程的并行度远高于加机器。只有在**单机能力到顶**或**需要独立部署单元/故障域**时才上集群。

## 节点配置

每个节点一份配置，靠三个字段定位自己：

```lua
harbor = 1                       -- 本节点 harbor id，0 表示单节点
address = "127.0.0.1:2526"       -- 本节点内部监听地址（harbor 之间）
master = "127.0.0.1:2013"        -- 集群中心（standalone 节点提供）
standalone = "0.0.0.0:2013"      -- 提供 master 服务，通常只有一台
```

`harbor = 0` 且没有 `standalone` 就是最简单的单节点模式，此时 `skynet.harbor()` 恒为 0 且跨节点 API 无意义。

## 节点间寻址

```lua
local cluster = require "skynet.cluster"

cluster.reload { db = "127.0.0.1:2528", game1 = "127.0.0.1:2529" }  -- 节点名 → 地址
cluster.open "db"                    -- 监听一个端口供别的节点接入
cluster.register("sdb", addr)        -- 把本节点服务注册进全局名
cluster.query("db", "sdb")           -- 在别的节点查名 → 远端地址
cluster.unregister "sdb"
```

调用方式与本地一致，只是多一个节点前缀：

```lua
local r = cluster.call("db", "sdb", "lua", "GET", "k")
cluster.send("db", "sdb", "lua", "PUSH", payload)
```

- `cluster.proxy(node, name)` 把远端服务包成本地可直接 `skynet.call` 的句柄；本地/远端切换不用改调用点。
- `cluster.snax(node, name)` 只用于遗留 snax 服务（见 [../snax.md](../snax.md)）。

## 语义边界（比 API 更常出错）

- **跨节点 `call` 可能失败**：目标节点不可达、服务已退出、网络断开，调用方拿到 `call failed`。跨节点调用一律带超时与重试策略，本地调用可以不管。
- **顺序只在一条连接内成立**：同节点内的消息顺序由单个连接保证；跨节点并发多个来源时不要假设全局顺序，需要顺序就带自增序列号自己排序。
- **没有分布式事务**：跨节点写入要么做补偿，要么把写集中到一个权威服务（推荐：数据只归一个节点所有，别处只调用它）。
- **节点名是配置，不是常量**：`cluster.reload` 后新连接才生效，硬编码节点名会让扩缩容变成改代码。
- **全局限流**：一个节点被打满会通过 `call` 把压力回传到上游，跨节点调用必须限并发。

## 广播

`skynet.multicast` / `skynet.multicastd` 提供节点内多播（一个订阅表 + 逐目标 `send`），适合"配置变更通知"这类事件。跨节点广播不在框架内，需要自己用 `cluster.send` 循环，或落 datacenter + 版本号轮询。

## 排查顺序

1. 对端节点活着吗（`debug_console` 的 `list`、`ping`）。
2. 名字解析对不对：`cluster.query(node, name)` 是否返回地址。
3. 端口/`cluster.open` 是否真的监听了：`netstat`。
4. 是否只是慢：对端 `mqlen`、`stat` 是否堆积（见 [../debug/index.md](../debug/index.md)）。

## 下一步

- 复审清单 → [cluster-check.md](cluster-check.md)
- 跨节点协议序列化 → [../protocol/index.md](../protocol/index.md)
