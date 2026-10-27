# 交付证据门禁

按需加载：交付行为或结构变更（feature、bug-fix、refactor、hillclimb、技能与文档交付）时读这一份。判据、receipt 字段与失败信号都在这里，playbook 只引用、不复述。

## 四段合同

固定顺序：作者自测 `A` → 冻结候选 → 独立验收 `B` → 独立审查 `C` → 机械证据门禁 `D`。

| 段 | 谁做 | 交付物 |
| --- | --- | --- |
| A 自测 | 作者（实现 worker 或父级） | 先红后绿的同一命令复验、逐条判据结果、基线与交回 SHA、变更范围 |
| B 验收 | 父级派发的非作者 agent，新鲜上下文 | 每条判据 `PASS / FAIL / BLOCKED` + 命令或操作与输出，另加一项自选边界/反向检查 |
| C 审查 | 另一个非作者 agent，不看 B 的结论 | 完整读变更与调用链，finding 带位置、根因、影响、严重度、建议与处置 |
| D 门禁 | 只读脚本 `./scripts/gate.py` | `PASS` 或失败原因；`grade != full` 时输出「已按豁免交付」 |

- `A` 保留 TDD：失败证据先于修复，确认因预期原因失败，再用同一检查复验。refactor 换成同一组前后等价性证据；hillclimb 换成相同条件的基准与数字，不强套红测试。
- `B` 拿到原始需求、确认过的判据、排除项、基线与候选 SHA、源码与验证入口、环境与资源安排。作者命令是入口，不是测试清单；只重跑作者命令不算独立验收。客户端/服务端继续以 unity-mode、skynet-mode 的领域验证为准，编译过不等于行为验收通过。
- `C` 不先收作者的「正确性」结论，也不收 B 的 `PASS`。允许空评审，但必须写覆盖范围、缺口与残余风险。`P0/P1` 必须修复，或用可核对证据证明误报；`P2/P3` 不强制修改，但每处 finding 都要有处置：`改`、`讨论`、`仅记录`、`舍弃`。
- 独立性来自角色、上下文与执行边界，**不按模型家族区分**作者、验收者与审查者；同模型可用，不新增模型相关配置或通过条件。
- 拓扑一层：实现 worker、B、C 都是父级的直接子 agent。父级可以自己当作者，但不能用自检冒充 B/C，也不能为过门自行降低门槛。

## 分级与豁免

验证深度按风险缩放，但 receipt 必须显式记录，不靠父级自判：

| `grade` | 需要的记录 | 何时用 |
| --- | --- | --- |
| `full` | A+B+C+D | 高风险、安全、协议、数据、持久化、并发，以及用户明确要求完整闭环 |
| `acceptance` | A+B+D | 普通行为修改，缺口只需独立验收 |
| `review` | A+C+D | 结构复杂、行为面窄，只需独立审查 |
| `minimal` | A+D | 低风险、无行为变化 |

`grade != full` 必须同时写 `downgrade_by`（授权人）与 `exemption{authorized_by, reason, gaps}`，授权人要与 `downgrade_by` 一致；D 只输出「已按豁免交付」，不打印完整 `PASS`。`skip: <理由>` 不等于门禁通过。没有槽位、不能派生或不能实跑时记能力缺口，不退回父级自测冒充独立通过。

## receipt 形态

`./scripts/gate.py check --repo <仓库> --receipt <路径或 ->` 读一个 JSON 对象。顶层字段：

```text
schema(1) task parent_session grade grade_reason downgrade_by exemption
judgement{path,hash} base{sha} candidate{sha,scope} criteria[{id,text}]
records{A,B,C} sources[] dispatch{B,C} findings[] budget
```

- `judgement.path` 是仓库内相对路径，`judgement.hash` 是**候选提交里**这份内容的 SHA256；工作区有未提交的判据改动时以 `dirty-criteria` 拒绝。取哈希用内容哈希，不是 `git hash-object`（它给的是对象 id，SHA-1 仓库还只有 40 位）：

```bash
git cat-file blob <候选SHA>:<判决载体路径> | shasum -a 256   # macOS
```
- 判据载体是需求文档本身：任务简报 `.mozi/artifacts/<主题>/brief.md`（判据是其中的判据小节）或该交付的 Agent Note。**一个任务只有一份 brief**，判据不另存文件——另存一份就是两份事实源，改需求必然漂移。也不新建「装判据」的目录：那样的目录不在清单里、不归任何检查管、每交付一次多一份。
- 判据小节用 `## 完成判据`（等价写法 `## 判据` / `## 验收判据` / `## 验收标准`）。**一个载体里只写一个**：门禁只读命中的第一个，补一个空的 `## 判据` 会让它读空。
- 载体按这个顺序选，不要为了凑数造文件：① 有 brief → `judgement.path` 指向 brief；② 没有 brief 但有该交付的 Agent Note（长期约束、真实取舍）→ 指向那份 Note；③ 两者都没有 → **D 不可执行**（`judgement.path` 是必填且必须在候选树里）。
- 第 ③ 类不是「豁免」，也不能被当作常态：按 [SKILL.md](./SKILL.md) 原则 7 记 `skip: 无持久载体，未过 D`，待办里写这一条原文，报告里不得写成「已完成」，只能写「已实现，未过 D，证据为会话内 A/B/C」，并写一句「本交付不属于分级表 `full` 行的任一情形」的理由。D 的省略与 `grade` 降级一样只有两种情况允许：不适用（上一条 `skip`）或用户明确授权；授权省略时把授权人与原话写进报告——没有 receipt 时这是唯一可核的落点。
- **凡分级表 `full` 行的任一情形，都不接受第 ③ 类**，一律先落一份 brief。这里不另立类别清单：分级表就是唯一权威，抄一份子集就会与它漂移（首版抄了五类，漏掉「高风险」与「用户明确要求完整闭环」两项）。
- D 跑不了时 `grade` 也不得降到 `minimal`：`minimal` 是 A+D，D 没了就只剩作者自测。至少要有一段独立记录（`acceptance` 的 B 或 `review` 的 C），否则先落一份 brief。
- 「receipt 默认走会话内」说的是**不落盘**，不是跳过 D：receipt 照样组装、照样喂给 `gate.py`，只是不写文件。落盘只在用户要求跨会话留证时。
- 门禁只把两类行当作判据：id 已在 receipt 里声明的，或 id 形如 `c1`/`C-1` 的编号；`- 日期：…` 这类元信息不算。支持 `-`/`*`/`1.` 三种列表与缩进续行；载体里有 `## 判据`、`## 验收判据`、`## 完成判据` 或 `## 验收标准` 小节时只读那一节。声明的判据在载体里找不到、或文本不一致，以 `bad-criteria` 拒绝；判据被改写、放宽或删项即新版本，旧证据不得授权新判据。
- `candidate.sha` 必须等于当前 `HEAD`；`scope` 是交付路径清单，必须覆盖 `base..candidate` 的全部改动，且范围内没有未提交改动。
- `records.A/B` 有 `stage`（`final` / `acceptance`）、`actor`、`base`、`candidate`、`judgement`、`method`、`environment`、`results[]`、`gaps[]`；`C` 用 `coverage[]` 与 `residual_risk` 代替 `results`。
- 结果项：`id`、`result`（`PASS`/`FAIL`/`BLOCKED`）、`method`（`command`/`operation`）、`command` + 整数 `exit_code` + 可选 `expect`（`success` 默认 / `failure`），或用 `observation`；再加 `evidence`。
- `expect` 说明这条命令正常时应以什么状态结束：否定式检查（找不存在的符号、确认缺陷不再出现）写 `expect: failure`，`PASS` 就要求退出码非零。这样不必为了凑退出码去写 `false`。
- 证据至少 12 个字符，且不能是 `PASS`/`FAIL`/`OK`/`通过`/`没复现` 这类填充词，不能与 `command` 相同；`operation` 的 `observation` 同样要过这道门槛。
- 只判「没有算符的单条命令」是不是裸常量：`true`、`false`、`:`、`env true`、`/usr/bin/env true`、`sh -c true`、`python3 -c pass`、`test ""`/`test -n ""`、`echo`/`printf` 常量输出。带 `&&`、`||`、`;`、`|`、`&` 的**复合命令一律不判**（尾随算符不算复合命令，所以 `true;` 仍按裸常量处理）；`test -f <路径>` 这类读文件系统的判断、`python3 -c 'raise SystemExit(pytest.main())'` 这类真的做事的内联脚本、`sudo -n pytest` 这类带开关的正常命令也都不判。
- 这份名单是**列举**，不是完整判定：`sh -c 'exit 0'`、`node -e 'process.exit(0)'` 换一种写法就放行，`pytest || true` 这类掩蔽写法同样能通过。这是已知、已声明的限制，不是被修好的保证。
- 这是信息量门槛，不是真实性证明。门禁不执行命令、看不到执行过程：它能拦住明显空转与没内容的写法，**不能证明**证据是真的，也不能保证记录未被伪造。包装命令、编造输出都能通过。要真正的证据需要宿主 trace 或人工复核；receipt 的这一层只能算声明。
- `sources[]` 保存各切片的 A（`stage: slice`），基线与候选必须真在这个仓库里可解析，可以各不相同，判据版本必须与顶层一致；最终候选另有一份覆盖组合的复验记录。单切片交付时 `sources` 可以为空——门禁不判这次交付是否并行，那需要 receipt 之外的证据。
- `dispatch.B/C` 三字段必填：`run_id`、绝对路径 `worktree`、ISO 8601 `dispatched_at`；三者互不相同且都不是父级会话。比较前统一去空白——尾随空格不能把同一 agent 变成两个角色。门禁只判 `worktree` 是绝对路径，不判目录是否还在（worktree 常已清理）；`dispatched_at` 只判互不相同，B/C 并行时 C 可以早于 B。
- finding：`id`、`location`、`cause`、`impact`、`severity`（`P0`–`P3`）、`suggestion`、`disposition`、`resolved`；`舍弃` 另需 `false_positive: true`、`reason`、`evidence`，`讨论`/`仅记录` 另需 `reason`。`P0/P1` 必须带 `reproduction`：与结果项同形（`method`、`command` 与整数 `exit_code`（可带 `expect`），或 `observation`，再加 `evidence`），但**不写 `result`**，改用独立的 `reproduced` 布尔值——`舍弃` 要求 `reproduced: false`（缺陷没能重现），`改` 要求 `reproduced: true`（复现后已修好）。这样「跑一条正常应该通过的测试、确认缺陷没出现」可以直接写，不必谎报 `expect`。复现记录只校验形态：`reproduced` 不参与 `exit_code`/`expect` 的一致性判断，出现 `result` 字段也不报错（它没有意义）。要让门禁核对退出码，请写结果项；复现记录的结论由 `reproduced` 声明。
- `C.coverage` 是仓库内相对路径清单（门禁只校验形态与是否逃出仓库，不要求存在）；`residual_risk` 必填。
- `budget`：`fix_rounds`、`redispatch{B,C}`、`env_retries`。

## 候选与失效

```text
worker 停止写入 -> 父级核对范围与提交 -> 串行集成 -> 最终组合复验
  -> 冻结候选 SHA -> B/C -> D -> 可交付
```

「只读」指不改交付源码；构建、测试会写缓存、日志与数据库，必须分配独立输出或串行资源。B/C 针对明确提交检出，验证开始前确认 SHA、工作区状态与必要配置，不能在持续变化的工作区验证。

代码、测试、依赖、配置、生成物、判据或候选基线改变：旧证据留作历史，不授权新候选，默认重跑 A/B/C/D。rebase、冲突处理、`amend` 一律按新候选全量复验；只有提交信息变化且文件树、基线语义、构建输入都未变时才可重新绑定并重跑 D，不能把任意 `amend` 当豁免。只改证据排版、未动候选与受检内容时只重跑 D。文档是交付目标时同样按判据验证，`.md` 后缀不自动免检。

## 预算与停止

| 情况 | 额度 | 达到后 |
| --- | --- | --- |
| B/C 证明真实代码问题 | 初始 C0 后最多两个自动修复轮 C1、C2 | 仍阻塞就停止自动修复，标交付受阻，报告问题与恢复点 |
| B/C 缺 SHA、方法或输出格式错误 | 每个角色最多重派一次 | 记录缺口，不能当通过 |
| 工具、网络或环境暂时失败 | 同一失败最多重试一次 | 记录环境阻塞，停止盲重试 |
| 判据不清、不可判定或与需求冲突 | 不重试代码 | 回 clarify，确认前不按新解释改代码 |

换 agent、换阶段、换 SHA 都不重置计数。所有派发补 `TIMEBOX`：执行前定明确上限，到期返回部分结果与缺口。连续修复基于同一前提失败时，先直接验证共同前提，无新证据不继续同类修复。继续执行需要用户明确授权新预算，带上已有次数、失败原因和新计划。

## 门禁命令与退出码

```bash
python3 <技能目录>/scripts/gate.py check --repo <仓库> --receipt <路径或 ->
```

stdout 恒为一个 JSON 对象：成功时 `ok`、`verb`、`verdict`、`grade`、`base`、`candidate`、`independence`（固定 `声明级`）、`checks`；失败时 `ok: false`、`reason`、`message`。退出码 `0` 通过、`1` 证据不成立、`2` 用法错误。

退出码边界：`0` 通过；`1` 证据不成立**或**仓库不可用（`not-a-git-repository`、`no-head`）；`2` 用法错误（`bad-argument`）。

拒绝原因按组列全（共 31 个）：`not-a-git-repository`/`no-head`/`bad-argument`（仓库与用法）、`bad-receipt`/`schema-unsupported`/`missing-field`/`bad-grade`/`bad-exemption`/`missing-exemption`（形态与分级）、`bad-criteria`/`criteria-hash-mismatch`/`dirty-criteria`（判据载体）、`bad-base`/`bad-candidate`/`bad-source`/`stale-candidate`/`bad-scope`/`dirty-scope`/`scope-mismatch`（候选、来源与范围）、`missing-evidence`/`bad-result`/`criterion-missing`/`criterion-failed`/`criterion-blocked`（证据）、`bad-record`/`role-conflict`/`dispatch-conflict`（记录、角色与派发）、`finding-undisposed`/`finding-blocking`（处置）、`budget-exceeded`（预算）、`changed-during-check`（检查期间变化）。GATES.md 的这份清单由仓库侧测试与 `gate.py` 的 `REASONS` 逐项核对，缺一即失败。

门禁不改源码、不合并、不清理、不派生 agent，也不执行 receipt 里的任何字符串。它判声明与记录的一致性，**不证明记录未伪造、不证明 agent 思考独立**：没有宿主 trace 时，独立性就是声明级，报告里不得写成已核实。

## 交付报告与落盘

完成声明固定包含：自测、验收、审查、门禁结果、候选 SHA、finding 处置、剩余缺口、降级或豁免。只有适用门禁通过才可称已完成。

- receipt 默认走会话内结构化内容、stdout 或标准输入；父级可以组装输入，不得改写原始结果来伪造 `PASS`。
- receipt 只在用户要求跨会话留证时才落盘，落点是该任务的 `.mozi/artifacts/<主题>/receipt.json`，与判据载体同目录；默认走会话内，不写文件。落盘时先跑 `gate.py` 让 D 通过，再提交——提交 receipt 本身就是新候选，`candidate.sha` 随即不等于 `HEAD`。复核在 receipt 记录的 `<candidate>` 上检出跑，结果留会话、不再提交；已提交的 receipt 是当次交付的历史证据。**前提**：`<candidate>` 必须被某个会随仓库传输的引用可达（分支、tag）——rewrite 之后旧提交只剩本机 `refs/backup/*`，`clone` 或换机器就查不到对象，那份 receipt 只能读、不能复核，复核改为在新 `HEAD` 上重跑 A/B/C/D 并在报告里写清。`.mozi/` 入库，未提交的证据与交接包同样算脏，基线检查与 worktree 清理都会拒绝。
- 单片派发 brief、执行清单与 worker report 仍默认不落盘；不要建立第二份需求合同。
- `worktree.py remove --verified` 的 `--verified` 仍是调用方声明；接上门禁前它不等于可信验收。
- 交付完成后按 [PARALLEL.md](./PARALLEL.md) 的 worktree 生命周期收尾：`audit` 列出所有切片，`remove --verified --delete-branch` 逐片清理；含被忽略文件（构建产物、本地缓存）时先归档再加 `--allow-ignored`，最后 `git worktree prune`。门禁本身不合并、不清理。
- push 到共享分支仍要用户确认，门禁绿灯不构成推送授权。
