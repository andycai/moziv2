# Agent Note: 删掉专装判据的 acceptance 目录

Status: implemented

> 取代：[交付前增加独立验收、独立审查与机械证据门禁](./2026-10-24-independent-acceptance-gates.md) — 部分取代：只取代「判据载体必须另建仓库侧目录」这一条；四段合同、分级、receipt 字段、预算与门禁本身不变

## 问题

`acceptance/` 是 2026-10-24 为绕开一个约束而建的目录：当时 `.mozi/` 被 `.gitignore` 忽略，任务简报进不了候选提交，而 `GATES.md` 要求 `judgement.hash` 取自候选里的内容。于是新增一个「已提交、不发布」的目录专装判据。

它有三个可判定的毛病：

- **没有归属。** 不在 `manifest.json`、不受 `check.py` 管辖、不在 Agent Note 的分类表里、`tests/` 零引用。没有任何机制知道它存在，也就没有保留期、没有所有者、没有检查。
- **每交付一次多一份。** 删除从不发生，因为它不属于任何清单的「退役」路径。
- **与需求文档形成两份事实源。** 判据本来就是任务简报的内容，另存一份就会漂移：简报改了，判据副本没有。

更根本的是，它的前提已经被取消：`.mozi/` 现在入库，任务简报可以随候选提交，`GATES.md` 原本就写着「判据载体可以就是需求文档」。

## 决策

- 删除 `acceptance/` 整个目录。判据载体是任务简报（`.mozi/artifacts/<主题>/`）或该交付的 Agent Note。
- 不为「装判据」新建任何目录。`GATES.md` 写明这条，并给出落点。
- 根目录出现 `acceptance/` 即失败：`tests/test_release_surface.py` 的 `legacy_dir_problems`。
- 同时收掉配套的两类执行态文件：worker report、临时 receipt、plan 文档被 Git 跟踪即失败（`tracked_forbidden_artifacts`）。它们此前的落盘路径是派发时自创的，先于任何文档提到该路径。
- `PARALLEL.md` 第 7 步与「report 一律不落盘」的冲突就地解除：report 不落盘，所以没有报告需要归档；`.mozi/` 下出现 `ignored` 是信号，不是待归档的成果。
- 历史处理：把引入这批文件的提交从本地历史中移除（未推送），旧 SHA 保留在 `refs/backup/` 备份下，供既有 receipt 解析。

## 曾考虑的替代方案

**保留目录、加清单声明与保留期。** 落选：那要为一个前提已经不存在的目录维护清单条目、迁移逻辑与清理责任；判据本来就是需求文档，删掉比治理便宜。

**保留为历史证据，只加「已取代」标记。** 落选：三份判据记录的是当次判据版本，与当次 receipt 一一对应；没有 receipt 保留时，它们的复核价值为零。真正需要留的是决策，那在 Agent Note 里。

**用 `.mozi/artifacts/<主题>/criteria.md` 标准化，但保留 `acceptance/` 作为兼容。** 落选：两套落点就是两份真相；旧目录没有任何仍被依赖的读者。**同一份记录里的第一步就犯了同一个错**：先把判据搬进 `criteria.md`，等于换个名字重建了它。后续把判据并入 `brief.md` 的 `## 判据` 一节，见[判据并入任务简报](./2026-10-26-criteria-live-in-the-brief.md)。

**加宽检查到「`.mozi` 下不许有任何 md」。** 落选：任务简报、交接包、判据都必须落盘，按文件名判比按目录判准确。

## 后果

- **收益**：仓库少一个无人管辖的目录；判据只有一份，跟需求文档同命运；执行态文件被 Git 跟踪会当场失败，而不是等人复审。
- **代价**：`GATES.md` 的判据载体说明多两行；发布面测试多两个检查（`legacy_dir_problems`、`tracked_forbidden_artifacts`），其中后者依赖 Git，无 Git 的临时夹具树会跳过——跳过是刻意的，不猜。
- **边界**：检查判「有没有被跟踪」，判不了「这份 report 的内容是否被当成验收依据」；`.mozi/` 下不检索仍只有文字执行者。
- **对既有交付的影响**：移除提交会改动其后所有提交的 SHA。已提交的 receipt 记录的是旧 SHA，靠 `refs/backup/pre-mozi-cleanup` 仍可解析；新交付按新 SHA 记账。
- **备份引用的处置**：`refs/backup/pre-mozi-cleanup` 与 `refs/backup/pre-backpack-move` 只存在本机，不随 `clone`/`push` 传输。删除条件：确认旧 receipt 不再需要复核、背包设计稿已归档到仓库外（`../psd2ui/Tools/game-backpack/`）之后；删前先 `git bundle create` 一份或确认资产另有副本。两者都不该长期留在 `.git/refs` 里当隐形依赖。

## 验证

2026-10-26 实测：`python3 docs/mozi/scripts/check.py` 全部通过；`python3 -m unittest discover -s tests` 全绿。

反向验证：重建 `acceptance/` 目录 → `test_legacy_acceptance_dir_fails` 与仓库级用例各报「acceptance/ 仍然存在」；把一份 `-report.md` 提交进 `.mozi/artifacts/` → 报「被 Git 跟踪」；只放在磁盘不提交 → 通过（判跟踪状态，不判目录内容）。旧 SHA 可解析：`git cat-file -t 2510c82…` 返回 `commit`。
