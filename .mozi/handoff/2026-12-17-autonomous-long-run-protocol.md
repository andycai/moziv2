状态截至 findings 修复候选 eb222b7（独立验收 B 已通过；本交接文档随后提交）
下一段要做什么 无强制切片：自主长跑协议已交付并通过独立验收 B；基线 profile 重复（skynet）已由 e11a79e 修复；方向 C 未做。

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

目标与已定设计见第 0 节。longrun#2 至 longrun#6 已实现并提交（fad36de、8529b86）；longrun#7（跨会话自动拉起）按设计不做。基线 profile 重复另由 e11a79e 修复（见第 6 节）。

## 2. 切片台账

| 编号 | 一句话内容 | 状态 | 判据 | 证据 |
| --- | --- | --- | --- | --- |
| longrun#1 | 四项设计决策确认（Q1 载体 / Q2 驱动范围 / Q3 挂起策略 / Q4 落点） | 已验收 | 用户逐项确认 | 用户回复「都按推荐」；第 0 节记录四项选择 |
| longrun#2 | 写 Agent Note（process）：`.mozi/` 第三项白名单与自治长跑契约 | 已验收 | 记录四章齐全、相对链接可打开，与实现同一变更 | fad36de；`docs/mozi/agent-notes/implemented/process/2026-12-17-autonomous-run-ledger.md`；相对链接检查 missing=[] |
| longrun#3 | 新增 run playbook 并接入 `skills/mozi/mozi-mode/SKILL.md` 触发表/收尾、`docs/mozi/AGENTS.md` 白名单、`manifest.json` directories | 已验收 | grep 可查新增引用；status 在临时目录通过 | fad36de；B 验收 c3 PASS；publish 在临时目录创建 `.mozi/run`（B c4 PASS，status 退出 1 仅因基线重复 profile；后由 e11a79e 修复） |
| longrun#4 | 账本数据规格：events.jsonl / state.json / 决策票字段、状态闭集、挂起闭集、resume 对账规则 | 已验收 | 规格写进 run playbook，含状态迁移表与票模板 | fad36de；`skills/mozi/mozi-mode/RUN.md`、`skills/mozi/mozi-mode/playbooks/run.md`；B c3 行数/章节 PASS |
| longrun#5 | 最小 resume 脚本（status / next / resume），固化在项目根 scripts 目录 | 已验收 | 能在临时仓库跑出就绪集与漂移报告，命令可复跑 | 8529b86；`scripts/run_ledger.py` → `skills/mozi/mozi-mode/scripts/run_ledger.py`；`python3 scripts/verify_run_ledger.py` 退出 0 |
| longrun#6 | 验证实验：6 片 DAG（2 片可并行 + 1 片触发人类确认），中途中断后恢复；另制造一次 git 漂移 | 已验收 | 恢复后不重问已答问题、只停在票、答完到 done；漂移被报出而非假装无事 | 8529b86；`python3 scripts/verify_run_ledger.py` 9 条 PASS + RESULT PASS；B 独立验收 c1/c5 PASS |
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

- longrun#1：四项决策已拍板，记录在第 0 节。
- longrun#2、longrun#3、longrun#4：提交 fad36de；新增 `skills/mozi/mozi-mode/RUN.md`、`skills/mozi/mozi-mode/playbooks/run.md`、Agent Note，接入 SKILL.md、docs/mozi/AGENTS.md、manifest.json、USAGE.md、ARCHITECTURE.md。
- longrun#5、longrun#6：提交 8529b86；新增 `skills/mozi/mozi-mode/scripts/run_ledger.py`、`scripts/verify_run_ledger.py` 与根 `scripts/run_ledger.py` 同实现入口；`python3 scripts/verify_run_ledger.py` 9 条 PASS + RESULT PASS；独立验收 B（声明级）c1–c5 全 PASS，c5 反向注入非法 seq 退出 2、反向搜索无旧说法。
- 2026-12-17：提交 e11a79e 删除 `skynet` profile（保留 `product-engineer`），修复重复 profile 导致的 status 退出 1；临时目标 publish core 后 status 退出 0（实测）。
- 2026-12-17：处理复审 findings：638cf24 在 `README.md:45` 补 `.mozi/run`；eb222b7 修复 `run_ledger.py` 的 needs_human 漂移对账与 `run.done` 不变量，`scripts/verify_run_ledger.py` 新增 2 项回归（11 条 PASS + RESULT PASS）；候选 eb222b7 的 detached worktree 由独立验收 B 复核 c1–c4 全 PASS（反向检查 run.aborted 退出 0），worktree `verify-eb222b7` 已清理。
- 2026-12-17：真实会话 dogfood（`/tmp/mozi-dogfood-real-run`，3 片真实切片 + 决策票）：运行到 `done`、票已答、S1/S2/S3 accepted；`status` 报出 3 条已验收 worktree 未清理的 `DRIFT`，并暴露 `events.jsonl` 可被原地改写。提交 6d85cd8 增加受校验 `append` 子命令与 done 后遗漏 worktree 的 `DRIFT` 对账；3da5e81 让首条 `run.created` 自动初始化账本且校验失败不留空文件。`scripts/verify_run_ledger.py` 扩为 13 条 PASS + RESULT PASS；最终候选 3da5e81 由独立验收 B 复验判据 1–4 全 PASS（无改动文件；仅 `playbooks/run.md:13` 存在非阻断顺序措辞建议）。
- 2026-12-17：主分支期间另有外部提交 2b1a0e7 `docs: add MIT license`，不在本任务改动范围。

## 5. 进行中

无。交接文件之外工作区无改动；worktree `verify-8529b86`、`verify-eb222b7`、`verify-f79da7e`、`verify-3da5e81` 均已清理。

## 6. 下一步与第一个可验证的切片

无强制切片。真实 dogfood 已跑通并验证了 `append` 写入与 done 后 worktree 清理漂移；基线 profile 重复已由 e11a79e 修复（删除 `skynet`，保留 `product-engineer`；临时目标 `publish --profile core` 后 `status` 退出 0）。若要继续，可做 longrun#7 方向 C（先验证宿主能否程序化拉起新会话）。

## 7. 阻塞与开放问题

- 基线重复 profile（`product-engineer` 与 `skynet` 相同）曾令 `python3 mozi.py status -t <临时目录>` 退出 1；已于 e11a79e 删除 `skynet` 修复，临时目标 status 退出 0。
- 宿主能否程序化拉起新会话未验证；只影响 longrun#7，不阻塞第一版。
- 本仓库没有自检脚本与测试目录；改 `mozi.py` 的无自动化回归，必须手动在临时目录实跑受影响路径。
- `.mozi/run/` 已确认复用 `manifest.json` 的 `directories` 机制由 publish/ copy 创建。
- 最终候选 3da5e81 的独立验收 B 为声明级独立性（子 agent 实跑，无宿主 trace）；`skills/mozi/mozi-mode/playbooks/run.md:13` 有一处非阻断顺序措辞建议（先列建目录再调用 append），不影响脚本行为。

## 8. 文件位置

本交接文件位于 .mozi/handoff/ 下，随仓库入库（未提交等于没交接）。

## 9. 缺口

- 独立验收 B 由子 agent 实跑（声明级独立性，无宿主 trace）；本轮只要求 acceptance 档，未派 C。
- 提交 8529b86 时 `mozi.py status` 在临时目标曾因基线重复 profile 退出 1，已由 e11a79e 修复；publish 与 `.mozi/run` 目录创建已实测通过。
- 宿主程序化拉起会话的能力未测（longrun#7 不做）。

## 10. 下一个会话先加载什么

- 基线 profile 重复已由 e11a79e 修复：删除 `skynet` profile，保留 `product-engineer`；活文档与 Agent Note 已同步。
- 若继续长跑方向 C：先读 `skills/mozi/mozi-mode/RUN.md`、`skills/mozi/mozi-mode/playbooks/run.md`、`skills/mozi/mozi-mode/GATES.md`、`skills/mozi/mozi-mode/PARALLEL.md`。

结论：自主长跑协议已按受控运行账本（方向 B）落地：run playbook / RUN.md 契约、`.mozi/run/` 白名单与发布目录、Agent Note、最小 resume 脚本与 6 片 DAG 恢复实验全部完成并通过独立验收 B；复审 findings（638cf24、eb222b7）、真实 dogfood 暴露的问题（6d85cd8、3da5e81）均已修复并复验。
证据等级：实测
证据：提交 fad36de、8529b86、e11a79e、638cf24、eb222b7、6d85cd8、3da5e81；`python3 scripts/verify_run_ledger.py` 输出 13 条 PASS 与 RESULT PASS；真实 dogfood 账本 status 报出 S1/S2/S3 收尾漂移；最终候选 3da5e81 的 detached worktree `verify-3da5e81`（已清理）由独立验收 B 复核判据 1–4 全 PASS。
剩余不确定性：方向 C 未做；基线重复 profile 已由 e11a79e 修复（临时目标 status 实测退出 0）；独立验收 B 为声明级（无宿主 trace）；`playbooks/run.md:13` 有一处非阻断措辞建议。
