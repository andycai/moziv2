# Agent Note: 目标项目自己的知识文件集中在 `docs/mozi/local/`

Status: implemented

## 问题

`seeded` 的三份知识文件（`ARCHITECTURE.md`、`MEMORY.md`、`LESSONS.md`）与 `managed` 的 `AGENTS.md`、`agent-notes/`、`scripts/` 平铺在同一个 `docs/mozi/` 根下。清单里区分得很清楚，目标项目却看不出来：它面对的是九个并列文件，要判断「哪个我该改、哪个改了会被覆盖」只能读 `manifest.json`——而那份清单在目标项目里不存在（不随发布）。实际后果是两种：改到 managed 文件上，下次 `copy` 静默覆盖；或者不敢改 seeded 文件，模板永远是模板。

## 决策

- 三份 seeded 知识文件搬进 `docs/mozi/local/`；目标项目看到一个目录就知道「这里归我改」。`docs/mozi/AGENTS.md` 的加载顺序同步改成 `local/MEMORY.md` 等相对链接，并在开头加一句归属说明。
- 根 `AGENTS.md`、`CLAUDE.md` 留在仓库根并继续属于 `seeded`：harness 只在根找入口，搬走即失效，所以「同一目录」只能覆盖知识文件，入口靠清单表达归属。
- 发布语义不变：目标相对路径仍等于仓库相对路径，`copy`/`status` 不需要路径映射。`check.py` 零改动，链接检查在源树与目标树上同时成立。
- 清单升到 `3.1.0`，新增 `retired` 数组记录退役的旧位置（`docs/mozi/ARCHITECTURE.md` 等三条）。`copy` 在发布前删掉目标上这些旧副本并计入摘要；`--dry-run` 只打印。`status` 不删文件，但把残留报到 stderr 并退出 1，提示去跑 `copy`。
- 新增两条执行者：`manifest_layer_problems` 要求 `seeded` 里 `docs/mozi/` 下的路径必须以 `docs/mozi/local/` 开头，且 `retired` 不得与现行条目重叠；`mozi.py` 三例测试钉住「旧副本被清、dry-run 不动、status 报残留」。

## 曾考虑的替代方案

**发布时剥掉 `local/` 前缀，目标侧仍是 `docs/mozi/*.md`：** 落选。目标项目因此无感迁移，但发布语义会从「路径恒等」变成「路径映射」，`status` 要显示映射后的路径、`check.py` 的链接检查要在源树与目标树之间二选一，之后每处链接都要先问「哪一侧成立」。一次性迁移成本换来永久性的概念分叉，不划算。

**只改文档说明归属、不改目录：** 落选。读者要先读文档才知道哪些文件归自己，而文档本身也在要判断的那堆文件里。

**把 `AGENTS.md`、`CLAUDE.md` 也搬进 `docs/mozi/local/`：** 落选。harness 只在仓库根找入口文件，搬走等于入口失效。

**退役旧位置时不删、只报警：** 落选。目标里会长期并存两份同名文件，agent 读到哪一份取决于加载顺序；`retired` 是明确的一次性迁移动作，删掉才是完成迁移。

## 后果

目标项目的迁移是自动的：升级后跑一次 `copy`，旧位置被清、新位置写入，`status` 回到 0；没跑 `copy` 的项目会在 `status` 上看到一条 `已退役的位置` 错误，退出 1，不会静默停在半迁移状态。代价是路径变长一处（`docs/mozi/local/LESSONS.md`），以及 `retired` 列表需要长期保留——它是幂等的，留着只是让新目标项目也能从更早的布局升上来；确认没有旧布局目标后可以清空，删掉时不需要同步任何代码。
