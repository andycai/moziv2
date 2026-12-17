# Agent Note: 发布目录清单——`directories` 只保证目录存在

Status: implemented

## 问题

`handoff` playbook 让代理把交接写进 `.mozi/handoff/<yyyy-mm-dd>-<主题>.md`，`.mozi/artifacts/` 则承载工作产物。这两条路径只存在于墨子仓库自己：目标项目里没有任何东西会创建它们，代理照着 playbook 写入时只能自己 `mkdir -p`，忘了就让指令落空。

清单原先只描述**文件**：`managed` 与 `seeded` 都是仓库相对路径，`copy` 展开成文件逐个写入。目录不是文件——没有内容可比、没有源副本可拷——所以它既不能进 `managed`（`status` 会把它判成 `foreign`），也不能进 `seeded`，`expand_entry` 会把它展开成空列表。

`check.py` 当时把 `.mozi/` 当作「本仓库不存在的机制」写进黑名单，正是这条缺口的回声：机制不存在，所以正文提到它就是悬空契约。要让它存在，得让清单能表达目录。

## 决策

清单加第三个数组 `directories`，schema 升到 `5`、发布版本升到 `4.1.0`：

- 条目是目标上的相对路径（当前为 `.mozi/artifacts`、`.mozi/handoff`），语义只有一条：**发布后必须存在**。
- `copy` 用 `mkdir -p` 建出来并计入摘要（`创建目录 N 项`），已存在则跳过；`--dry-run` 只打印 `would create`。目录在文件之前创建，后面的条目才能落在里面。
- `status` 只比存在性，新增 `directories` 数组（`present` / `missing` / `foreign`），漂移计入 `ok` 与退出码；文本输出把 `missing`/`foreign` 与其它漂移并列。
- `doctor` 单独一组「目标目录」，缺失给 `copy` 的建议；`migrate --dry-run` 打印 `mkdir:` 行并计入变更数。
- 位置被文件或符号链接占着算冲突，沿用 managed 的策略：默认 `overwrite`，`--force` 或 `--managed=overwrite` 清掉重建，`preserve-local` 保留并报告。
- 校验拒绝三种清单：与 `managed`/`seeded` 重叠（同一路径既按文件发布又按目录创建）、重复条目、指向仓库里已有的文件。
- `check.py` 把 `.mozi/` 从「不存在的机制」黑名单里移出；作为替代，`tests/test_release_surface.py` 的 `undeclared_runtime_directories` 要求发布出去的文档提到的每个 `.mozi/<目录>` 都在清单 `directories` 里声明。

目录内容归目标项目所有：上游不比对、不清理、不把目录里的文件当发布面。

## 曾考虑的替代方案

**把 `.mozi/handoff` 写成 seeded 条目：** 落选。seeded 的语义是「一份目标项目拥有的文件」，`copy` 会去源仓库找那份文件来写；目录没有源副本，硬塞进去只会让 `expand_entry` 返回空，`status` 还会把它判成 `foreign`。

**让 `copy` 在写入 `docs/mozi/` 时顺手建 `.mozi/`：** 落选。目录会变成脚本里的硬编码常量，清单就不再是发布面的唯一描述；`status` 也无从知道某个目录缺失是不是问题。

**在 playbook 里让代理自己 `mkdir -p`：** 落选。那是把「目录存在」交给每个读者每次重记，`LESSONS.md` 的口径里就是 `执行者: 无`；而且目标项目里没有任何文档会告诉它这个约定。

**`directories` 也判内容（例如要求为空）：** 落选。目录里装的正是目标项目自己的交接与产物，判它就是否定「内容归目标项目」。

## 后果

目标项目跑一次 `copy` 就有了 `.mozi/artifacts/` 与 `.mozi/handoff/`，`handoff` playbook 的落点是可执行的指令，而不是一句要求。代价有两条：清单多一个数组，读取方（`copy`、`status`、`doctor`、`migrate`）各多一段分支；schema 从 4 升到 5，旧脚本读新清单会忽略 `directories`（旧行为不变，只是不建目录），`min_compatible` 仍写 `3.0.0`，因为不认这个字段的版本不会因此坏掉。

另一条代价在 `check.py`：`.mozi/` 移出黑名单后，那份「已移除机制」清单少了一条真实条目。补偿是发布面测试里新增的双向约束——文档提到就必须声明，声明了就一定被 `copy` 建出来。
