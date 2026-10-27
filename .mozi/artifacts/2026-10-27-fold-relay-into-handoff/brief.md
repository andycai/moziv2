# 任务简报：把跨执行者转场并回 handoff，删掉 RELAY.md

- 状态：实施完成，待 B/C 与门禁（判据随本文件提交，`gate.py` 校验 receipt 的 `criteria` 与本文 `## 完成判据` 逐字一致）。
- 基线：`8f34a1f`。
- 相关记录：[跨执行者转场写一份包](../../../docs/mozi/agent-notes/implemented/process/2026-10-26-cross-executor-relay.md)（本简报取代其中「另立一份按需规程」的结论）。

## 目标

`RELAY.md` 与 `handoff` / `session-pickup` / `AGENTS.md` 任务纪律大面积重复，重复处又各自演进出需要按措辞维护的护栏。把其中不可再推导的六条 git 事实并进 `handoff.md`，其余删除，`RELAY.md` 整份删掉，指针与测试同步收缩。零行为变化：交接与续作要做的事、判据、证据一个不少。

## 完成判据

- c1：`python3 docs/mozi/scripts/check.py` 退出 0
- c2：`python3 -m unittest discover -s tests` 退出 0
- c3：`skills/mozi/mozi-mode/RELAY.md` 不存在；`grep -rn "RELAY" skills/ docs/USAGE.md docs/mozi/AGENTS.md README.md manifest.json` 无命中（`docs/mozi/agent-notes/` 的历史记录不计）
- c4：跨执行者知识各有落点：`handoff.md` 同时含「父提交」、「不要在文件里写」（反自指警告）、「基线与分支尖端」、「git bundle create」、「`handoff/<主题>`」、「`.mozi/handoff/`」、「缺口」、「复验命令 <命令>」，且 `session-pickup.md` 含「基线」与「<基线>..<分支>」（定位包的命令）；逐条删掉任一断言时测试失败（`handoff_cross_executor_problems`）。【原判据要求 `handoff.md` 含「交接 SHA」。审查方 C 实测证明该要求自相矛盾：文档说交接 SHA 指含包那次、不指补丁提交，而它给的识别命令 `git log --oneline -1 -- .mozi/handoff` 在补丁提交后返回的恰是补丁提交（本机实测复现）。自指无解，故删掉整个要求，包的边界改由基线与分支尖端界定。】
- c5：`handoff.md` 与 `session-pickup.md` 均 ≤ `PLAYBOOK_MAX_LINES`（40 行）
- c6：`python3 mozi.py status -t .` 的输出与 HEAD 逐行等价（本仓库根不是 link 目标，HEAD 自身即 rc=1 `missing 12`，故判等价不判 0；原写「退出 0」是不可达判据）
- c7：旧的转场护栏机制已删：`tests/test_release_surface.py` 中下述符号全部零命中——`def relay_contract_problems`、`def relay_doc`、`def relay_template_blocks`、`def relay_minimum_problems`、`def step_crosses`、`def crossing_word_problems`、`RELAY_CROSSING_`、`RELAY_MINIMUM`、`RELAY_BLOCKS`（用带 `def ` 前缀与常量全名的精确形式判，否则 `test_resurrected_relay_doc_fails` 会以子串形式误命中）；在 30daead 处该文件对 8f34a1f 净减 ≥ 250 行（实测 2089→1779，净减 310）。【原判据写「不再出现 relay/RELAY」并只要求净减——该措辞与 c12 的反回退护栏互斥，该护栏必须写出 `RELAY.md` 路径才守得住。改判据的原因记在这里，不是事后放宽：旧机制的字面量仍然是零命中，净减数字仍然按同一个基准核。】
- c8：路由不变量不变：`tests/routing_cases.tsv` 的 handoff / session-pickup 两条原样保留（「把没做完的活交给另一个 harness 或同事」落 handoff、「这个会话用不了了，换另一个 agent 接着做」落 session-pickup）
- c9：发布面：`copy -t <T>`、再 `link -t <T> --profile engineering`（`copy` 不接受 `--profile`）后 `status` 为 `missing 0、differs 0、broken 0` 且退出 0；发布出的 `skills/mozi-mode/` 无 `RELAY.md`
- c10：`docs/USAGE.md` 的「按需规程」小节与技能清单不再列 `RELAY.md`，`tests/test_usage_guide.py` 与 `tests/usage_drill.py` 通过
- c11：本次决策落成一份 Agent Note，并在旧 Note 中标注被取代
- c12：转场规程不得退回成独立文件：`skills/mozi/mozi-mode/RELAY.md` 一旦重新出现在技能目录，`handoff_cross_executor_problems` 报违规；把基线那份 101 行原文放回树里时测试变红（`test_resurrected_relay_doc_fails`）。此条由验收方 B 的边界检查发现——原护栏随文件删除一起消失，复活 RELAY.md 没有任何用例会红。
- c13：`handoff.md` 文件头要求的三行里，第三行 `复验命令 <命令>` 必须存在且被断言：只写裸词「复验命令」时，同一 bullet 后半句「复验命令在提交包之前定稿」也含这四个字，故删掉文件头那一行仍全绿（实测）；占位符钉的是文件头那一行的形态。

## 交付边界

本交付与另一个会话在同一分支上交替提交：`base..candidate` 的 17 项改动里只有 5 项属本交付，其余 12 项属那边的交付（`gate.py` schema v2、`worktree.py` 容器落点、`PARALLEL.md`/`USAGE.md` 同步等）。作者一次 `git add -A`（`983a113`）把对方未提交的 9 个文件卷进了同一提交。不改写历史，因为对方已在其上继续提交。

判据 c1–c13 因此只对「作者的 5 个路径 + 被测行为」成立；候选树整体从未被本次审查覆盖。正确做法是交付起点就在独立 worktree 里，同一分支两个写者会让「候选」这个概念失效。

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
