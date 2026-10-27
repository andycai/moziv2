# 任务简报：把跨执行者转场并回 handoff，删掉 RELAY.md

- 状态：实施中（判据随本文件提交，`gate.py` 取候选提交里这份内容的内容哈希）。
- 相关记录：[跨执行者转场写一份包](../../../docs/mozi/agent-notes/implemented/process/2026-10-26-cross-executor-relay.md)（本简报取代其中「另立一份按需规程」的结论）。

## 目标

`RELAY.md` 与 `handoff` / `session-pickup` / `AGENTS.md` 任务纪律大面积重复，重复处又各自演进出需要按措辞维护的护栏。把其中不可再推导的六条 git 事实并进 `handoff.md`，其余删除，`RELAY.md` 整份删掉，指针与测试同步收缩。零行为变化：交接与续作要做的事、判据、证据一个不少。

## 完成判据

- c1：`python3 docs/mozi/scripts/check.py` 退出 0
- c2：`python3 -m unittest discover -s tests` 退出 0
- c3：`skills/mozi/mozi-mode/RELAY.md` 不存在；`grep -rn "RELAY" skills/ docs/USAGE.md docs/mozi/AGENTS.md README.md manifest.json` 无命中（`docs/mozi/agent-notes/` 的历史记录不计）
- c4：六条独有知识各有落点：`handoff.md` 同时含「父提交」、「交接 SHA」、「git bundle create」、「`handoff/` 分支名或 `handoff/<主题>`」、「`.mozi/handoff/`」、「缺口」，且 `session-pickup.md` 含「基线」；逐条删掉任一断言时测试失败（`handoff_cross_executor_problems`）
- c5：`handoff.md` 与 `session-pickup.md` 均 ≤ `PLAYBOOK_MAX_LINES`（40 行）
- c6：`python3 mozi.py status -t .` 的输出与 HEAD 逐行等价（本仓库根不是 link 目标，HEAD 自身即 rc=1 `missing 12`，故判等价不判 0；原写「退出 0」是不可达判据）
- c7：删除量：`tests/test_release_surface.py` 中不再出现 `relay`、`RELAY`、`step_crosses`、`crossing_word`；该文件行数净减 ≥ 250 行
- c8：路由不变量不变：`tests/routing_cases.tsv` 的 handoff / session-pickup 两条原样保留（含「换另一个 harness」那条落到 session-pickup）
- c9：发布面：`copy -t <T>`、再 `link -t <T> --profile engineering`（`copy` 不接受 `--profile`）后 `status` 为 `missing 0、differs 0、broken 0` 且退出 0；发布出的 `skills/mozi-mode/` 无 `RELAY.md`
- c10：`docs/USAGE.md` 的「按需规程」小节与技能清单不再列 `RELAY.md`，`tests/test_usage_guide.py` 与 `tests/usage_drill.py` 通过
- c11：本次决策落成一份 Agent Note，并在旧 Note 中标注被取代

## 这次不做

- 不改 `gate.py`、`worktree.py`、`check.py` 的逻辑。
- 不改 `PARALLEL.md` 的两道准入与 `GATES.md` 的四段合同。
- 不重写 `handoff.md` 第 1–6 条的语义（只在第 6 条后追加第 7 条与跨执行者三段）。
- 不 push，不动远端。

## 切片

1. 内联：把六条独有知识写进 `handoff.md`（新第 7 条 + 跨执行者三段），`session-pickup.md` 第 1–2 步改指文件头与 `基线..交接` → c4、c5。
2. 迁移调用方：`SKILL.md`、`PARALLEL.md`、`skynet-mode`/`unity-mode` 的触发表、`docs/USAGE.md` 去掉 `RELAY.md` 指针 → c3、c10。
3. 删遗留：删 `RELAY.md`、`relay_*` 检查器与 11 条用例、过界词表与其自测，新增 `handoff_cross_executor_problems` 一条粗断言与对应用例 → c3、c4、c7。
4. 记录：Agent Note + 旧 Note 标注 → c11。
