# Agent Note: 收拢 agent-notes 的空生命周期目录与脚手架

Status: implemented

> 取代：[让 Agent Note 成为唯一决策记录](../process/2026-10-20-agent-notes-as-sole-decision-record.md) — 部分取代：`proposed/`、`rejected/` 常驻目录与各自 `AGENTS.md` 作废；决策只落 Agent Note、不建旁路台账仍有效。

## 问题

`docs/mozi/agent-notes/` 的生命周期矩阵常驻五个目录、五份目录级 `AGENTS.md`，但 `proposed/` 与 `rejected/` 各只有一份 `AGENTS.md`、零条记录，README 自己写着「`proposed/` 与 `rejected/` 暂无存量，提案评审需要时再启用」。为「需要时再启用」的状态保留空目录、脚手架文件与发布清单条目，读者要读两套空置规范，`status` 也要维护两条永远没有内容的 managed 条目。

## 决策

删除 `proposed/`、`rejected/` 两个空目录及其 `AGENTS.md`，并从 `manifest.json` 的 `managed` 移除；把两者的操作约束与格式骨架折进 `docs/mozi/agent-notes/README.md` 的「布局与命名」与「正文骨架」两节。确需评审未交付提案时，在同一变更里新建目录与其 `AGENTS.md`，README 写明启用规则。

## 曾考虑的替代方案

**保留两个目录，只删 README 里的空置规范。** 不采用：目录与 `AGENTS.md` 仍在发布面与清单里，读者仍会进入空目录并读一份只有几条规则的局部文件。

**把五个目录级 `AGENTS.md` 全部删掉，规则全并进 README。** 不采用：`implemented/` 与 `archived/` 有真实内容且规则随目录自动生效；全部合并会让 README 继续膨胀，也削弱目录作用域的自动加载。

**不删目录，只在 README 注明「可忽略」。** 不采用：靠读者记住例外不是简化，与这次体检的方向相反。

## 后果

- `manifest.json` 的 `managed` 从 7 项减为 5 项；`docs/mozi/agent-notes/` 只剩 `implemented/` 与 `archived/` 两个生命周期目录。
- 需要 `proposed/` 或 `rejected/` 时多一步「建目录 + 建 `AGENTS.md`」，规则在 README 里可查。
- 发布出去的知识层不再携带两个空生命周期的规范。

## 验证

2026-12-18 实测：`python3 mozi.py status -t <临时目录>` 退出 0（清单与文件双向一致）；`ls docs/mozi/agent-notes/` 只剩 `AGENTS.md`、`README.md`、`archived/`、`implemented/`。
