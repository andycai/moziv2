# Agent Note: 交付前增加独立验收、独立审查与机械证据门禁

Status: implemented

> 取代：[开发任务采用先红、复验与独立审查闭环](./2026-10-21-development-closure.md) — 部分取代：独立审查从「父级自己执行一次 review」改为「父级派发两个非作者 agent 分别做验收 B 与审查 C，再由只读脚本判证据一致性 D」；先红、同命令复验、P0/P1 必修与 `skip` 显式降级仍然有效
> 取代：[让独立切片走并行实现，而不是在一条队列里排队](./2026-10-23-parallel-slice-dispatch.md) — 部分取代：并行切片的验收与 `worktree.py remove --verified` 从父级自述改为派发加证据门禁；两道准入、worktree 隔离、串行 `merge --no-ff` 与 report 默认不落盘仍然有效
> 被取代：[删掉专装判据的 acceptance 目录](./2026-10-26-drop-acceptance-dir.md) — 部分取代：「判据载体必须另建仓库侧目录」被取消，载体回到任务简报或 Agent Note；四段合同、分级、receipt 字段与预算仍然有效
> 被取代：[判据并入任务简报，不另存文件](./2026-10-26-criteria-live-in-the-brief.md) — 部分取代：判据不再允许独立文件（含 `criteria.md`）；载体是 `brief.md` 的 `## 判据` 一节或 Agent Note，四段合同与分级不变

## 问题

旧闭环靠「作者自测 + 提示词要求一次非作者 review」。三个缺口共用一个根因——没有绑定候选提交的机械证据：

- 父级可以自己承担审查角色，也可以把自述当成验收结论；作者与审查者共用上下文时，最省力的路径就是把「我看过了」当成看过。
- 报告里的 `PASS` 与「真的跑了命令」在文本上不可区分；没有候选标识，rebase 或补一次提交后旧结论仍然被当作当前结论。
- 修复与重派没有计数，同一条缺陷可以无限循环，而「换了个 agent」看起来像是新的开始。

这条取舍不能只写在提示词里：项目已经有 `worktree.py` 这种「拒绝在不可靠基线上开工」的先例，验收同样需要一个会失败的信号。

## 决策

固定顺序：作者自测 A → 冻结候选 SHA → 独立验收 B → 独立审查 C → 机械证据门禁 D。合同集中写在技能根目录的按需规程 `GATES.md`，由 `feature`、`bug-fix`、`refactor`、`hillclimb`、`authoring-a-skill`、`correct` 与 `PARALLEL.md` 按需引用，不复制第二套工作流。

### 角色与拓扑

`A` 是作者自测；`B` 是独立验收；`C` 是独立审查。B、C 由父级派发给两个不同的非作者 subagent，拓扑保持一层委托（实现 worker 不派生验收者或审查者）。父级负责确认判据、拆片、派发、范围核对、串行集成、冻结候选、处置发现、执行 D 与报告，不用自己的检查冒充 B/C。同一逻辑门不能合并成同一个 agent 的一次判断。

`A` 保留 TDD：失败证据先于修复，确认因预期原因失败，再用同一检查复验；`refactor` 保留同一组前后等价性证据；`hillclimb` 保留相同条件的基准与数字。`B` 使用新鲜上下文，自己实跑涉及的真实表面，逐条返回 `PASS / FAIL / BLOCKED`，并至少增加一项独立选取或构造的边界、反向或失败路径检查——只重跑作者命令不算完成独立验收。`C` 同样不继承作者推理与 B 的结论，读完整相关文件与必要执行路径，finding 带位置、根因、影响、严重度、建议与处置，允许空评审但必须写覆盖范围、缺口与残余风险。

### 证据与失效

证据绑定任务、判据版本、基线、候选、阶段、执行者声明、方法、环境、结果与缺口，另加交付路径清单与修复/重派预算计数。**判据版本**是判据载体的仓库相对路径加其内容 SHA256，取的是候选提交里的内容而不是工作区（工作区与候选不一致时以 `dirty-criteria` 拒绝），不是自由文本或口头版本号。载体必须一行写一条 `- <id>：<描述>`，与 receipt 的 `criteria` 一一对应；声明一套而载体里没有，属于可被绕过的门，直接拒绝。判据被改写、放宽或删项即新版本，旧证据不得授权新判据。

固定顺序是：worker 停止写入 → 父级核对范围与提交 → 串行集成 → 最终组合复验 → 冻结候选 SHA → B/C → D → 可交付。B/C 针对明确提交检出，验证开始前确认 SHA、工作区状态与必要配置；构建、测试会写缓存、日志与数据库，必须分配独立输出或串行资源。代码、测试、依赖、配置、生成物、判据或候选基线改变，旧证据保留为历史但默认重跑 A/B/C/D；新增提交或交付范围内的未提交改动使旧结果失效。第一版不做基于 `git patch-id` 或构建等价性的跨 SHA 复用，rebase、冲突处理与 `amend` 一律按新候选全量复验；只修正证据排版且未改变候选与受检内容时才只重跑 D。

### 分级与豁免

验证深度按风险与规模缩放：低风险无行为修改用 A+D，普通行为修改按风险缺口选 B 或 C，高风险、安全、协议、数据、持久化、并发强制 A+B+C+D。分级不是父级自判：receipt 必须写 `grade`、`grade_reason` 与 `downgrade_by`；`grade != full` 时还必须带 `exemption`（授权人、理由、缺口清单），D 输出固定写「已按豁免交付」而不是完整 `PASS`。本机制实施与后续明确要求完整闭环的任务以 A+B+C+D 为准，父级不能套用分级表静默省掉 B 或 C。没有槽位、不能派生或不能实跑时标出能力缺口，不退回父级自测冒充独立通过。

### 预算与停止

修复、agent 重派与环境重试分别计数，但受同一任务总预算约束；换 agent、换阶段或换 SHA 不重置。

| 情况 | 额度 | 达到后 |
| --- | --- | --- |
| B/C 证明真实代码问题 | 初始 C0 后最多两个自动修复轮 C1、C2 | 仍阻塞则停止自动修复，标记交付受阻并报告恢复点 |
| 验证 agent 缺 SHA、方法或输出格式错误 | 每个角色最多重派一次 | 记录缺口，不能当通过 |
| 工具、网络或环境暂时失败 | 同一失败最多重试一次 | 记录环境阻塞，停止盲重试 |
| 判据不清、不可判定或与需求冲突 | 不重试代码 | 回 clarify，确认前不按新解释改代码 |

所有派发补 `TIMEBOX`，到期返回部分结果与缺口，不无限等待。父级不能为过门自行扩大预算、降低严重度或添加白名单；继续执行需要用户明确授权新预算，带上已有次数、失败原因与新计划。

### 落盘边界

默认 receipt 通过会话内结构化内容、stdout 或标准输入传递；父级可以组装门禁输入，但不允许修改原始结果来伪造 `PASS`。用户要求跨会话留证时，可把最终 receipt 写入 `.mozi/artifacts/<主题>/receipt.json`（原始日志与证据索引不落盘：`.mozi/artifacts/` 只收 `brief.md` 与 `receipt.json`（交接包另在 `.mozi/handoff/`），见[判据并入任务简报](./2026-10-26-criteria-live-in-the-brief.md)）；该目录入库，落盘后按切片提交，未提交的证据同样算脏，`worktree.py check` 拒绝基线、`remove --verified` 也拒绝清理（归属见[把 `.mozi/` 过程产物纳入版本库](./2026-10-26-process-artifacts-committed.md)）。单片派发 brief、执行清单与 worker report 仍默认不落盘。

### 辅助命令契约

`skills/mozi/mozi-mode/scripts/gate.py` 是 D 的唯一实现，只判字段齐全、候选与判据一致性、新鲜度、finding 处置、缺口与预算；它不派生 agent、不改源码、不合并、不清理现场，也不执行 receipt 里的任何命令字符串。receipt 只被当作数据读，Git 调用一律用参数数组与固定 verb。

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `check` | 是 | 唯一 verb |
| `--repo` | 是 | 候选所在的 Git 仓库（主工作树或检出） |
| `--receipt` | 否 | receipt 路径；`-` 表示标准输入（默认） |

stdout 恒为单个 JSON 对象。公共字段 `ok`、`verb`；成功时 `verdict`（`PASS` 或 `已按豁免交付`）、`grade`、`base`、`candidate`、`independence`（固定 `声明级`）与 `checks`；失败时 `reason`（闭集里的一个代码）与 `message`。退出码：`0` 通过；`1` 证据不成立或格式错误；`2` 用法错误（`bad-argument`）。

receipt 顶层字段：`schema`（当前为 `1`）、`task`、`parent_session`、`grade`、`grade_reason`、`downgrade_by`、`exemption`、`judgement{path,hash}`、`base{sha}`、`candidate{sha,scope}`、`criteria[{id,text}]`、`records{A[,B][,C]}`、`sources[]`、`dispatch{B,C}`、`findings[]`、`budget{fix_rounds,redispatch{B,C},env_retries}`。A/B 记录含 `stage`（`final` / `acceptance`）、`actor`、`base`、`candidate`、`judgement`、`method`、`environment`、`results[]`、`gaps[]`；C 记录把 `results` 换成 `coverage[]` 与 `residual_risk`。结果项含 `id`、`result`（`PASS`/`FAIL`/`BLOCKED`）、`method`（`command`/`operation`）、`command` 与整数 `exit_code` 及可选 `expect`（`success` 默认 / `failure`，否定式检查用后者），或用 `observation`；再加 `evidence`（至少 12 个字符，不能是结果字面量或填充词，不能与命令相同）。裸常量的单条命令（`true`、`false`、`:`、`env true`、`/usr/bin/env true`、`sh -c true`、`python3 -c pass`、`test ""`）会被拒绝；带算符的复合命令、`test -f <路径>`、真的做事的内联脚本、`sudo -n pytest` 这类带开关的命令**都不判**——推断它们的退出状态需要执行上下文，门禁没有，所以宁可不判也不误杀。名单是列举：换个写法（`sh -c 'exit 0'`、`node -e 'process.exit(0)'`）或加一层掩蔽（`pytest || true`）就能通过，这一点如实写在 GATES.md 里。这是信息量门槛，不是真实性证明：门禁不执行命令，拦得住明显没内容的写法，拦不住编造。`sources[]` 保存各切片的 A，`stage` 固定 `slice`，候选可以不同，判据版本必须与顶层一致。

finding 含 `id`、`location`、`cause`、`impact`、`severity`（`P0`–`P3`）、`suggestion`、`disposition`（`改`/`讨论`/`仅记录`/`舍弃`）、`resolved`；`舍弃` 另需 `false_positive: true`、`reason` 与 `evidence`，`讨论`/`仅记录` 另需 `reason`。`P0/P1` 另需 `reproduction`：与结果项同形，但不写 `result`，改用 `reproduced` 布尔值——`舍弃` 要求 `false`（缺陷没能重现），`改` 要求 `true`（复现后已修好）。独立字段的存在是因为借用 `result` 会让「正常通过的测试、确认缺陷未出现」被判成自相矛盾。复现记录只校验形态：`reproduced` 不参与 `exit_code`/`expect` 的一致性判断，出现 `result` 也不报错（它在那里没有意义）——要门禁核对退出码，就写结果项，不要把结论藏在复现记录里。

门禁的判定边界：`grade` 必须是字符串（对象或数组以 `bad-grade` 拒绝，不抛 traceback）；`grade=full` 必须有 A/B/C，`acceptance` 有 A+B，`review` 有 A+C，`minimal` 有 A；`candidate.sha` 必须等于当前 `HEAD`；`base` 必须是候选祖先；`scope` 必须覆盖 `base..candidate` 的全部改动且范围内无未提交改动；所有记录的候选、基线与判据版本必须与顶层一致；B/C 与作者彼此不同、均非父级会话；`dispatch` 三字段必填、互不相同、均非父级会话；`P0/P1` 只允许「改 + 已解决 + 可核对证据」或「舍弃 + 核实误报 + 复现记录」，「讨论」「仅记录」与阻塞严重度互斥；预算超限直接拒绝。校验一开始就取快照、结束前再取一次，且两次都要求 `HEAD` 仍等于候选：检查期间出现新提交或范围脏改动，以 `changed-during-check` 拒绝。实测的突变结论是：删掉末尾 `before != after` 比较时测试仍全绿，删掉 `snapshot_state` 里的 HEAD 复核时有 1 条用例变红，删掉候选段的早期 `stale-candidate` 检查时有 3 条变红，两处同删 2 条变红。也就是说这三道检查并非对称冗余，回归用例只保护行为不被放过，不保护某一行守卫是否还在。`git diff --name-only --no-renames` 取变更路径，避免 rename 检测只报新路径而藏起范围外的删除。

拒绝原因闭集：`bad-argument`、`not-a-git-repository`、`no-head`、`bad-receipt`、`schema-unsupported`、`missing-field`、`bad-grade`、`bad-exemption`、`missing-exemption`、`bad-criteria`、`criteria-hash-mismatch`、`dirty-criteria`、`bad-base`、`bad-candidate`、`bad-source`、`stale-candidate`、`bad-scope`、`dirty-scope`、`scope-mismatch`、`bad-record`、`missing-evidence`、`bad-result`、`criterion-missing`、`criterion-failed`、`criterion-blocked`、`role-conflict`、`dispatch-conflict`、`finding-undisposed`、`finding-blocking`、`budget-exceeded`、`changed-during-check`。`bad-criteria` 覆盖「载体没有条目 / id 重复 / 与 receipt 不对应 / 文本不一致」。

门禁能检查声明与记录的一致性，不能证明记录未伪造或 agent 思考独立。宿主 trace 可作为附加证据；没有时明确「独立性为声明」，不伪装成可信执行证明。没有宿主强制集成时，它是可执行的本地交付检查，不宣称能阻止绕过脚本的操作。

## 曾考虑的替代方案

**用不同模型家族做验证。** 用户明确否决，不做。独立性来自角色、上下文与执行边界，不是模型身份；把它写成条件反而给「换个同名模型就算独立」的捷径。

**保持父级自审。** 省一次派发，但作者与审查者共上下文，最省路径就是把自述当证据——这正是要修的缺口。

**引入 pstack 的完整 units / ledger / frontier 持久化编排。** 不采用。它绑定固定 harness 与远端流程；本仓库要的是随技能发布、离线可复核的最小合同，只借鉴 TIMEBOX、SHA 绑定、有限重试与「空评审合法」四个机制。

**把门禁塞进 `mozi.py status/doctor` 或 `check.py`。** 不采用。前者判发布状态，后者判知识形态；任务级门禁混入会让两者都失去单一职责。

**让 `copy` 自动把 `.mozi/` 写进目标项目 `.gitignore`。** 不采用：那是目标项目拥有的文件，写入规则需要单独决策。当时按「先要求父级在 receipt 落盘前确认忽略状态」实施，后续改为 `.mozi/` 入库、不忽略，见[把 `.mozi/` 过程产物纳入版本库](./2026-10-26-process-artifacts-committed.md)。

**第一版做 patch-id / 构建等价性的跨 SHA 复用。** 延后。等价性无法机械证明时，把它当成豁免是给「差不多还是同一份代码」开口子；出现真实需求后另行决策。

## 后果

- **收益**：验收与审查变成两次真实派发而不是一句自述；候选、判据版本、finding 处置与预算进入机器检查，旧 SHA、被放宽的判据与未解决 P0/P1 会失败；并行切片的 A 与最终组合复验有固定对应关系。
- **代价**：每个交付多两次派发与可能的两个修复轮，时间变长；`grade != full` 的交付还要显式豁免，不能再靠「看起来没问题」默认通过。
- **边界**：独立性只有声明级证据，字段可以伪造；门禁自身失效会静默放行，因此要求非作者 C 自造坏 receipt 试门禁并把漏放用例补回测试。本地检查不能阻止绕过脚本的操作。
- **观察窗口**：上线后以约 8–10 次真实交付为初步观察窗口，记录额外耗时、真实漏检/误报、返工轮次、重复验证成本、宿主派发失败与预算中止；数据不足前不调整风险分级，更不能因为「看起来慢」自动削弱 B/C。
- **延后**：跨 SHA 的 patch-id / 构建等价复用、完整持久化台账、跨会话常驻调度、宿主可信 trace 强制验证。

## 验证

- `tests/test_gate.py` 覆盖正向（完整门禁、stdin、sources、四种分级、误报核实、P2 仅记录）与反向（缺字段、非法分级、豁免缺失或授权人不一致、旧候选、脏交付范围、范围外改动、判据哈希变化、工作区判据放宽、记录判据版本不一致、载体与 receipt 不对应、绝对 scope、无证据 PASS、证据等于结果字面量、非零退出码、缺判据结果、FAIL、完整门禁下的 BLOCKED、角色合并与尾随空格、派发三字段重复或等于父级会话、相对 worktree、非法时间、未解决 P0/P1、P0 误报缺复现、无处置、无理由记录、预算超限、非法 JSON、非仓库、载体不可读仍出 JSON），并钉住只读、不执行 receipt 命令字符串，以及试跑装置本身被执行。
- 正向与反向用例先于实现变红（2026-10-24 会话内演示：`gate.py` 不存在时 54 个用例全部因找不到脚本失败），实现后全部通过。
- `GATES.md` 的合同文本由 `tests/test_release_surface.py` 钉住关键字段与输出措辞；行数预算与其他技能根规程一致。

## 延后事项

- 跨 SHA 的 patch-id / 构建等价复用、完整持久化台账、跨会话常驻调度与宿主可信 trace 强制验证延后，出现真实需求后另行决策。
- 8–10 次真实交付的观察数据尚未开始：本记录只交付机制、命令契约与行为测试，不以计划中的预期收益代替实测。
