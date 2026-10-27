# Agent Note: 隔离回到 git 原生命令，不再包一层辅助脚本

Status: implemented

> 取代：[让独立切片走并行实现，而不是在一条队列里排队](../process/2026-10-23-parallel-slice-dispatch.md) — 部分取代：两道准入、七项 brief、状态机、串行 `merge --no-ff`、report/brief 不落盘与 2 个并发上限不变；`scripts/worktree.py` 的五 verb JSON 契约、17 个拒绝原因码、`ignored_by` 三分类与 `--verified` 标志被删除，隔离改由四条 git 命令承担

## 问题

隔离机制本身是必要的：两个 worker 在同一个工作目录改源码，测试会读到对方半成品。问题出在承载它的那份脚本：

- **大半判定是 git 的原生行为。** `create` 拒绝已存在分支/路径/非法基线、`remove` 拒绝脏目录、`branch -d` 拒绝未合入分支——这些 git 自己会 `fatal` 退出。脚本只是把同样的判定重写一遍，再翻译成 JSON 与原因码。
- **一条判定无法核实自己。** `remove --verified` 只检查这个 flag 在不在，它无法知道验收是否真的通过；`--allow-ignored` 同理。这和 2026-10-27 那次「删掉证明不了自己声称的东西的字段」是同一形状。
- **增长来自审查轮，不来自需求。** 20 次提交里绝大多数是 `fix: 处置审查方的 F1/F2/F3`：每发现一个边界就加一条原因码 + 一条 message + 一句 `PARALLEL.md` + 一到两条测试 + 一段 Agent Note。脚本从 327 行长到 661 行，测试长到 951 行 / 73 例。
- **文档被迫替脚本背实现细节。** `PARALLEL.md` 的 worktree 生命周期 22 行在逐字解释 JSON 字段、`ignored_by` 三分类与回滚顺序；同一份事实在 `docs/USAGE.md` §7.4（34 行）、本目录的「辅助命令契约」节与 `worktree.py` 的 docstring 里各有一份。文档没法比它描述的机器更简单。

真正只有 git 不做、且做错会**静默出事**的，只有两条：

1. **先写容器忽略文件，再建切片。** 缺了它，`git add -A` 会把切片收成 gitlink（mode `160000`），提交进去就是嵌入式仓库。
2. **`git worktree remove` 会连被忽略文件一起删。** 构建产物、`.env`、本地缓存在 `status` 里不显示为脏，`remove` 直接 exit 0 把它们删掉，没有任何提示。

## 决策

- **删掉 `skills/mozi/mozi-mode/scripts/worktree.py` 与 `tests/test_worktree.py`。** 隔离用四条命令，写在 `PARALLEL.md` 的 worktree 生命周期一节，并在 `docs/USAGE.md` §7.4 给出可复制的同一份配方。
- **守卫从脚本降级为配方，但保留可失败的断言。** 断言只看「worktree 生命周期」这一节，且每条守卫一个可执行标记：容器忽略先于创建（`.worktrees/.gitignore`）、不覆写既有忽略文件（`[ -e … ] ||`）、符号链接容器被拒（`test -L`）、`add` 失败不吞成成功（`exit 1`）、删前看得见被忽略文件（`status --porcelain --ignored -uall`）与归档动作。判整份文档时别处的同词能把删除掩盖掉——实测删掉整条「清理」仍全绿，所以改成按节判。`REMOVED_WORKTREE_HELPER` 钉住脚本不会复活。
- **清理义务从四处副本收敛成一句指针。** `SKILL.md` 收尾、`bug-fix` / `feature` / `refactor` 各留一行指向 `PARALLEL.md`，不再复述 `audit` / `remove --verified --delete-branch` 这串命令。
- **`tests/parallel_drill.py` 直接执行文档里那段配方。** 它从 `PARALLEL.md` 抽出 bash 段落（替换 `<id>` 与 `<基线SHA>`）再跑，文档与命令分叉就红；覆盖容器忽略先于创建、既有忽略文件不被覆写、两片并行、串行集成、冲突定界修复、脏目录被 git 拒绝、被忽略文件先归档再删、`add` 失败后的孤儿分支回收、符号链接容器被拒、收尾对账。
- **根目录按需规程加字符预算（`ROOT_DOC_MAX_CHARS = 11000`）。** 只数行拦不住「行少、每行一段长文」——`PARALLEL.md` 曾到 13 267 字符。数值写进 `authoring-a-skill.md`，由仓库侧测试反向核对。

## 曾考虑的替代方案

**把脚本缩到 60 行，只留两条守卫。** 保留 `create`（含容器忽略）与 `remove`（含被忽略文件检查）两个 verb，删掉 `check`/`status`/`audit` 与 JSON 契约。落选：两条守卫都是「照抄配方就不会错」的形状，包一层仍然要维护 verb 契约与拒绝原因闭集；而脚本存在本身就会让人以为隔离需要工具。

**只减文档，脚本不动。** 半年内成本最低。落选：它不回答「为什么 661 行」，而且下一次审查仍会往脚本里加边界。

**回到 markdown 交付报告式的纯提示词。** 与本次范围无关（那是证据门禁的取舍），且不会减法。放弃。

## 后果

- **收益**：技能树少 661 行脚本与 951 行测试；每次交付少读约 1.2k tokens；改一条隔离规则从四处变一处；自检里最慢的一块（每例 `git init`）消失。原来 `audit` 的三项判定有自己的命令等价物，已写进配方：`git worktree list --porcelain`（路径/分支/HEAD）、`git -C <切片> rev-list --count <基线>..HEAD`（领先提交数）、`git merge-base --is-ancestor mozi-<id> HEAD`（是否已合入）与 `git -C <切片> status --porcelain --ignored -uall`（脏与被忽略文件）；`list --porcelain` 本身**只有**路径、分支与 HEAD，不能单独承担审计。
- **代价**：丢掉两层能力——「建完之后告诉你切片有没有被忽略」的预检（改为建前一律写容器忽略文件，反而更简单），以及「`--verified` 提醒人先验收」的仪式（本来就是自述，真正的把守是 `GATES.md`）。JSON 化的机器可读审计结果没有了，需要时由 `git worktree list --porcelain` 自己解析。
- **风险**：两条守卫现在是**配方 + 断言 + 行为装置**，忘掉它时症状分别是「切片被收成 gitlink」与「切片目录里的构建产物被删了」。缓解：`parallel_drill.py` 每次执行文档那段配方；`PARALLEL_RECIPE` 按节钉住每条标记。仍未把守的（记录在案）：切片目录之外的路径不存在「已验收」的机械信号，`--verified` 的仪式被彻底移除，改由 `GATES.md` 的 D 与父级对账承担。
- **边界**：worktree 仍不隔离外部服务、绝对路径输出与符号链接；四类环境降级不变，非 Git 项目照旧串行。

## 判据

- c1：`skills/mozi/mozi-mode/scripts/worktree.py` 与 `tests/test_worktree.py` 不存在，且 `parallel_doc_problems` 对此有反向断言。
- c2：`PARALLEL.md` 的 worktree 生命周期给出配方与两条守卫，`PARALLEL_RECIPE` 的每条标记只在该节内判定；删掉整条「清理」、去掉 `--ignored`/`-uall`、去掉符号链接检查或「不覆写」都会变红。
- c3：`docs/USAGE.md` §7.4 是同一份配方，排障表覆盖被忽略文件被删、gitlink、脏目录三种症状；`test_usage_guide.py` 不再把 `worktree.py` 当 CLI 判。
- c4：`python3 tests/parallel_drill.py` 全步通过，且它执行的是从文档抽出的配方；覆盖容器忽略、不覆写、被忽略文件归档、`add` 失败回收与符号链接容器。
- c5：`python3 -m unittest discover -s tests`、`python3 docs/mozi/scripts/check.py`、`python3 mozi.py status -t .agents` 全通过。

## 验证

- `tests/test_release_surface.py` 新增五条反向用例：根目录规程超字符预算失败、并行规程缺 `--ignored -uall` / 缺归档失败、清理那一条删掉后别处同词不能掩盖失败、整节被删失败、辅助脚本复活失败；另加预算文档缺新数值一项。变异实测：删「清理」整条、去掉 `--ignored`、去掉 `-uall`、去掉 `test -L`、去掉 `[ -e … ] ||`、把「先归档」改成「直接删」，六种改法全部变红。
- `tests/parallel_drill.py` 重写后实测输出：容器忽略后主树 `status` 为空且 `git add -A` 后仍为空；两片 `merge --no-ff` 后分支可见；冲突一次并返工一片；脏目录 `git worktree remove` 退出 128 且目录保留；被忽略文件时守卫拒绝，归档后才可删；收尾 `git worktree list` 只剩主树，未合入的 `mozi-c` 分支保留。
- 迁移前的判定实验（临时仓库）：`git add -A` 把未忽略的切片收成 `160000`；`git worktree remove` 对含 `*.log` 的切片 exit 0 并删文件；`branch -d` 对未合入分支 exit 1；`worktree add` 对已存在分支/路径/坏基线各自 `fatal`。
