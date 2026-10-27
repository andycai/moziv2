# Agent Note: 跨执行者转场并回 handoff，删掉一份按需规程

Status: implemented

> 取代：[跨执行者转场写一份包，而不是另立技能](../process/2026-10-26-cross-executor-relay.md) — 部分取代：「提交切片 → 提交包 → 过界」的顺序、基线取父提交、两条 bundle 命令、`handoff/` 分支前缀与「缺口」一节全部保留；「另立一份技能根目录的按需规程」这个载体决定被撤掉。

## 问题

`RELAY.md` 存在时，它不拥有任何一条自己的完成判据：转场包该写什么归 `handoff`，接收方怎么接手归 `session-pickup`，接收方没装技能时的最小纪律归 `docs/mozi/AGENTS.md` 的「任务纪律」。**一份文档只能靠复述别人来存在时，每处复述都要一份护栏。** 实测账：

- 正文 101 行、8 个小节，其中约 40% 是 `handoff` 第 1–6 条、`session-pickup` 第 1–4 步与 `AGENTS.md` 任务纪律的再写一遍。
- 为它写的护栏 336 行（`relay_contract_problems` 与三个辅助函数 220 行 + 12 条用例 116 行），测试/正文比 3.3:1。同层的 `PARALLEL.md` 131 行配 5 条用例、`GATES.md` 44 行（压缩后；当时的 117 行）配 9 条。
- 同一事实写了两遍就要两条用例：「提交、写包、再过界」与「交出方五步」各写一遍顺序，于是顺序断言要判两次（`test_relay_order_inverted_fails` 与 `test_relay_giver_order_inverted_fails`）。
- 5 次提交里 4 次是 `fix`，且都在改文档自身的形状与顺序；判法修了三轮，记录自己承认残余「词表仍为闭集，换同义动作可绕」。
- 发布面要维护 13 处指针：三张触发表（`SKILL.md`、skynet-mode、unity-mode）、两个 playbook、`PARALLEL.md`、`USAGE.md` 三处。而 `tests/routing_cases.tsv` 把「换另一个 harness」判给 `handoff`、把「这个会话用不了了」判给 `session-pickup`——`RELAY.md` 是唯一进了触发表却路由不到的规程，只能挂在「不适用」那一栏。

换句话说：**复杂度不来自它写了什么，而来自它是一个没有归属的副本。** 护栏只能钉措辞（钉不住行为），钉不住时就得改判法，改判法又产生新的措辞。

## 决策

留下无法从别处推导的东西，其余删除，`RELAY.md` 整份删掉。

六条 git 事实并进 `handoff.md`：基线是切片提交的**父提交**（写成切片提交本身，接收方 `fetch` 会报 `Repository lacks these prerequisite commits`）、包提交必须早于过界、范围 bundle 的正向端必须是分支名（裸 SHA 报 `Refusing to create empty bundle`）、全量 `HEAD` bundle 在接收方 `clone` 会落游离 HEAD、分支用 `handoff/<主题>` 避开 `worktree.py` 的 `mozi-` 前缀、跑不了的验证写进「缺口」不写 PASS。

载体决定：**跨执行者不是第二种任务，是交接与续作的一个分支。** 所以它进 `handoff.md` 的一节（「接收方不是同一个执行者时」）与 `session-pickup.md` 的两句，不另立文件、不进触发表、不加 playbook。`handoff.md` 31 行、`session-pickup.md` 14 行，都在 40 行 playbook 预算内。

护栏降到一条粗断言：`handoff_cross_executor_problems` 判 `handoff.md` 是否仍含六条事实、`session-pickup.md` 是否仍含「基线」与定位包的范围命令。它不判顺序、不判步数、不判措辞——顺序与包内容归 playbook 的正文，读一遍就知道，不需要第二份机器副本。反向用例删任一事实即红；删掉聚合调用时 2 条用例同时红。

## 曾考虑的替代方案

**瘦身保留（`RELAY.md` 降到 30 行，只留顺序与两条 bundle 命令）。** 保留一个仍不可路由的入口，用户的困惑只减轻不消失；而且「并入交接」比「留在旁边」少一处需要同步的落点。放弃。

**并进 `PARALLEL.md`。** `PARALLEL.md` 讲会话内并发切片的两道准入，转场讲跨会话跨机器的交付，两份合同无交集；塞进去会让它从 131 行膨胀，并让「两道准入」变成两套准入。放弃。

**完全不删，只重排并补护栏。** 已经试过：三轮判法修正、5 次提交里 4 次 `fix`。规则总量没减，半年后回到今天。放弃。

**整份塞进 `handoff.md`，一条不落。** 会把 7 块模板、交出方五步、接收方四步门、三种起点、五行纪律、与既有规程的关系一并搬进来，`handoff.md` 从 16 行涨到 90 行，超 40 行预算，且仍然保留三处复述。放弃。

## 后果

- **收益**：发布面指针 13 → 0；`tests/test_release_surface.py` 从 2089 行降到 1779 行（至 `30daead`，净减 310 行；交付终态 1830 行，净减 259——反回退用例与文件头断言各占一部分）；删掉一个进了触发表却路由不到的条目，`routing_cases.tsv` 与文件从「矛盾」变回「自洽」；换 harness 的人只需读 `handoff.md` 一节加交接文件，不必在三份文档里找哪一份是权威。
- **代价**：`handoff.md` 从 16 行涨到 31 行，职责从「同一执行者的交接」扩到「外加跨执行者的 git 顺序」。这是有意的：跨执行者本来就是交接的一个分支。
- **代价**：护栏变粗。顺序、步数、七块模板、交出方步骤与「别用 `mozi-` 前缀」这句告警都不再有断言，只剩一组字面量存在性检查；改坏顺序、或把某段改成同义说法都不会有失败信号，靠复审。这是有意换的——原来的护栏钉的就是措辞，三轮判法修正后仍自述「词表仍为闭集，换同义动作可绕」。约束边界已写进 `handoff_cross_executor_problems` 的 docstring，避免下一个人误以为有保护。
- **风险**：`handoff.md` 涨到 31 行后仍在 40 行预算内，但余额只剩 9 行。若将来要加第八条，先按 `authoring-a-skill.md` 的预算规则删旧内容。
- **边界**：台账 `docs/mozi/AGENTS.md` 的「任务纪律」一栏不受影响，它本来就是给「不装技能的 harness」用的最小纪律，`RELAY.md` 的五行只是它的第二份副本。

## 交付边界（本次的环境限制，不是设计的一部分）

本次交付与另一个会话在同一分支上交替提交，因此候选提交是一个合成树：`base..candidate` 含 17 项改动，
其中 12 项属于那边的交付（`gate.py` schema v2 收缩、`worktree.py` 容器落点、`PARALLEL.md` 与 `USAGE.md`
同步等），只有 5 项属本交付。作者用 `git add -A` 提交时把对方未提交的 9 个文件卷进了同一个提交（`983a113`）。

- **为什么不改写历史**：对方已在此之上继续提交（`8ed0cf9`），rebase 会把它们一起搬走。
- **后果**：本交付的 A/B/C 证据只覆盖作者的那 5 个路径与被测行为；候选技术上包含从未被本次审查过的代码。
  复审者若在候选上跑绿，不等于那 12 项被审过。
- **正确做法**：交付应在独立 worktree 里做，验收与门禁只针对该 worktree 的分支；同一分支上的两个写者
  会让「候选」这个概念失效。

## 验证

- `python3 docs/mozi/scripts/check.py` 全程通过（终态 83 项）。
- 候选提交在干净 worktree 里全绿：`python3 -m unittest discover -s tests` → 388 tests OK（`016d39d`，截至 2026-10-27；用例数随反回退与「缺口」计数断言增加）。
- 复审与验收各一派（GATES 的 B/C）：B 在干净检出上逐条判 c1–c13 并自选边界检查（四轮，每轮重构候选后重跑），C 独立审 diff。两条 P1 已修并各有失败信号：`.gitignore:9` 的注释还指向已删的 `RELAY.md`；`session-pickup.md` 要求接收方「先跑文件头那条复验命令」，而 `handoff.md` 只规定文件头记两行 SHA（文件头没有命令）。另修一条 P2：`handoff_cross_executor_problems` 的 docstring 声称守「别用 `mozi-` 前缀」，字面量里没有它。
- 边界检查暴露的真缺口（已修）：把基线那份 `RELAY.md` 101 行原文整份放回树里，全套测试仍全绿——删规程时护栏随文件一起消失，复活无人报警。新增 `RESURRECTED_RELAY_DOC` 断言后，复原原文即红。
- **审查方 C 第四轮的 P1（自指）**：文档要求文件头写「交接 SHA = 含包那次提交」，而提交无法包含自己的 SHA。作者先试「事后补一次只改这一行的提交」，C 指出补丁提交本身也改 `.mozi/handoff/` 下的文件，于是文档给的识别命令 `git log --oneline -1 -- .mozi/handoff` 返回的恰是补丁提交——本机实测复现。最终决定删掉整个要求：包的边界由「基线..分支尖端」界定，接收方跑 `git log --oneline <基线>..<分支> -- .mozi/handoff`，第一条就是含包那次。判据 c4 相应改为断言「不要在文件里写」这条反自指警告在场。
- 同类收紧：「复验命令」四个字曾被子串检查放过（成因不是跨文件串味：`CROSS_EXECUTOR_FACTS` 只读 `handoff.md`。是同一 bullet 的后半句「复验命令在提交包之前定稿」也含这四个字），改为带占位符的 `复验命令 <命令>` 后，删文件头那条即红。
- 反向验证（逐个实测）：删掉 `CROSS_EXECUTOR_FACTS` 里任一事实时 `test_handoff_missing_cross_executor_fact_fails` 变红；删掉 `session-pickup.md` 的「基线」时 `test_pickup_without_baseline_fails` 变红；把聚合里的 `handoff_cross_executor_problems(root)` 一行删掉时两条同时变红。
- 发布面：临时目标 `copy` + `link --profile engineering` 后 `status` 为 `same 18、missing 0、differs 0、broken 0`，发布出的 `skills/mozi-mode/` 已无 `RELAY.md`。
