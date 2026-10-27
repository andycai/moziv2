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
- **发布模型：** 知识层随 `mozi.py copy` 以真实副本发布，目标项目拥有并改写自己的副本；技能随 `mozi.py link` 以符号链接发布，源码只有一份，改源头即生效。
- **清单合同：** `manifest.json` 与 `docs/mozi/` 下的实际文件双向一致（漏声明与漂移各查一个方向），由 `mozi.py status` 判定；技能不进清单。清单分 `managed`（上游所有，比内容）与 `seeded`（目标项目所有，只比存在性）两组；`seeded` 的知识文件集中在 `docs/mozi/local/`，目标项目靠目录判断归属；seeded 条目里的 `seed:cut` 标记块是上游专有内容，`copy` 发布时剪掉；`retired` 列出退役的旧位置，`copy` 会清理目标上的旧副本。`directories` 列出发布后目标上必须存在的目录（`.mozi/artifacts`、`.mozi/handoff`）：`copy` 用 `mkdir -p` 建出，`status`/`doctor` 只比存在性，缺失或被文件占着才算漂移；目录内容归目标项目所有，上游不清理、不比内容。归属边界记在 Agent Note「清单分层」「发布出去的东西里不留仓库侧指令」「知识文件集中在 local/」「发布目录清单」中。
- **检查权划分：** `docs/mozi/scripts/check.py` 随知识层发布，只判目标上 `docs/mozi/` 那棵树。技能源树与仓库根文档不在它的管辖范围内，只在墨子仓库成立的检查不写进这里。
- **依赖方向：** 仓库侧检查复用 `check.py` 的 `link_failures`；反向不成立——`check.py` 看不到技能源树，不得为它添加检查项。
- **技能复用结构：** 工作流 playbook 只在 `skills/mozi/mozi-mode/playbooks/` 存在一份；`unity-mode` 与 `skynet-mode` 是薄模式技能，与 mozi-mode 同分类，触发表经 `../mozi-mode/playbooks/<name>.md` 跨技能引用。
- **改进技能边界：** `mozi-improve` 只负责「用架构与质量/对标两条 lens 列全部候选与差距 → 等用户确认 → 按批准项切片」；执行阶段复用 mozi-mode 的 `refactor`/`feature`/`bug-fix` 与 `GATES.md`，不另造交付合同。它与 mozi-mode 同属 `engineering` profile；`core` 保持最小接入。上线门禁不在本技能内，归项目自己的发布流程。
- **技能分类布局：** 技能一律放在一层分类目录下（`skills/<分类>/<技能>/SKILL.md`）；`link` 在目标 `skills/` 下建立平铺链接（`skills/<技能>` → 具体技能目录，不镜像分类层级，harness 的技能发现只扫目标 skills/ 顶层）；同分类跨技能引用 `../<技能>/playbooks/…` 经平铺链接在源树与目标树解析到同一路径。
- **模式技能发布前提：** 模式技能必须与 mozi-mode 一起 link——目标上 `../mozi-mode/…` 经 sibling 平铺链接解析，单独 link 模式技能时其触发表全是死链。
- **vendored 技能分类：** `skills/unity/` 与 `skills/office/` 是上游技能仓库的原样副本（来源见 Agent Note），不改写上游内容；仓库侧行数与 description 预算、发布泄漏检查对这两个分类豁免，frontmatter 名一致与相对链接完整性仍全树检查。
- **行数预算：** `SKILL.md`、playbook 与技能根目录按需规程（如 `GATES.md` ≤45 行 / 2600 字符）的行数、`description` 的字符阈值写在 `skills/mozi/mozi-mode/playbooks/authoring-a-skill.md`，那里是唯一权威——技能随链接发布，目标项目看不到仓库侧的测试，只写「见常量」在那里等于没给数值。仓库侧测试反过来核对那份文档的数值与常量一致，一边改了另一边没跟上就失败。
- **Agent Note 归属：** Agent Note 记录归目标项目所有，不进 `manifest.json`、不随发布；发布出去的文档不得链接到记录。
- **诊断入口：** `mozi.py doctor` 是发布状态唯一的只读诊断入口：清单、源技能树、目标链接与 sibling 死链、知识层漂移、目标上的 `check.py` 五组检查在同一个命令里聚合；`check.py` 仍是知识层形态的唯一权威，doctor 只调用它、不复制规则。退出码 0 通过 / 1 违规 / 2 用法错误。
- **profile 是清单数据：** `profiles` 定义在 `manifest.json`，不是脚本常量；`link`、`status`、`doctor` 读同一份定义。发布依赖只算技能树里对 `../<skill>/playbooks/` 的引用——模式技能没有自己的 playbook，缺了 `mozi-mode` 就是死链；「边界」一节的互相说明不算依赖。
- **升级默认值：** `copy` 的策略按归属分两个开关（`--managed`、`--seeded`），默认值就是归属本身：managed 归上游，默认 `overwrite`；seeded 归目标，默认 `preserve-local`（存在即跳过）。覆盖不静默：managed 覆盖逐条打印 `overwrite:`，seeded 模板已变时打印 `stale:`。`--strategy` 是同时设定两组的简写，与分组开关取值不同时报用法错误；`--force` 是 `--strategy=overwrite` 的别名。
- **交付门禁边界：** `skills/mozi/mozi-mode/scripts/gate.py` 只判交付 receipt 的字段、候选与判据文本一致性、角色分离与 finding 处置；发布状态归 `mozi.py status/doctor`，知识形态归 `docs/mozi/scripts/check.py`，三者互不接管。receipt 的字段表、取值闭集与拒绝原因由 `gate.py schema` 打印，是唯一事实源——`GATES.md`（≤45 行 / 2600 字符双预算）与 `USAGE.md` 只引用它，不抄副本。它不执行 receipt 里的字符串，独立性固定输出为「声明级」——字段只能证明记录一致，不能证明执行真实。判断证据内容真伪不属于它的职责：那是 C 的审查与人工复核。
- **版本元数据：** 清单的 `schema`、`version`、`min_compatible` 是目标项目判断当前接入版本与迁移门槛的唯一来源，不另建台账；`migrate` 只读预览，必须带 `--dry-run`。
<!-- /seed:cut -->
