# 墨子 (Mozi) — 项目架构与稳定事实

> 本文件由目标项目拥有：`copy` 只写一次，之后归你改。记录源码无法推导的稳定事实。

## 写什么

一行一条 `- **主题：** 内容`，一条只讲一个事实：模块与包的所有权、依赖方向、不允许出现的边；长期不变的约束（协议语义、持久化格式、安全不变式、部署拓扑）；只有长期维护者才知道的「为什么长这样」。引用代码写符号名不写行号（行号会漂移）；引用数字带时间锚（`截至 2026-10`），否则改写成取数命令。

## 不写什么

源码、测试或 `git log` 能直接读出的调用链与函数签名；会随时间漂移的计数、耗时与文件清单；待办与方案权衡（归 Agent Note）；沟通人格与偏好（归 [`USER.md`](USER.md)）、工具怪癖（归 [`MEMORY.md`](MEMORY.md)）。

## 验证入口

> 填具体命令与判定标准，不写结果与耗时。

- **构建：** `<命令>`。失败即不可交付。
- **测试：** `<命令>`。全绿才算验证过。
- **实跑：** `<命令或操作>`。行为类 `实测` 以它为准；进不去时降级为 `推断`，附日志或 Profiler 输出。

## 稳定事实

> 本节从你自己项目的源码与历史里长出来，不从模板继承；空着比照抄上游更诚实。

<!-- seed:cut -->
- **发布模型：** 日常一条 `mozi.py publish`：知识层以真实副本落到项目根（目标项目拥有并改写自己的副本），技能以符号链接落到 `<项目根>/.agents/skills`（源码只有一份，改源头即生效），末尾写 `.mozi/publish.json` 版本戳。`link` / `copy` / `unlink` 仍保留，用于只动一半的场合。
- **版本戳：** `.mozi/publish.json` 记下这一版的上游指纹（版本号、源 HEAD、逐 managed 文件、逐 seeded 模板、逐技能链接落点），落盘在目标项目里、随它入库。记上游指纹而不是目标指纹：两者都记就永远相等，比对退化成恒真。有戳时 `status` 做三方比对，分出 `local-modified`（目标改过）与 `upstream-newer`（上游前进过），并把指向别的 checkout 的技能链接报成 `checkout-mismatch`。
- **清单合同：** `manifest.json` 与 `docs/mozi/` 下的实际文件双向一致（漏声明与漂移各查一个方向），由 `mozi.py status` 判定；技能不进清单。清单分 `managed`（上游所有，比内容）与 `seeded`（目标项目所有，只比存在性）两组；`seeded` 的知识文件集中在 `docs/mozi/local/`，目标项目靠目录判断归属。`directories` 列出发布后目标上必须存在的目录（当前为 `.mozi/handoff` 与 `.mozi/reports`）：`copy` 用 `mkdir -p` 建出，`status` 只比存在性，缺失或被文件占着才算漂移；目录内容归目标项目所有，上游不清理、不比内容。
- **单一判定入口：** `mozi.py status` 是唯一的只读门禁，同时判清单、源技能树、技能根、sibling 死链、知识层漂移与版本戳。`doctor` 已并入 `status`；`migrate`、`retired`、`min_compatible` 已删除，升级走 `publish`，旧文件手工清理。
- **技能复用结构：** 工作流 playbook 只在 `skills/mozi/mozi-mode/playbooks/` 存在一份；`unity-mode` 与 `skynet-mode` 是薄模式技能，住在 `skills/gamedev/`（与 `photocraft` 同分类），触发表经 `../mozi-mode/playbooks/<name>.md` 跨分类引用。
- **改进技能边界：** `mozi-overhaul` 是唯一的改进入口。默认直接执行——基线调查、切片、改造、验证、交付，只在三处停：用户要方案、该片跨仓库外契约（公开 API/持久化/CLI/配置键/并发/安全/迁移）、不可逆操作。用户说「先出清单/给方案/先别改」即进体检模式：按 9 组质量基线取证、必要时对标，枚举候选后停下等确认，确认前不改代码。方向优先级固定为「删掉不必要的东西 > 保住生产关键保障 > 补齐能力」；能力缺失只在被要求对标/替换时进清单。执行阶段复用 mozi-mode 的 `refactor`/`feature`/`bug-fix` 与 `GATES.md`，不另造交付合同；不替代单一 bug、feature、refactor 或 investigate 流程。它在 `core`、`unity`、`skynet`、`all` 里，只有 `photocraft` 不带。上线门禁（部署、容量、备份、值班）不在本技能内，归项目自己的发布流程。
- **PRD 技能边界：** `mozi-prd` 只把项目意图整理成简洁、可执行、可验收的 PRD 文本；篇幅随复杂度调整、需求不设最低条数且最多 6 条，不改代码、不提交，落地走 mozi-mode 的 `feature`/`refactor`/`bug-fix`。它在 `core`、`unity`、`skynet`、`all` 里，`photocraft` 不带。
- **profile 内容必须互不相同：** `status` 靠目标上的链接集合反推 profile，`profile_problems` 因此拒绝内容相同的两个 profile（`all` 除外）。给某个 profile 加技能时，若它会与另一个 profile 重合，就得让被包含的一方退休——`engineering` 就是这样退休的。
- **技能分类布局：** 技能一律放在一层分类目录下（`skills/<分类>/<技能>/SKILL.md`）；`link` 在目标 `skills/` 下建立平铺链接（`skills/<技能>` → 具体技能目录，不镜像分类层级，harness 的技能发现只扫目标 skills/ 顶层）；跨技能引用 `../<技能>/playbooks/…` 按**技能名**解析到该技能自己的分类目录（`skill_dependencies` 查 `sources[name].parent`，重名已被拒绝所以名字是唯一键），引用方与被引用方可以分居两类；这种写法只在发布后的平铺树下可点，源树里点不开，由 `status` 的依赖检查兜住（不是错，别去「修」它）。
- **模式技能发布前提：** 模式技能必须与 mozi-mode 一起 link——目标上 `../mozi-mode/…` 经 sibling 平铺链接解析，单独 link 模式技能时其触发表全是死链。
- **vendored 技能分类：** `skills/unity/`、`skills/office/` 与 `skills/gamedev/fantasy-net/` 是上游技能仓库的原样副本，不改写上游内容；仓库侧行数与 description 预算、发布泄漏检查对这些分类豁免，frontmatter 名一致与相对链接完整性仍全树检查。`fantasy-net/templates/` 下的 `bin/`、`obj/`、`Fantasy.xsd` 是 C# 语言服务器就地 build 的产物，已进 `.gitignore`——不要清理成「改动」，也不要提交。`.pi-lens.json` 把这三个目录排除在诊断之外，规则级 `ignorePaths` 保证显式点探也不报警。
- **行数预算：** `SKILL.md` ≤110 行、每个 playbook ≤40 行、技能根目录按需规程 ≤200 行 / 11000 字符、`description` ≤200 字，数值写在 `skills/mozi/mozi-mode/playbooks/authoring-a-skill.md`。**当前没有脚本执行这些预算**，超限靠复审发现。
- **Agent Note 归属：** Agent Note 记录归目标项目所有，不进 `manifest.json`、不随发布；发布出去的文档不得链接到记录。路径是 `{lifecycle}/{class}/yyyy-mm-dd-<slug>.md`，五层生命周期与六个分类见 `agent-notes/README.md`。
- **无脚本、无测试目录：** 本仓库没有 `docs/mozi/scripts/`、没有 `tests/`、没有交付证据门禁。可复跑的回归只有三条：死引用 grep、`py_compile`、临时目录跑通 `link`/`copy`/`status`。
- **交付证据合同在技能里：** `skills/mozi/mozi-mode/GATES.md` 32 行写四段与分级；D 段是回复里的文字，没有 receipt、没有判定脚本，独立性是声明级。
- **profile 是清单数据：** `profiles` 定义在 `manifest.json`，不是脚本常量；`link`、`status` 读同一份定义。发布依赖只算技能树里对 `../<skill>/playbooks/` 的引用——模式技能没有自己的 playbook，缺了 `mozi-mode` 就是死链；「边界」一节的互相说明不算依赖。
- **升级默认值：** `copy` 的策略按归属分两个开关（`--managed`、`--seeded`），默认值就是归属本身：managed 归上游，默认 `overwrite`；seeded 归目标，默认 `preserve-local`（存在即跳过）。覆盖不静默：managed 覆盖逐条打印 `overwrite:`，seeded 模板已变时打印 `stale:`。`--strategy` 是同时设定两组的简写，与分组开关取值不同时报用法错误；`--force` 是 `--strategy=overwrite` 的别名。
- **版本元数据：** 清单的 `schema` 与 `version` 是目标项目判断当前接入版本的唯一来源，不另建台账。跨版本门槛不再可表达（`min_compatible` 已删）。
<!-- /seed:cut -->
