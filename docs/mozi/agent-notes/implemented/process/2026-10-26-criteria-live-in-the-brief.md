# Agent Note: 判据并入任务简报，不另存文件

Status: implemented

> 取代：[删掉专装判据的 acceptance 目录](./2026-10-26-drop-acceptance-dir.md) — 部分取代：删掉 `acceptance/` 的决定不变，但「判据搬到 `.mozi/artifacts/<主题>/criteria.md`」这一步被取消，判据并回 `brief.md`

## 问题

删掉 `acceptance/` 的同一轮里，判据被搬进了 `.mozi/artifacts/<主题>/criteria.md`。那只是换了名字：

- **仓库里没有一份 brief。** `git ls-files .mozi` 只有两个 `criteria.md`，没有任何 `*-brief.md`。于是 `GATES.md` 写的「载体是需求文档本身」零实例，`criteria.md` 就是那份需求文本——需求改了，判据副本照样漂移。
- **归属比原来只是换了个位置。** `manifest.json` 只声明 `.mozi/artifacts` 这个目录；`check.py` 不管；`gate.py` 对 `judgement.path` 没有任何约束；无保留期、无所有者、每交付一份。与对 `acceptance/` 的三条指控逐字相同。
- **决策记录自己打了自己。** 同一份记录的落选方案里写着「两套落点就是两份真相」，而实现正是那个落选方案。

## 决策

- `clarify` 落盘的任务简报是唯一载体：`.mozi/artifacts/<主题>/brief.md`，判据是其中的 `## 判据` 一节。不另存 `criteria.md`。
- 五个交付的判据并回 `brief.md`；`receipt.json` 的 `judgement.path` 指向它（重命名不改内容，内容哈希不变）。
- `.mozi/` 的入库内容改为白名单，不再是黑名单：只收 `handoff/<名>.md`、`<主题>/brief.md`、`<主题>/receipt.json`。黑名单按「被删文件的确切命名」写，改名、换大小写、加后缀都能绕过，而那些命名本来没有任何文档规定。
- 任意层级名为 `acceptance` 的目录都失败，不再只判根目录。

## 曾考虑的替代方案

**保留 `criteria.md`，把它明写为第三类载体，再加机械约束（每主题至多一份、必与 receipt 同目录、有 receipt 必须有 brief）。** 落选：那是给一个多余的文件补齐治理成本，而它存在的唯一理由是这个任务本来就有一份 brief。

**继续用黑名单，只修掉 `^delivery-receipt` 的前缀错误。** 落选：修好一条还有下一条（`report.md`、`B1-REPORT.MD`、`*-findings.md`），而白名单只需要列三个有归属的路径。

**让 `gate.py` 校验 `judgement.path` 的落点（必须是 `brief.md` 或 Agent Note）。** 延后：门禁管证据一致性，不管目录规范；这条用仓库侧检查就够，放进 `gate.py` 会让它同时承担两件事。

## 后果

- **收益**：一个任务一份文档，判据跟需求同命运；`.mozi/` 的入库内容从「什么都可能」变成三类白名单；`acceptance` 换个位置也复活不了。
- **代价**：`GATES.md` 的载体说明多两句；白名单要随新的过程产物类型扩一次（是有意的摩擦）；已有两份 `criteria.md` 要迁移。
- **边界**：白名单判的是「被 Git 跟踪的路径」，判不了「brief 里那份判据写得好不好」；`brief.md` 是否真的由 `clarify` 产出，仍只有文字执行者。
- **对既有 receipt 的影响**：photocraft 的 receipt 改了 `judgement.path`，hash 不变（内容未改）。该 receipt 本身仍过不了门禁（`dispatch.B/C` 同一 worktree、`budget.fix_rounds` 超限），这是它自己的问题，另记。

## 验证

2026-10-26 实测：`python3 docs/mozi/scripts/check.py` 全部通过；`python3 -m unittest discover -s tests` 全绿；`python3 tests/usage_drill.py` 55 步通过。

反向验证：`.mozi/handoff/x.md`、`<主题>/brief.md`、`<主题>/receipt.json` 三类各自通过；`delivery-receipt-*.json`、`x/report.md`、`x/B1-REPORT.MD`、`evidence-gates/*-plan.md` 各自失败——上一版的 `^delivery-receipt` 前缀锚点永远撞不上 `.mozi/` 开头的路径，实测恒不匹配。`.mozi/acceptance/x.md` 失败。
