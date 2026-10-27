# Agent Note: 模式技能复用 mozi-mode 的 playbook，不自带副本

Status: implemented

> 被取代：[技能树引入分类层级，外来技能按 vendored 分类副本发布](2026-10-22-skill-category-layout.md) — 部分：共享机制与「一起 link」前提仍然有效，技能落点与跨技能引用形态改为分类层级

## 问题

目标项目需要 unity-mode（Unity 客户端）与 skynet-mode（skynet 服务端）两个模式技能。若每个模式技能自带整套 playbook，11 份与 mozi-mode 完全相同的工作流文件就要复制三份；逐份核对，bug-fix、feature、handoff 等零领域内容，复制是纯重复——工作流的一处修正要同步三处，漂移只是时间问题。

## 决策

playbook 留在 mozi-mode 作为共享工作流库；模式技能只写薄 `SKILL.md`（触发表 + 模式增量 + 边界），触发表用 `../../mozi/mozi-mode/playbooks/<name>.md` 跨技能引用共享 playbook（分类层级见被取代标记指向的记录）。现有合同天然支持：`PLAYBOOK_LINK` 只匹配 `./playbooks/…`，跨技能链接不参与「入口↔磁盘」双向索引；`link_failures` 按 `path.parent / target` 解析 `..` 相对路径；目标项目里技能以符号链接发布，`../../mozi/mozi-mode/…` 经 sibling 链接解析。前提：mozi-mode 与模式技能必须一起 link——`mozi.py link` 按技能独立建链，单独 link 一个模式技能，其触发表全是死链。

## 执行者

`tests/test_release_surface.py` 的 `cross_skill_playbook_problems`：技能树内所有跨技能 playbook 引用必须指向本仓库存在的 `skills/<skill>/playbooks/<name>.md`；正反两向都有用例（引用不存在目标 → 失败，指向存在目标 → 通过）。

## 曾考虑的替代方案

**发布时组合：** 给 `mozi.py` 加 compose 命令，发布时把共享 playbook 与模式覆盖拼成自包含目录。落选：需要定义覆盖冲突语义并新增工具，而当前目标项目自己控制发布，sibling 耦合可接受；等模式技能要独立分发给其他团队时再启用。

**模式知识并进知识层、不拆技能：** 落选。丢失 pstack 式的显式模式切换与各自触发生效，模式增量（验证权威、易混淆场景）需要独立入口才能被单独调用。

## 后果

收益：工作流一处修、所有模式生效；模式技能在行数预算内装得下触发表与增量。代价：模式技能的发布依赖 mozi-mode 同时在位，目标侧靠「一起 link」的约定，源侧由上述检查钉住；模式技能没有本技能目录下的 playbook 时，专属流程只能以后按需在自己的 `playbooks/` 里补，届时触发表对应行改回 `./playbooks/…` 即被双向索引接管。
