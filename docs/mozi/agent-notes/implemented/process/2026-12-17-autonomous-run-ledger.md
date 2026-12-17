# Agent Note: 自主长跑运行账本与 `.mozi/run/` 契约

Status: implemented

## 问题

澄清后的需求交给 AI 长跑时，切片进度、待决问题与重试只存在会话里：换会话或中断后只能重问、重做，且人类确认点没有可核对的载体。同时「一份事实写两遍必然漂移」：手写断点/计划文件会与真实 git 进度分叉，报告文件又容易被后来者误当验收证据。需要一个只收机器对象、可对账、只在真正需要人类拍板时挂起的持久契约。

## 决策

- 新增 `skills/mozi/mozi-mode/playbooks/run.md`（路由入口）与 `skills/mozi/mozi-mode/RUN.md`（按需规程）：澄清后的需求由 AI 自己切片、并行、跑到完成、可恢复，只在挂起闭集处出票；切片准入直接引用 `PARALLEL.md`，`verifying → accepted` 直接引用 `GATES.md`，不另造规则。
- 运行目录 `.mozi/run/<run-id>/` 只有三样对象：追加式 `events.jsonl`（每条带连续 `seq` 与写者 `lease`）、由事件与 git 对账派生的 `state.json`、给人看的 `tickets/<id>.md`。只由 conductor 写账本；worker 只交代码和结构化 report，不碰账本。
- 真相分层：代码进度以 git 的分支、worktree、SHA 为锚；账本只存不能从 git 推出的意图、决策、待决问题与重试计数。恢复先对账 git，出 `DRIFT` 报告并停下，修好漂移前不推进状态。
- 状态机取闭集：切片 `blocked → ready → dispatched → verifying → accepted`，旁路 `failed / needs_human / abandoned`；运行级 `running ↔ waiting_human → done | aborted`，只有运行级能进 `waiting_human` 且必须挂未答票。挂起闭集固定五类：不可逆/对外动作、判据缺失或冲突、真实方案分歧且政策未覆盖、重试预算耗尽无新证据、超出 exclude 的范围蔓延。
- 开工前只问一次授权包（目标、≤7 条判据、exclude、并行上限 2、重试预算 2、证据档位、挂起触发项）；其余可逆决定按默认值继续并记 `decision.recorded`。
- 决策票含问题、选项、推荐加一句理由、按推荐后的动作、被阻塞切片、恢复点与可选 `default_on_timeout`（默认关闭）；票答后记一次 `ticket.answered`，已答票不重问。
- `.mozi/run/` 成为 `docs/mozi/AGENTS.md` 的 `.mozi/` 落盘白名单第三项，并在 `manifest.json` 的 `directories` 声明；发布器会在目标项目建出该目录，内容归目标项目。
- 最小可重入入口放在 `skills/mozi/mozi-mode/scripts/run_ledger.py`（`status / next / append / resume`），仓库根 `scripts/run_ledger.py` 指向同一实现；`append` 强制校验 JSON、保留键、写者租约与派生状态，禁止手写或改写 `events.jsonl` 行；第二个驱动者用不同 `--actor` 默认拒绝接管。第一版只做同一会话内父 agent 循环 + 可重入 resume，写者租约与运行 ID 已留钩子，跨会话自动拉起（外部调度器）不在第一版。

## 曾考虑的替代方案

**只把长跑流程写成文字规程，断点交给 `handoff`。** 不采用：文字规程没有可核对的机器状态，中断恢复仍靠重读会话；`handoff` 是跨会话交接包，不是运行中每次切片迁移的账本。

**让手写快照或计划文件当真相。** 不采用：同一事实写两遍必然漂移；把 `state.json` 降为事件 + git 的派生视图，恢复时重算即可发现漂移。

**第一版就做外部调度器跨会话自动拉起（方向 C）。** 不采用：需要宿主程序化拉起新会话的能力尚未验证；先固化运行 ID、租约与可重入 `resume`，方向 C 以后接在 `resume` 入口上。

**另起一个长跑技能。** 不采用：切片准入、worktree 隔离与四段验收已经由 `mozi-mode` 的 `PARALLEL.md` / `GATES.md` 持有，另起技能会复制规则；做成 `mozi-mode` 的 run playbook 并引用现有合同即可。

## 后果

- `.mozi/` 入库白名单从交接包与版本戳扩到三项；`directories` 新增 `.mozi/run`，目标项目发布后拿到空的运行账本目录。
- 相关旧记录 [mozi-overhaul 不再落方案并交 mozi-mode 执行](./2026-12-17-overhaul-delegates-to-mozi-mode.md) 的「白名单只剩 handoff」已按当前事实同步。
- 恢复时任何分支/worktree/handed_back_sha 与 git 不一致都会以 `DRIFT` 报出并阻止 resume 推进；不会静默假装无事。`done` 后已验收切片仍残留 worktree 也会报 `DRIFT`（收尾清理缺失），清理后才干净。
- 真实会话 dogfood 暴露了 conductor 手拼 `ticket.opened` JSON 后原位改写事件的问题；`append` 入口把写前校验固化进脚本，坏 JSON/保留键/越权写者/非法状态均拒绝落盘；首条 `run.created` 会在校验通过后自动初始化 `events.jsonl`，校验失败不留空文件。
- 脚本只负责账本派生、对账与票文件，不代父 agent spawn worker；跨会话自动拉起仍缺。
- 目标是机器对象，`.mozi/run/` 不进检索；验收证据仍只认独立角色实跑的命令输出，账本不是验收证据本身。

## 验证

2026-12-17 实测：

```bash
python3 scripts/verify_run_ledger.py
# PASS 初始就绪集只有 S1
# PASS S1 后 S2/S3 两片同时就绪（可并行）
# PASS 中断后 resume 只停在票，不重复出票
# PASS 第二驱动者被写者租约拒绝
# PASS 票回答后恢复运行，且后续 resume 不重问已答问题
# PASS git 漂移被 status/resume 报出且 resume 不推进
# PASS 修复漂移后继续，S4/S5 两片就绪
# PASS S4/S5 完成后 S6 就绪
# PASS 答票后到 done，不重问，事件带连续 seq 与 lease
# PASS needs_human 切片损坏 branch/worktree 时 status 报 DRIFT
# PASS run.done 拒绝未完成切片
# PASS append 入口校验 JSON/保留键/租约/语义，嵌套票原样落盘
# PASS done 后遗留 worktree 被 status 报出，清理后转绿
# RESULT PASS 6 片 DAG + 决策票 + 中断恢复 + git 漂移 + append/收尾回归验证通过

python3 -m py_compile skills/mozi/mozi-mode/scripts/run_ledger.py scripts/verify_run_ledger.py
# 无输出（语法通过）
```
