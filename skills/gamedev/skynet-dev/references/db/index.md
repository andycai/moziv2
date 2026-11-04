# 存储与数据库

读它的时机：接 MySQL/Redis/MongoDB、设计落库时机、或排查"数据丢了"。

skynet 自带三个客户端（都在 `lualib/skynet/db/`），都不带连接池、不带重连策略、不带 ORM，也不是事务管理器。

## 三条铁律

1. **阻塞调用一律 `call` 给独立的 db 服务**。任何 `skynet.call` 到数据库的调用都会挂起当前协程；如果它发生在玩家状态服务里，这个服务在处理期间不能再响应别的消息——所以把 DB 访问集中到独立服务，业务服务只 `call` 它。
2. **连接是资源，必须显式管理**。每个连接服务持有一个连接（或极少数），断了要重连并让调用方拿到明确错误。
3. **没有分布式事务**。跨多条 `call` 的写入不原子，必须自己设计补偿或"单点权威 + 顺序写"。

## MySQL

```lua
local mysql = require "skynet.db.mysql"

local db = mysql.connect {
	host = "127.0.0.1", port = 3306,
	database = "game", user = "u", password = "p",
	max_packet_size = 64 * 1024,
}
local res = db:query("select * from player where id = 1")
local stmt = db:prepare("insert into log(v) values(?)")
db:execute(stmt, value)
db:stmt_close(stmt)
```

- `query`/`execute` 都是挂起式调用，必须在能挂起的协程里；它们抛错即网络/语法错误，要 `pcall`。
- 拼接 SQL 一定走 `db:quote_sql_str` 或 `prepare`，不要 `..` 拼字符串。
- `db:ping()` 做健康检查；重连要重建连接对象并替换持有者。

## Redis

```lua
local redis = require "skynet.db.redis"

local r = redis.connect { host = "127.0.0.1", port = 6379, db = 0 }
r:set("k", "v")
local v = r:get("k")

local pipeline = r:pipeline()      -- 批量，减少往返
local watch = redis.watch { ... }  -- 订阅
```

- `pipeline` 是唯一的批量手段；逐条命令的网络往返就是延迟。
- 用作缓存时缓存失效策略要显式：写库成功后删缓存，比"过期时间"可靠。

## MongoDB

`lualib/skynet/db/mongo.lua`，用法与官方驱动同构（`mongo.client`、`db:createCollection`、`cursor:next`）。同样需要独立的服务持有连接。

## 落库时机

| 策略 | 适用 | 代价 |
| --- | --- | --- |
| 每次变更立即写 | 关键资产、交易 | 延迟高，DB 成为单点 |
| 定时批量（如 30s / 退线时） | 常规玩家数据 | 进程崩溃丢最后一个窗口 |
| 只写日志 + 重放 | 可重建的状态 | 需要幂等重放 |

选择必须写进文档（`docs/mozi/local/ARCHITECTURE.md` 的稳定事实），否则下一个人会假设"已经实时落库"。

## 优雅停机

节点被要求下线时：拒绝新连接 → 等业务排空 → 把内存状态刷库 → `skynet.exit()`。刷库动作要在一个仍活着的 db 服务里完成，且不能依赖已被 kill 的服务。没有这一步的方案要显式写"接受丢失窗口"。

## 排查顺序

1. 连接对象还活着吗（`ping`）。
2. 调用点是否在能挂起的协程里（不在会直接 error）。
3. 是否阻塞了整个玩家服务（看 `mqlen`）。
4. 写入是真的执行了，还是 `pcall` 吞了错误（日志里有没有 SQL 错误）。

## 下一步

- 自检 → [db-check.md](db-check.md)
- 停机与生命周期 → [../service/lifecycle.md](../service/lifecycle.md)
