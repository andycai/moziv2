# Agent Note: 并行切片用 git 原生命令，报告不落盘

## 问题

多片并行修改时，两个问题决定成败：改动之间能否建立可靠基线，以及执行态信息放在哪里。第一版把两个问题都交给了辅助脚本 `scripts/worktree.py`：五个 verb、17 个拒绝原因码、`ignored_by` 三分类、`--verified` 标志。它要判的事（建切片、查干净、清理）全是 git 已有的能力，脚本只是在 git 之上加了一层会漂移的语义。

## 决策

- **隔离用四条 git 命令，不装辅助脚本。**
  ```bash
  mkdir -p .worktrees && printf '*\n' > .worktrees/.gitignore      # 先忽略容器，再建切片
  git worktree add -b mozi-<id> .worktrees/<id> <基线SHA>
  git -C .worktrees/<id> status --porcelain -uall                   # 空才开工
  git worktree remove .worktrees/<id> && git branch -d mozi-<id>    # 交付后清理
  ```
- **两道准入，缺一不可。** 第一道：能否委托（只读调查、可并行的独立切片）。第二道：能否并行写（有可靠基线）。一个文件同时只能有一个写者；同一文件的并发写一律串行。
- **七项 brief：** 目标、范围、上下文、完成判据、验证命令、禁令、回报格式。缺项就不派。
- **执行态信息不落盘。** 执行清单、单片 brief、单片 report 一律只在会话内传递。report 落盘会让后来者把文件里的 PASS 当成已验收；`git worktree remove` 还会连切片里的被忽略文件一起删掉。跨会话靠 `handoff` 重建。
- **状态机三个态：未就绪 → 待验收 → 已验收。** 下游只认已验收，不认 worker 的 PASS 或完成通知。
- **串行集成，`merge --no-ff`。** 集成后跑一次覆盖组合的复验，并在最终组合上派发 B/C；worker 被禁止派生，所以 B/C 由父级统一派发。

## 曾考虑的替代方案

**继续只靠提示词，不建任何辅助命令。** 落选过，现在采纳——前提是提示词里写清命令本身。前置检查、路径命名、清理顺序都是可失败的判定，写在提示词里没有失败信号；解法是把这四条命令连同失败条件一起写进 `PARALLEL.md`，而不是写一个脚本替人判。

**保留 `scripts/worktree.py` 的 JSON 契约。** 落选：五个 verb 与 17 个原因码描述的是一套 git 已经提供的语义，维护它等于维护一份 git 行为的第二事实源。

**建独立 worktree 辅助脚本，只做「建 + 查干净」。** 落选：`git worktree add` 与 `git status --porcelain -uall` 两行就是全部；封装后仍要解释 `--verified` 之类的新概念。

**允许 worker 自己派生 B/C。** 落选：worker 在隔离切片里，派生的角色看不到最终组合，验收结论对不上交付物。

**让切片并行写同一个文件。** 落选：冲突处理会把「等价性证据」变成「谁的改动更晚」，串行是唯一能保住基线的方式。

## 后果

收益：隔离规则与 git 行为一致，没有会漂移的中间层；`PARALLEL.md` 从 131 行收进 200 行预算内，且命令可被读者逐条复跑。

代价：清理前的两处硬失败（脏目录、被忽略文件）要读者自己记住。`git worktree remove` 拒绝脏目录，`git branch -d` 拒绝未合入分支——**不要用 `--force` 绕过**；它不提示的是切片里的被忽略文件，所以清理前先跑 `status --porcelain --ignored` 归档。
