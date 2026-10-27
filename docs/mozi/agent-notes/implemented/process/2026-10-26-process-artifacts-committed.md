# Agent Note: 把 `.mozi/` 过程产物纳入版本库

Status: implemented

> 取代：[交付前增加独立验收、独立审查与机械证据门禁](../process/2026-10-24-independent-acceptance-gates.md) — 部分取代：只取代「receipt 落盘前确认 `.mozi/` 已在 `.gitignore`」这一条；四段合同、分级、预算与门禁本身不变

## 问题

`directories` 让 `copy` 在目标项目建出 `.mozi/artifacts/` 与 `.mozi/handoff/`，交接包、证据与任务简报就落在这里。但当时把 `.mozi/` 当成运行时目录：`PARALLEL.md` 说未跟踪的 `.mozi/` 算脏、先加进 `.gitignore`，`GATES.md` 要求落盘前确认它已被忽略。

三条后果都成立：

- **交接包不跟仓库走。** 交接的读者是另一个执行者——另一台机器、另一个 harness、另一个同事。被忽略的文件只存在于当前工作树，同机以外整包消失。
- **写下交接包反而挡住基线。** 「未跟踪的 `.mozi/` 算脏」与「交接包写进 `.mozi/handoff/`」互相拆台：照文档做完，派发前的基线检查开始拒绝（当时是辅助脚本的 `check`，现在是「主工作树干净」这条前置）。
- **两处落点同病。** `clarify` 的任务简报落在 `.mozi/artifacts/`，同样过不了界。

## 决策

- `.mozi/` 入库。交接包与留证 receipt 跟着提交走；任务简报不在其中（它只在会话内）；未提交的过程产物与未提交的代码一样算脏，解法是提交，不是忽略。
- `.mozi/` 不进检索。它是过程产物，不是知识库；可检索的知识只有 `docs/mozi/local/`。接收方只读点名的文件，不扫描整个目录。这条纪律写在 `docs/mozi/AGENTS.md` 的「过程产物」一节，随知识层发布。
- 忽略规则不进技能。目标项目的 `.gitignore` 归目标项目所有：上游只保证 `.mozi/` 目录存在，不替它决定忽略什么，也不改写它。
- 清理前对「被忽略文件」的说明改为泛指（构建产物、本地缓存），不再点名 `.mozi/artifacts`；那个 `--allow-ignored` 标志随辅助脚本一起删除，现在由清理前的 `status --ignored` 承担。

## 曾考虑的替代方案

**保持忽略，跨机器时用 `git add -f` 单独加一份。** 落选：一条反直觉的 git 用法要写进规程，忘了就是静默丢包；而且「忽略」与「交接包必须到达接收方」仍在同一份文档里互相拆台。

**把过程产物搬到 `docs/handoff/`。** 落选：`docs/mozi/` 之外的 `docs/` 属目标项目所有，等于给每个目标项目新开一条约定与一次迁移；`.mozi/` 作为统一落点已经够用。

**让 `copy` 把 `.mozi/` 写进目标项目 `.gitignore`。** 落选（沿用旧记录的判断）：那是目标项目拥有的文件，替它决定忽略规则正是这次要撤回的做法。

## 后果

- **收益**：交接包与证据能过界；写下交接包不再破坏基线；「过程产物」与「可检索知识」的分工有了明确边界。
- **代价**：仓库里多出过程产物目录，提交历史与评审要多区分「交付物」与「过程记录」。目录内容归目标项目所有、上游不清理——入库后这一点不变。
- **边界**：「不检索」只有文字执行者（`doc`），没有机械手段禁止 agent 扫描目录，只能靠入口纪律与复审发现。可判定的另一半（不许忽略、入口纪律存在，以及 `.mozi/` 的白名单）由发布面测试钉住；白名单本身归[任务简报只在会话内](./2026-10-27-brief-stays-in-session.md)。

## 验证

2026-10-26 实测：`python3 docs/mozi/scripts/check.py` 全部通过；`python3 -m unittest discover -s tests` 通过。

反向验证，各自实测：把 `/.mozi/` 加回 `.gitignore`，仓库级用例 `test_this_repository_passes` 变红——夹具用例自己造临时根目录，加回仓库的忽略规则不会让它变红，这里只记实际变红的那个；删掉 `docs/mozi/AGENTS.md` 的「过程产物」一节，同样只有仓库级用例变红（`process_artifact_problems` 的 `PROCESS_ENTRY` 分支没有自带夹具，属已知覆盖缺口）。

忽略写法的覆盖按夹具逐个算：`.mozi/*` 由 `test_process_ignored_by_glob_fails`、`/.mozi/artifacts/` 由 `test_process_ignored_subdirectory_fails`、整行 `.mozi` 由 `test_ignored_process_dir_fails`。前两条各自单独存在，是因为把 `ignores_process_dir` 的子目录前缀判定删掉时，只写 `.mozi/*` 的夹具仍然全绿——它测不到子目录这一半。

## 相关内容

`acceptance/` 下那三份旧判据已随目录一并删除（连同它们过时的「`.mozi/` 被忽略」结论），见[删掉专装判据的 acceptance 目录](./2026-10-26-drop-acceptance-dir.md)。落盘顺序改由 `GATES.md` 的「先过 D 再提交」承担；worker report 与临时 receipt 不落盘的执行者见同一记录的「后果」。
