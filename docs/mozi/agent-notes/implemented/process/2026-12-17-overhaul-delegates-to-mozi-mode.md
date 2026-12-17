# Agent Note: mozi-overhaul 不再落方案并交 mozi-mode 执行

Status: implemented

## 问题

`mozi-overhaul` 原先要求两种模式都先把方案写进文件再动手，并自带一套执行与验收流程。这带来两份成本：方案文件把一次会话内就能确定的候选变成额外文件与提交，且容易被后来者误当验收证据；执行流程与 `mozi-mode` 的 playbook、`GATES.md` 独立验收、worktree 隔离重复，两套规则随时间漂移。

## 决策

- `mozi-overhaul` 不再写方案或计划文件：直接执行模式的候选与顺序在回复与会话内说明后继续；体检/对标模式的候选清单在回复里给出后停下等确认。
- 默认直接执行交给 `mozi-mode`：`mozi-overhaul` 负责边界、真实路径、候选排序与反面核对，选定后按 `mozi-mode` 路由到 refactor / feature / bug-fix / hillclimb 等 playbook 执行，沿用其 worktree 询问与隔离、独立验收与收尾。
- `docs/mozi/AGENTS.md` 的 `.mozi/` 落盘白名单收窄到 `.mozi/handoff/<名>.md`（后加 `.mozi/run/`，见[自主长跑运行账本](./2026-12-17-autonomous-run-ledger.md)）；`manifest.json` 的 `directories` 移除报告与计划目录，只留 `.mozi/handoff` 与后加的 `.mozi/run`。

## 曾考虑的替代方案

**保留报告但只在体检模式落盘。** 不采用：直接执行模式同样需要跨会话与回退记账，真正承载跨会话的是 handoff；体检清单随确认结束，放进回复即可，不必新增持久文件。

**保留 `mozi-overhaul` 自带的执行步骤，只删报告文件。** 不采用：执行步骤与 `mozi-mode` 的 playbook、`GATES.md` 与 worktree 规则重复，继续保留会让两处规则各自演化；默认执行应复用 `mozi-mode` 的单一规程。

## 后果

- `mozi-overhaul` 任务的候选与删除账本只在会话与最终回复中；跨会话接手依赖 `mozi-mode` 的 handoff。
- `.mozi/` 落盘路径与发布目录减少，目标项目不再收到报告与计划两个空目录。
- 执行质量的风险控制集中到 `mozi-mode` 的 `GATES.md` 与独立验收，不再有两套并行描述。

## 验证

2026-12-17 实测：

```bash
grep -rnE '\.mozi/(reports|plans)' --exclude-dir=.git --exclude-dir=.worktrees . \
  | grep -v 'agent-notes/archived'                                # 无命中
tmp=$(mktemp -d) && python3 mozi.py publish -t "$tmp" --profile core --dry-run
python3 mozi.py publish -t "$tmp" --profile core                  # would create / create: …/.mozi/handoff、…/.mozi/run（2 项）
ls "$tmp/.mozi"                                                   # handoff publish.json run
```
