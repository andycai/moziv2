# Agent Note: 清单分层——managed 归上游，seeded 归目标项目

Status: implemented

## 问题

`manifest.json` 原本只有一个 `files` 数组，于是所有知识文件都被当成同一种东西：`status` 对每份都比内容，`copy` 对每份都可能报冲突。但知识层里有两类归属——`AGENTS.md`、`agent-notes/*/AGENTS.md`、`check.py` 必须与上游一致才有意义；`MEMORY.md`、`ARCHITECTURE.md`、`LESSONS.md` 的文档原文写明「归目标项目拥有，之后归你改」。把后者按前者判，目标项目只要按文档要求改过自己的记忆，`status` 就永久退出 1，门禁因此失效。

## 决策

清单升到 `3.0.0`，分两个数组：

- `managed`：上游所有。`status` 比内容，漂移即退出 1；`copy` 无条件升级到最新（目标位置被目录或符号链接占着时仍报冲突，加 `--force` 才清）。
- `seeded`：目标项目所有，只写一次。`status` 只比存在性，内容差异不算漂移；`copy` 只在缺失时写入，`--force` 才覆盖。
- 旧形态 `files`（以及 v1 的 `knowledge.copied`）仍可读，其中条目一律按 `managed` 处理：旧清单没有归属信息，少给升级比多给升级更危险。旧形态读取（后来删除，见[删除 v1 单根兼容与重复 CLI 入口](../simplification/2026-12-18-remove-v1-compat-and-cli-duplicates.md)）。

`undeclared_knowledge_files` 合并两组判漏声明；`status` 摘要行标注 `seeded 本地所有`，让「不判内容」这件事在输出里可见，而不是只在文档里。

## 曾考虑的替代方案

**保留 `files`，在条目上写 `{"path": ..., "mode": "seeded"}`：** 落选。清单条目从字符串变对象，所有读取方都要改；两个数组的形态更短，也让「有哪些 seeded」一眼可数。

**给 seeded 也判内容，只降级为警告：** 落选。警告没有失败信号，等同 `LESSONS.md` 里的 `执行者: 无`；而且判了就会有人去修，等于否定了「归目标项目所有」。

**不兼容旧清单，直接只认 `managed`/`seeded`：** 落选。清单与脚本同仓发布，本没有跨版本消费者，但保留旧形态的读取只是一行回退，能让「旧 checkout + 新清单」这类半升级状态继续可用。

## 后果

`status` 从此可以当门禁：干净目标退出 0，改写 `AGENTS.md` 退出 1，改写 `MEMORY.md` 仍退出 0。代价是 `seeded` 只比存在性——目标项目可能长期停在旧版 `ARCHITECTURE.md` 模板而无人发现；这是有意的取舍，上游不判目标项目拥有的内容。另一代价是 `copy` 对 managed 的本地改写直接覆盖，`--force` 不再是 managed 的护栏，只对 seeded 与结构冲突生效。
