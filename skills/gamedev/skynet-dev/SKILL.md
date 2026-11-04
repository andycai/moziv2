---
name: skynet-dev
description: skynet（cloudwu/skynet）Lua 服务端开发与复审：服务生命周期、call/send/response、cluster 跨节点、gate/socket 分包、sproto 协议、sharedata/datacenter、MySQL/Redis、debug_console 排障与 profile 调优。报错、卡住、丢包、过载、启动配置问题都能用。
---

# skynet-dev

skynet 的领域知识：服务模型、消息契约、接入、集群、存储与观测。**工作流不在这里**——缺陷修复、加功能、复审、提交走 `skynet-mode` / `mozi-mode` 的 playbook；本技能只回答"skynet 里这件事应该怎么做、错在哪"。

若存在 `docs/mozi/local/SKYNET-GUIDE.md`，先读它：项目的工具选择与操作边界以它为准，本技能不覆盖项目约定。

## 五条不可让步的规则

1. **时间单位是 1/100 秒**。`sleep(100)` 才是 1 秒。
2. **`call` 必须被回应恰好一次**。抛 error 会被告知（调用方拿到 `call failed`），但正常返回而忘了 `ret` 只会留下一条 `Maybe forgot response` 日志、对端永久挂起；多了会报 `Can't response more than once`。
3. **挂起点之后状态可能已被改**。每个 `call`/`sleep` 后重读状态，或整段放进 `skynet.queue` 临界区。
4. **只读表用 sharedata/sharetable，可变状态归单一服务**。往只读表里写不报错也不生效。
5. **接入层分包是应用层责任**。默认 2 字节大端长度头，单包 65535 上限。

## 参考文件导航

按问题类型取一份，不要整包读。

| 文件 | 读它的时机（触发词） |
| --- | --- |
| `references/service/index.md` | 新建服务、定服务边界、地址与名字、`newservice`/`uniqueservice`/`queryservice`、`skynet.start` |
| `references/service/message.md` | `call` vs `send`、dispatch、`skynet.ret`/`retpack`/`response`、`PTYPE_ERROR`、命令分派 |
| `references/service/lifecycle.md` | 启动顺序、`skynet.init`、`skynet.exit`/`kill`/`abort`、服务重启、热更新 `inject`/`clearcache` |
| `references/service/concurrency.md` | 伪并发、`skynet.queue` 临界区、定时器、超时调用、`fork`、阻塞 worker 线程 |
| `references/service/service-check.md` | 交付前复核对齐：回应、状态、生命周期、契约 |
| `references/cluster/index.md` | 跨节点：`harbor`/`address`/`master`/`standalone`、`cluster.call/send/register/query/proxy`、多播 |
| `references/cluster/cluster-check.md` | 跨节点改动后的复审清单 |
| `references/socket/index.md` | 网关与接入：`socket.listen/start/read`、`netpack` 分包、`gateserver` handler、fd 归属 |
| `references/socket/socket-check.md` | 接入层复审：分包、C 指针释放、连接生命周期 |
| `references/protocol/index.md` | 协议与序列化：sproto 三件套、`sprotoloader` 槽位、`register_protocol`、兼容性 |
| `references/protocol/protocol-check.md` | 协议改动复审 |
| `references/state/index.md` | 共享数据：`sharedata`、`sharetable`、`datacenter`、只读约束与热更 |
| `references/state/state-check.md` | 共享数据复审 |
| `references/db/index.md` | 存储：`skynet.db.mysql`/`redis`/`mongo`、连接归属、落库时机、停机刷库 |
| `references/db/db-check.md` | 存储改动复审 |
| `references/config/index.md` | 启动配置：`thread`/`harbor`/`luaservice`/`logger`/`daemon`、启动失败排查 |
| `references/config/config-check.md` | 配置改动复审 |
| `references/debug/index.md` | 观测：debug_console 命令表、`stat`/`task`/`info`/`trace`、profile 计时、排障顺序 |
| `references/debug/debug-check.md` | 可观测性上线前自查 |
| `references/http.md` | HTTP 服务端（`http.httpd` + sockethelper）与客户端（`http.httpc`）、WebSocket |
| `references/http-check.md` | HTTP 与观测口复审 |
| `references/performance.md` | 提升吞吐/降延迟：`mqlen` 判据、优化顺序、反模式表 |
| `references/snax.md` | 维护遗留 snax 服务、`accept`/`response`、迁移到裸 skynet |
| `references/best-practices.md` | 开工前定四件事、切片原则、代码风格、不要做的事 |
| `templates/config` | **只在真要写启动配置时读**：带注释的最小可用配置 |

## 边界

- `skynet-mode`：把任务路由到 mozi-mode 的 playbook 并叠加 skynet 验证纪律；本技能不路由、不做交付判定。
- `unity-mode` / `unity-cli`：客户端侧；本技能只管服务端（跨端协议改动时两侧都要看，但流程按完成条件归属选一个）。
- `mozi-overhaul`：全仓激进改造；本技能只提供领域事实。

## 验证判据

服务端行为的 `实测` 只有一种：把节点跑起来，走通涉及的消息路径，日志里看到预期的请求/回应。

```bash
./skynet examples/config      # 起节点
# 另一个终端：telnet 127.0.0.1 8000 → list / stat / task <addr>
```

跑不起来就说结论是 `推断`，附日志或 `task` 堆栈。没有 `stat`/`task` 证据的性能结论一律不算交付。
