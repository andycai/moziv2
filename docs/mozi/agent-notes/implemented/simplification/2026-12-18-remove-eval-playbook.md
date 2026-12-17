# Agent Note: 删除 eval playbook，试触发并回 authoring-a-skill

Status: implemented

> 取代：[发布出去的东西里不留仓库侧指令](../process/2026-10-21-publish-surface-has-no-repo-paths.md) — 部分取代：其中 `eval.md` 回归集的处置随 playbook 删除作废；发布面规则与剪裁标记仍有效。
> 取代：[预算数值的权威位置在随技能发布的文档里](../process/2026-10-21-budget-statement-in-shipped-doc.md) — 部分取代：其中 `eval.md` 第 4 步的替代做法随 playbook 删除作废；预算数值权威与自检规则仍有效。

## 问题

`skills/mozi/mozi-mode/playbooks/eval.md` 要求把路由回归集写成「与技能同仓的一个数据文件」，并要求「跑一次自检……它会指出没有用例的 playbook、重复请求与指向不存在文件的用例」。仓库里没有该数据文件，也没有该自检脚本（`grep -rln 回归集` 只命中 `eval.md` 自身）；死引用 CI 的正则也抓不到它。这个 playbook 承诺的机制不存在，读者照做只会去找一个不存在的文件。

## 决策

删除 `eval.md` 与触发表对应行；把盲测要求并入 `authoring-a-skill.md` 第 9 步：改触发表时逐条盲测受影响的 playbook，请求里不出现 `playbook`、`路由`、`触发表` 等字眼，不给候选期望答案，以候选实际读到的 playbook 为准；命中与期望不一致时，先判断请求是否有歧义，再改触发表或易混淆列。

## 曾考虑的替代方案

**实现 `route_eval.py` 与回归集数据文件。** 不采用：为一个只在改触发表时偶尔使用的流程新增脚本与数据文件，且没有历史用例可迁移；盲测本身仍由人或子 agent 执行，脚本只能查用例覆盖与路径存在，判断不了路由语义。

**只删掉第 4、6 步的悬空承诺，保留 `eval.md`。** 不采用：剩余步骤与 `authoring-a-skill.md` 第 9 步的试触发重叠，留下两个入口会重新制造路由歧义。

## 后果

- 路由盲测的入口只剩 `authoring-a-skill.md` 第 9 步；playbook 从 14 个减到 13 个。
- 之前引用 `eval.md` 的两份记录已同步改写为指向本记录，不再描述一个不存在的文件。

## 验证

2026-12-18 实测：`grep -rn "eval.md" skills docs/mozi README.md USAGE.md`（排除 agent-notes）无命中；`ls skills/mozi/mozi-mode/playbooks/*.md | wc -l` = 13；触发表与 `playbooks/` 双向一致。
