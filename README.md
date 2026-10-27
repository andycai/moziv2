# 墨子 v2

给编码 agent 的轻量工作流加一层可执行的知识体系：一个工作流库、一个改进技能、两个模式技能，加上 vendored 的 Unity/Office 技能与驱动 PhotoCraft 的 craft 技能；十三个 playbook、四份知识文件、两层决策记录。

发布器只有四条命令：`link`（技能符号链接）、`copy`（知识层真实副本）、`status`（唯一只读门禁）、`unlink`（回收链接）。

完整接口、逐条示例与故障排查见 [USAGE.md](docs/USAGE.md)。

```bash
python3 mozi.py status -t <目标目录>                          # 只读门禁：清单、源技能树、目标链接、知识层
python3 mozi.py link   -t <目标目录> --profile core           # 技能 → <目标>/skills/，符号链接
python3 mozi.py copy   -t <目标目录>                          # 知识层 → 目标：managed 升版并打印 overwrite:，seeded 存在即跳过
python3 mozi.py status -t <目标目录> --format json            # 机器可读，可当 CI 门禁
python3 mozi.py unlink -t <目标目录>                          # 只解除指向本 checkout 的链接
```

发布命令都支持 `--dry-run`；`link` 支持 `--force`（覆盖目标里与源不一致的条目）；`unlink` 只解除指向本 checkout 的符号链接。

## profile 与升级策略

`manifest.json` 的 `profiles` 决定 `link` 发布哪些技能：`core`（最小接入）、`engineering`（+ 代码库改进）、`unity`、`skynet`、`photocraft`、`all`。技能依赖共享的 `mozi-mode`，profile 定义缺了它由 `status` 与 `link --profile` 一起报错。

`copy` 的升级策略按归属分成两个开关：`--managed` 与 `--seeded`，各取 `fail` / `preserve-local` / `overwrite`。默认值就是归属本身：managed 归上游，默认 `overwrite`，覆盖时逐条打印 `overwrite:`；seeded 归目标项目，存在即跳过，默认 `preserve-local`，上游模板已变时打印 `stale:`——这是唯一能让目标看见模板演进的信号，重装用 `--seeded=overwrite`。

`manifest.json` 分两层：`managed` 归上游所有（`docs/mozi/AGENTS.md`、`agent-notes/README.md`），`status` 比内容；`seeded` 归目标项目所有（`AGENTS.md`、`CLAUDE.md`、`docs/mozi/local/` 下的六份文件），`status` 只比存在性。seeded 条目里的 `<!-- seed:cut -->` 块是上游专有的具体条目与仓库侧命令，`copy` 发布时剪掉；标记不配对时 `copy` 报错，不写入半份。

`directories` 列出发布后目标上必须存在的目录，当前只有 `.mozi/handoff`。`copy` 用 `mkdir -p` 建出来并计入摘要，`status` 把缺失或被文件占着报成漂移。目录内容归目标项目所有——上游只保证目录存在，不比内容、不清理。

目标目录按 harness 选：Claude Code 用 `-t .claude`，其余 harness（含 pi）用 `-t .agents`。

## 怎么验证

本仓库**没有测试目录，也没有自检脚本**。可复跑的回归只有三条：

```bash
grep -rn "check\.py\|gate\.py\|tests/" docs skills/mozi README.md   # 不该再有指向已删机制的死引用
python3 -m py_compile mozi.py                                        # 发布器语法
T=$(mktemp -d) && python3 mozi.py link -t "$T" --profile core \
  && python3 mozi.py copy -t "$T" && python3 mozi.py status -t "$T"  # 发布链端到端
```

改动必须在回复里附上这三条的真实输出。`status` 顺带判清单与文件的双向一致：`docs/mozi/` 下漏声明或清单里多声明都会退出 1。

## 目录

| 路径 | 作用 |
| --- | --- |
| `skills/<分类>/<技能>/` | 技能树：一层分类目录（mozi、unity、office、craft），发布为目标 `skills/<技能>` 的平铺链接 |
| `skills/mozi/mozi-mode/` | 工作流库：路由、原则、13 个 playbook、`GATES.md`（交付证据合同）、`PARALLEL.md`（并行切片） |
| `skills/mozi/mozi-improve/` | 代码库改进：架构与质量/对标两条 lens 列候选，确认后按切片执行 |
| `skills/craft/photocraft/` | 驱动 PhotoCraft：无头转换与批处理、引擎命令、控制通道与截图、MCP |
| `AGENTS.md` / `CLAUDE.md` | 代理入口（seeded：目标项目拿到后归自己） |
| `docs/mozi/` | 知识层：AGENTS（代理入口）与 `agent-notes/`，归上游所有 |
| `docs/mozi/local/` | 目标项目自己的知识库：USER、MEMORY、ARCHITECTURE、LESSONS，只写一遍，之后归目标项目改 |
| `docs/mozi/agent-notes/` | 决策记录：`{lifecycle}/{class}/yyyy-mm-dd-<slug>.md` |
| `mozi.py` | 发布器：`status` / `link` / `copy` / `unlink` |
| `.pi-lens.json` | 把 vendored 的 `skills/unity`、`skills/office` 排除在诊断之外 |

## 设计取向

**宁缺毋滥，规则要有执行者。** 能用类型或一条可复跑命令钉住的规则，不留成文字。

本版本删掉了三样曾经很重的东西，理由记在 Agent Note 里：

- `tests/`（6 078 行）——约一半在钉文档措辞，改了措辞就红，行为没变也红。
- `gate.py`（1 047 行）——它自己声明的保证是「声明级」，交付的证据是回复里的文字，不需要一个解析器。
- `check.py`（486 行）——它判的目录结构已被收成两层，其中 `notes-candidates` 按构造永不触发。

代价写在同一处：发布器不再有回归网，文档漂移不再有检测器。这两条是明知的取舍，不是遗漏。
