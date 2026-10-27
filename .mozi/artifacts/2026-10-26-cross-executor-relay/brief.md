# 任务简报：跨执行者转场、`.mozi/` 的归属与判据载体

- 状态：实施中（判据随本文件提交，`gate.py` 取候选提交里这份内容的内容哈希）。
- 相关记录：[把 `.mozi/` 过程产物纳入版本库](../../../docs/mozi/agent-notes/implemented/process/2026-10-26-process-artifacts-committed.md)、[删掉专装判据的 acceptance 目录](../../../docs/mozi/agent-notes/implemented/process/2026-10-26-drop-acceptance-dir.md)、[跨执行者转场写一份包](../../../docs/mozi/agent-notes/implemented/process/2026-10-26-cross-executor-relay.md)。

## 目标

换 harness、换机器、换人接手半路工作时，一份能过界、能被照做的转场包；同时收掉为「装判据」而生的野目录，让判据只有一个落点。

## 完成判据

- c1：`python3 docs/mozi/scripts/check.py` 退出 0
- c2：`python3 -m unittest discover -s tests` 退出 0
- c3：临时目标上 `copy` + `link --profile engineering` 后 `status` 退出 0 且 `differs 0`
- c4：把 `/.mozi/` 加回 `.gitignore` 时发布面测试失败，恢复后通过（先红后绿）
- c5：转场包模板按「围栏内、编号与块名成对」判定；删掉模板第 1–5 块（内联五行仍在）或把块名改成「4 依赖」时测试失败
- c6：`.mozi`、`/.mozi/`、`.mozi/*`、`/.mozi/artifacts/` 四种忽略写法都被判为违规
- c7：整份 `RELAY.md` 连同全部指针一起删除时仍报缺件
- c8：根目录重建 `acceptance/` 时测试失败；任意层级名为 `acceptance` 的目录同样失败
- c9：`.mozi/` 下被 Git 跟踪的文件只允许白名单三类（`handoff/<名>.md`、`<主题>/brief.md`、`<主题>/receipt.json`）；`delivery-receipt-*.json`、`B1-REPORT.MD`、`x/report.md` 等一律失败，只落磁盘不提交的文件不报
- c10：`RELAY.md` 的顺序是「提交切片 → 写包并提交 → 过界」；含 push/bundle 的步骤不是最后一步时失败（三步小节与五步小节同判）；基线取切片提交的父提交；两条过界命令（范围 bundle + fetch、全量 bundle + clone + `switch -c`）实跑可用
- c11：口径一致：`PARALLEL.md`、`GATES.md`、`SKILL.md`、`USAGE.md`、`worktree.py` 都不再把 `.mozi/` 当被忽略文件，且都不再要求归档 worker report
- c12：`skills/**` 无仓库专属路径（`tests/`、`mozi.py`、`/Users/`）、无断链、无超预算文件
- c13：四份 Agent Note 与实测一致，分类符合 `docs/mozi/agent-notes/README.md`；转场记录写明顺序规则与结构护栏
- c14：`git ls-files` 里没有 `acceptance/`、没有 `a9125ec` 引入的 22 个越权文件、没有背包设计产物
- c15：`python3 tests/usage_drill.py` 全步通过（USAGE 的事实行与实测输出逐字一致）

## 这次不做

- 不改 `gate.py` 的判定逻辑（`stale-candidate`、`dispatch-conflict`、`budget-exceeded` 的语义保持）。
- 不 push，不动远端。
- 不重写 `skills/craft/photocraft/` 的内容事实。

## 切片

1. 转场规程与指针（`RELAY.md` 及各入口）：整份重写顺序与包内容 → c5、c10、c13。
2. `.mozi/` 归属与判据载体：删 `acceptance/`、判据并入 `brief.md`、白名单护栏 → c8、c9、c14。
3. 口径同步与文档：`PARALLEL`/`GATES`/`USAGE`/`README`/`worktree.py` 与 `usage_drill` → c11、c15。
