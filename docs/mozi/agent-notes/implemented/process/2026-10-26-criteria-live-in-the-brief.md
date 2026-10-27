# Agent Note: 判据并入任务简报，不另存文件

Status: implemented

> 取代：[删掉专装判据的 acceptance 目录](./2026-10-26-drop-acceptance-dir.md) — 部分取代：删掉 `acceptance/` 的决定不变，但「判据搬到 `.mozi/artifacts/<主题>/criteria.md`」这一步被取消，判据并入任务简报
> 被取代：[任务简报只在会话内，判据由 receipt 承载](./2026-10-27-brief-stays-in-session.md) — 部分取代：任务简报不再落盘，载体改为 receipt 的 `criteria`；「不另存判据文件」与白名单按文档承诺对账仍然有效

## 问题

删掉 `acceptance/` 的同一轮里，判据被搬进了 `.mozi/artifacts/<主题>/criteria.md`。那只是换了名字：

- **仓库里没有一份 brief。** `git ls-files .mozi` 只有两个 `criteria.md`，没有任何 `*-brief.md`。于是 `GATES.md` 写的「载体是需求文档本身」零实例，`criteria.md` 就是那份需求文本——需求改了，判据副本照样漂移。
- **归属比原来只是换了个位置。** `manifest.json` 只声明 `.mozi/artifacts` 这个目录；`check.py` 不管；`gate.py` 对 `judgement.path` 没有任何约束；无保留期、无所有者、每交付一份。与对 `acceptance/` 的三条指控逐字相同。
- **决策记录自己打了自己。** 同一份记录的落选方案里写着「两套落点就是两份真相」，而实现正是那个落选方案。

## 决策

- 原写：`clarify` 落盘的任务简报是唯一载体：`.mozi/artifacts/<主题>/brief.md`，判据是其中的 `## 完成判据` 一节（已退役，见[任务简报只在会话内](./2026-10-27-brief-stays-in-session.md)）。不另存 `criteria.md`。
- 仓库里两份 `criteria.md`（本次交付与 photocraft）重命名为同目录的 `brief.md`；photocraft 的 `receipt.json` 把 `judgement.path` 指向它，内容未改，哈希不变（`000bfae2…` 在重命名前后相同）。此前 `acceptance/` 下的三份判据是**随目录删除**的，没有并回：它们记录的是当次投递的判据版本，没有留存价值；需要留下来的决策在 Agent Note 里。
- `.mozi/` 的入库内容改为白名单，不再是黑名单：原写收三类 `handoff/<名>.md`、`<主题>/brief.md`、`<主题>/receipt.json`；现在收两类 `handoff/<名>.md` 与 `<主题>/receipt.json`。黑名单按「被删文件的确切命名」写，改名、换大小写、加后缀都能绕过，而那些命名本来没有任何文档规定。
- 任意层级名为 `acceptance` 的目录都失败，不再只判根目录。
- 原写：落点跟着统一：`clarify` 的简报固定为 `.mozi/artifacts/<主题>/brief.md`，`feature`/`review` 的引用同步，`mozi-improve` 的改进候选清单写进同一份 `brief.md` 的一节（通报已退役：简报只在会话内，候选清单留在回复或交接包里）。
- 新增对账：技能文档里承诺写入 `.mozi/` 的路径，必须被白名单接受。收紧白名单时最容易误伤正当产物——这次就差点挡掉 `clarify` 与 `mozi-improve` 的落点，而那两处在文档里已经承诺了很久。

## 曾考虑的替代方案

**保留 `criteria.md`，把它明写为第三类载体，再加机械约束（每主题至多一份、必与 receipt 同目录、有 receipt 必须有 brief）。** 落选：那是给一个多余的文件补齐治理成本，而它存在的唯一理由是这个任务本来就有一份 brief。

**继续用黑名单，只修掉 `^delivery-receipt` 的前缀错误。** 落选：修好一条还有下一条（`report.md`、`B1-REPORT.MD`、`*-findings.md`），而白名单只需要列三个有归属的路径。

**白名单只放三个固定文件名，不动 `clarify` / `mozi-improve` 的落点。** 落选：那会把两处早已承诺的正当产物判成违规；白名单与文档对账（`documented_artifact_landings`）比让文档去迁就检查更便宜。

**让 `gate.py` 校验 `judgement.path` 的落点（必须是 `brief.md` 或 Agent Note）。** 延后：门禁管证据一致性，不管目录规范；这条用仓库侧检查就够，放进 `gate.py` 会让它同时承担两件事。

## 后果

- **收益**：一个任务一份文档，判据跟需求同命运；`.mozi/` 的入库内容从「什么都可能」变成三类白名单；`acceptance` 换个位置也复活不了。
- **代价**：`GATES.md` 的载体说明多两句；白名单要随新的过程产物类型扩一次（是有意的摩擦）；已有两份 `criteria.md` 要迁移。
- **边界**：白名单**只判路径归属，不判内容**——`.mozi/handoff/b1-report.md` 或 brief 里写满 `PASS` 都能通过；它拦的是「执行态文件被当成证据入库」这一类，不是伪造。`brief.md` 是否真的由 `clarify` 产出，仍只有文字执行者。
- **这一层全是字面断言**：词表、禁止词、`.mozi/` 路径都按字面匹配，改写措辞即可绕过或误报（`推到第 6 块`、`把包提交`、`别为它单独造一份简报` 三例都实测过）。它拦的是无意漂移，不是刻意规避。
- **对账是单向的**：`documented_artifact_landings` 只判「文档承诺了但白名单不收」，不判「白名单收了但没文档承诺」，也只扫 `skills/`（`docs/` 里混着历史记录）。放宽白名单不会红，这是刻意的取舍，代价是散落在散文里的白名单副本可能漂移。
- **白名单的文字载体只在仓库侧**：`docs/mozi/AGENTS.md` 随发布走，所以它只写行为规则（不落盘、入库、不检索），不写 `.mozi/artifacts/` 只收哪两个文件名——那条是仓库侧约定，目标项目没有这个检查。代号在 `GATES.md`（随技能发布）与本文件。
- **原写：D 可被省略，但要写在报告里**：既无 brief 也无 Agent Note 时 `judgement` 无处可指，于是记 `skip: 无持久载体，未过 D`。（该豁免已取消：判据恒在 receipt 的 `criteria` 里，没有载体不是省略 D 的理由。）
- **白名单按文档承诺写**：`PROCESS_ALLOWED` 与技能文档里出现的 `.mozi/` 落点对账（`documented_artifact_landings`）。按「此刻仓库里恰好有的文件」反推时，`clarify` 与 `mozi-improve` 明写的两条路径会被判违规，而 `brief_contract_problems` 又要求 `clarify` 保留那条路径——两条护标互斥；现在 `clarify` 不产出任何 `.mozi/` 落点，对账不再互相拉扯。
- **对既有 receipt 的影响**：photocraft 的 receipt 在当次改动里把 `judgement.path` 指向重命名后的 `brief.md`。该 receipt 今天过不了门禁，首先要过的是 schema：它是 `schema: 1`，现在以 `schema-unsupported` 拒绝（判据哈希字段也已删除，见[门禁只判结构](../simplification/2026-10-27-gate-structure-only.md)）。它只剩历史证据的用途，不迁移。

## 验证

2026-10-26 实测：`python3 docs/mozi/scripts/check.py` 全部通过；`python3 -m unittest discover -s tests` 全绿；`python3 tests/usage_drill.py` 55 步通过。

反向验证（2026-10-26 当时）：`.mozi/handoff/x.md`、`<主题>/brief.md`、`<主题>/receipt.json` 三类各自通过（`brief.md` 已于 2026-10-27 退出白名单）；`delivery-receipt-*.json`、`x/report.md`、`x/B1-REPORT.MD`、`evidence-gates/*-plan.md` 各自失败——上一版的 `^delivery-receipt` 前缀锚点永远撞不上 `.mozi/` 开头的路径，实测恒不匹配。`.mozi/acceptance/x.md` 失败。
