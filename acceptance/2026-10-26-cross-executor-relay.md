# 验收判据：跨执行者转场与 `.mozi/` 的版本库归属

交付物：`skills/mozi/mozi-mode/RELAY.md`、相关指针、`.mozi/` 归属规则与发布面护栏。
判据载体随候选提交，`gate.py` 取的是候选提交里这份内容的内容哈希。

## 判据

- c1：`python3 docs/mozi/scripts/check.py` 退出 0
- c2：`python3 -m unittest discover -s tests` 退出 0
- c3：临时目标上 `copy` + `link --profile engineering` 后 `status` 退出 0 且 `differs 0`
- c4：把 `/.mozi/` 加回 `.gitignore` 时发布面测试失败，恢复后通过（先红后绿）
- c5：`RELAY.md` 的七块按行首编号各出现一次，交出方 5 步、接收方 4 步，五行内联纪律齐全
- c6：`.mozi`、`/.mozi/`、`.mozi/*`、`/.mozi/artifacts/` 四种写法都被判为忽略并失败
- c7：删掉 `RELAY.md` 且同时删掉所有指针时仍报缺件，不静默放行
- c8：`.mozi/` 脏改动的处置在 `PARALLEL.md`、`GATES.md`、`SKILL.md`、`USAGE.md` 与 `worktree.py` 口径一致，不再把 `.mozi/artifacts` 举作被忽略文件
- c9：`GATES.md` 写明 receipt 先过 D 再提交，已提交的 receipt 是历史证据
- c10：`skills/**` 无仓库专属路径（`tests/`、`mozi.py`）、无断链、无超预算文件
- c11：`RELAY.md` 可执行——块 0 有基线与候选 SHA，块 1 引用任务简报，块 3 有等待项，过界步骤写明 push 前问用户
- c12：两份 Agent Note 与实测一致：分类正确，验证措辞不夸大，旧 acceptance 的冲突判据有取代说明
