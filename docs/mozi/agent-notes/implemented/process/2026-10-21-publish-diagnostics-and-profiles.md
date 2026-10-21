# Agent Note: 发布诊断、profile 与显式升级策略

Status: implemented

## 问题

发布器只有 `status` 一个只读入口，它回答的是「目标与源一不一样」，回答不了「为什么不一样、该做什么」：清单条目指向不存在的文件、模式技能被单独 link 导致 `../mozi-mode/…` 全是死链、目标上的 `check.py` 报错，这些都要人自己拼三条命令去发现。发布单位也只有「全部技能」一种，接入 Unity 的目标项目被迫同时拿到 skynet-mode。升级则只有一个 `--force` 开关：managed 条目默认直接覆盖，seeded 条目默认保留，两套语义都没有显式名字，脚本想按策略批处理也无处表达。

## 决策

`mozi.py` 升到 `4.0.0`，清单 `schema` 为 `4`，新增四组能力，全部保持只读或显式覆盖：

- **`doctor`**：唯一的只读诊断入口，聚合五组检查——清单结构与声明路径、源技能树、目标链接（含 broken 与 sibling 死链）、知识层（缺失 / 漂移 / foreign / 退役残留）、目标上随知识层发布的 `check.py`。每条失败项给路径、原因与建议动作；退出码 0 通过 / 1 违规 / 2 用法错误；输出结尾固定「结论 / 证据等级 / 证据 / 剩余不确定性」四行。它复用 `status` 的判定函数，不复制规则，也不新增第二套检查逻辑。
- **`profiles`** 写在 `manifest.json`：`core`、`unity`、`skynet`、`all`。`link --profile` 只链接该组技能并清掉本 checkout 在组外的链接；`status` 从目标的链接集合反推当前 profile。发布依赖不另设字段，由技能树里对 `../<skill>/playbooks/` 的实际引用推导；profile 缺依赖、`all` 漏技能、两组内容相同都由 `doctor`、`status`、`link --profile` 共同报错。
- **`--strategy=fail|preserve-local|overwrite`**：默认值不对称，managed 用 `fail`、seeded 用 `preserve-local`。`--force` 保留为 `overwrite` 的别名，与显式 `--strategy` 同时给出且不一致时报用法错误。
- **`status --format json`** 与 **`migrate --from/--to --dry-run`**：前者输出技能与知识层的逐项状态、归属、失效链接、当前 profile、建议动作与退出状态；后者只列出会创建、会保留、会删除的文件与需人工处理的冲突，必须带 `--dry-run`，本版本不自动改写。

## 曾考虑的替代方案

**`doctor` 做成独立脚本：** 落选。它需要 `manifest_paths`、`expand_entry`、`link_state`、`file_state` 这些判定，独立脚本会复制一份并在两处漂移；发布器已经拥有全部输入。

**profile 写成脚本常量或 CLI 白名单：** 落选。`status` 与 `doctor` 也要判 profile 定义，定义放清单才能让三者读同一份数据；清单本身就是发布合同。

**给技能加显式 `requires` 字段：** 落选。字段与真实引用是两份真相，忘记同步就漏报；从 `../<skill>/playbooks/` 引用推导，改引用即改依赖。代价是「边界」一节的纯说明性链接不能算依赖，因此匹配限定在 `playbooks/` 路径。

**默认策略设为 `overwrite`：** 落选。manifests 的 `managed` 本地改动通常是手工补丁或旧版本，静默覆盖等于把「目标项目拥有自己的仓库」这条边界作废；默认失败至少会让人看见。

**`migrate` 直接改写：** 落选。迁移需要判断本地改动该保留还是该丢，这是人的决定；第一阶段只做预览，把风险列出来。

## 后果

`doctor` 能一条命令回答「为什么发布状态是红的」，失败项自带建议动作，可以直接进 CI。代价是它要在目标目录里执行随知识层发布的 `check.py`——信任边界从「只读自己的 checkout」扩到「执行目标上的脚本」；`doctor` 对符号链接形态的 `check.py` 直接拒绝执行，脚本本身仍是发布物的一部分。

`profile` 让接入方只拿需要的技能，`status` 因此按 profile 推断期望集合：目标只剩 skynet 的两个技能时是合法状态而不是漂移。代价是推断依赖「任意两个 profile 内容不相同」，这条由 `profile_problems` 钉住。

`copy` 的 managed 默认从「直接升级」改为「冲突即失败」，自动化脚本若想保持旧行为必须显式 `--strategy=overwrite`。这是有意的兼容破坏：默认值的方向从「覆盖」调成「先失败再问人」，与 seeded 的 `preserve-local` 一起保证默认升级不静默丢目标改动。

`status --format json` 成为脚本接口，字段一旦被消费就不该随意改名；新增字段允许，改语义要按清单 `schema` 升版。
