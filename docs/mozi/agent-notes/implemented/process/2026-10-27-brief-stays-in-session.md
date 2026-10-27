# Agent Note: 任务简报只在会话内，判据由 receipt 承载

Status: implemented

## 问题

任务简报一度是判据的唯一载体：`clarify` 按三条件把它写到 `.mozi/artifacts/<主题>/brief.md`，`gate.py` 的 `judgement` 指向它并逐字比对 `criteria`。三条代价逐渐显现：

- **多数交付不需要持久载体。** 一次会话能做完的任务也要先写一份文件、提交它、再取基线；写与不写的判据是「预计超过 3 个切片 / 会跨会话 / 有冲突约束」——靠估计，估错就从没写过。
- **同一份需求有了两个生命周期。** 会话里的共同理解与文件里的版本各自演进，改宽判据只能靠 `dirty-criteria` 与逐字比对事后发现；发现之前，B/C 验的是哪一版判据说不清。
- **白名单要为非交付物开一条路径。** `.mozi/` 的入库白名单本来只该收交接包与留证 receipt，却为了 brief 留了一个洞；收窄它又会撞上「文档承诺写这里」的对账，两条护栏互相拉扯。

## 决策

- 判据只在会话内，由 receipt 的 `criteria` 承载。`clarify` 确认的四样（目标、完成判据、这次不做、切片清单）写进待办清单，不产生任何文件；判据一行一条 `- c1：描述`。
- `gate.py` 的 `judgement` 变为可选：省略或写 `null` 表示没有载体，D 只核 `criteria` 与 A/B/C 记录里的 id 一一对应；给了载体（Agent Note 的决策小节、仓库内需求文档）就仍在候选提交树里读那份内容、逐字比对，并拒绝工作区未提交改动。receipt `schema` 由 2 升到 3。
- 持久载体只剩两种：跨会话交接包 `.mozi/handoff/<名>.md`（`handoff` 把四样内容写进去），以及用户要求跨会话留证的 `.mozi/artifacts/<主题>/receipt.json`。`.mozi/` 白名单收窄为这两类。
- 历史遗留的六份 `.mozi/artifacts/*/brief.md` 随本变更从 Git 跟踪里删除，内容仍在 Git 历史。两份历史 receipt 的 `judgement` 因此指向历史文件，不再指向可读文件；它们本来就过不了门禁（候选 SHA 已不是 `HEAD`，现在还会被 `schema-unsupported` 拒绝）。
- `mozi-improve` 的改进候选留在回复里；会跨会话时按 `handoff` 写进交接包，不再借任务简报的一节承载。
- `无持久载体，未过 D` 这条豁免取消：判据永远在 receipt 里，没有载体不再是省略 D 的理由。

## 曾考虑的替代方案

**保留 brief，但只在跨会话时写。** 落选：阈值靠估计，估错就是没写；而跨会话真正需要的是交接包，它已经承载环境、基线与下一步。

**把载体固定成 Agent Note。** 落选：Agent Note 有「长期影响 + 真实取舍」的门槛，多数交付达不到，强制写只会产出空壳记录，还会让「什么时候写 Note」出现第二套判据。

**保留 brief，只改文档措辞。** 落选：载体不变，白名单与文档承诺的拉扯仍在，会话内与文件两份真相也仍在。

**保留历史 brief 并在白名单里加一条 legacy 规则。** 落选：那等于给退役机制留一条仍可写入的路径，与「不作任何落盘」直接冲突；历史文件按仓库既有惯例（旧报告目录只停止写入、不删文件）改为随机制删除，内容由 Git 历史保留。

**让 `gate.py` 在多份载体之间做选择。** 落选：门禁只该判证据一致性，让它同时管目录规范会让它承担两件事，也让「哪份是权威」变成脚本的隐式规则。

## 后果

- **收益**：一个任务一份判据，判据跟会话同命运；跨会话只剩一个持久载体（交接包）；`.mozi/` 白名单少一条路径，`tracked_forbidden_artifacts` 现在会拒绝被跟踪的 `brief.md`。
- **代价**：没有载体时 D 不再能发现「取证后把 `criteria` 改宽」——这层保护本来只对文件载体成立，而 receipt 全程在会话内传递，独立性一直是**声明级**，门禁不证明记录未伪造。
- **代价**：`clarify` 不再留下可被下个会话直接读到的需求文件；跨会话必须走 `handoff`，多一步，但交接包本来就要写，信息不再重复两处。
- **边界**：`brief.md` 不再出现的判据由仓库侧测试（`tests/test_release_surface.py` 的 clarify 合同、白名单与文档落点对账）执行；目标项目拿不到这三条检查，只有 `GATES.md` 的「只在会话内」是文字执行者。
- **对既有 receipt 的影响**：`schema: 2` 的历史 receipt 现在以 `schema-unsupported` 拒绝。这是有意的版本边界：字段可省略改变了 receipt 的形态，旧证据不迁就。

## 验证

2026-10-27 实测：

```bash
python3 docs/mozi/scripts/check.py            # 全部通过
python3 mozi.py status -t .agents             # same 28、missing 0、differs 0
python3 -m unittest discover -s tests         # 全绿
python3 tests/gate_drill.py --json            # failures: []
```

反向验证：把 `clarify` 的落盘句写回 `.mozi/artifacts/<主题>/brief.md` → `brief_contract_problems` 同时报「落盘文件名」与「过程产物落点」；跟踪一份 `.mozi/artifacts/topic/brief.md` → `tracked_forbidden_artifacts` 报不在白名单；`gate.py` 收一份无 `judgement` 的 receipt → `PASS`；同一份把 `judgement` 指向改宽了判据的文件 → `bad-criteria`。
