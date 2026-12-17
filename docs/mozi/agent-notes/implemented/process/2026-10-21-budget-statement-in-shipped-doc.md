# Agent Note: 预算数值的权威位置在随技能发布的文档里

Status: implemented

## 问题

行数与 `description` 的阈值原本只写在 `tests/test_release_surface.py` 顶部常量里，技能文档被要求「引用常量、不抄数值」。这条规则成立的前提是读者能看到那个文件——而技能随 `mozi.py link` 以符号链接发布给目标项目，`tests/` 不随发布走。于是 `authoring-a-skill.md` 里写的是「阈值以 `tests/test_release_surface.py` 顶部常量为唯一权威」，目标项目的 agent 拿到一句指不到任何文件的引用：既要写技能，又量不到预算。`eval.md` 的回归集指向 `tests/routing_cases.tsv` 是同一个错——把仓库侧检查当成了发布面的一部分（该 playbook 后来在[删除 eval playbook](../simplification/2026-12-18-remove-eval-playbook.md) 中删除）。

## 决策

- 预算数值写在 `skills/mozi-mode/playbooks/authoring-a-skill.md`，随技能一起发布；`ARCHITECTURE.md` 不再重复数值，只指向那处。
- 仓库侧测试反转方向：`budget_statement_problems` 要求那份文档里出现由常量拼出的「150 行」「40 行」「200 字」，缺一条或对不上就失败。抄写不再是禁令，而是被核对的对象——一边改了另一边没跟上，`unittest` 立即红。
- 技能文档提到仓库侧检查时，必须写明它不随发布、并给出目标项目里可执行的等价做法（`authoring-a-skill.md` 第 8 步列四条自检；`eval.md` 曾给出没有回归集时的替代，该 playbook 已删除，见[删除 eval playbook](../simplification/2026-12-18-remove-eval-playbook.md)）。

## 曾考虑的替代方案

**继续只许引用常量，让技能在目标项目里「不需要知道数值」：** 落选。删掉数值后，目标项目写技能没有任何预算可依据，等于把规则替换成一句姿态。

**把数值复制进 `ARCHITECTURE.md`（同为发布面）：** 落选。发布面内部出现两份数值同样会漂移，而漂移检查只钉一处；`ARCHITECTURE.md` 只留指向，保持单一权威。

**为发布面加一份只在目标项目存在的预算文件：** 落选。目标项目要为此多维护一份分叉副本，而阈值属于技能作者，属于发布后的技能本身。

## 后果

阈值改动现在是两步：改常量、改文档数值，漏一步就失败——比「只改常量」多一次编辑，换来发布出去的数字不再是错的。技能里仍会提到 `tests/`，但只在两处显式标注「随仓库走、不随技能发布」的位置，并各自给出目标项目里的替代做法；新增文档若要提仓库侧检查，必须照这个写法。
