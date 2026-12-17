# Agent Note: publish 前门、两个根与目标侧版本戳

Status: implemented

## 问题

真实目标项目里，技能是 `.agents/skills/` 下的符号链接，知识却是仓库根的 `docs/mozi/`。发布器只有一个 `-t`，它的知识落点与技能落点是同一个目录，于是：

- **没有一个 `-t` 能让 `status` 判完两个根。** `-t .` 报技能全缺，`-t .agents` 报知识全缺，两边都退出 1。门禁永久全红，几周后没人再读它。
- **技能已经跟着 checkout 前进，知识停在发布那一刻。** 链接是引用，拷贝是快照，两条命令的时间语义不同，这本身没有错；错在没有任何地方记下「这一版是谁发的」。`status` 只能拿目标与当前 checkout 比内容，于是「目标改过」和「上游前进过」都是同一个 `differs`，处置却相反。
- **技能链接指向另一份 checkout 时看不见。** `link_state` 只要解析到的路径不是本 checkout 就返回 `foreign`，而 `foreign` 同时也是「目标位置被别的文件占着」；v1 与 v2 并存时链接依然有效，于是版本漂移静默存在。

## 决策

- **`publish` 成为前门，`unlink` 保留。** 一次 `publish` = 重建技能链接 + 升级知识层 + 写版本戳。`--only link|copy` 只做一段，版本戳只更新这一段。`link`/`copy` 子命令（后来删除，见[删除 v1 单根兼容与重复 CLI 入口](../simplification/2026-12-18-remove-v1-compat-and-cli-duplicates.md)）。
- **发布物分两个根。** 知识落**项目根**（`docs/mozi/`、`AGENTS.md`、`CLAUDE.md`、`directories`），技能落**技能根下的 `skills/`**。技能根由 `--harness`（`.agents` / `.claude`）指定；不给时按 **版本戳记录 → `.agents`** 的顺序推定，推定来源打印在 `roots:` 行上。旧单根布局与 `-t .agents` 这样的 v1 用法（后来删除，见[删除 v1 单根兼容与重复 CLI 入口](../simplification/2026-12-18-remove-v1-compat-and-cli-duplicates.md)）。
- **`status` 与 `publish` 共用同一套布局解析**，所以一条 `status -t <项目根>` 就能判完两个根——这是把门禁从「永远红」变回「能绿」的关键，不是为了少记一条命令。
- **发布末尾写 `.mozi/publish.json`**：`version`、`source`/`source_head`/`source_dirty`、`roots: {project, harness}`（`harness` 记最近发布的那一槽，供下次推定）、逐 managed 文件的上游指纹、逐 seeded 模板剪裁后的指纹，以及**按 harness 分槽**的 `harnesses: {"<相对路径>": {profile, skills}}`。戳落在目标项目并随它入库：它是目标自己的「我基于哪一版」。
- **戳按 harness 分槽（`schema` 2）。** 第一个版本把 `profile`/`skills` 放在顶层，等于假设一个项目只有一个 harness；同时接 `.agents` 与 `.claude` 时，后一次发布覆盖前一槽的记录，`status` 对另一槽的漂移彻底失明——`rm .claude/skills/docx` 之后不带参数的 `status` 照样退出 0。现在一槽一记录，`publish --harness X` 只改 X 那一槽（`--only copy` 时所有槽整体沿用），`status` 不带 `--harness` 时遍历戳里记的每一槽并兜底扫一遍两个常见 harness 目录。
- **戳里记上游指纹，不记目标指纹。** 两者都记就永远相等，比对退化成恒真；记上游才能让「目标当前 / 戳里的上游 / 当前源」三方比对成立。
- **`status` 的状态从 5 种扩到 8 种**：`managed` 多了 `local-modified`（目标改过）与 `upstream-newer`（上游前进过），技能多了 `checkout-mismatch`（链接指向另一份 checkout）。`upstream-newer` 与 `checkout-mismatch` 都判漂移（退出 1）：前者正是「技能已是新版、知识还停在旧版」的信号，后者是 v1/v2 并存的现场。
- **seeded 的「模板已变」由戳算出，不进漂移集合。** 目标副本归目标项目，判它漂移会强迫所有人覆盖自己的文件；`stale:` 仍是唯一提示，但现在不必等下一次 `copy` 才出现。
- **戳内容除 `published_at` 外没变就不重写**，免得每次发布都在目标仓库留一行假 diff。`--no-stamp` 留给不想让发布器写文件的场合。
- **写失败不写戳、退出 1。** 退出 0 加一份新戳，等于把「没发出去」记成「已发布」，下一次 `status` 还会给那份没写成的文件贴上 `local-modified` 的错标签。
- **不认的戳不被覆盖。** 目标里那份戳若是更高 `schema`、被手改或合并冲突残留，`publish` 留原文件并退出 1，`status` 打 `warn: 版本戳被忽略` 后降级成两方比对——降级是失败安全的，用旧格式抹掉别人更新的记录不是。
- **`--only` 只写跑过的那一段。** 没跑的那一段沿用上一份戳的指纹；连旧戳都没有时干脆不写那一段，而不是拿本次源内容冒充「已发布」。
- **旧布局靠证据认，不靠目录名。** 只有 `<dir>/skills` 里存在解析到 `…/skills/<分类>/<技能>` 的链接才算 v1 技能根；只看「有没有 `skills/` 目录」会把链接写进用户自己的源码目录，还会顺手清掉那里与墨子无关的失效链接。（后来删除，见[删除 v1 单根兼容与重复 CLI 入口](../simplification/2026-12-18-remove-v1-compat-and-cli-duplicates.md)）。

## 曾考虑的替代方案

**`publish` 只做 `link && copy` 的外壳。** 落选：少记一条命令是唯一收益，四条根因（单根、无版本戳、状态分不开、技能版本不可见）一条都不解决，还会让「一次发布成功了一半」的退出码语义更含糊。

**保留单一 `-t`，让 `status` 同时探两处。** 落选：探测结果不可见时，判的是哪棵树只能靠猜；显式两个根 + 打印 `roots:` 来源，让「这次判的是哪个布局」成为输出的一部分。

**不做戳，改为把版本写进目标文件的注释里。** 落选：managed 文件由上游生成，目标改过的副本会漂移；注释也会被 `copy` 覆盖掉。戳是独立文件，不参与内容比对。

**记目标指纹，让 `status` 只判「有没有人改过」。** 落选：那样 `upstream-newer` 永远算不出来，而它正是本条记录要解决的问题。

**用 vendored 拷贝锁死技能版本。** 落选：会丢掉「改源头即生效」，也就是技能树可以被一个 checkout 服务多个项目的能力；技能锁不住内容这件事，改为在戳里记下链接指向的 HEAD 来代言。

**删掉 `link`/`copy`，让 `publish` 唯一。** 当时落选：只升知识层、只重建某个 profile 的链接是有真实需求的场合，`--only` 虽能表达，但 `link`/`copy` 的独立参数（`--managed` / `--seeded` / `--strategy`）比 `publish --only copy --managed=...` 更短；保留它们也让 v1 的调用方式原样可用。该替代方案后来被采纳，见[删除 v1 单根兼容与重复 CLI 入口](../simplification/2026-12-18-remove-v1-compat-and-cli-duplicates.md)。

**`schema` 1 的戳直接拒收、要求重发。** 落选：旧戳里只有一个 harness 的记录，重发一遍就能升到 `schema` 2，而拒收会让所有已有目标在升级那天集体变红、还得先手工删文件。改成 `read_stamp` 里就地归一化（`normalize_stamp`），读的人只认一种形状，写的时候自然写成新版。

**`status` 不带 `--harness` 时只判最近一次发布的那一槽。** 落选：这正是要修的病根。「判一槽」看起来省事，实际是让另一个 harness 的漂移没有门禁——而这与「技能与知识版本不一致能长期无人发现」是同一个错误，只是从时间维度换到了 harness 维度。

**给 `--project` 就让 `-t` 变成技能根。** 落选的是「`--project` 只换知识根、技能根仍从项目根推定」：那样 `-t .claude --project .` 会把技能写进 `./.agents`，而用户明明指了 `.claude`；显式分开两个根时，`-t` 就是技能根，不再猜。

**两个根都必填（`--project` + `--harness`）。** 落选：日常最常用的布局是「项目根 + `.agents`」，强制两个参数会让最常见的调用更啰嗦；推定 + 可见的 `roots:` 行是同等安全的做法。

## 后果

收益：一条命令发完、一条命令判完；目标侧第一次有了「我基于哪一版」的可核对记录，于是「技能已更新、知识还是旧版」从不可见变成 `upstream-newer`；v1 与 v2 并存从静默的 `foreign` 变成 `checkout-mismatch`。

代价：目标仓库多一个随发布变化的文件（`.mozi/publish.json`），它的 `published_at` 每次发布都会变——不想要就 `--no-stamp`，代价是回到两方比对。`status` 的输出从 5 列变成 8 列，读的人要分得清 `local-modified` 与 `upstream-newer`，因此两者的处置写成同一张表。

`status --format json` 新增 `roots`、`publish`、`stale_templates`、`harnesses` 四个字段并扩了 `counts` 的键；技能行加了 `harness` 与 `target`。只增不改，按清单 `schema` 的规则，改语义时才升版。`publish.profile` 改成 `publish.profiles`（按 harness 列出），这是本版唯一一处语义变更，因为单值在多 harness 下没有意义。
