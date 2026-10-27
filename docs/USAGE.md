# 墨子（mozi）使用指南

面向两类人：把墨子接入自己项目的人，和在本仓库里维护墨子的人。全文命令都能直接复制执行。

一句话：`link` 把技能发布成符号链接（源码只有一份，改源头即生效），`copy` 把知识层发布成真实副本（目标项目拥有并改写），`status` 是唯一的只读门禁，`unlink` 回收链接。

> 本文终端输出取自一次真实运行（macOS，Python 3.14）。两个绝对路径前缀缩写成 `<墨子>`（本仓库 checkout）与 `<目标>`（目标目录），除此之外逐字保留，包括退出码。

## 0 概念模型

墨子发布两类东西，规则相反，混起来就会丢工作：

| | 技能（skills） | 知识层（knowledge） |
| --- | --- | --- |
| 发布方式 | 符号链接 `<目标>/skills/<技能>` | 真实文件副本，落在 `<目标>/` 下的仓库相对路径 |
| 源码份数 | 只有一份（`skills/<分类>/<技能>/`），改源头即生效 | 每个项目一份自己的副本 |
| 归属 | 上游（本仓库） | 目标项目 |
| `status` 怎么判 | 链接是否指向本 checkout：`same / missing / foreign / broken` | managed 比内容（`same / differs`），seeded 只比存在性 |
| `copy` 默认怎么升 | `link` 重建链接 | managed 覆盖并打印 `overwrite:`；seeded 存在即跳过 |
| 想改内容 | 改 `skills/` 源树 | 直接改目标项目里的副本 |

三条贯穿全部命令的约定：

1. **一条命令只做一件事。** 四条命令互相独立，必须分开调用。
2. **退出码只有三种。** `0` 通过；`1` 发现违规或漂移（可修）；`2` 用法错误（参数、清单结构、版本号）。
3. **`-t/--target` 是目标目录，不是项目根。** Claude Code 用 `-t .claude`，其余 harness（含 pi）用 `-t .agents`。技能落到 `<目标>/skills/`，知识落到 `<目标>/docs/mozi/`。

前置条件：Python ≥ 3.10（`mozi.py` 使用 `X | None` 注解）、能跑 `git`（并行切片隔离需要）。

## 1 五分钟接入

```bash
git clone <墨子仓库> ~/tools/mozi          # 拿到 checkout，之后所有命令都用它的绝对路径
cd ~/code/my-project                        # 你的项目
python3 ~/tools/mozi/mozi.py link   -t .agents --profile core
python3 ~/tools/mozi/mozi.py copy   -t .agents
python3 ~/tools/mozi/mozi.py status -t .agents   # 期望退出码 0
```

`link` 与 `copy` 的真实输出：

```text
link: <目标>/.agents/skills/mozi-mode -> <墨子>/skills/mozi/mozi-mode
done: 链接 1 项，跳过 0 项

create: <目标>/.agents/.mozi/handoff
copy: <墨子>/docs/mozi/AGENTS.md -> <目标>/.agents/docs/mozi/AGENTS.md
copy: <墨子>/docs/mozi/agent-notes/README.md -> <目标>/.agents/docs/mozi/agent-notes/README.md
copy: <墨子>/AGENTS.md -> <目标>/.agents/AGENTS.md
copy: <墨子>/CLAUDE.md -> <目标>/.agents/CLAUDE.md
copy: <墨子>/docs/mozi/local/USER.md -> <目标>/.agents/docs/mozi/local/USER.md
copy: <墨子>/docs/mozi/local/ARCHITECTURE.md -> <目标>/.agents/docs/mozi/local/ARCHITECTURE.md
copy: <墨子>/docs/mozi/local/MEMORY.md -> <目标>/.agents/docs/mozi/local/MEMORY.md
copy: <墨子>/docs/mozi/local/LESSONS.md -> <目标>/.agents/docs/mozi/local/LESSONS.md
copy: <墨子>/docs/mozi/local/UNITY-GUIDE.md -> <目标>/.agents/docs/mozi/local/UNITY-GUIDE.md
copy: <墨子>/docs/mozi/local/SKYNET-GUIDE.md -> <目标>/.agents/docs/mozi/local/SKYNET-GUIDE.md
done: 拷贝 10 项，跳过 0 项，创建目录 1 项
```

`status`：

```text
$ python3 ~/tools/mozi/mozi.py status -t .agents
profile: core（version 6.0.0，schema 6）
status: same 11、missing 0、differs 0、foreign 0、broken 0
        seeded 本地所有：8 项只比存在性，改内容不算漂移
```

接入后的目标树：

```text
<目标>/
├── AGENTS.md                     # seeded 模板（已剪掉上游专有片段）
├── CLAUDE.md                     # seeded 模板
├── skills/
│   └── mozi-mode -> <墨子>/skills/mozi/mozi-mode
├── docs/mozi/
│   ├── AGENTS.md                 # managed：代理入口
│   ├── agent-notes/README.md     # managed：决策记录规范
│   └── local/                    # seeded：USER / MEMORY / ARCHITECTURE / LESSONS / UNITY-GUIDE / SKYNET-GUIDE
└── .mozi/
    └── handoff/                  # 交接文件落盘处（内容归目标项目）
```

目标目录按 harness 选：

| harness | 命令里的 `-t` | 技能可见位置 |
| --- | --- | --- |
| Claude Code | `.claude` | `.claude/skills/` |
| pi、Codex 等其余 harness | `.agents` | `.agents/skills/` |

## 2 命令参考

`python3 mozi.py --help` 打印命令清单与易错开关；`python3 mozi.py <命令> --help` 打印该命令的参数。脚本以自身所在目录为源，因此在任意 cwd 下都能执行。

| 命令 | 作用 |
| --- | --- |
| `status -t <目标> [--format json]` | 只读门禁：清单与文件双向一致、源技能树、目标链接与 sibling 死链、知识层漂移、当前 profile |
| `link -t <目标> [--profile <名>] [--force]` | 建技能符号链接；`--profile` 只链接该 bundle 并清掉 profile 外的本 checkout 链接 |
| `copy -t <目标> [--managed|--seeded <策略>] [--strategy <策略>] [--force]` | 发布知识层：managed 升级、seeded 只补缺、`directories` 建目录 |
| `unlink -t <目标>` | 只删指向本 checkout 的技能符号链接 |

通用参数：

| 参数 | 含义 |
| --- | --- |
| `-t, --target` | 必填。目标目录；`link`/`copy` 会创建它，`status` 只读、不创建 |
| `--dry-run` | 只打印将要做的动作，不落盘 |
| `--format` | `status` 的输出格式：`text`（默认）或 `json` |

`status` 是唯一的只读判定入口：它同时报漂移与「下一步跑什么」（`next:` 行）。有漂移、漏声明或源技能树不合规时退出 1。

### 2.1 升级策略

`copy` 的两个开关按归属分开，默认值就是归属本身：

| 策略 | `--managed`（默认 `overwrite`） | `--seeded`（默认 `preserve-local`） |
| --- | --- | --- |
| `fail` | 目标内容与源不同即失败 | 目标已存在即失败 |
| `preserve-local` | 保留目标内容并打印 `keep:` | 保留目标内容；上游模板变了打印 `stale:` |
| `overwrite` | 用上游版本覆盖，逐条打印 `overwrite:` | 用上游模板覆盖 |

`--strategy` 是同时设定两组的简写，与分组开关取值不同时报用法错误（`2`），不让其中一个静默胜出。`--force` 是 `--strategy=overwrite` 的别名。

`stale:` 是「上游模板已演进」的唯一信号——`status` 对 seeded 只比存在性，不看内容。要重装模板用 `--seeded=overwrite`。

### 2.2 profile

`manifest.json` 的 `profiles` 决定 `link` 发布哪些技能，定义见 [§4](#4-manifestjson-完整字段)。当前六个：`core`（最小接入）、`engineering`（+ 代码库改进）、`unity`、`skynet`、`photocraft`、`all`。

`link --profile` 校验三条：引用的技能存在；有共享 playbook 依赖的技能其依赖同组；`all` 覆盖全部技能。不指定 profile 时链接全部技能，并保留目标上已有的其它链接。

## 3 场景手册

### 3.1 日常门禁

```bash
python3 ~/tools/mozi/mozi.py status -t .agents            # 人读
python3 ~/tools/mozi/mozi.py status -t .agents --format json   # CI 消费
```

`--format json` 输出同样的判定：技能与知识层逐项状态、归属（`linked`/`managed`/`seeded`）、失效链接、当前 profile、`actions` 建议动作、`exit_code`。

### 3.2 升级到新的墨子版本

```bash
cd ~/tools/mozi && git pull
python3 mozi.py link -t <目标> --profile <你的 profile>
python3 mozi.py copy -t <目标>
python3 mozi.py status -t <目标>
```

`managed` 文件会被上游版本覆盖并逐条打印 `overwrite:`；`seeded` 已存在即跳过，模板变了打印 `stale:`。本地对 managed 的改动若想保留，先手工合并，或加 `--managed=preserve-local`。

### 3.3 本地改了 managed 文件

`status` 会把它报成 `differs`（退出 1）。三种处理：不要这些改动（跑 `copy` 覆盖）；要这些改动（先合到上游再发布）；暂时保留（`--managed=preserve-local`，`status` 会一直红着，这是有意的）。

### 3.4 修漂移

| 症状 | 处理 |
| --- | --- |
| `missing` | 跑 `copy`（知识层）或 `link`（技能） |
| `differs` | 跑 `copy`，或按 §3.3 决定保留 |
| `foreign` | 目标位置被非普通文件占着；移走占用后重跑 |
| `broken` | 链接指向已不存在的路径；`link` 会自动清理失效链接 |
| `dead_links` | 技能引用了 `../<技能>/playbooks/`，但那个技能没发布；补进 profile |

### 3.5 解除接入

```bash
python3 ~/tools/mozi/mozi.py unlink -t .agents
```

只删指向本 checkout 的技能符号链接，别的一律不碰。知识层副本归目标项目所有，要删得自己删。

## 4 `manifest.json` 完整字段

```json
{
  "schema": 6,
  "version": "6.0.0",
  "profiles": { "core": ["mozi-mode"] },
  "managed": ["docs/mozi/AGENTS.md", "docs/mozi/agent-notes/README.md"],
  "seeded": ["AGENTS.md", "docs/mozi/local/USER.md"],
  "directories": [".mozi/handoff"]
}
```

| 字段 | 含义 |
| --- | --- |
| `schema` | 清单结构版本（整数） |
| `version` | 发布版本（`x.y.z`） |
| `profiles` | 技能 bundle：名字 → 技能名数组。`all` 必须覆盖全部技能 |
| `managed` | 上游所有的条目：`status` 比内容，`copy` 默认覆盖 |
| `seeded` | 目标项目所有的条目：`status` 只比存在性，`copy` 只补缺 |
| `directories` | 发布后目标上必须存在的目录；内容归目标项目，不比、不清理 |

条目可以是文件或目录（目录按整棵树展开，跳过隐藏文件）。`managed`/`seeded` 与 `directories` 不得重叠，条目不得重复，路径必须是仓库内相对路径。

`seeded` 条目里的 `<!-- seed:cut -->` 与 `<!-- /seed:cut -->` 之间的内容是上游专有的（具体条目、仓库侧命令），`copy` 发布时剪掉。标记不配对时 `copy` 报错，不写半份。

## 5 知识层怎么用（代理侧）

### 5.1 加载顺序

`docs/mozi/AGENTS.md` 规定：`local/USER.md` → `local/MEMORY.md` → `local/ARCHITECTURE.md` → `local/LESSONS.md`。

`local/` 归目标项目所有（`copy` 只写一遍）；`local/` 之外的 `docs/mozi/` 归上游所有，下次升级会被覆盖。

### 5.2 Agent Notes（决策记录）

完整规范见 [`agent-notes/README.md`](mozi/agent-notes/README.md)。要点：

- 路径是 `{lifecycle}/{class}/yyyy-mm-dd-<slug>.md`：生命周期分 `proposed` / `implemented` / `rejected` / `archived`，分类分 `feature` / `bug-fix` / `simplification` / `architecture` / `process` / `testing`。
- 必需四节：`## 问题`、`## 决策`、`## 曾考虑的替代方案`、`## 后果`。
- 写入门槛：同一变更最多新增一条记录，已有同类记录时改写它；普通实现、测试增补与无取舍的跨文件修改不建记录。
- 归档的处置权归人；候选条件与执行者见 README 的「归档与删除」。

### 5.3 `LESSONS.md` 条目

格式：`- [YYYY-MM-DD｜来源] **简要标题：** 发生了什么 -> 正确做法 ｜ 执行者: <check|test|type|doc|无>`。

执行者按可靠性从高到低：`check` > `test` > `type` > `doc` > `无`。规则的强度由执行者决定，不由措辞决定。**本仓库删掉了自检脚本与测试目录，所以 `check` 与 `test` 两级当前不可达**，能用的最高一级是 `type` 与可复跑命令。

条目上限 15 条、单条 200 字。同一条教训第二次复发，把执行者往上抬一级；抬不上去就承认它实际上没人执行。

### 5.4 自检

本仓库没有自检脚本。改完知识层按四条逐项核，并把命令与输出写进回复：相对链接打得开；`docs/mozi/` 下的知识文件都在清单里声明（`status` 双向判）；Agent Note 的路径与四个固定章节；`LESSONS.md` 的条目格式与容量。

## 6 技能怎么用（代理侧）

### 6.1 技能清单

| 技能 | 作用 |
| --- | --- |
| `mozi-mode` | 工作流库：路由、原则、13 个 playbook、`GATES.md`（交付证据合同）、`PARALLEL.md`（并行切片） |
| `mozi-improve` | 代码库改进：架构与质量/对标两条 lens 列候选，确认后按切片执行 |
| `unity-mode` / `skynet-mode` | 薄模式技能：复用 mozi-mode 的 playbook，只叠加领域增量 |
| `unity-cli` / `unity-pipeline` / `ui-ugui` | Unity 编辑器与 uGUI 操作（vendored） |
| `docx` / `pdf` / `pptx` / `xlsx` | 办公文档读写（vendored） |
| `photocraft` | 驱动 PhotoCraft：无头转换、引擎命令、控制通道、MCP |

`skills/unity/`、`skills/office/` 是上游技能仓库的原样副本，不改写上游内容；`.pi-lens.json` 把它们排除在诊断之外。

### 6.2 一次任务的最小流程

读 `mozi-mode/SKILL.md` 的触发表 → 路由到恰好一个 playbook → 把该 playbook 的步骤**原文**复制进待办清单 → 执行，跳过项标 `skip: <理由>` → 按 `GATES.md` 定档并派发非作者角色 → 报告带候选 SHA 与各段结果。

### 6.3 13 个 playbook

`bug-fix`、`feature`、`investigate`、`review`、`hillclimb`、`refactor`、`handoff`、`session-pickup`、`commit`、`correct`、`eval`、`authoring-a-skill`、`clarify`。

两份按需规程在技能根目录：`GATES.md`（交付证据）与 `PARALLEL.md`（并行切片）。

## 7 交付证据

合同全文见 `skills/mozi/mozi-mode/GATES.md`（32 行）。要点：

| 段 | 谁做 | 带回什么 |
| --- | --- | --- |
| A 自测 | 作者 | 先红后绿的**同一命令**、逐条判据结果、基线与交回 SHA |
| B 验收 | 父级派发的非作者 agent | 每条判据 `PASS/FAIL/BLOCKED` + 命令与输出，另加一项边界或反向检查 |
| C 审查 | 另一个非作者 agent | `coverage`、`residual_risk`；finding 带位置、根因、影响、严重度、处置 |
| D 报告 | 作者 | 把 A/B/C 的结果与缺口写进回复 |

默认档由交付范围推出：只改 `.md` → `minimal`（只需 A），否则 `acceptance`（A+B）。高于默认档随时可以；低于必须写 `downgrade_by`。

**没有脚本，没有 receipt。** D 段就是回复里的文字。独立性是声明级——报告里不得写成已核实。

并行切片的隔离用四条 git 命令，规程见 `skills/mozi/mozi-mode/PARALLEL.md`：

```bash
mkdir -p .worktrees && printf '*\n' > .worktrees/.gitignore      # 先忽略容器，再建切片
git worktree add -b mozi-<id> .worktrees/<id> <基线SHA>
git -C .worktrees/<id> status --porcelain -uall                   # 空才开工
git worktree remove .worktrees/<id> && git branch -d mozi-<id>    # 交付后清理
```

`git worktree remove` 会静默删掉切片里的**被忽略文件**（构建产物、`.env`、本地缓存）。清理前先跑 `git -C .worktrees/<id> status --porcelain --ignored` 归档。未验收、未合入或要保留的现场不删。

## 8 故障排查

| 症状 | 原因与处理 |
| --- | --- |
| `status` 退出 2 | 用法错误：参数、清单结构或版本号。看 stderr 的 `error:` 行 |
| `status` 报 `未声明的知识文件` | 清单漏声明该文件，补进 `managed`/`seeded`，或删除该文件 |
| `status` 报 `profile ... 依赖 ... 未包含` | 该技能引用了 `../<技能>/playbooks/`，但 profile 没含那个技能 |
| `link` 后技能不可见 | 目标 `skills/` 里应是**平铺**链接；镜像层级解析不到 |
| `copy` 报 `seed:cut 标记不配对` | 检查 `<!-- seed:cut -->` 与 `<!-- /seed:cut -->` 是否成对 |
| 目标上有旧版本残留文件 | 本版本不再有 `retired` 清理机制，需手工删除 |
| 从 5.x 升级上来 | `doctor`/`migrate` 已删除；用 `status` 代替 `doctor`，迁移按 §3.2 手工做 |

## 9 速查表

```bash
python3 mozi.py status -t <目标> [--format json]        # 只读门禁，退出 1 = 有漂移
python3 mozi.py link   -t <目标> --profile <名>          # 技能 → <目标>/skills/（符号链接）
python3 mozi.py copy   -t <目标>                         # 知识层 → 目标（managed 覆盖，seeded 补缺）
python3 mozi.py unlink -t <目标>                         # 只删指向本 checkout 的链接
```

| 我想 | 命令 |
| --- | --- |
| 看会不会有改动 | 加 `--dry-run` |
| 覆盖目标对 managed 的改动 | `--managed=overwrite`（默认） |
| 保留目标对 managed 的改动 | `--managed=preserve-local` |
| 重装 seeded 模板 | `--seeded=overwrite` |
| 冲突即失败（CI 用） | `--managed=fail` 或 `--seeded=fail` |

## 10 设计边界（不做什么）

- **不做一次装完。** 四条命令各做一件事，没有 `install` 聚合命令。
- **不做版本迁移工具。** `migrate`、`retired`、`min_compatible` 已删除；升级按 §3.2 手工做，旧文件手工删。
- **不做交付证据门禁。** 没有 receipt、没有 `gate.py`；证据写在回复里。
- **不做自检脚本。** 没有 `check.py`、没有 `tests/`；改完按 §5.4 的四条核。
- **不做自动归档。** 只有条数上限会指出积压，处置权归人。
- **不改写 vendored 上游技能。** `skills/unity/`、`skills/office/` 是原样副本。
- **不替目标项目决定 `.gitignore`。**
