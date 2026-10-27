# Agent Note: 跨执行者转场写一份包，而不是另立技能

Status: implemented

> 被取代：[跨执行者转场并回 handoff，删掉一份按需规程](../simplification/2026-10-27-fold-relay-into-handoff.md) — 部分取代：顺序、基线、bundle 命令、分支前缀与「缺口」一节仍有效；它们现在住在 `handoff.md` 的「接收方不是同一个执行者时」一节，不再是一份独立的 `RELAY.md`。

## 问题

三种真实场景没有被覆盖：半路工作换 harness 接着做；需求聊清了换执行者实现；半路工作交给同事。

- `handoff` 面向同一执行者，读者是三天后的自己。它落成 `.mozi/handoff/`，但不含「接收方跑不了哪些验证」，也不要求先提交——未提交的改动本来就不在仓库里。
- `session-pickup` 第 1 步读 Agent Note、提交历史、未提交 diff，最后才是聊天记录；它从没提到 `.mozi/handoff/`，发了没人收。跨 harness 时聊天记录基本拿不到，排在第 4 顺位等于没有。
- 用户当时的做法是让交出方写一份 spec 或 plan 再转过去。spec 只写「要做什么」，丢掉「做到哪、试过什么不行、工作树里是什么」——恰好是转场真正会丢的东西。

## 决策

新增按需规程 `RELAY.md`（技能根目录，与 `PARALLEL.md`、`GATES.md` 同层），不进触发表、不加 playbook、不加技能：

- **顺序：提交切片 → 写包并提交 → 过界。** 包本身是一次提交，过界动作必须在它之后，否则接收方拿到的分支或 bundle 里没有包（首版把过界写在写包之前，实测接收方 `git log -- .mozi/handoff` 为空）。这次提交就是**交接 SHA**，与基线 SHA 一起写进块 0。
- **七块转场包**：0 三十秒 / 1 需求合同 / 2 已落地 / 3 进行中与落选 / 4 环境 / 5 下一步 / 6 缺口。块 1 引用 `brief.md` 而不复述；交出方填 0–5，块 6 留给接收方。
- **基线取切片提交的父提交**：写成切片提交本身，接收方 `fetch` 会报 `Repository lacks these prerequisite commits`。
- **两条过界命令**：已有仓库用 `<基线>..<分支名>`（正向端必须是分支名，裸 SHA 报 `Refusing to create empty bundle`）+ `fetch`；新机器用全量 `HEAD` bundle + `clone` 后 `switch -c`（clone 落在游离 HEAD）。推分支用 `handoff/<主题>`，不用 `mozi-` 前缀，免得被收尾核对当成残留切片。
- **交出方五步、接收方四步门**：复述 → 重建 → 声明缺口 → 续作。复验命令在提交包**之前**定稿并自跑，否则改命令就是改已提交的文件，交接 SHA 与包内容脱钩。
- **内联五行最小纪律**：接收方 harness 可能没装这套技能；必须是一块可直接复制的围栏。
- **两条指针**：`handoff` 与 `session-pickup` 各加一行；`session-pickup` 第 1 步把 `.mozi/handoff/` 的包排到最前。

护栏（`tests/test_release_surface.py`）：模板只认「## 转场包七块」围栏内、编号与块名**成对**的行——首版扫全文件 `^[0-6] `，内联五行的 1–5 顶替了模板，删掉模板 1–5 仍然全绿；五步与四步按小节计数；五行纪律必须在围栏内且编号 1–5 齐；**两个写顺序的小节（三步小节与五步小节）里，描述推出动作的步骤必须是唯一且最后一步，且过界前一步（包提交）必须记下交接 SHA**——「接收方四步门」不判，那里不该出现过界。判法经过三次修正：① 首版只判三步小节的最后一步含「过界」，把五步小节改回旧顺序即可通过；② 改用「含过界/push/bundle」判词，又被「push 前问用户」这句必写的告警污染；③ 按标点截断主干，把「提交包，记下交接 SHA，然后 git push」变成盲区、「记录 `git bundle create` 的命令」变成误报。现在按整步判并排除两类正当上下文（反引号内命令、`推到第 N 块`）；残余是词表仍为闭集，换同义动作可绕；转场规程在 `handoff`/`session-pickup` 存在时不得缺件，指针与文件一起删也报缺件。`tests/routing_cases.tsv` 增两条路由样例——两个 playbook 在基线已各有一条用例，两行不构成新覆盖，只记录用户原话怎么落到这两个入口。

## 曾考虑的替代方案

**新增 `relay` playbook。** 落选：转场不是新的任务类型，是 `handoff` / `session-pickup` 在「换了执行者」条件下的增量，与 `PARALLEL.md` 之于 feature/refactor 同构。进触发表会出现两行语义重叠，还要回答「relay 与 handoff 谁先」。

**新增技能。** 落选：会和 `mozi-mode` 抢同一条路由，产生两份真相；这套内容只在已装工作流的会话里需要，`description` 却要挂在每一轮系统提示里。

**把七块塞进 `handoff.md`。** 落选：40 行预算装不下，且会把「同一执行者的交接」与「跨执行者的转场」混成一份，读者不再能一眼判断该读到哪。

**先写 `relay.py check` 校验包形态。** 延后：形状还没被真实用过两次，先让文档走一轮；等出现「包缺块但没人发现」的真实案例再固化。

## 后果

- **收益**：转场有了可判定的形状与双向门；接收方拿不到上下文时，缺口会被说出来，而不是用 PASS 掩盖。
- **代价**：多一份按需规程、`SKILL.md` 多两处指针、路由样例多两行要维护。
- **边界**：检查能判「七块写没写」，判不了「证据是不是真的」。包仍是文档，不是 receipt。
- **分工**：`PARALLEL.md` 的切片 brief 在会话内传递、不落盘；包跨会话、跨执行者，必须落盘并入库。

## 验证

2026-10-26 实测：`python3 docs/mozi/scripts/check.py` 全部通过；`python3 -m unittest discover -s tests` 通过。

反向验证（逐个实测，恢复后全绿）：删掉「6 缺口」模板行、把块名改成「4 依赖」、只把块名写进散文、**删掉模板 1–5 而保留内联五行**、把交出方五步删成四步、把三步小节的过界提到前面、把五步小节改回「先过界后写包」、去掉五行的围栏、整份 `RELAY.md` 连同指针一起删、把 `/.mozi/` 加回 `.gitignore`——各自让对应用例变红。其中「加回 `.gitignore`」只让仓库级用例变红，夹具用例自己造临时目录，见[把 `.mozi/` 过程产物纳入版本库](./2026-10-26-process-artifacts-committed.md)的「验证」。

两条过界命令实跑：接收方重置到基线后 `git fetch range.bundle main:refs/heads/relay` + `switch`，`git log --oneline -1 -- .mozi/handoff` 输出包提交；新机器 `git clone full.bundle` + `switch -c work` 同样可见。基线取切片提交时 `fetch` 复现 `Repository lacks these prerequisite commits`。
