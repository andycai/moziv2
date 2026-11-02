# Agent Note: 技能树引入分类层级，外来技能按 vendored 分类副本发布

Status: implemented

> 取代：[模式技能复用 mozi-mode 的 playbook，不自带副本](2026-10-21-mode-skills-share-playbooks.md) — 部分：共享机制与「一起 link」前提不变，技能落点与跨技能引用形态改为分类层级
> 被取代：[游戏开发技能独立成类，跨技能依赖改按技能名解析](2026-11-02-skill-category-gamedev.md) — 部分：「同分类 sibling 引用经平铺链接在源树与目标树解析到同一路径」与「`game` 分类并入 `mozi`」两条作废；分类层级、平铺链接、vendored 界线仍然有效

## 问题

skills/ 顶层平铺后技能只增不减，工作流技能（mozi-mode 及其模式技能）与外来工具技能（Unity CLI、Office 文档处理）混在同一层，无法从路径看出归属与来源；外来技能想进本仓库，又不能为它们改写上游内容——上游的 SKILL.md 行数与 description 全部超出本仓库预算，逐份改写会让每次上游同步都变成手工合并。

## 决策

技能树加一层分类目录：技能一律放 `skills/<分类>/<技能>/SKILL.md`，本期分类为 `mozi`（工作流库与模式技能）、`unity` 与 `office`（外来技能）；`game` 分类当日并入 `mozi`——模式技能的工作流复用本来就指向 mozi-mode，单独成类没有存在价值。发布器按分类发现技能，但目标上不镜像分类层级：`link` 建立的是 `skills/<技能>` → 具体技能目录的平铺链接——harness 的技能发现只扫目标 skills/ 顶层（2026-10-22 会话实测：镜像层级下的链接 `skill://` 解析不到；同日用户复核确认链接应直达具体技能目录），同分类 sibling 引用 `../<技能>/playbooks/…` 经平铺链接在源树与目标树解析到同一路径。`status`/`doctor`/`unlink` 按平铺链接名比对；旧镜像层级留下的失效链接由 `link` 开头的清理兜底。profile 仍用技能名（叶子名）：`all` 覆盖全部技能（合同强制），unity profile 并入 unity-cli、unity-pipeline、ui-ugui；office 技能进 `all`，并按用户决定（2026-10-22）并入 unity 与 skynet profile。发布版本：4.2.0 链接布局初版（镜像层级）、4.2.1 profile 扩充、4.2.2 改平铺链接并归并 game——已接入的目标需要重跑 `link`。

vendored 界线：`skills/unity/` 与 `skills/office/` 是上游技能仓库的原样副本，不改写上游内容；`tests/test_release_surface.py` 以 `VENDORED_CATEGORIES` 豁免这两个分类的行数、description 预算与发布泄漏检查（上游文档里的 `tests/` 等字面量指上游项目自己的路径），frontmatter 名一致、入口存在与相对链接完整性仍全树检查。

## 执行者

- `mozi.py` 的 `skill_sources`：技能重名（跨分类同名叶子）直接报错，分类层级缺失时 discover 为空即失败。
- `tests/test_release_surface.py` 的 `VENDORED_CATEGORIES`：预算与泄漏检查按分类豁免，夹具正反两向覆盖。

## 曾考虑的替代方案

**保留顶层平铺、兼容两种形态：** 落选。`../` 与 `../../` 两种引用形态并存会让 sibling 依赖解析出现歧义（从分类内技能指向平铺技能的相对路径取决于两侧形态），发布器要长期背负双路径逻辑，只为省一次目录移动。

**复制外来技能时改写至本仓库预算内：** 落选。7 个外来技能全部超预算（unity-cli 的 SKILL.md 628 行），改写等于 fork，上游每次更新都要重新手工合并；vendored 原样副本让「同步上游」退化为重新复制。

**目标侧仍保持平铺链接：** 落选。技能文档里的相对引用只有一份，必须同时在源树与目标树解析；镜像层级是唯一让 `../../<分类>/<技能>/` 两边都通的布局。

## 后果

收益：归属与来源在路径上可见；外来技能同步上游 = 重新复制整目录，无合并成本；模式技能共享机制原样保留。代价：目标项目的 skills/ 下出现分类子目录，已接入目标必须重跑 `link`（旧平铺链接断开后由 link 清理）；本仓库工作区（`.agents/skills/`）的技能路径从 `skills/<技能>/` 变为 `skills/<分类>/<技能>/`，依赖旧路径的会话内引用需要按新路径取。
