# Agent Note: 按归属拆开 copy 的升级策略

Status: implemented

> 取代：[发布诊断、profile 与显式升级策略](../process/2026-10-21-publish-diagnostics-and-profiles.md) — 部分：`copy` 的默认值与开关形态改由本记录持有；`doctor`、`profiles`、`status --format json`、`migrate` 仍以那条记录为准。

## 问题

`copy --strategy` 是一个全局开关，一次同时设定 managed 与 seeded 两组策略。两组归属不同、默认值相反，却被绑在同一根轴上：三个取值只能产生三组对角组合，「managed 覆盖 + seeded 跳过」这个最常用的组合根本表达不出来。

后果在 2026-10-22 发布 nexttask 时落地：两个 managed 冲突其实是旧版本残留，默认的 `fail` 把一次正常升级判成失败，退出 1 并提示 `--force`；而 `--force` 等价 `--strategy=overwrite`，连 seeded 一起覆盖，冲掉了目标项目自己写的三条 `local/LESSONS.md` 条目（靠 git 找回）。工具没有给出正确的动作，只给了一个过头动作，于是人只能用过头动作。

同一个默认值还让常见路径付代价：每次向已经接入过的目标发布，都要为「文件是旧版本」这个正常状态处理一次假冲突。`managed` 归上游所有，`docs/mozi/**` 的本地改写本身就是违约，漂移检测由 `status` 与 `doctor` 这两个只读门禁承担；`copy` 再当一次报警器是重复的，代价是把升级路径堵住。

## 决策

`copy` 的策略拆成两个按归属命名的开关，默认值就是归属本身：

- **`--managed`**，默认 `overwrite`。managed 归上游所有，目标上的旧版本或本地改写都用上游版本替换。覆盖不静默：`copy_entry` 收到 `replacing=True` 时打印 `overwrite:` 而不是 `copy:`，摘要里单列 `覆盖 N 项`。
- **`--seeded`**，默认 `preserve-local`。seeded 归目标项目所有，存在即跳过，一律不重写。上游模板已变时打印 `stale:` 行并在摘要里给出 `（其中上游模板已变 N 项）`——发布器不重写目标副本，这行是目标唯一能看见模板演进的信号；重装用 `--seeded=overwrite`。
- **`--force`** 是唯一的全局覆盖开关：链接冲突替换，知识层等价于同时设定两组 `overwrite`；与任一显式分组开关取值不同时报用法错误（退出 2），不让其中一个静默胜出。`--strategy` 简写（后来删除，见[删除 v1 单根兼容与重复 CLI 入口](../simplification/2026-12-18-remove-v1-compat-and-cli-duplicates.md)）。
- **`directories`** 跟随 `--managed`：占位不是目录时按 managed 策略处理，`overwrite` 下清掉重建并打印 `overwrite:` 行。
- **`migrate` 预览同一套语义：** 目标上内容不同的 managed 文件打印 `overwrite:` 行并计入变更，不再计进「需人工处理」；退出码不再因为「目标有本地改动」而变成 1。

策略解析集中在 `resolve_policies`，返回 `(managed, seeded)` 两个值；`cmd_copy` 只读这两个值，不再有「一个值代表两组」的分支。

## 曾考虑的替代方案

**保留单一 `--strategy`，只把默认值改成 managed=overwrite、seeded=preserve-local：** 落选。默认值能修好本仓库的常见路径，但「只覆盖 managed」这个动作仍然无法表达——需要它的人还是得回到 `--strategy=overwrite` 或逐个手工同步，事故路径原样留着。

**允许分组开关覆盖 `--strategy`，冲突时以分组为准：** 落选。两个都说是自己生效的输入里挑一个，等于让人靠猜来确认覆盖范围；报用法错误能迫使调用方说清楚要哪一种。

**默认 managed 保持 `fail`，只补一个 `--managed` 开关：** 落选。这就是本次事故的直接成因：默认值把常见路径（升级旧版本）判成失败，而唯一的出路是破坏性的全局开关。

**seeded 跳过时不打印 `stale:`：** 落选。`status` 与 `doctor` 对 seeded 只比存在性，那行是模板变更的唯一出口；删掉它，`local/` 模板的结构改进将永久无人知晓。

## 后果

常规升级从「先失败再问人」变成「直接覆盖并打印」，向已接入目标的重复发布会稳定成功，不再需要为旧版本假冲突做一次人工决策。代价是：managed 上的真实本地改写现在会被静默之外的默认动作丢掉——保护手段从「默认失败」换成「覆盖可见 `overwrite:` + 只读门禁 `status`/`doctor` 报 `differs`」。想恢复旧行为的目标或自动化脚本必须显式 `--managed=fail`。

`--force` 的语义收窄成「连 seeded 一起重装」：managed 默认已是覆盖，`--force` 相对默认只多出 seeded 那一半，因此它从「常规升级开关」退化成「重装模板开关」。

兼容性：退出码语义变了——此前「managed 有差异」退出 1，现在退出 0。把 `copy` 当门禁的脚本要改用 `status`，或者显式 `--managed=fail`。

`stale:` 行与摘要里的模板变更计数成为 seeded 层的唯一演进信号，`tests/test_mozi.py` 的 `StrategyTest` 把三件事钉在一起：默认覆盖 managed、默认不动 seeded、混用分组开关与全局覆盖开关报用法错误。
