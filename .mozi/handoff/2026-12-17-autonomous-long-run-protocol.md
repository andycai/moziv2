状态截至 86526cac6d54fa58ac029d9ae5422adfe3a025f0
下一段要做什么 在 mozi-mode 新增 run playbook 与 .mozi/run/ 运行账本契约，先落规格与 Agent Note，再做最小 resume 脚本与 6 片 DAG 验证实验。

# 自主长跑协议交接包

## 0. 背景与已定设计

**目标**：澄清后的需求交给 AI 后，AI 自己切片、并行、跑到底、可恢复，只在真正需要人类拍板时挂起。落地物不是给人看的说明书，而是三样机器对象：运行状态机、依赖任务队列、断点。

**已定四项**（用户逐项回复「都按推荐」）：

- Q1 载体：新增 .mozi/run/ 作为 `.mozi/` 第三项落盘白名单（改 `docs/mozi/AGENTS.md`，加 `manifest.json` 的 directories，并写 Agent Note）。
- Q2 驱动范围：第一版只做「同一会话内父 agent 的循环 + 可重入 resume 入口」；写者租约与运行 ID 留好，跨会话自动拉起（方向 C）不在第一版。
- Q3 挂起策略：挂起闭集（五类）+ 开工前授权包（推荐即默认，不可逆才问）。
- Q4 落点：做在 mozi-mode 里的新 playbook（run），扩展 `.mozi/` 契约，不另起技能；准入与验收直接引用现有 PARALLEL/GATES 规则，不另写一套。

**协议设计要点**（方向 B：受控运行账本，git 为对账锚）：

- 数据对象：事件日志 `events.jsonl`（追加式，记状态迁移、决策、重试、挂起/回答）；派生视图 `state.json`；决策票目录 tickets（唯一给人看的东西）。
- 单写者：conductor（父 agent）写账本；worker 只提交代码并回结构化 report，不碰账本。
- 真相分层：代码进度以 git 为锚（分支、worktree、SHA）；账本只存不能从 git 推出的东西（意图、决策、待决问题、重试计数）；恢复时先拿账本对账 git，出漂移报告。
- 切片状态机：blocked → ready → dispatched → verifying → accepted；旁路状态 failed（可重试）、needs_human、abandoned。
- 运行级状态：running ↔ waiting_human → done | aborted；只有运行级能进 waiting_human，且必须挂着一张决策票。
- 队列项字段：id、goal、deps[]、write_scope、acceptance[]、verify（命令）、status、attempts、base_sha、branch、worktree、handed_back_sha、evidence_refs[]（对应 PARALLEL 六项的持久版）。
- 断点：由事件 + git 对账派生，不手写快照（避免「一份事实写两遍必然漂移」）。最小集 = 运行状态、就绪集、在飞切片的 (base_sha, branch, worktree, last_phase)、待回答的票、已做决策摘要。
- 挂起闭集（只有这五类出票，其余按授权包默认值继续并记事件）：1) 不可逆或对外动作（push 共享分支、部署、删数据、对外发消息）；2) 完成判据缺失或互相冲突；3) 两个真实替代方案、代价差明显、事前政策未覆盖；4) 达重试预算仍失败且无新证据（沿用 GATES 两轮上限）；5) 发现超出 exclude 的范围蔓延。
- 决策票内容：问题、选项、推荐 + 一句理由、选「按推荐」后的动作、被阻塞的切片、恢复点；可选 default_on_timeout（默认关闭）。
- 授权包（开工前只问一次）：目标、完成判据（≤7 条）、这次不做（exclude）、自治政策（可逆决定的默认取法、重试预算、并行上限 2、证据档位、挂起触发项）。
- 恢复循环：读账本 → 对账 git 出漂移报告 → 票已答则记为事件 → 由 DAG 与已验收集重算就绪集 → 有界滚动窗口内派发（≤2）→ 遇闭集出票，运行级转 waiting_human 并停。幂等：每条事件带序号与写者租约，第二个驱动者默认拒绝接管。
- 准入/验收不另起规则：出 ready 看 `skills/mozi/mozi-mode/PARALLEL.md` 两道准入；verifying → accepted 看 `skills/mozi/mozi-mode/GATES.md` 四段与默认档。

## 1. 任务与当前状态

目标与已定设计见第 0 节。当前只完成了头脑风暴与四项方向拍板；未写任何代码、未改任何技能或项目文档；唯一的落盘产物是本交接文件。

## 2. 切片台账

| 编号 | 一句话内容 | 状态 | 判据 | 证据 |
| --- | --- | --- | --- | --- |
| longrun#1 | 四项设计决策确认（Q1 载体 / Q2 驱动范围 / Q3 挂起策略 / Q4 落点） | 已验收 | 用户逐项确认 | 用户回复「都按推荐」；第 0 节记录四项选择 |
| longrun#2 | 写 Agent Note（process）：`.mozi/` 第三项白名单与自治长跑契约 | 未开始 | 记录四章齐全、相对链接可打开，与实现同一变更 | 无 |
| longrun#3 | 新增 run playbook 并接入 `skills/mozi/mozi-mode/SKILL.md` 触发表/收尾、`docs/mozi/AGENTS.md` 白名单、`manifest.json` directories | 未开始 | grep 可查新增引用；status 在临时目录通过 | 无 |
| longrun#4 | 账本数据规格：events.jsonl / state.json / 决策票字段、状态闭集、挂起闭集、resume 对账规则 | 未开始 | 规格写进 run playbook，含状态迁移表与票模板 | 无 |
| longrun#5 | 最小 resume 脚本（status / next / resume），固化在项目根 scripts 目录 | 未开始 | 能在临时仓库跑出就绪集与漂移报告，命令可复跑 | 无 |
| longrun#6 | 验证实验：6 片 DAG（2 片可并行 + 1 片触发人类确认），中途中断后恢复；另制造一次 git 漂移 | 未开始 | 恢复后不重问已答问题、只停在票、答完到 done；漂移被报出而非假装无事 | 无 |
| longrun#7 | 跨会话自动拉起（外部调度器，方向 C） | 不做 | 理由：第一版只做可重入 resume，租约与运行 ID 已留钩子 | 无 |

## 3. 引用

- 任务路由与自主度：`skills/mozi/mozi-mode/SKILL.md`
- 并行准入、切片六项、worktree 生命周期：`skills/mozi/mozi-mode/PARALLEL.md`
- 证据四段与默认档：`skills/mozi/mozi-mode/GATES.md`
- 澄清与探索模式：`skills/mozi/mozi-mode/playbooks/clarify.md`
- 交接格式与台账要求：`skills/mozi/mozi-mode/playbooks/handoff.md`
- 过程产物落盘白名单与任务纪律：`docs/mozi/AGENTS.md`
- Agent Note 写入门槛与格式：`docs/mozi/agent-notes/README.md`
- 发布器与目录声明：`manifest.json`、`mozi.py`

## 4. 已完成项

- longrun#1：四项决策已拍板，记录在第 0 节。无代码提交。

## 5. 进行中

无。本交接文件之外工作区无改动。

## 6. 下一步与第一个可验证的切片

先做 longrun#4 与 longrun#3（纯 `.md` 改动，按 GATES 默认档 minimal）：在 `skills/mozi/mozi-mode/playbooks/` 新建 run playbook，把第 0 节规格展开为状态迁移表、队列项字段表、票模板、授权包模板与恢复循环步骤，并接入 SKILL.md 触发表与收尾、`docs/mozi/AGENTS.md` 的 `.mozi/` 白名单（改为三项）、`manifest.json` 的 directories（加 .mozi/run），同变更写 longrun#2 的 Agent Note。

然后在 scripts/ 目录下写 longrun#5 的最小脚本，最后按 longrun#6 做验证实验。改动含 `mozi.py` 或脚本时 GATES 默认档升为 acceptance（需派 B），并按 `docs/mozi/AGENTS.md` 的要求在临时目录实跑 publish 受影响路径、附命令与输出。

## 7. 阻塞与开放问题

- 宿主能否程序化拉起新会话未验证；只影响 longrun#7，不阻塞第一版。
- 本仓库没有自检脚本与测试目录；改 `mozi.py` 的无自动化回归，必须手动在临时目录实跑受影响路径。
- .mozi/run/ 的目录创建是否复用 `manifest.json` 的 directories 机制（publish 的 copy 已按目录 `mkdir -p`），longrun#3 时核对 `mozi.py` 行为再定。

## 8. 文件位置

本交接文件位于 .mozi/handoff/ 下，随仓库入库（未提交等于没交接）。

## 9. 缺口

- 尚未写任何实现，longrun#2 至 longrun#6 的判据均未验证，证据栏均为「无」。
- 断点最小集是否足以恢复尚未验证，由 longrun#6 回答，当前仅为推断。
- 未派发独立验收或审查角色。
- 宿主程序化拉起会话的能力未测。

## 10. 下一个会话先加载什么

- 走 `skills/mozi/mozi-mode/playbooks/authoring-a-skill.md`（给 mozi-mode 加 playbook 并改技能结构）。
- 先读 `docs/mozi/AGENTS.md` 与 `skills/mozi/mozi-mode/SKILL.md`，再读 `PARALLEL.md`、`GATES.md`、`skills/mozi/mozi-mode/playbooks/clarify.md`、`skills/mozi/mozi-mode/playbooks/handoff.md`、`docs/mozi/agent-notes/README.md`。
- 先读 `docs/mozi/local/LESSONS.md` 再动手。

结论：自主长跑协议方向已拍板为受控运行账本（方向 B），落地落点为 mozi-mode 新 run playbook + .mozi/run/ 契约；下一步先写规格与 playbook，再写最小 resume 脚本并做 6 片 DAG 恢复实验。
证据等级：推断
证据：第 0 节记录的四项用户确认与既有合同文件 `skills/mozi/mozi-mode/SKILL.md`、`skills/mozi/mozi-mode/PARALLEL.md`、`skills/mozi/mozi-mode/GATES.md`、`docs/mozi/AGENTS.md`、`manifest.json`。
剩余不确定性：未见任何实现与实跑，断点集合是否足够、宿主能否程序化拉起会话均待 longrun#6 与后续验证。
