# Agent Note: 任务简报不再落盘

Status: implemented

> 部分取代：[mozi-overhaul 两种模式都先落方案](2026-12-01-overhaul-report-first.md) — 白名单不再是只有交接包与 receipt 两类：`.mozi/reports/` 收 mozi-overhaul 的方案（方案不是判据，不改变本记录「brief 不落盘」的结论）。

## 问题

任务简报原先是判据的唯一载体：`clarify` 按三条件把它写到 `.mozi/artifacts/<主题>/brief.md`，`gate.py` 的 `judgement` 指向它并逐字比对 `criteria`。同时存在三条代价：

- **多数交付不需要持久载体。** 一次会话能做完的任务也要先写文件、提交、再取基线；写与不写的判据是「预计超过 3 个切片 / 会跨会话 / 有冲突约束」——靠估计，估错就等于没写过。
- **同一份需求有两个版本。** 会话里的共同理解与文件里的版本各自演进，改宽判据只能靠 `dirty-criteria` 事后发现。
- **白名单为非交付物开了一条路径。** `.mozi/` 的入库白名单本来只该收交接包与留证 receipt，却为 brief 留了一个洞。

## 决策

- `clarify` 确认的四样（目标、完成判据、这次不做、切片清单）写进待办清单，**不产生任何文件**；判据一行一条 `- c1：描述`。跨会话时由 `handoff` 把同一份内容写进交接包——交接包是它唯一的持久载体。
- `.mozi/` 入库白名单收窄为两类：`.mozi/handoff/<名>.md` 与 `.mozi/artifacts/<主题>/receipt.json`。被跟踪的 `brief.md` 由 `tracked_forbidden_artifacts` 拒绝。
- 六份历史 `.mozi/artifacts/*/brief.md` 随本变更退出 Git 跟踪，内容留在 Git 历史。两份历史 receipt 因此不再指向可读文件；它们本来就过不了门禁（候选 SHA 已不是 `HEAD`）。
- `mozi-improve` 的改进候选留在回复里；会跨会话时按 `handoff` 写进交接包，不借任务简报的一节承载。
- **判据载体改为已入库的持久文档**：Agent Note 的决策小节或仓库内需求文档。`gate.py` 的 `judgement` 仍必填、receipt `schema` 仍为 2——变的只是载体从「每次易手的 brief」换成「本来就要入库的记录」；逐字比对、候选树约束与 `dirty-criteria` 一律不变。确实没有载体时仍记 `skip: 无持久载体，未过 D`。

## 曾考虑的替代方案

**一并把 `judgement` 改为可选（receipt `schema` 升到 3）。** 落选：那会顺带削弱「取证后把判据改宽」这层保护，属于门禁合同变更，超出「删掉 brief 落盘」的范围；真要放宽应单独决策。

**保留 brief，只在跨会话时写。** 落选：阈值靠估计，估错就是没写；跨会话真正需要的是交接包，它已经承载环境、基线与下一步。

**把载体固定成 Agent Note。** 落选：Agent Note 有「长期影响 + 真实取舍」的门槛，多数交付达不到；强制写只会产出空壳，还会让「何时写 Note」出现第二套判据。所以载体是「Agent Note 或仓库内需求文档」二选一。

**在 `.mozi/` 白名单里给 brief 留一条 legacy 规则。** 落选：那等于给退役机制留一条仍可写入的路径，与「不产生任何文件」直接冲突。

## 后果

- **收益**：一个任务一份判据，判据跟载体同命运；跨会话只剩一个持久载体（交接包）；`.mozi/` 白名单少一条路径。
- **代价**：小任务的判据不再有文件副本，跨会话必须走 `handoff`，多一步；但交接包本来就要写，信息不再重复两处。
- **代价**：载体从「clarify 顺手写的一份短文件」变成「必须已存在的正式记录」，没有 Agent Note 也没有需求文档的交付要用 `skip: 无持久载体，未过 D` 如实记账，不能宣称已过 D。
- **边界**：`brief.md` 不再出现的判据由仓库侧测试执行（clarify 合同、白名单、文档落点对账）；目标项目拿不到这三条检查，只有 `GATES.md` 的「只在会话内」是文字执行者。

## 验证

2026-10-27 实测：

```bash
python3 docs/mozi/scripts/check.py            # 全部通过
python3 mozi.py status -t .agents             # same 28、missing 0、differs 0
python3 -m unittest discover -s tests         # 全绿
python3 tests/gate_drill.py --json            # failures: []
```

反向验证：把 clarify 的落盘句写回 `.mozi/artifacts/<主题>/brief.md` → `brief_contract_problems` 同时报「落盘文件名」与「过程产物落点」；跟踪一份 `.mozi/artifacts/topic/brief.md` → `tracked_forbidden_artifacts` 报不在白名单；文档承诺写 `brief.md` → `documented_artifact_landings` 报白名单不收。
