# Agent Note: 让独立切片走并行实现，而不是在一条队列里排队

Status: implemented

> 取代：[界定 v2 的边界——只吸收机制，不吸收体量](../architecture/2026-10-20-v2-scope.md) — 部分取代：并行编排从「明确不做」改为受两道准入约束的默认执行方式，「只吸收机制、不吸收体量」与 40 行预算仍然有效；多层协调、远端 PR 与长时自主仍不做
> 被取代：[交付前增加独立验收、独立审查与机械证据门禁](./2026-10-24-independent-acceptance-gates.md) — 部分取代：验收阶段「父级统一执行非作者审查」改为父级派发 B/C，清理前的验收改为证据门禁判定；两道准入、worktree 隔离、串行 `merge --no-ff` 与 report 默认不落盘仍然有效

## 问题

mozi-mode 在「子 agent」一节允许把独立切片委托出去，但没有任何一处要求在**拆片之后**检查依赖与隔离，于是实际行为是：切片被逐个串行执行，即使它们本来可以同时开工。feature playbook 只要求「每片结束时可验证」，没有说什么时候允许两片同时动手、两片凭什么互不干扰、隔离手段是什么。

后果不是慢一点，而是三个具体缺口：

- **该并行却串行**：拆出 `A → B/C → D` 时，B 和 C 没有理由排队，但也没有规则允许它们同时开工，父 agent 只能凭感觉。
- **并行了却互相踩**：没有隔离时，两个 worker 在同一个工作目录改源码，测试跑的是对方半成品，暂存区互相污染。
- **自报通过当验收**：worker 说 PASS 就被当成完成，父级没有复核范围、提交集合与集成后验证的固定动作。

本仓库的 Agent Note 规范要求长期决策落在记录里，不建旁路台账；并行派发是一项长期工作方式，因此边界、准入与验收必须写在记录与技能里，而不是散落进提示词。

## 决策

并行是执行方式，不是新任务类型：任务路由不变（仍是 feature / refactor 等），拆片之后必须过两道检查并留下判定记录，环境允许就真的派发，不允许就显式降级。规程落地在技能根目录的按需加载文件 `PARALLEL.md`（与 `REFERENCE.md` 同层，不进 `playbooks/`），隔离交给可复跑的 `scripts/worktree.py`。

### 需求与执行信息分层

主任务简报（clarify 产出：目标、完成判据、这次不做、切片清单）保持原样，不扩成派发模板；`tests/test_release_surface.py` 逐字钉住四个字段、三条件落盘阈值与「不写 FRD/设计/计划」，并禁止 `SCOPE：`/`FORBIDDEN：`/`REPORT：` 渗入。

进入执行阶段后由父 agent 补齐执行信息：切片 ID 与目标、前置依赖、写入范围（含测试、配置、锁文件与生成文件）、接口约定、验证方式、集成检查。

worktree 路径、分支、基线 SHA、agent ID、交回提交与状态只在会话内记录，**一律不落盘**：执行清单一旦落盘就是与主简报冲突的第二份权威，report 落盘还会让后来者把文件里的 PASS 当成已验收。跨会话恢复改用可复跑命令（`git worktree list --porcelain`、`git branch --list 'mozi-*'`、`git log --oneline <基线>..<分支>`），不用留下的文件。

### 切分规则

按可独立交付、验证和集成的结果切，不按文件数切；实现与对应测试通常同片。公共类型、签名、协议与数据格式先作为契约切片落地并验收，再启动消费者。需要持续协商接口的工作合并给一个负责人。公共入口、注册表、锁文件指定唯一写者或留给后置集成切片。文件不重叠不代表无语义依赖——worktree 隔离不能替代依赖分析。

### 派发准入（两道检查）

第一道，能否委托单个切片：已获执行授权且工具允许派生；七项 brief 完整可执行；前置依赖已验收并存在于指定基线；上下文可交接；验证安排明确（worker 只自验局部，需父级环境的明示待验）；委托是完整工作单元。

第二道，能否并行写入：至少两个互不等待的就绪单元；每个 worker 独占 worktree、分支与可指定的工作目录（默认机制是 brief 让 worker 开工先切换目录）；基线 SHA 明确且包含依赖；不竞争相同逻辑修改；检查符号链接的真实落点，没有共享外部源码；端口、数据库、缓存、构建输出可隔离；worker 以提交交回、父级能及时验收；有可用槽位（默认最多 2 个实现 worker）。

判定结果必须出现在父级回复里：`派发决定`（派发 / 不派发）与 `不派发原因`（逐条引用未满足的检查项）。采用有界滚动窗口，完成并处理回报后补位。

### 环境降级（四类）

- Git 且能建立可靠基线、能用 worktree：默认独立 worktree 并行实现。
- Git 但无可用 HEAD、相关脏改动未处理、无法创建 worktree 或无法控制工作目录：修改串行，记录具体原因，不退回共享目录并发写。
- SVN、其他 VCS 或无 VCS：当前未适配该项目的隔离工作副本机制，修改原项目串行（不写「非 Git 不支持并行」）。
- 只读调查、互不覆盖的独占输出型任务：可并行；不得实际触发共享构建、安装或其他写入。

连续根因调试与同一环境的性能测量默认串行。

### 单片 brief 七项

`GOAL`（切片 ID 与结果）、`SCOPE`（worktree 绝对路径、分支、允许写入路径）、`CONTEXT`（主简报入口、基线 SHA、上游已验收产物与接口）、`ACCEPTANCE`（可判定结果，区分局部检查与最终验收）、`VERIFY`（确切命令、通过条件、串行资源预约）、`FORBIDDEN`（范围外修复、不碰目标分支、不合并、不 rebase、不 push、不强制清理、不再派生）、`REPORT`（PASS / ISSUES / BLOCKED、切片 ID、基线与交回提交 SHA、改动路径、失败与复验输出、证据等级、待验事项）。brief 与 report 都是会话内联文本；worker 在仓库里新建报告文件不算交付物。

### 状态与验收

`未就绪 → 就绪 → 执行中 → 待验收 → 已验收`，任一状态可转 `阻塞 / 失败`。下游只认已验收，不认 worker 的 PASS。父级验收 = 范围检查 + 串行集成 + 集成后复验，再按[证据门禁](./2026-10-24-independent-acceptance-gates.md)在最终组合上派发独立验收与独立审查（worker 被禁止派生，B/C 由父级派发、父级不亲自承担）。自动重派至多一次；失败 worktree 不强清；重派用独占空间。

### 隔离生命周期

父级串行创建 worktree 与分支（默认树内容器 `<仓库根>/.worktrees/<切片ID>`，容器不存在就建；树外同级 `<仓库名>.worktrees/<切片ID>` 用 `--location outside` 选。两者都禁止覆盖既有目录）。环境准备成本进准入：需要网络安装或单次准备预计超过 5 分钟（被忽略的依赖目录）的切片不并行。worker 只在自己 worktree 内读写、精确暂存、逐片本地提交并回报基线。回收时父级核对实际 diff、越界与未跟踪产物。集成默认 `git merge --no-ff`：报告的 SHA 在目标分支上保持可见，禁止 squash 与 cherry-pick 后对账。清理只在 worker 已停止、目录干净、成果已验收时进行，禁止强制删除与盲目 prune。

### 辅助命令契约

`skills/mozi/mozi-mode/scripts/worktree.py` 把前置检查、创建、状态与安全清理固化成可复跑命令；它不派生 agent，也不写任何报告文件。契约先于实现写下并让断言先红（`tests/test_worktree.py`；条数以该文件为准，不在正文写计数），实现随后逐条对齐。

| verb | 必填参数 | 可选参数 | 作用 |
| --- | --- | --- | --- |
| `check` | `--repo` | — | 判断是否具备并行前置：真实仓库根、HEAD、脏改动 |
| `create` | `--repo` `--slice` `--base` | `--location inside\|outside`（默认 `inside`） | 在确定 SHA 上建分支与 worktree |
| `audit` | `--repo` `--base` | — | 只读列出所有切片 worktree 的 clean/merged/removable |
| `status` | `--repo` `--path` `--base` | — | 回报分支、基线、领先提交数与是否 dirty |
| `remove` | `--repo` `--path` | `--verified` `--delete-branch` `--allow-ignored` | 安全清理：脏目录、未验收、未合并分支一律拒绝；忽略文件需先归档 |

stdout 恒为单个 JSON 对象。公共字段 `ok`、`verb`；失败时增加 `reason`（闭集里的一个代码）与 `message`。

- `check`：`repo_root`、`head`、`branch`、`dirty`、`problems`
- `create`：`slice`、`path`、`branch`、`base`、`location`；`inside` 另带 `ignored_by`（`repository` 表示最终由仓库规则忽略——`.gitignore`、`.git/info/exclude` 或全局排除文件都算；`container` 表示由容器自己的 `.gitignore` 忽略。以建完之后 `git check-ignore -v` 报出的来源文件判定，不用预检猜）
- `audit`：`repo_root`、`base`、`head`、`worktrees[]`（`path`、`slice`、`branch`、`head`、`commits`、`clean`、`ignored`、`merged`、`managed`、`removable`）、`cleanup[]`
- `status`：`path`、`branch`、`head`、`base`、`commits`、`dirty`
- `remove`：`path`、`branch`、`branch_deleted`

退出码：`0` 就绪或成功；`1` 拒绝（前置或安全条件不满足，`ok: false` 且带 `reason`）；`2` 用法错误（缺参数或参数取值非法为 `bad-argument`，切片 ID 不合规为 `bad-slice-id`）。参数错误也走 JSON 出口，`stdout` 恒为一个对象。

所有 verb 的锚点是**主工作树**：`--repo` 指向同一仓库的链接 worktree 时以 `not-main-worktree` 拒绝。否则脏主目录检查、`<仓库>.worktrees` 命名与清理判定会各自长出一套基准，隔离纪律被绕过。

`audit` 只读，不改任何 worktree；`removable` 只表示「目录干净、无被忽略文件、head 已合入当前 HEAD、分支是 `mozi-<目录名>`」的机械条件，不等于已验收，真正删除仍要 `remove --verified`。含 `.mozi/artifacts` 等被忽略文件时，先归档到主树再加 `--allow-ignored`；否则 `remove` 以 `ignored-files` 拒绝。收尾时先 `audit` 列出，再逐片清理，最后 `git worktree prune`。

`check` 把「脏改动」也算作不就绪：存在改动时 `ok: false`、`reason` 为该问题的代码、`problems` 按契约顺序列出全部发现（无 HEAD 时也照实报告 `dirty`）。`create` 同样拒绝脏的主工作目录——基线必须无歧义；两种位置都按真实落点校验，`<仓库>/.worktrees` 或 `<仓库>.worktrees` 若把 worktree 送进别人的目录（符号链接到仓库外或指向仓库本身）则以 `location-not-ignored` 拒绝。拒绝原因按下列顺序取第一个：`not-a-git-repository` → `no-head` → `worktree-unsupported` → `dirty-worktree` → `bad-base` → `branch-exists` → `path-exists` → `location-not-ignored`；`check` 的顺序是 `not-a-git-repository` → `no-head` → `dirty-worktree` → `worktree-unsupported`。

拒绝原因闭集：`not-a-git-repository`、`no-head`、`dirty-worktree`、`worktree-unsupported`、`bad-argument`、`bad-slice-id`、`path-exists`、`branch-exists`、`bad-base`、`location-not-ignored`、`unknown-worktree`、`main-worktree`、`not-main-worktree`、`not-verified`、`ignored-files`、`not-slice-branch`、`branch-not-merged`。

固定命名：分支 `mozi-<切片ID>`；树内路径 `<仓库根>/.worktrees/<切片ID>`（默认），树外路径 `<仓库父目录>/<仓库目录名>.worktrees/<切片ID>`。树内容器必须是仓库里的普通目录，被忽略的判定对象是**切片路径本身**：Git 只按目录是否被忽略决定它算不算未跟踪。**权威判据是建完之后 `git status` 限定到切片路径的那一行**，不是 `git check-ignore` 预检，也不是全仓库 `git status`：预检对尚不存在的路径按「非目录」匹配，`!<切片>/` 这类仅目录负则在建之前既匹配不上也不被报告（`-v` 对否定匹配返回 0，读到 `!` 模式也必须当「没被忽略」）；全仓库 `git status` 会把并发会话或钩子写在别处的脏改动当成「切片没被忽略」，于是正确的切片被回滚；两条判据都必须显式带 `-uall`——`status.showUntrackedFiles=no`（大仓库常见的省时设置）会隐掉未跟踪项，而 `--porcelain` 不覆盖它，少了 `-uall` 时「脏」与「没被忽略」会一起被读成「干净」。预检只用来决定要不要写容器自己的忽略文件。切片自己进了版本控制就回滚，能接管容器忽略文件（文件不存在）就补写一次并重建、再按同一判据复判，接管不了（用户自己的文件）就以 `location-not-ignored` 拒绝。所有拒绝路径都要先回滚再报错：`ignored_by` 判不出来源时同样如此，否则「拒绝」会变成「现场留着未跟踪切片」，正是 gitlink 的入口。回滚顺序固定为 `unlock → worktree remove --force → prune → branch -D`：`git worktree add` 可能在建完目录、登记完 worktree、建好分支之后才失败（钩子非零、中断、ENOSPC），此时分支正被那个 worktree 检出，单删分支必然失败；收不干净的部分按收尾时的实际状态列进 message，不声称已回收。容器内的忽略规则对它内部的路径生效，但仓库规则把容器本身排除时 Git 不再深入容器、`.worktrees/.gitignore` 不会被读取；工具不改入库的 `.gitignore`，也不覆写容器里既有的忽略文件。`ignored_by` 按来源文件的**解析后完整路径**与容器忽略文件比对得出——全局 `core.excludesFile` 可能恰好也叫 `<某仓库>/.worktrees/.gitignore`，按后缀判会把别的仓库的文件认成自己的容器。容器是符号链接、或被同名文件占用时同样拒绝：`audit` 的 `managed` 按字面父目录判定，穿链接的切片永远不可回收。切片 ID 只允许 `[a-z0-9][a-z0-9-]*`。`remove` 的判定顺序：未知 worktree、主工作目录、脏目录、未带 `--verified`、`--delete-branch` 时的分支归属与合并判定。分支名必须等于 `mozi-<切片目录名>`，否则以 `not-slice-branch` 拒绝——别人的 `feature-x` 不能被顺手删掉。worktree 处于游离 HEAD 时，`--delete-branch` 要求 HEAD 至少被一个分支包含，否则以 `branch-not-merged` 拒绝：否则删目录就让这些提交只剩 reflog 可达。

## 曾考虑的替代方案

**继续只靠提示词，不建辅助命令：** 落选。前置检查、路径命名、安全清理都是可失败的判定，写在提示词里没有失败信号；第二次并行时就会靠记忆重新发明命名与清理顺序。

**共享工作目录并发改源码，靠人工避免冲突：** 落选。间接写入（生成物、格式化、测试半成品）无法靠文件不重叠保证，一个 worker 的测试会读到另一个的半成品。

**引入完整 Orchestrate（多层协调者、常驻调度、PR 栈）：** 落选。当时缺的只是派发与隔离的闭环，多天调度与远端流程属于另一种体量；本仓库的边界是不搬重量进来。

**同时适配 SVN 与其他 VCS 的工作副本隔离：** 落选。要为每套 VCS 维护基线与集成协议，而当前没有真实需求；未适配期间串行修改即可，降级措辞如实写明缺口。

**把并行拆片做成新的顶层 playbook：** 落选。并行是执行方式，与 feature / refactor 正交；新增顶层路由会与现有触发表竞争，并为「同一任务两份路由」制造歧义。

## 判据

- f1：`worktree.py audit --repo <主工作树> --base <SHA>` 只读列出所有切片 worktree 的 `clean`、`merged`、`removable`，排除主工作树，并给出 `cleanup[]`。
- f2：`audit` 对脏目录、未合入提交、非法基线给出可判定结果；`removable` 只表示机械条件，不等于验收。
- f3：`PARALLEL.md` 的 worktree 生命周期包含 `audit` → 逐片 `remove --verified --delete-branch` → `git worktree prune`；`SKILL.md` 收尾、feature/bug-fix/refactor 与 `GATES.md` 都链接到这一步。
- f4：`remove` 仍拒绝脏目录、未验收、未合入分支；`--verified` 的依据是证据门禁，不是 `audit` 的 `removable` 或 worker 的 PASS。
- f5：本仓库交付后 `git worktree list` 只剩主工作树，`git branch --list 'mozi-*'` 为空。worker report 不落盘，因此没有报告需要归档；跨会话要留的东西是交接包与任务简报，规程在 mozi-mode 技能的 `handoff` playbook「接收方不是同一个执行者时」一节。
- f6：`test_worktree.py`、`test_usage_guide.py`、`check.py`、`unittest`、`usage_drill.py`、`parallel_drill.py` 全部通过。

## 验证

- `tests/test_worktree.py` 覆盖前置检查（真实仓库根、无 HEAD、脏改动、链接 worktree 不能当基线、无 HEAD 时 `dirty` 仍如实）、创建（树内默认路径、容器自建并自忽略、仓库已忽略容器、手写容器忽略文件不覆写且归为 `container`、容器内已有忽略文件却没忽略该切片时拒绝、`!` 否定规则把切片目录或整棵树重新纳入时拒绝、仅目录负则 `!<切片>/` 由建后复核兜住并自动补忽略、仓库 `.<切片>/` 规则不误拒、建成功后主工作树仍干净且 `git add -A` 吞不进切片、别处的脏改动不被读成切片失败、同名全局排除文件不被认成容器、容器不可写时 JSON 拒绝、`git worktree add` 注册前失败不留分支、注册后失败（钩子非零）目录/注册/分支全收掉、locked worktree 先 unlock、回收不掉时如实列残留、容器是符号链接/被同名文件占用、树外可选路径、树外父目录成环或被同名文件占用、符号链接落点、路径/分支已存在、非法基线、非法切片 ID、缺参数）、拒绝顺序、状态（分支、基线、领先提交数、dirty、未知路径）、审计（列出切片、排除主树、脏目录/未合入提交/忽略文件/非切片树不可清理、非法基线）、清理（脏目录、未验收、忽略文件需 `--allow-ignored`、未合入分支、非切片分支、游离 HEAD 无分支可达、主工作目录、符号链接到主树、跨仓库 worktree、未知路径、干净已验收可无需 force 删除）；全部跑在 `tempfile` 下的临时仓库。
- `tests/test_release_surface.py`：并行规程必须含两道准入、`派发决定`/`不派发原因`、四类降级与 `merge --no-ff`；`SKILL.md` 必须链接它；feature/refactor 必含「依赖检查 + 两道准入」；`SKILL.md` 的 description 不得退回「慎重」措辞。删掉 `## 两道准入` 与「修改串行」两句后该用例变红，恢复即绿。
- `tests/parallel_drill.py`：一次行为试跑覆盖建树、双片提交、串行 `merge --no-ff`、集成后复验、安全清理、脏现场拒绝清理与收尾对账；脚本只报自己看得到的事实，派发次数由父级回复记录。
- 首轮实测（2026-10-23）数值：见 `## 后果`，随每次重跑刷新命令输出而不是改写这里的计数。

## 后果

- **收益**：拆片后「能否派发」变成两个固定字段而不是感觉；worktree 与安全清理由命令执行，脏目录、未验收成果与未合入分支不会被顺手删掉；下游只认已验收，worker 的 PASS 不再冒充完成。
- **代价**：新增一次验收循环（范围检查 + 集成 + 集成后复验 + 审查），交付时间变长；忽略判定要等 `git worktree add` 落地后看 `git status` 才权威，`create` 因此可能做一次「建→回滚→补忽略→重建」；树内默认落点要求切片路径能被忽略（仓库规则或容器自带的 `.gitignore`），两者都不成立时只能改用树外位置或串行。切片清理完只留下 `.worktrees/.gitignore`，它继续让容器被忽略，主工作树不会因此变脏。
- **边界**：worktree 不隔离外部服务、绝对路径输出与符号链接，也不隔离共享构建；这些资源另行隔离或串行。四类降级写进 `PARALLEL.md`，非 Git 项目照实说明缺口。
- **退出判据**：启用后累计至少 8 次派发（覆盖就绪、阻塞、重派、清理），逐次记录建/清耗时、环境准备耗时、集成冲突与返工次数；返工或冲突的切片占比超过 1/3，或隔离开销显著超过收益时回退串行，本机制降级为「仅在用户显式要求并行时启用」，并把结论写回本节。`2` 个并发是起点，不是结论。

## 延后事项

- 8 次派发的度量尚未开始：首轮只完成行为试跑装置与一次端到端试跑（两片 + 一个失败现场），数字不足以判断并发上限。
- SVN 与其他 VCS 的工作副本隔离未适配；出现真实需求时再按同样的契约形状增加 verb，而不是在提示词里补一句「尽量隔离」。
- 多层子协调者、常驻调度、PR 栈与自动远端合并仍不做。
