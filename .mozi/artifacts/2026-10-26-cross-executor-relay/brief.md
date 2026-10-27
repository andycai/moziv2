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
- c14：`git ls-files` 里没有 `acceptance/`；没有那 22 个越权过程文件（worker report、`delivery-receipt-*.json`、`*-plan.md`、重复的终审报告、evidence receipt）；没有背包设计产物。用路径与文件名判，不依赖 rewrite 前的 SHA
- c15：`python3 tests/usage_drill.py` 全步通过（USAGE 的事实行与实测输出逐字一致）；`tests/test_usage_guide.py` 的技能表 profile 列与 `manifest.json` 对账，改表格会红
- c16：技能文档承诺写入 `.mozi/` 的路径都在白名单内（`clarify` 的 `brief.md`、`mozi-improve` 的候选清单、`handoff` 的包）；把任一文档改回白名单外的落点时测试失败
- c17：判据只有一个落点：仓库里不存在 `criteria.md`，`receipt.json` 的 `judgement.path` 指向 `<主题>/brief.md`
- c18：五步小节里「写复验命令」必须早于「提交包」；把两步倒置时测试失败
- c19：过界步骤只按推出动作（`git push`/`git bundle`/推分支/导出）识别，且交接 SHA 必须出现在它之前的步骤里；把「写包并提交…写完后过界已完成（push 前问用户）」放到末位时测试失败
- c20：`tests/test_usage_guide.py` 的表格对账逐行覆盖每个技能；删掉技能表的一整行、或给某技能加一个 profile 成员时测试失败
- c21：`GATES.md` 写明判据小节名（`## 完成判据` 及等价写法）、一个载体只写一个，以及载体的三种归属
- c22：无载体时 D 不可执行这一点写清了：按 `skip: 无持久载体，未过 D` 记录，报告不得写「已完成」；凡分级表 `full` 行的任一情形都不接受该路径（不另立枚举）；D 跑不了时不得降到 `minimal`；且「receipt 默认走会话内」被说明为「不落盘」而不是「跳过 D」
- c23：`docs/mozi/AGENTS.md` 的 `.mozi/` 落点与白名单一致（artifacts 只收 `brief.md`/`receipt.json`，中间稿不落盘）；`2026-10-22` 那条旧简报路径已标为被取代
- c24：过界按整步识别推出动作，并排除两类正当上下文（反引号内的命令示例、`推到第 N 块`）：块 0 的「记录 `git bundle create` 的文件路径」、「推到第 6 块」、「把包推到 origin 的 handoff 分支」都不误报；而「提交包，记下交接 SHA，然后 git push …」与括号里的「交给接收方」都被判成过界
- c25：技能文档里出现任意 `.mozi/<新目录>/` 落点时测试失败，目录名不设字符集（`Notes/`、`drafts_v2/` 同样报）；不带反引号的散文提到的新目录由 `directories` 检查报；「不要写 `<路径>`」这类紧邻禁止不报，而「…写到 `<路径>`，别为它单独造一份 brief」仍要报
- c26：GATES 的 D 省略规则不另立类别清单：凡分级表 `full` 行的任一情形都不接受第 ③ 类；D 跑不了时不得降到 `minimal`；用户授权省略要写授权人与原话
- c27：`docs/mozi/AGENTS.md` 只写行为规则（不落盘、入库、不检索），不再声称「写进去会被仓库侧检查判违规」——那是仓库侧事实，随发布走会变成目标项目无法核实的声明
- c28：交接 SHA 断言按位置判——过界前一步（包提交，三个顺序小节同判）必须含交接 SHA；三步小节与五步小节各删掉它时都失败，同义写成「把包提交」不误报
- c29：c21–c24 有执行者（强度限于「整段删除」与「写回收窄枚举」）：删掉 GATES 的载体三分支、删掉 `AGENTS.md` 的落点短语、把禁止词改成整行子串、把过界词表换回旧版、把 GATES 的 D 省略规则写回「五类」枚举，各自让测试失败；「都不接受」弱化成「通常不接受」不在此层，属复审

## 这次不做

- 不改 `gate.py` 的判定逻辑（`stale-candidate`、`dispatch-conflict`、`budget-exceeded` 的语义保持）。
- 不 push，不动远端。
- 不重写 `skills/craft/photocraft/` 的内容事实。

## 切片

1. 转场规程与指针（`RELAY.md` 及各入口）：整份重写顺序与包内容 → c5、c10、c13。
2. `.mozi/` 归属与判据载体：删 `acceptance/`、判据并入 `brief.md`、白名单护栏 → c8、c9、c14。
3. 口径同步与文档：`PARALLEL`/`GATES`/`USAGE`/`README`/`worktree.py` 与 `usage_drill` → c11、c15。
