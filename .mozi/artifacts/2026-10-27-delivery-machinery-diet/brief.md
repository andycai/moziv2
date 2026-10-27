# 任务简报：交付机器与并行规程的减肥

- 状态：审计完成，等确认（第 6 步硬门；确认前不改代码）
- 基线：`b944954`（2026-10-27）＋工作区 5 个未提交文件，审计时间 2026-10-27
- 参照：无外部项目。主参照是**本仓库自己的历史**（10-24 之前的轻量版、10-27 的 `gate-structure-only` 简化先例）；量级参照 pstack（56 技能 / 23 playbook，见 `docs/mozi/agent-notes/implemented/architecture/2026-10-20-v2-scope.md`）
- 判据：清单每项都有位置、问题、证据、方案、收益/风险、验证、规模，并分三组（见 [SKILL 第 1 步](../../../skills/mozi/mozi-improve/SKILL.md)）；本项目目标「轻量简洁、发布到目标项目后快」两条都进判据。

## 覆盖

- 审了：`skills/mozi/mozi-mode/`（SKILL、GATES、PARALLEL、RELAY、11 个 playbook、`scripts/gate.py`、`scripts/worktree.py`）、`docs/mozi/AGENTS.md` + `local/`、`mozi.py copy/status/doctor` 的实测耗时、`tests/` 规模与耗时、`manifest.json`、`.mozi/artifacts/*/brief.md`。
- 未审：`skills/craft`、`skills/office`、`skills/unity`（vendored，与本次疑问无关）；`mozi.py` 的内部实现只测了时间、没审逻辑；`docs/mozi/scripts/check.py` 内部只跑了结果；`agent-notes/archived` 未读。
- 质量组：G（可维护/可测试）与 E（性能/资源）深审；A（契约一致）审出 1 处；B/C/D/F/H 未审（本项目是文档＋CLI，运行时组多半不适用，但不适用需逐项写理由，本轮未做）；I 对标：无外部参照，标 `不适用`。

## 结构地图（入口 → 调用链 → 状态 → 测试）

```text
用户任务
 └ SKILL.md（路由 + 上下文预算 + 子 agent + 收尾 + 自主度）     102 行
    └ playbooks/<task>.md（每份 13–31 行，含"必须派两个非作者 agent"）
       ├ GATES.md（四段 A/B/C/D + 分级表 4 档）              45 行
       │   └ scripts/gate.py（receipt 形态与一致性）         967 行
       └ PARALLEL.md（切分 / 两道准入 16 项 / 七项 brief / 状态机 / worktree 生命周期 7 步） 131 行
           └ scripts/worktree.py（check/create/audit/status/remove） 482 行
```

- 浅模块：`PARALLEL.md` 一个文件同时承担「并行决策、worker 交接格式、worktree 运维、验收状态机」四件事；串行交付为了读第 7 步（清理）必须读完整份。
- 漏接缝：`worktree.py` 只回答「能不能并行 / 目录在哪 / 干净吗」，但清理纪律的**权威文字**在 PARALLEL 与 SKILL 两处各写一遍，命令自述里没有。
- 改动放大点：`PLAYBOOK→GATES→gate.py→schema` 加 `PLAYBOOK→PARALLEL→worktree.py`，同一条规则常有 3–4 个副本；`tests/test_release_surface.py` 逐条钉住这些副本的短语，只允许变长。

## 质量矩阵（本轮实际取证的部分）

| 组 | 状态 | 证据 |
| --- | --- | --- |
| A 正确性 | 缺陷 | playbook/SKILL 无条件要求 B+C，GATES 却提供 4 档分级（#1） |
| E 性能与资源 | 缺陷 | 强制自检 126.7s / 361 例；`test_worktree` 66.2s、`test_gate` 40.4s（#4） |
| G 可维护与可测试 | 缺陷 | 重复副本（#5）、PARALLEL 四合一（#3）、判据膨胀 29 条（#6） |
| I 对标 | 不适用 | 无外部参照；用本仓库历史作内部基线 |
| B/C/D/F/H | 未知 | 本轮未审（文档＋CLI 项目，多数项需逐项判不适用） |

## 改进候选

### 建议执行

**#1 分级表没人走：每次交付都被要求两个非作者 agent** `lens: both` `类型: 缺陷` `严重度: P1`
- 位置：`playbooks/feature.md:14`、`bug-fix.md:15`、`refactor.md:12`、`hillclimb.md:15`、`SKILL.md:87`、`GATES.md:20-29`
- 问题：GATES 定义了 `full/acceptance/review/minimal` 四档，`gate.py:31-38` 也实现了；但四个交付 playbook 与 SKILL「自主度」一律写「派两个非作者 agent 分别做 B 与 C」，且 `GATES.md:29` 规定 `grade != full` 必须写 `downgrade_by`（人授权）。结果：默认永远 full，分级表在实践里不可达——文档互相冲突（A1 契约一致）。
- 证据：`实测` 原文见上述 6 处；`docs/mozi/agent-notes/implemented/process/2026-10-24-independent-acceptance-gates.md:39`「父级不能套用分级表静默省掉 B 或 C」、`:95`「代价：每个交付多两次派发与可能的两个修复轮，时间变长」。`推断`：这是「执行任务变重、时间变长」的主因。
- 方案（两个形态，推荐 A）：
  - **A 按 diff 形状定档**（默认给低档，升级不需要授权）：只改 `docs/` 或纯文案 → `minimal`（A+D）；单模块＋已有测试 → `acceptance`（A+B）；跨模块/协议/持久化/并发/安全，或用户点名 → `full`。`downgrade_by` 只在**低于**表格默认值时必填（把当前语义反过来）。playbook 里那半句改成「按 GATES 分级表定档，档位写进 receipt」。
  - **B 合并 B/C 为一次派发**：一个验证者交两段输出（判据 PASS/FAIL + 覆盖与残余风险），`full` 才拆成两次。收益更大但动了 10-24 决策的核心（「同一逻辑门不能由同一个 agent 的一次判断完成」），需要用户明确点头。
- 收益：普通改动从 2 次派发降到 1 次；每片少一整轮 agent 往返与一次上下文交接。
- 风险/回退：独立性弱化（独立审查只在 `full` 出现）。回退＝把 `GATES.md:20-29` 与 4 个 playbook 改回无条件 B+C，receipt 形态不变。
- 验证：`tests/test_release_surface.py` 新增一条反向用例——playbook 出现「两个非作者」而不指向分级表即失败；用 3 份 receipt 样例分别跑 `minimal/acceptance/full` 全 PASS（`gate.py check`）；`python3 -m unittest discover -s tests` 全绿。
- 规模：GATES 分级节 1 段 + 4 个 playbook 各 1 行 + SKILL 1 行 + 1 条测试。半个片。

**#2 B/C 的 worktree 字段是自述，不是隔离需求** `lens: both` `类型: 缺陷` `严重度: P1`
- 位置：`scripts/gate.py:578-604`、`GATES.md:4-6`、`PARALLEL.md:96-120`、`SKILL.md:65`、`bug-fix.md:15`、`refactor.md:13`
- 问题：每次交付要建两个 worktree（B 一个、C 一个），交付后再跑 `worktree.py audit` + `remove --verified` + `prune`。但 gate 只校验 `dispatch.{B,C}.worktree` 是绝对路径且两者不同（`gate.py:584-604`），**从不检查目录存在、也不检查任何执行真的在里面发生**；B/C 又是只读（`playbooks/review.md` 第 6 条「不顺手改」）。等于用两个目录 + 一轮清理换一个字符串自查项。
- 证据：`实测` 读码 `gate.py:578-604`（只有 `is_absolute()`、互不相同、非父级）；`tests/gate_drill.py:192-195` 证明「共用 worktree」被拒；`tests/test_gate.py` 的 dispatch 反向用例同理。先例：`docs/mozi/agent-notes/implemented/simplification/2026-10-27-gate-structure-only.md` 已删掉同类「证明不了自己声称的东西」的字段（命令空转启发式 212 行），理由是「只拦住诚实的作者」。
- 方案：`dispatch` 只留 `run_id` + `dispatched_at`（可选 `cwd` 作信息不判）；删 `worktree` 字段与「B/C worktree 必须不同」判定；worktree 只在**并行实现切片**时要求（那里真有并发写）。同步：`SKILL.md:65` 与 `bug-fix.md:15`/`refactor.md:13` 的清理义务改成「本次建过 worktree 才适用」，并且只保留一句命令、细节归 `worktree.py --help`。
- 收益：每次串行交付省 2 个 worktree 的建立与清理；串行 bug-fix 的必读从 ≈9.8k tokens（SKILL 3.4k + GATES 1.0k + PARALLEL 3.7k + schema 1.1k + playbook 0.6k）降到 ≈6.1k。
- 风险/回退：失去「B/C 各自有现场」的弱保证（原本也无法核实）。回退＝恢复字段与三条拒绝用例。
- 验证：`gate.py schema` 输出不含 `worktree`；`test_gate` 删 3 条 dispatch-worktree 用例、其余 97 条不改全绿；`python3 tests/gate_drill.py` 的 `minimal` 与派发冲突两步仍过；一行 receipt（`acceptance`）`check` PASS。
- 规模：`gate.py` ≈15 行 + 3 条测试 + 3 处文档。半片。

**#3 PARALLEL.md 四合一，串行交付也被要求读** `lens: architecture` `类型: 架构瓶颈` `严重度: P1`
- 位置：`skills/mozi/mozi-mode/PARALLEL.md`（131 行 / 5.7KB / ≈3.7k tokens）
- 问题：一份文档塞了四件事——①切分规则 6 条 ②两道准入 16 项 ③七项 brief + report 模板 ④worktree 生命周期 7 步 + 5 个 verb；外加「需求与执行信息分层」「环境降级」「状态与验收」。串行任务（`bug-fix.md:15`）只为一句话的清理义务就要读完整份。
- 证据：`实测` `wc -l`=131；`grep` 显示 4 个 playbook + `mozi-improve/SKILL.md` + `INTERFACE-DESIGN.md` 引用它；`tests/test_release_surface.py:55-64` 的 `PARALLEL_OK` 只钉「存在哪些短语」，行数预算只有 `ROOT_DOC_MAX_LINES=200`（还剩 69 行余量），没有任何向下压力——与 10-27 简化先例里 GATES.md 的病因完全同型（那次 GATES 到了 117 行才被治）。
- 方案：按「决策 / 交接格式 / 运维」拆接缝——①PARALLEL.md ≤60 行，只留「何时并行（3 问）＋切分 3 条＋集成与验收一句话」；②16 项准入压成 3 问（能否交接？两片是否写不相交？有槽位吗？），其余 13 项降级为 worker brief 的 `SCOPE`/`FORBIDDEN` 里的具体禁令（它们本来就是给 worker 看的，不是给父级逐条打勾的）；③worktree 7 步迁到 `worktree.py --help` 的自述（命令是唯一权威，正文只留一行指针）；④七项 brief 保留字段名，删说明性长句。
- 收益：目标项目每次交付少读 ≈2k tokens；规则数 16+6+7 → 3+3+7 字段（字段是交接格式，不是决策项）。
- 风险/回退：准入压得太狠会误派（两片改同一外部源码）。回退＝保留原文件。
- 验证：新增 `PARALLEL_LINE_BUDGET = 60` 与 `PARALLEL_OK` 同步收缩；`python3 tests/parallel_drill.py` 全步通过（脚本覆盖建树/集成/冲突/拒删，是这半边的真执行者）；`unittest` 全绿。
- 规模：1 份文档重写 + 1 份测试改写。1 片。

**#4 强制自检 2 分 07 秒，82% 花在交付机器的测试上** `lens: quality` `类型: 缺陷` `严重度: P2`
- 位置：`tests/test_worktree.py`（550 行 / 45 例）、`tests/test_gate.py`（1350 行 / 100 例）
- 证据：`实测` `python3 -m unittest discover -s tests` = 126.7s / 361 例；分模块 `test_worktree` 66.2s、`test_gate` 40.4s、`test_mozi` 17.9s、其余 4.8s。成因：`test_worktree.py:61-73` 每个用例 `git init` + 4 次 `git` 子进程；`gate.py` 单次启动 ≈0.28s（`schema` ×5 = 1.39s），每个用例 spawn 一次。`docs/mozi/AGENTS.md` 要求每个会话跑这套自检，`2026-10-27-gate-structure-only.md` 也把它当交付证据。
- 方案：①`test_worktree` 用模块级模板仓库（`git clone --local` 或 `cp -a`）代替每例 `git init`；②`gate.py`/`worktree.py` 暴露 `main(argv) -> dict`，测试在进程内调用（CLI 契约仍留 2–3 条 subprocess 用例守 stdout/退出码）；③慢用例分 `unittest` 标签，`discover` 默认跑全量但增量入口给 `-k`。目标 <30s。
- 收益：每片交付的自检从 2 分钟降到 30 秒内——这是「用起来慢」里唯一能直接量到时间的部分。
- 风险/回退：共享 fixture 泄漏状态会造成假绿。用每例断言 repo 指纹（HEAD + status 空）把它钉住；回退＝恢复 setUp。
- 验证：`time python3 -m unittest discover -s tests` < 30s 且 361 例全绿；故意改坏 `worktree.py remove` 的一条判定，对应用例仍红（证明提速没削弱覆盖）。
- 规模：2 个测试文件重构 + 2 个脚本各露出一个函数入口。1–2 片。

**#5 同一规则三到四份副本** `lens: architecture` `类型: 架构瓶颈` `严重度: P2`
- 位置：`SKILL.md:65`（worktree 清理）↔ `PARALLEL.md` 第 7 步；`SKILL.md:87`（B/C 派发）↔ `GATES.md:20-29`；`SKILL.md:49-53`（委托/不委托）↔ `PARALLEL.md` 两道准入 + 七项 brief
- 证据：`实测` 两处清理文本几乎逐字相同（`audit`→`remove --verified --delete-branch`→`prune`）；`grep -c GATES.md SKILL.md` = 5。10-27 简化先例把「三到四份副本互相钉死」列为 GATES 臃肿的成因之一，但那一条只治了 GATES，SKILL↔PARALLEL 没治。
- 方案：SKILL.md 只留路由与「读哪一份」，复述段落删成一行指针；每条规则单点存放（`GATES` 管证据，`PARALLEL` 管并行，`worktree.py --help` 管运维）。
- 收益：SKILL.md 102 → ≈85 行；改一条规则从改 2–4 处变 1 处。
- 风险/回退：指针断了就没人读（`check.py` 只管 `docs/mozi/` 的链接，技能树的链接靠 `test_release_surface`）。现有全树链接检查兜住。
- 验证：新增反向用例「SKILL.md 不出现 `--verified`/`prune`」（复述即失败）；`SKILL_MAX_LINES` 收紧到 120；`unittest` 全绿。
- 规模：1 份文档 + 1 条测试。半片。

**#6 判据膨胀：删一个文件要 11 条判据，一次交付 29 条** `lens: quality` `类型: 缺陷` `严重度: P2`
- 位置：`.mozi/artifacts/2026-10-26-cross-executor-relay/brief.md`（29 条）、`2026-10-27-fold-relay-into-handoff/brief.md`（11 条）、`GATES.md:33`、`gate.py:389`（criteria 逐字比对）
- 问题：gate 要求 `criteria` 与载体逐字一致、每条给 `PASS/FAIL/BLOCKED`，于是「每处细节一条」成了唯一写法；B 要把 29 条逐条实跑，receipt 随之膨胀。判据本该是**验收面**（3–7 条），细节是检查点。
- 证据：`实测` `grep -c '^- c'`；`playbooks/clarify.md:6` 自己写「完成判据（3-5 条可判定条件）」，与实际产物差 6 倍——文档与产物不一致（A1）。
- 方案：①`clarify.md` 与 `GATES.md` 写明上限 7 条，超出必须合并成一条可判定命令（如「整套自检全绿」）；②`gate.py` 加 `criteria-too-many`（阈值常量 7，与 `authoring-a-skill.md` 同法单点声明）；③细节留在「这次不做 / 切片」两节，不进判据。
- 收益：B 的执行量、receipt 体积、简报写作时间同时下降；判据回到「能判定通过/失败」而不是「穷举改动」。
- 风险/回退：粗判据可能掩盖个别缺口 → 由 C 的 `residual_risk` 与切片清单兜底；回退＝删阈值常量。
- 验证：`gate.py schema` 的响应里出现上限值；用现有 29 条 brief 造一份 receipt 被 `criteria-too-many` 拒绝；新 brief 样例（7 条）PASS。
- 规模：`gate.py` ≈8 行 + 2 条测试 + 2 处文档。半片。

**#7 `.mozi/` 未提交就挡住基线，等于每个任务先多一次提交** `lens: quality` `类型: 缺陷` `严重度: P2`
- 位置：`PARALLEL.md:97-100`（「`.mozi/` 入库，未提交同样算脏」）、`worktree.py check`
- 证据：`实测` 在本仓库跑 `worktree.py check --repo .` → `{"ok": false, "reason": "dirty-worktree"}`，只因上一任务的 `.mozi/artifacts/…` 未提交；`git status` 同时有 5 个改动文件。派发门与证据门用的是同一个「脏」判据，但两者的真实需求不同：派发只要**代码**在可靠基线上；D 只要是**brief 在候选提交里**。
- 方案：`worktree.py check` 把 `.mozi/` 的未提交排除出「代码脏」（仍拒绝代码脏），`gate.py` 的 `judge` 继续要求 brief 在候选树里——派发门看代码，证据门看载体，各管一头，不靠「先提交一次」绕过。
- 收益：任务起步少一次提交、少一次「先提交简报」的往返；仓库不再处在自家规则判定的「不能开工」状态。
- 风险/回退：`.mozi/` 里可能混入别的改动被 worktree 带走——git worktree 从 HEAD 起，未提交的 `.mozi/` 不会被带走，无风险。回退＝恢复原判据。
- 验证：`test_worktree` 新增「只有 `.mozi/` 未提交 → check 通过」与「代码脏 → 仍拒绝」两条；`worktree.py check --repo .` 在本仓库返回 0。
- 规模：`worktree.py` ≈5 行 + 2 条测试 + 1 处文档。半片。

### 可选

**#8 `mozi-improve` 自身 416 行参考文档** `lens: architecture` `类型: 架构瓶颈` `严重度: P3`
- 位置：`skills/mozi/mozi-improve/{SKILL 98, CHECKLIST 85, BENCHMARK 77, QUALITY 58, INTERFACE-DESIGN 37, DEEPENING 31, LANGUAGE 30}.md`
- 问题：本次审计读了其中 ≈350 行才开工；`BENCHMARK.md`（77 行）在没有外部参照时完全用不上，`INTERFACE-DESIGN.md` 只在多形态接口时用得上，却和必读项同层。
- 证据：`实测` `wc -l`；本次会话实际读取清单。
- 方案：把 `BENCHMARK.md`、`INTERFACE-DESIGN.md` 标成「有条件必读」并在 SKILL 里给出触发条件（有外部参照 / 接口有多种形态），不合并（合并会让必读项更长）。
- 收益：无对标的常规审计少读 114 行。
- 风险/回退：触发条件被忽略 → 由报告骨架里的「参照」一节兜底。回退＝恢复无条件引用。
- 验证：无需测试（文档层，`执行者: doc`）；以「下次审计实际读取行数」观察。
- 规模：1 份文档 2 行。极小。

**#9 目标项目 init 必读的 always-on 面** `lens: quality` `类型: 能力缺失` `严重度: P3（证据不足）`
- 位置：`docs/mozi/AGENTS.md`（51 行：4 份 local 必读 + 任务纪律 + 收尾自查 + Agent Notes + 自检）
- 问题：目标项目每次会话要先读 `local/` 4 份＋入口文档，再读 SKILL.md 102 行。发布面的 always-on 成本没有任何人量过。
- 证据：`实测` 行数；`未知` 目标项目的真实会话读取量（需要目标项目的会话 trace 或 token 统计）。
- 方案：先取一次真实证据（目标项目一个月的会话里，`docs/mozi/**` 的读取次数与 token 占比），再决定是否把 `local/` 拆成「入口必读 / 按需」。
- 验证：拿到 trace 再定阈值；当前不立项。
- 规模：待证据。

### 不建议

**N1 回到 markdown 交付报告、去掉 `gate.py`。** `2026-10-27-gate-structure-only.md` 已评估并否决（候选绑定、判据版本、角色分离全退回自述）；本轮证据支持它留，问题在字段不自证（#2）与无条件 full（#1），不在脚本存在本身。
**N2 父级自兼 B/C。** 直接抵消 10-24 决策唯一可核的收益（「父级可以当作者，但不能用自己的检查冒充 B/C」）。#1 的 A 形态已经给了合法的轻档，不需要这一步。
**N3 再给 PARALLEL.md 加「何时可以跳过并行」的细则。** 与病因同向：它的臃肿来自准入项与运维细节堆积，再补一节只会更长。#3 是唯一方向。

## 建议顺序

`#2`（拆掉不可核的字段，最快见效）→ `#1`（分级真正可走）→ `#3`（PARALLEL 减肥）→ `#5` → `#7` → `#4` → `#6`。`#2+#1` 合起来把普通交付压到「1 次派发、0 个额外 worktree、1 份回执」；`#3+#5` 把必读面从 ≈9.8k 降到 ≈5k tokens。

## 待确认

回复以下之一：`全部执行`、`执行 #1 #3`、`只做低风险`（= #5 #7 #8：回退成本低、不动公开契约）、`接受未知 #ID（理由/批准人/期限/回滚条件）`、`接受未审 #ID（同上）`、`豁免 P0/P1 #ID（同上）`、`不执行`。确认前不改代码、不提交、不部署。批准结果（编号、处置、批准人、时间）写回本文件。
