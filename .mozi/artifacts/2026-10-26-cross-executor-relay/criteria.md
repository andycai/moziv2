# 判据：跨执行者转场、`.mozi/` 的归属与删掉 acceptance 目录

交付物：`skills/mozi/mozi-mode/RELAY.md`、相关指针、`.mozi/` 归属规则、`acceptance/` 删除与配套护栏。
判据载体随候选提交（`.mozi/artifacts/2026-10-26-cross-executor-relay/criteria.md`），`gate.py` 取的是候选提交里这份内容的内容哈希。

## 判据

- c1：`python3 docs/mozi/scripts/check.py` 退出 0
- c2：`python3 -m unittest discover -s tests` 退出 0
- c3：临时目标上 `copy` + `link --profile engineering` 后 `status` 退出 0 且 `differs 0`
- c4：把 `/.mozi/` 加回 `.gitignore` 时发布面测试失败，恢复后通过（先红后绿）
- c5：转场包模板按「围栏内、编号与块名成对」判定；删掉模板第 1–5 块（内联五行仍在）或把块名改成「4 依赖」时测试失败
- c6：`.mozi`、`/.mozi/`、`.mozi/*`、`/.mozi/artifacts/` 四种忽略写法都被判为违规
- c7：整份 `RELAY.md` 连同全部指针一起删除时仍报缺件
- c8：根目录重建 `acceptance/` 时测试失败
- c9：`.mozi/` 下被 Git 跟踪的 `-report.md`、`delivery-receipt*.json`、`-plan.md` 使测试失败；只存在于磁盘、未被跟踪的同类文件不报
- c10：`RELAY.md` 的顺序是「提交切片 → 写包并提交 → 过界」，把过界提到前面时测试失败；两条过界命令（范围 bundle + fetch、全量 bundle + clone）实跑可用
- c11：口径一致：`PARALLEL.md`、`GATES.md`、`SKILL.md`、`USAGE.md`、`worktree.py` 都不再把 `.mozi/` 当被忽略文件，且都不再要求归档 worker report
- c12：`skills/**` 无仓库专属路径（`tests/`、`mozi.py`、`/Users/`）、无断链、无超预算文件
- c13：四份 Agent Note（两条转场/产物记录、`drop-acceptance-dir`、被取代侧标记）与实测一致，分类符合 `docs/mozi/agent-notes/README.md`
- c14：`git ls-files` 里没有 `acceptance/`，也没有 `a9125ec` 引入的 22 个越权文件
