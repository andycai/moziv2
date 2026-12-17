# 自主长跑协议（受控运行账本）

按需加载的执行规程：澄清后的需求需要 AI 自己切片、并行、跑到完成、可恢复，只在真正需要人类拍板时挂起。任务路由在 [run](./playbooks/run.md)；切片准入与隔离在 [PARALLEL.md](./PARALLEL.md)，验收与定档在 [GATES.md](./GATES.md)，本文只写运行账本特有条件。

## 数据对象与真相分层

运行目录 `.mozi/run/<run-id>/` 只有三样机器对象：

- `events.jsonl`：追加式事件日志。每行一个 JSON，字段含 `seq`（从 1 连续递增）、`type`、`at`、`lease`（写者租约持有者）与事件自身字段。只由 conductor（父 agent）通过 `run_ledger.py append` 追加；不得手写或改写已有行。worker 只交代码与结构化 report，不碰账本。
- `state.json`：由事件与 git 对账派生的视图，不手写、不当真相；每次 `resume` 重算覆盖。
- `tickets/<id>.md`：唯一给人看的对象；人类改 `回答：` 行或由 conductor 用 `--answer` 记事件。

真相分层：**代码进度以 git 为锚**（分支、worktree、SHA）；账本只存不能从 git 推出的东西——意图、决策、待决问题、重试计数。恢复时先用账本对账 git，出现漂移就报出，不假装无事。

写者租约：同一运行同一时刻只有一个 lease 持有者；每条事件带 `lease`。第二个驱动者用不同 `--actor` 执行 `resume` 时默认拒绝接管。跨会话自动拉起（外部调度器）不在第一版。

## 授权包（开工前只问一次）

写进首条 `run.created` 事件：

- `goal`：一句话目标。
- `acceptance[]`：完成判据，最多 7 条，每条可判定通过/失败。
- `exclude[]`：这次不做的事。
- `policy`：`parallel_limit`（默认 2）、`retry_budget`（默认 2，沿用 GATES 两轮上限）、`evidence_grade`（按 GATES 默认档）、`suspension_triggers[]`（只用下面的挂起闭集）、可逆决定的默认取法。

授权包之外的普通可逆决定由 conductor 按政策默认值继续，记一条 `decision.recorded`，不出票。

## 队列项字段

每条切片由 `slice.added` 声明，字段对应 [PARALLEL.md](./PARALLEL.md) 的六项并带上持久执行信息：

| 字段 | 含义 |
| --- | --- |
| `id` | 运行内唯一短名 |
| `goal` | 切片目标 |
| `deps[]` | 前置切片 id；全部 `accepted` 后才可进入 `ready` |
| `write_scope[]` | 写入范围 |
| `acceptance[]` | 切片级可判定判据 |
| `verify` | 复验命令 |
| `status` | 闭集：`blocked / ready / dispatched / verifying / accepted / failed / needs_human / abandoned` |
| `attempts` | 已派发次数，受 `retry_budget` 约束 |
| `base_sha` | 派发时基线 SHA |
| `branch` | 切片分支 |
| `worktree` | 隔离工作树路径 |
| `handed_back_sha` | worker 交回 SHA |
| `evidence_refs[]` | 验收/审查证据引用 |

## 状态机

切片迁移（闭集，事件驱动）：

| 从 | 到 | 触发 |
| --- | --- | --- |
| `blocked` | `ready` | 全部 `deps` 已 `accepted` |
| `ready` | `dispatched` | `slice.dispatched`：记 `attempt`、`base_sha`、`branch`、`worktree` |
| `dispatched` | `verifying` | `slice.handed_back`：记 `handed_back_sha`、`evidence_refs[]` |
| `verifying` | `accepted` | `slice.accepted`：过 GATES 四段/默认档 |
| `dispatched` / `verifying` | `failed` | `slice.failed`：记原因与证据 |
| `failed` | `ready` | `slice.retried`：`attempts < retry_budget` 或有新证据 |
| 任意非终态 | `abandoned` | `slice.abandoned`：明确放弃并记理由 |
| `blocked` / `ready` | `needs_human` | `ticket.opened` 阻塞该切片 |
| `needs_human` | `blocked` / `ready` | `ticket.answered` 后按依赖重算 |

运行级状态闭集：`running ↔ waiting_human → done | aborted`。只有运行级能进 `waiting_human`，且必须挂着一张未答决策票；遇到闭集即转 `waiting_human` 并停，不派发新切片。

## 挂起闭集（只有这五类出票）

1. 不可逆或对外动作：push 共享分支、force-push、部署、删数据、对外发消息。
2. 完成判据缺失或互相冲突。
3. 两个真实替代方案、代价差明显、事前政策未覆盖。
4. 达到重试预算仍失败且无新证据。
5. 发现超出 `exclude` 的范围蔓延。

其余情况按授权包默认值继续并记 `decision.recorded`。

## 决策票模板

票内容只来自 `ticket.opened` 事件；`resume` 缺文件时按模板渲染。人类改 `回答：` 行即可，`<未答>`、空值不算回答。

```markdown
# 决策票 <id>

- 问题：<一句话问题>
- 选项：A: <选项 A>；B: <选项 B>
- 推荐：A — <一句理由>
- 选「按推荐」后的动作：<动作>
- 被阻塞的切片：<id,...>
- 恢复点：<resume 后从哪一步继续>
- default_on_timeout：off
- 状态：待答
- 回答：<未答>
```

可选 `default_on_timeout` 默认关闭；启用时写清超时后选哪项与依据。

## 事件类型

`lease.acquired`、`run.created`、`slice.added`、`slice.dispatched`、`slice.handed_back`、`slice.accepted`、`slice.failed`、`slice.retried`、`slice.abandoned`、`decision.recorded`、`ticket.opened`、`ticket.answered`、`run.done`、`run.aborted`。事件里的 `seq` 必须连续；`ticket.answered` 同时记 `ticket_id` 与 `choice`。所有事件用 `append` 追加：脚本自动填 `seq/at/lease/run`，写前校验 JSON、保留键、写者租约与派生状态；非法事件不会落盘，已有事件行不可修改。

`ticket.opened` 的 `ticket` 对象含：`id`、`question`、`options`、`recommendation`、`why`、`on_recommend`、`blocked_slices[]`、`resume_point`、`default_on_timeout`。

## 恢复循环（resume）

1. 读 `events.jsonl` 与租约：校验 `seq` 连续；`--actor` 不是当前 lease 持有者就拒绝（退出 3），首条 `lease.acquired` 由第一个成功驱动者写入。
2. 对账 git：用 `git rev-parse` / `git cat-file` / worktree 检查每条切片的 `base_sha`、`branch`、`worktree`、`handed_back_sha`；不一致列为 `DRIFT`。有漂移只报告并停下，修好漂移前不推进状态、不派发。
3. 处理票：票文件 `回答：` 已填或传入 `--answer <id>=<choice>` 时追加一次 `ticket.answered`；已答票不重开、不重问。
4. 由 DAG 与已 `accepted` 集合重算就绪集、写 `state.json`、渲染票文件。
5. 有未答票 → `waiting_human` 停；全部切片 `accepted/abandoned` → `done`；否则按 `parallel_limit` 在有界窗口内派发就绪切片，`ready` 准入看 PARALLEL 两道准入。
6. 切片 `verifying → accepted` 只看 GATES 四段与默认档；缺独立角色时标 `推断` 并记缺口。

## 最小脚本

技能自带可复跑入口 [scripts/run_ledger.py](./scripts/run_ledger.py)：

```bash
python3 <技能目录>/scripts/run_ledger.py status --run-dir .mozi/run/<id>
python3 <技能目录>/scripts/run_ledger.py next   --run-dir .mozi/run/<id>
python3 <技能目录>/scripts/run_ledger.py append --run-dir .mozi/run/<id> --actor <lease> --type <event-type> --data @payload.json
python3 <技能目录>/scripts/run_ledger.py resume --run-dir .mozi/run/<id> --actor <lease> [--answer <id>=<choice>]
```

`--data` 接受 JSON 对象字符串、`@文件` 或 `-`（stdin）；嵌套对象（如 `ticket`）优先用 `@文件` 或 `-`，不要手拼 JSON 行。首条事件必须是 `run.created`：账本文件尚不存在时，`append --type run.created` 会在校验通过后创建账本并写入首条事件（校验失败不留空文件）；其他类型在缺账本时拒绝落盘。

`status` / `next` 只读；`append` 追加一条受校验事件；`resume` 追加必要事件、写 `state.json`、建/更新票文件。有 `DRIFT` 时 `status` 与 `resume` 退出 1 并打印 `DRIFT ...`；第二驱动者退出 3。运行到 `done` 后，已验收切片的 `worktree` 仍未删除会被 `status` 报为收尾清理漂移，清理后才能干净收尾。

## 准入与验收边界

- 出 `ready`：看 [PARALLEL.md](./PARALLEL.md) 两道准入与切片六项；不另写一套规则。
- `verifying → accepted`：看 [GATES.md](./GATES.md) 四段与默认档；证据引用记进 `evidence_refs[]`。
- 收尾清理：运行到 `done` 后，`accepted` 切片仍残留 worktree 会被 `status` 报 `DRIFT`（`收尾清理缺失`）；按 [PARALLEL.md](./PARALLEL.md) 清理后再交付。
- 断点由事件 + git 对账派生，不写手抄快照：最小信息就是运行状态、就绪集、在飞切片的 `base_sha/branch/worktree/last_phase`、未答票与已做决策摘要。
- `.mozi/run/` 随仓库入库（见 `docs/mozi/AGENTS.md`），不放进检索；它是过程账本，不是验收证据本身。
