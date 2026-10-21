# 墨子 (Mozi) — 项目架构与稳定事实

> 本文件由目标项目拥有：`copy` 只写一次，之后归你改。记录源码无法推导的稳定事实。

## 写什么

- 模块与包的所有权、依赖方向、不允许出现的边；
- 长期不变的约束：协议语义、持久化格式、安全不变式、部署拓扑；
- 只有长期维护者才知道的历史决定——它为什么长这样。

## 怎么写

- 一行一条，格式 `- **主题：** 内容`，一条只讲一个事实；
- 引用代码用反引号写符号名，不写行号（行号会漂移，符号名会被重命名检查抓住）；
- 要引用数字时带时间锚（`截至 2026-10`），否则写取数命令而不写数字。

## 不写什么

- 能从源码、测试或 `git log` 直接读出来的调用链与函数签名；
- 会随时间漂移的计数、耗时与文件清单；
- 待办、一次性背景与方案权衡——那是 Agent Note 与提交信息的事；
- 用户偏好与工具怪癖——它们都属于 `MEMORY.md`。

## 验证入口

> 目标项目填写本节；模式技能（unity-mode、skynet-mode）的「验证权威」从这里读具体命令。只写命令与判定标准，不写结果与耗时。

- **构建：** `<命令>`。失败即不可交付。
- **测试：** `<命令>`。全绿才算验证过。
- **实跑：** `<命令或操作>`。行为类 `实测` 以它为准；进不去时降级为 `推断`，附日志或 Profiler 输出。

## 稳定事实

- **发布模型：** 知识层随 `mozi.py copy` 以真实副本发布，目标项目拥有并改写自己的副本；技能随 `mozi.py link` 以符号链接发布，源码只有一份，改源头即生效。
- **清单合同：** `manifest.json` 与 `docs/mozi/` 下的实际文件双向一致（漏声明与漂移各查一个方向），由 `mozi.py status` 判定；技能不进清单。清单分 `managed`（上游所有，比内容）与 `seeded`（目标项目所有，只比存在性）两组，归属边界记在 Agent Note 「清单分层」中。
- **检查权划分：** `docs/mozi/scripts/check.py` 随知识层发布，只判目标上 `docs/mozi/` 那棵树；技能源树的 frontmatter、行数预算、playbook 双向索引与跨技能引用由 `tests/test_release_surface.py` 判定，只在墨子仓库成立。
- **依赖方向：** `tests/test_release_surface.py` 复用 `check.py` 的 `link_failures`；反向不成立——`check.py` 看不到技能源树，不得为它添加检查项。
- **技能复用结构：** 工作流 playbook 只在 `skills/mozi-mode/playbooks/` 存在一份；`unity-mode` 与 `skynet-mode` 是薄模式技能，触发表经 `../mozi-mode/playbooks/<name>.md` 跨技能引用，引用存在性由 `tests/test_release_surface.py` 钉住。
- **模式技能发布前提：** 模式技能必须与 mozi-mode 一起 link——目标上 `../mozi-mode/…` 经 sibling 符号链接解析，单独 link 模式技能时其触发表全是死链。
- **行数预算：** `SKILL.md` 与 playbook 的行数、`description` 的字符阈值写在 `skills/mozi-mode/playbooks/authoring-a-skill.md`，那里是唯一权威——技能随链接发布，目标项目看不到仓库侧的测试，只写「见常量」在那里等于没给数值。仓库侧测试反过来核对那份文档的数值与常量一致，一边改了另一边没跟上就失败。
- **Agent Note 归属：** Agent Note 记录归目标项目所有，不进 `manifest.json`、不随发布；发布出去的文档不得链接到记录（由 `tests/test_release_surface.py` 判定）。
