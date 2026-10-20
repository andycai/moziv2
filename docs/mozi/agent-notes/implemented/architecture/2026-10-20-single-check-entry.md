# Agent Note: 把知识层合同收敛到一个可执行自检入口

Status: implemented

> 被取代：[把自检范围收窄到知识层自己拥有的那棵树](../process/2026-10-21-check-scope-knowledge-tree.md) — 部分取代：frontmatter 与清单一致性两项不再是本入口的检查项，换由 `tests/test_release_surface.py` 执行；其余决策仍然有效

## 问题

这套仓库的产品是文档契约，但没有任何东西在契约被破坏时会失败：入口文档的五条链接全部解析到不存在的路径，`LESSONS.md` 与 `ARCHITECTURE.md` 只有标题，`agent-notes/README.md` 反复声称「验证器会拒绝」，而仓库里没有验证器。文档越像规范，静默失效的代价越大——读者会把它当成事实。

## 决策

`docs/mozi/scripts/check.py` 是唯一自检入口，用标准库实现，检查五项：Markdown 相对链接可解析、`SKILL.md` 的 frontmatter 与行数预算、`manifest.json` 与实际文件双向一致、知识文件的字符预算与教训条目格式、Agent Note 的路径/状态/固定章节/取代标记。

阈值只写在脚本常量里；`README.md`、`AGENTS.md` 与各 `AGENTS.md` 只说明查什么，不复述数字。脚本随知识层发布，目标项目跑同一条命令自检，并向 `docs/mozi/` 之外保持零依赖。CI 在每次 push 与 PR 上运行它，以及 `tests/` 下对发布器与自检器自身的行为测试。

## 验证

```bash
python3 docs/mozi/scripts/check.py
python3 -m unittest discover -s tests
```

反向验证由 `tests/` 承担：断链、来源越界、容量超限、英文标题、状态与目录不符、提案期标题、归档未来日期、取代标记指向站外——每条规则都有一条会失败的用例。

## 曾考虑的替代方案

**照搬 v1 的每包自带脚本：** 落选。v1 有 `validate_lessons.py`、`lock_index.py`、`validate_context_references.py` 等十余个脚本互相引用，那套机器契约把仓库拖成了重型系统，与本仓「轻量」的定位冲突。单一入口已经覆盖了当前全部规则。

**自检器不随知识层发布：** 落选。目标项目会重新陷入「规则没有执行者」的原状，而发布面自带执行者才让这套知识在目标项目里可维护。

**只做静态 lint，不写行为测试：** 落选。发布器的幂等、冲突与 `--force` 语义无法由静态检查证明，只能靠对临时目录跑真实子进程。

## 后果

多一个脚本与一处需要维护的重复（阈值在脚本、说明在文档），换来的是每条规则都有失败信号。代价是检查只判形态与位置：决策价值、取代语义、教训是否真的有用，仍然只能由人复审，脚本不做判断，也不假装做了。

## 延后事项

没有存量 Agent Note 时，取消替关系图与归档候选分级只是提醒而非门禁；`--supersede-graph`、`--supersede-audit` 已实现为只读报告，等有记录积累后再考虑是否需要账本。
