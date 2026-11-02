# Agent Note: 游戏开发技能独立成类，跨技能依赖改按技能名解析

Status: implemented

> 取代：[技能树引入分类层级，外来技能按 vendored 分类副本发布](2026-10-22-skill-category-layout.md) — 部分：「同分类 sibling 引用」改为按名字解析、`game` 分类并入 `mozi` 的结论作废；分类层级、平铺链接、vendored 界线不变

## 问题

`unity-mode` 与 `skynet-mode` 是游戏项目的领域增量，`photocraft` 也是游戏美术链路的工具，三者却分居 `skills/mozi/` 与 `skills/craft/`：从路径看不出归属，`mozi` 分类里混着三个只有游戏项目才用的技能。2026-10-22 并入 `mozi` 的理由是「模式技能的工作流复用本来就指向 mozi-mode」，那理由的真实形态是发布器的实现假设——`skill_dependencies` 把依赖的分类取成引用方自己的分类（`category = rel.parent.name`），于是跨分类引用在源树上被当成「引用了不存在的技能」。分类应当反映领域，不该被一条实现细节钉死。

## 决策

三个技能移到 `skills/gamedev/`（`skills/craft/` 随之消失）。发布器的依赖解析改为按技能名查落点：`skill_dependencies(rel, sources)` 返回 `(sources[name].parent.name, name)`，引用方与被引用方可以分居两类；名字解析不到时分类为 `None`，`source_skill_problems` 报「引用了不存在的技能」，与旧行为同等严格但不再依赖目录相邻。

`../<技能>/playbooks/…` 这条写法只在**发布后的平铺链接**下解析得到（目标 `skills/<技能>` 指向具体技能目录），在源树里点不开。这不新增破口：它在旧布局下同样只在平铺树下成立，源树同分类相邻只是顺带撞对了。代价体现在自检口径上——`docs/mozi/AGENTS.md` 与 `authoring-a-skill` 的「相对链接打得开」改为对该形态豁免，判定权交给 `python3 mozi.py status` 的依赖检查（目标缺依赖报 sibling 死链）。技能名是唯一键（跨分类重名已被 `skill_sources` 拒绝），所以按名解析不会歧义。

## 曾考虑的替代方案

**保持同分类，只把 `photocraft` 移进 `gamedev`。** 落选：发布器零改动、`status` 全绿，但两个模式技能仍留在 `mozi`，与「分类反映领域」的诉求相悖，用户明确否掉。

**把 `mozi-mode` 一并复制或移动进 `gamedev`。** 落选：workflow playbook 只在 `skills/mozi/mozi-mode/` 存一份是全仓库的复用前提（`core` profile 只带三个 mozi 技能，不装模式技能的机器不该多拿一份 playbook 副本）；复制则两份必然漂移。

**在 `skills/gamedev/` 下建符号链接 `mozi-mode` → `../mozi/mozi-mode`，让源树相对链接也能点开。** 落选：技能发现按目录遍历，一个指向技能目录的链接会与真身形成重名（`skill_sources` 直接报错），且链接进 git 后跨平台行为不一。

## 后果

- 收益：分类按领域重组，`mozi` 只留工作流与改进技能；发布器的依赖边以前靠目录巧合表达，现在靠显式的名字解析表达，移动技能不再需要迁移分类。
- 代价：源树里 `skills/gamedev/unity-mode/SKILL.md` 的 `../mozi-mode/…` 点不开，必须靠 `status` 判；单看文件的人容易误判为坏链接，已写进 `ARCHITECTURE.md` 与自检口径。
- 版本：`6.3.0`。已接入的目标需要重跑 `publish`——旧链接指向已不存在的 `skills/craft/photocraft` 与 `skills/mozi/unity-mode`，`publish` 开头的失效链接清理会删掉它们再按新落点重建。
