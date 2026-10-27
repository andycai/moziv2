# Agent Note: 门禁只判结构，形态归 schema 自述

Status: implemented

> 取代：[交付前增加独立验收、独立审查与机械证据门禁](../process/2026-10-24-independent-acceptance-gates.md) — 部分取代：四段角色、分级、候选 SHA 绑定、P0/P1 处置与「声明级」独立性不变；判据哈希、豁免对象、预算计数与命令空转启发式被删除，字段表改由 `gate.py schema` 自述

## 问题

`GATES.md` 长到 117 行 / 16KB，19 次提交里没有一次重写，只追加。读不懂的成因不是篇幅，而是四件事挤在同一份文档里：

- **体裁混装。** 「一次交付什么时候算完成」大约 25 行，剩下的是 receipt 的 JSON 字段手册（占 48% 字符）、`gate.py` 的判定边界与已知旁路说明。
- **测试只允许变长。** `tests/test_release_surface.py` 逐项要求文档含有 31 个拒绝原因码、7 个小节名、`MIN_EVIDENCE_CHARS` 的数值与若干固定短语，却没有任何行数上限。同类文档里 playbook 有 40 行预算、`SKILL.md` 有 150 行——只有这份没有。
- **三到四份副本互相钉死。** 同一批事实同时写在 `GATES.md`、`USAGE.md` §7、Agent Note 的「辅助命令契约」与 `gate.py` 的 docstring 里，改一处要改四处。
- **承诺与成本错配。** 证据内容启发式（212 行，占脚本 19%）自己声明「包装命令、编造输出都能通过」。按反伪造的规格写，只交付声明级保证。

文档没法比它描述的机器更简单：只要脚本保留这些判定，文档就必须解释它们。

## 决策

- **`gate.py schema` 是 receipt 形态的唯一事实源。** 新动词打印字段模板、取值闭集、分级表、证据阈值与拒绝原因。`GATES.md` 与 `USAGE.md` 只指向它，不抄副本；发布面测试改为断言「模板键与 `REQUIRED` 一致」「模板填上真实 SHA 后能过门禁」「文档抄了超过 3 个原因码就失败」。
- **`GATES.md` 只写合同，45 行预算。** 四段角色、分级表、判据载体、门禁命令、失效与声明级边界。预算由 `tests/test_release_surface.py` 的 `GATES_LINE_BUDGET` 执行，并写进 `authoring-a-skill.md`（技能随链接发布，目标项目看不到仓库侧测试）。
- **删掉判据哈希（`judgement{path,hash}` → `judgement: <path>`）。** 两重绑定是同一件事的第二个事实源：候选 SHA 已经绑定版本，`validate_judgement` 又从候选 blob 取内容、`validate_criteria` 再逐条比对文本。`dirty-criteria` 保留但换了语义：不再比对哈希，而是「载体在工作区有未提交改动即拒」——载体常先提交在基线里、不进 `scope`，`dirty-scope` 兜不住它，而作者取证读的正是工作区那份。
- **删掉 `exemption{authorized_by,reason,gaps}`。** 保留 `downgrade_by`（谁授权的）与 `grade_reason`（为什么）。`verdict` 恒为 `PASS`，输出里的 `grade` 说明这是哪一档；不再有「已按豁免交付」这个第二出口。
- **删掉 `budget{fix_rounds,redispatch,env_retries}`。** 它只由自我申报把守（`local/LESSONS.md` 有实测：如实记 6 轮失败、虚报 2 轮通过），把守不了任何事。修复轮次回到 `GATES.md` 的散文：两次修复仍阻塞就停下报告。
- **删掉命令空转启发式**（`split_commands` / `bare_constant` / `trivial_command` 与相关常量）。证据门槛只剩信息量：非填充词、至少 12 字符、不与命令相同。判断证据是否可信由 C 的审查与人工复核承担，不由脚本假装能做。
- **保留的判定**：候选与基线、`scope` 覆盖与干净、判据文本逐条一致、A/B/C 角色与 B/C 派发三字段互不相同、每档所需记录、`P0/P1` 只允许「修好+复现记录」或「误报+反证」、证据形态（`expect` 与退出码一致）、`changed-during-check`。
- **schema 升到 2。** 旧 receipt 明确以 `schema-unsupported` 拒绝，不静默兼容；仓库内唯一一份历史 receipt（`2026-10-27-photocraft-skill`）保留为历史证据，不迁移。

原因码从 31 个降到 27 个：删除 `bad-exemption`、`missing-exemption`、`criteria-hash-mismatch`、`budget-exceeded`；`dirty-criteria` 一度随之删除，第一轮审查证明它挡的是另一件事，已加回并改为按 `git status` 判。

## 曾考虑的替代方案

**只重排不删判定。** 半天成本，能读到 60 行左右，但规则总量没减，测试仍只允许变长，半年后回到今天。放弃。

**去脚本化，回到 markdown 交付报告 + 人工复核。** 直接抵消 2026-10-24 那次取舍的全部收益：候选绑定、判据版本、角色分离都会退回自述。放弃。

**把格式手册搬到另一份文件（`RECEIPT.md`）。** 换地方不减总量，还多一处需要同步的落点。放弃。

**保留哈希作为「第二道保险」。** 它拦不住改写判据的人，因为同一个人也会改哈希；它只拦住诚实的作者。放弃。

**保留预算计数器。** 唯一的用途是让超预算的交付在门禁处失败，但数字由同一方填写。真正的止损是人的判断与 `GATES.md` 的散文规则。放弃。

## 后果

- **收益**：`GATES.md` 从 117 行收到 45 行预算以内；`gate.py` 减少约 160 行；字段表与拒绝原因从四份副本收敛成一份（`schema`）加一份合同（`GATES.md`）。
- **代价**：门禁更弱——不再拦裸常量命令与超预算申报。这是有意换的：这些检查证明不了它们声称的东西，却要求读者理解 212 行 shell 语义启发式。
- **风险**：证据内容的质量完全依赖 C 与人工复核。若出现「C 被绕过、伪造证据过门」的真实事故，应在宿主 trace 或人工抽样上补强，而不是把启发式加回来。
- **边界**：独立性仍是声明级；schema 2 不向后兼容，跨版本比对 receipt 需要先转换。删掉一类判定在运行时等于「不再判」，不等于「拒绝」——未知顶层键被静默忽略，带着旧 `budget`/`exemption` 的 schema 2 receipt 仍会通过。

## 验证

- `python3 -m unittest discover -s tests` 全绿；知识层 `check.py` 全通过。
- 第一轮独立审查（C）报 1 条 P1 与 5 条 P2，全部修复：`dirty-criteria` 被删后，「载体先提交在基线里、不在 `scope` 内」的常规流程留下一条可复现路径（工作区删掉一条判据，门禁仍 `PASS`），因此把它加回并按 `git status` 判，避免 `eol=crlf` 误伤；`schema` 的键表补上条件键（`observation` / `reason` / `false_positive` / `reproduction`）并加「照 schema 写一条 P1 修复 + operation 结果必须通过」的用例；`GATES.md` 补回 `scope`、候选树与「提交 receipt 会改变 `HEAD`」两句；行数预算旁加字符预算（44 行 / 80KB 的变体能过行数判定）；`BLOCKED` 判据要求该记录 `gaps` 非空，否则未测项会随降级交付拿到干净 `PASS`。
- `tests/test_gate.py` 新增 `SchemaTest`：模板键与 `REQUIRED` / `RECORD_KEYS` / `REVIEW_KEYS` 一致、模板填真实 SHA 后通过、`REASONS` 与枚举与实现一致；删除裸常量用例 5 组、预算用例 3 个、豁免用例 3 个。
- `tests/test_release_surface.py` 新增三条反向用例：超 45 行失败、抄录原因码超过 3 个失败、缺 `gate.py schema` 指针失败；`budget_statement_problems` 增加 `GATES.md ≤45 行` 一项。
- `python3 tests/gate_drill.py` 9 步全通过，覆盖候选失效、判据改写、`criterion-failed`、格式错误、`minimal` 降级与派发冲突。
