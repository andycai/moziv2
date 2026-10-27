# 墨子（mozi）使用指南

面向两类人：把墨子接入自己项目的人，和在本仓库里维护墨子的人。全文的命令都能直接复制执行。

一句话：`link` 把技能发布成符号链接（源码只有一份，改源头即生效），`copy` 把知识层发布成真实副本（目标项目拥有并改写），`status`/`doctor` 判漂移，`migrate` 只读预览升级，`unlink` 回收链接。

- 首次接入：[§1 五分钟接入](#1-五分钟接入)
- 命令查参数：[§2 命令参考](#2-命令参考mozipy)
- 想看完整流程：[§3 场景手册](#3-场景手册)
- 出了错：[§9 故障排查](#9-故障排查)
- 需要跑的证据：[§8 自检与 CI](#8-自检与-ci)

> 本文所有终端输出取自一次真实运行（macOS，Python 3.14）。为可读性把两个绝对路径前缀缩写成 `<墨子>`（本仓库 checkout）与 `<目标>`（目标目录）；除此之外逐字保留，包括退出码。**省略的行用 `...` 标出**，没有标 `...` 的地方就是完整输出。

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

1. **一条命令只做一件事。** 六条命令互相独立，必须分开调用；没有 `mozi.py install` 这种一次做完的捷径。
2. **退出码只有三种。** `0` 通过；`1` 发现违规或漂移（可修）；`2` 用法错误（参数、清单结构、版本号）。
3. **`-t/--target` 是目标目录，不是项目根。** Claude Code 用 `-t .claude`，其余 harness（含 pi）用 `-t .agents`。技能落到 `<目标>/skills/`，知识落到 `<目标>/docs/mozi/`。

前置条件：Python ≥ 3.10（`mozi.py` 运行时使用 `X | None` 注解）、能跑 `git`（`worktree.py` 与 `gate.py` 需要）、`bash`（本文示例）。

## 1 五分钟接入

```bash
git clone <墨子仓库> ~/tools/mozi          # 拿到 checkout，之后所有命令都用它的绝对路径
cd ~/code/my-project                        # 你的项目
python3 ~/tools/mozi/mozi.py link   -t .agents --profile core
python3 ~/tools/mozi/mozi.py copy   -t .agents
python3 ~/tools/mozi/mozi.py status -t .agents   # 期望退出码 0
python3 ~/tools/mozi/mozi.py doctor -t .agents   # 期望退出码 0
```

`link` 的真实输出（`<目标>` 下此时还没有 `skills/`）：

```text
link: <目标>/.agents/skills/mozi-mode -> <墨子>/skills/mozi/mozi-mode
done: 链接 1 项，跳过 0 项
```

`copy` 首次运行会逐条打印 `copy: 源 -> 目标`（共 16 条，此处省略中间行）：

```text
create: <目标>/.agents/.mozi/artifacts
create: <目标>/.agents/.mozi/handoff
copy: <墨子>/docs/mozi/AGENTS.md -> <目标>/.agents/docs/mozi/AGENTS.md
...
copy: <墨子>/docs/mozi/local/SKYNET-GUIDE.md -> <目标>/.agents/docs/mozi/local/SKYNET-GUIDE.md
done: 拷贝 16 项，跳过 0 项，创建目录 2 项
```

`status` 与 `doctor`：

```text
$ python3 ~/tools/mozi/mozi.py status -t .agents
profile: core（version 5.0.0，schema 5）
status: same 17、missing 0、differs 0、foreign 0、broken 0
        seeded 本地所有：8 项只比存在性，改内容不算漂移

$ python3 ~/tools/mozi/mozi.py doctor -t .agents
OK   清单: schema 5，version 5.0.0，profile all/core/engineering/photocraft/skynet/unity
OK   源技能: 12 个技能可发布
OK   目标 profile: core
OK   目标目录: 2 项存在
OK   知识层: managed 8 项一致，seeded 8 项存在
OK   check: 全部通过（21 项）
结论：通过
证据等级：实测
证据：python3 mozi.py doctor -t <目标>/.agents；清单、源技能树、目标链接、知识层与 check.py 的上述检查
剩余不确定性：未运行目标项目自己的构建与测试；seeded 内容归目标项目所有，不判漂移
```

接入后的目标树：

```text
<目标>/
├── AGENTS.md                     # seeded 模板（已被剪掉上游专有片段）
├── CLAUDE.md                     # seeded 模板
├── skills/
│   └── mozi-mode -> <墨子>/skills/mozi/mozi-mode
├── docs/mozi/
│   ├── AGENTS.md                 # managed：代理入口
│   ├── agent-notes/              # managed：决策记录规范与生命周期目录
│   ├── scripts/check.py          # managed：知识层自检入口
│   └── local/                    # seeded：USER / MEMORY / ARCHITECTURE / LESSONS / UNITY-GUIDE / SKYNET-GUIDE
└── .mozi/
    ├── artifacts/                # 交付证据落盘处（内容归目标项目）
    └── handoff/                  # 交接文件落盘处（内容归目标项目）
```

目标目录按 harness 选：

| harness | 命令里的 `-t` | 技能可见位置 |
| --- | --- | --- |
| Claude Code | `.claude` | `.claude/skills/` |
| pi、Codex 等其余 harness | `.agents` | `.agents/skills/` |

## 2 命令参考（`mozi.py`）

`python3 mozi.py --help` 打印命令清单与易错开关；`python3 mozi.py <命令> --help` 打印该命令的参数。脚本以自身所在目录为源，因此在任意 cwd 下都能执行。

### 2.0 通用参数与行为

| 参数 | 适用 | 含义 |
| --- | --- | --- |
| `-t, --target` | 全部六条 | 必填。目标目录；`link`/`copy` 会创建它，`status`/`doctor` 只读、不创建 |
| `--dry-run` | 全部六条 | 只打印将要做的动作，不落盘。`migrate` 必须带它；`status`/`doctor` 本身只读，带上无副作用 |
| `-h, --help` | 全部 | 帮助 |

- **幂等：** 四条发布命令重复跑不会重复动作，第二次输出 `done: … 跳过 N 项`。
- **不静默：** 每次覆盖、清理、跳过都有一行输出，前缀见 [§10 速查](#10-速查表)。
- **只读的两条命令从不改写目标**：`status`、`doctor`；`migrate` 也只预览。

### 2.1 `link` — 发布技能（符号链接）

```text
python3 mozi.py link -t <目标> [--profile core|engineering|unity|skynet|photocraft|all] [--force] [--dry-run]
```

| 参数 | 默认 | 含义 |
| --- | --- | --- |
| `--profile` | 全部技能 | 只链接该 bundle 里的技能，并清掉本 checkout 在 bundle 之外的链接 |
| `--force` | 关 | 目标位置已有与源不一致的条目时覆盖它（不加则报冲突、退出 1） |
| `--dry-run` | 关 | 只报告 |

行为顺序：

1. 先清掉 `<目标>/skills` 里**失效**的符号链接（指向已不存在的路径）；仍有效的链接一律不动，指向别处的也保留。
2. 带 `--profile` 时，额外清掉「指向本 checkout 但不在该 profile 里」的链接。
3. 逐个建链接：`<目标>/skills/<技能>` → `skills/<分类>/<技能>`（平铺，不镜像分类层级）。

输出行：`link:`、`unlink (not in profile):`、`unlink broken:`、`error:`，末行 `done: 链接 N 项，跳过 M 项…`。

```text
$ python3 mozi.py link -t .agents --profile unity
link: <目标>/.agents/skills/mozi-improve -> <墨子>/skills/mozi/mozi-improve
link: <目标>/.agents/skills/unity-mode -> <墨子>/skills/mozi/unity-mode
link: <目标>/.agents/skills/unity-cli -> <墨子>/skills/unity/unity-cli
link: <目标>/.agents/skills/unity-pipeline -> <墨子>/skills/unity/unity-pipeline
link: <目标>/.agents/skills/ui-ugui -> <墨子>/skills/unity/ui-ugui
link: <目标>/.agents/skills/pdf -> <墨子>/skills/office/pdf
link: <目标>/.agents/skills/docx -> <墨子>/skills/office/docx
link: <目标>/.agents/skills/xlsx -> <墨子>/skills/office/xlsx
link: <目标>/.agents/skills/pptx -> <墨子>/skills/office/pptx
link: <目标>/.agents/skills/photocraft -> <墨子>/skills/craft/photocraft
done: 链接 10 项，跳过 1 项
```

从 `unity` 换回 `core` 时，profile 外的链接被清掉：

```text
$ python3 mozi.py link -t .agents --profile core
unlink (not in profile): <目标>/.agents/skills/docx
unlink (not in profile): <目标>/.agents/skills/mozi-improve
unlink (not in profile): <目标>/.agents/skills/photocraft
unlink (not in profile): <目标>/.agents/skills/pdf
unlink (not in profile): <目标>/.agents/skills/pptx
unlink (not in profile): <目标>/.agents/skills/ui-ugui
unlink (not in profile): <目标>/.agents/skills/unity-cli
unlink (not in profile): <目标>/.agents/skills/unity-mode
unlink (not in profile): <目标>/.agents/skills/unity-pipeline
unlink (not in profile): <目标>/.agents/skills/xlsx
done: 链接 0 项，跳过 1 项，清理 profile 外链接 10 项
```

目标位置被真实目录占着时（例如有人把技能拷了一份进去），不加 `--force` 会拒绝：

```text
$ python3 mozi.py link -t .agents --profile core
error: 目标已存在且与源不一致：<目标>/.agents/skills/mozi-mode
error: 确认丢弃目标本地内容后加 --managed=overwrite 或 --seeded=overwrite（会丢掉目标本地的改动）
# 退出码 1

$ python3 mozi.py link -t .agents --profile core --force
link: <目标>/.agents/skills/mozi-mode -> <墨子>/skills/mozi/mozi-mode
done: 链接 1 项，跳过 0 项
```

（冲突文案复用 `copy` 的提示语，`link` 的处置是 `--force`。）

### 2.2 `copy` — 发布知识层（真实副本）

```text
python3 mozi.py copy -t <目标> [--managed fail|preserve-local|overwrite]
                                [--seeded  fail|preserve-local|overwrite]
                                [--strategy fail|preserve-local|overwrite] [--force] [--dry-run]
```

| 参数 | 默认 | 含义 |
| --- | --- | --- |
| `--managed` | `overwrite` | managed 归上游：冲突时覆盖（逐条打印 `overwrite:`） |
| `--seeded` | `preserve-local` | seeded 归目标：存在即跳过；上游模板已变时打印 `stale:` |
| `--strategy` | — | 同时设定上面两组；与分组开关取值不同时报用法错误 |
| `--force` | — | `--strategy=overwrite` 的别名，**会连 seeded 一起覆盖** |
| `--dry-run` | 关 | 所有动作行改说 `would …` |

三种策略取值的行为：

| 取值 | managed | seeded |
| --- | --- | --- |
| `fail` | 冲突即退出 1，不写任何与该条目有关的文件 | 存在且与模板不同即退出 1 |
| `preserve-local` | 保留目标内容，打印 `keep:` | 保留目标内容（默认） |
| `overwrite` | 用上游版本覆盖 | 用上游模板覆盖，**丢弃目标本地内容** |

`copy` 一次做完五件事：

1. 删掉清单 `retired` 列出的旧位置副本（打印 `remove:`）。
2. 用 `mkdir -p` 建出 `directories` 里的目录（打印 `create:`）。
3. managed 条目：内容不同则覆盖（打印 `overwrite:`），缺失则写入（打印 `copy:`）。
4. seeded 条目：缺失才写入（打印 `copy:`），写入前剪掉 `<!-- seed:cut -->` 块；已存在则跳过，与模板不同时报 `stale:`。
5. 打印摘要：`done: 拷贝 N 项，跳过 M 项，…`。

```text
$ python3 mozi.py copy -t .agents
# 第一次运行（截取）
create: <目标>/.agents/.mozi/artifacts
create: <目标>/.agents/.mozi/handoff
copy: <墨子>/docs/mozi/AGENTS.md -> <目标>/.agents/docs/mozi/AGENTS.md
...
done: 拷贝 16 项，跳过 0 项，创建目录 2 项

# 第二次运行（幂等）
$ python3 mozi.py copy -t .agents
done: 拷贝 0 项，跳过 10 项，seeded 跳过 8 项

# managed 文件被本地改过
$ python3 mozi.py copy -t .agents
overwrite: <墨子>/docs/mozi/AGENTS.md -> <目标>/.agents/docs/mozi/AGENTS.md
done: 拷贝 1 项，跳过 9 项，seeded 跳过 8 项，覆盖 1 项

# seeded 文件被本地改过（保留目标内容，只提醒）
$ python3 mozi.py copy -t .agents
stale: <目标>/.agents/docs/mozi/local/USER.md（保留目标副本；上游模板已变，需要时用 --seeded=overwrite 重装）
done: 拷贝 0 项，跳过 10 项，seeded 跳过 8 项（其中上游模板已变 1 项）
```

`stale:` 的准确含义：**目标副本与当前上游模板（剪掉 `seed:cut` 块之后的文本）不同**。本地改过、或上游模板演进了，都会触发它；`copy` 两种情况都不动手，这就是唯一的演进信号。

要重装 seeded 模板（**丢弃本地改动**）。这个例子的现场：`handoff/` 与 `local/LESSONS.md` 被删过，`AGENTS.md`（managed）与 `local/USER.md`（seeded）被改过：

```text
$ python3 mozi.py copy -t .agents --seeded=overwrite
create: <目标>/.agents/.mozi/handoff
overwrite: <墨子>/docs/mozi/AGENTS.md -> <目标>/.agents/docs/mozi/AGENTS.md
overwrite: <墨子>/AGENTS.md -> <目标>/.agents/AGENTS.md
overwrite: <墨子>/CLAUDE.md -> <目标>/.agents/CLAUDE.md
overwrite: <墨子>/docs/mozi/local/USER.md -> <目标>/.agents/docs/mozi/local/USER.md
overwrite: <墨子>/docs/mozi/local/ARCHITECTURE.md -> <目标>/.agents/docs/mozi/local/ARCHITECTURE.md
overwrite: <墨子>/docs/mozi/local/MEMORY.md -> <目标>/.agents/docs/mozi/local/MEMORY.md
copy: <墨子>/docs/mozi/local/LESSONS.md -> <目标>/.agents/docs/mozi/local/LESSONS.md
overwrite: <墨子>/docs/mozi/local/UNITY-GUIDE.md -> <目标>/.agents/docs/mozi/local/UNITY-GUIDE.md
overwrite: <墨子>/docs/mozi/local/SKYNET-GUIDE.md -> <目标>/.agents/docs/mozi/local/SKYNET-GUIDE.md
done: 拷贝 9 项，跳过 8 项，覆盖 8 项，创建目录 1 项
```

对数：`拷贝 9` = 1 个 managed（`AGENTS.md` 内容不同）+ 8 个 seeded（其中 `LESSONS.md` 是被删掉的，所以走 `copy:` 而不是 `overwrite:`）；`覆盖 8` 只算“原本已存在而被重写”的；`跳过 8` = 7 个 managed 内容一致 + 1 个已存在的目录。这一节的所有数都能用同样的现场复现。

要拦下 managed 覆盖（比如你要先手工合并）：

```text
$ python3 mozi.py copy -t .agents --managed=fail
error: 目标已存在且与源不一致：<目标>/.agents/docs/mozi/AGENTS.md
error: 加 --managed=overwrite 覆盖（会丢掉目标本地的改动）
# 退出码 1；其它条目照常处理，seeded 该跳过的仍跳过
```

全局简写与分组开关冲突时直接报用法错误，不让其中一个静默胜出：

```text
$ python3 mozi.py copy -t .agents --strategy=overwrite --seeded=preserve-local
error: --seeded=preserve-local 与 --strategy=overwrite 冲突：二选一，别让全局开关掩盖分组语义
# 退出码 2
```

### 2.3 `status` — 只读比对（可当门禁）

```text
python3 mozi.py status -t <目标> [--format text|json]
```

判定七类东西，任一不满足即退出 1：

1. 每个期望技能的链接状态；
2. `<目标>/skills` 里的失效链接（含不属于当前 profile 的残留）；
3. managed 文件内容是否与源一致；
4. seeded 文件是否存在（内容不判）；
5. `retired` 旧位置是否还留着；
6. `directories` 目录是否存在；
7. 清单自身：漏声明的知识文件、profile 定义问题、sibling 死链。

text 输出（stdout）只列**不健康**的项，汇总里 `same` 是全部健康项的数量：

```text
$ python3 mozi.py status -t .agents
profile: unity（version 5.0.0，schema 5）
differs  docs/mozi/AGENTS.md
status: same 26、missing 0、differs 1、foreign 0、broken 0
        seeded 本地所有：8 项只比存在性，改内容不算漂移
next: python3 mozi.py copy -t <目标>/.agents（docs/mozi/AGENTS.md）：managed 会被上游版本覆盖，要保留本地改动先手工合并或加 --managed=preserve-local
# 退出码 1
```

`next:` 行与 `error:` 行都走 stderr，便于 `status > 报告.txt` 只留事实、把处置留给人看。技能缺失时还会给出带 profile 的修复命令：

```text
$ rm .agents/skills/ui-ugui && python3 mozi.py status -t .agents
next: python3 mozi.py link -t <目标>/.agents --profile unity（skills/ui-ugui）
profile: custom（version 5.0.0，schema 5）
missing  skills/skynet-mode
missing  skills/ui-ugui
status: same 26、missing 2、differs 0、foreign 0、broken 0
        seeded 本地所有：8 项只比存在性，改内容不算漂移
# 退出码 1
```

注意上面 `profile: custom`：目标链接集合与任何 profile 都不一致时，`status` 与**源树全部技能**比对，所以除了你删掉的那个，还会多报「本该在 unity profile 里不存在的 `skynet-mode`」。按 `next:` 提示跑一次 `link` 就回到正常——补回被删的那个时，提示会给出覆盖缺失技能的 profile（这里两个都缺，所以是 `all`）。

`profile` 行的取值：`none`（目标上一条本 checkout 的技能链接都没有，通常是还没 `link`）、`custom`（有链接但与任何 profile 都不一致）、`core`/`engineering`/`unity`/`skynet`/`photocraft`/`all`（完全匹配该 bundle），或者 `all`（`manifest.json` 没定义 profiles 时的退化值）。

状态取值：

| 状态 | 出现在 | 含义 |
| --- | --- | --- |
| `same` | 技能 + 知识 | 链接指向本 checkout / managed 内容一致 / seeded 存在 |
| `missing` | 技能 + 知识 + 目录 | 目标上没有 |
| `differs` | managed | 内容与源不同（本地改过，或旧版本） |
| `foreign` | 技能 + 知识 | 目标位置被别的东西占着（真实目录、文件、指向别处的链接） |
| `broken` | 技能 | 符号链接指向的路径已不存在 |

`--format json` 输出同一份判定，供脚本消费：

```bash
python3 mozi.py status -t .agents --format json
```

```json
{
  "target": "<目标>/.agents",
  "schema": 5,
  "version": "5.0.0",
  "min_compatible": "3.0.0",
  "profile": "unity",
  "ok": true,
  "exit_code": 0,
  "counts": {"same": 25, "missing": 0, "differs": 0, "foreign": 0, "broken": 0}
}
```

（上面为字段摘录。）完整字段：`target`、`schema`、`version`、`min_compatible`、`profile`、`ok`、`exit_code`、`counts`、`skills[]`、`knowledge[]`（每项 `path`/`state`/`ownership`）、`directories[]`、`broken_links[]`、`dead_links[]`、`retired_residues[]`、`undeclared[]`、`manifest_problems[]`、`actions[]`。

### 2.4 `doctor` — 只读诊断（聚合五组检查）

```text
python3 mozi.py doctor -t <目标> [--dry-run]
```

与 `status` 的分工：`status` 回答「目标与源是否一致」，`doctor` 回答「**整条发布链**哪里断了」——它把清单、源技能树、目标链接（含 sibling 死链）、知识层、目标上的 `check.py` 五组检查聚在一条命令里，每条失败给路径、原因与建议动作。

检查项：

| 组 | 查什么 |
| --- | --- |
| 清单 | `schema`/`version`/`min_compatible` 是否声明、profile 定义是否自洽、managed/seeded/directories/retired 是否重叠、知识层是否漏声明 |
| 源技能 | 分类层级（`skills/<分类>/<技能>/SKILL.md`）、frontmatter 的 `name`/`description`、跨技能引用是否指向存在的技能 |
| 技能链接 | 期望技能的链接 `missing`/`broken`/`foreign`、目标上额外的失效链接、sibling 死链 |
| 知识层 | managed 内容一致性、seeded 存在性、`retired` 残留、`directories` 存在性 |
| 知识层自检 | 在目标上跑 `docs/mozi/scripts/check.py`，转述它的失败项 |

输出以固定四行收尾（缺一行就是没交差）：`结论：`、`证据等级：实测`、`证据：…`、`剩余不确定性：…`。

```text
$ python3 mozi.py doctor -t .agents      # 删掉目标上的 check.py 之后
OK   清单: schema 5，version 5.0.0，profile all/core/engineering/photocraft/skynet/unity
...
FAIL 知识层: 缺少 docs/mozi/scripts/check.py
     建议：python3 mozi.py copy -t <目标>/.agents
FAIL 知识层自检: 目标上没有 docs/mozi/scripts/check.py：无法验证知识层形态
     建议：按 check.py 的 FAIL 行修复目标知识层
结论：发现 2 项违规
证据等级：实测
证据：python3 mozi.py doctor -t <目标>/.agents；清单、源技能树、目标链接、知识层与 check.py 的上述检查
剩余不确定性：未运行目标项目自己的构建与测试；seeded 内容归目标项目所有，不判漂移
# 退出码 1
```

### 2.5 `migrate` — 只读迁移预览

```text
python3 mozi.py migrate -t <目标> --from <x.y.z> --to <x.y.z> --dry-run
```

| 参数 | 含义 |
| --- | --- |
| `--from` | 目标当前版本；下面的示例假定目标是 `4.2.0`，你自己的项目填自己的当前版本 |
| `--to` | 必须等于 `manifest.json` 的 `version`：本 checkout 只能预览到自己的版本 |
| `--dry-run` | **必填**；不带直接退出 2（当前只做预览，不改写文件） |

输出行：

| 行 | 含义 |
| --- | --- |
| `create:` | managed 文件将在目标上新建 |
| `overwrite:` | managed 文件内容不同，升级会覆盖（本地改动需先合并） |
| `seed:` | seeded 文件缺失，将写入模板 |
| `preserve:` | seeded 已存在，归目标项目所有，不动 |
| `mkdir:` | 将建立 `directories` 里的目录 |
| `remove:` | 将清理 `retired` 旧位置 |
| `manual:` | 需要人工处理：foreign 占位、`--from` 低于 `min_compatible`、profile 不一致、sibling 死链 |

```text
$ python3 mozi.py migrate -t .agents --from 4.2.0 --to 5.0.0 --dry-run
overwrite: docs/mozi/agent-notes/README.md（目标内容与 5.0.0 不同，升级会覆盖；本地改动需先合并）
create: docs/mozi/agent-notes/proposed/AGENTS.md
...（此处省略 8 行 preserve:，seeded 条目归目标项目所有）
mkdir: .mozi/handoff/
migrate: 5.0.0（dry-run）将变更 3 项，需人工处理 0 项
# 退出码 0（存在 manual 项时为 1；用法错误为 2）
```

典型用法错误：

```text
$ python3 mozi.py migrate -t .agents --from 4.2.0 --to 5.0.0
error: migrate 目前只支持 --dry-run：只检测与报告，不改写文件          # 退出码 2

$ python3 mozi.py migrate -t .agents --from 4.2.0 --to 5.9.9 --dry-run
error: --to 5.9.9 不是当前发布版本 5.0.0：本 checkout 只能预览到自己的版本   # 退出码 2

$ python3 mozi.py migrate -t .agents --from 5.1.0 --to 5.0.0 --dry-run
error: --from 不能高于 --to                                          # 退出码 2

$ python3 mozi.py migrate -t .agents --from 5.0.0 --to 5.0.0 --dry-run
done: 无需迁移（--from 与 --to 都是 5.0.0）
# 退出码 0
```

`--from` 低于 `min_compatible` 时退出 1，并列进 `manual:`：

```text
$ python3 mozi.py migrate -t .agents --from 2.0.0 --to 5.0.0 --dry-run
...
manual: --from 2.0.0 低于最低兼容版本 3.0.0：需要人工迁移
migrate: 5.0.0（dry-run）将变更 0 项，需人工处理 1 项
# 退出码 1
```

### 2.6 `unlink` — 只回收自己的链接

```text
python3 mozi.py unlink -t <目标> [--dry-run]
```

只删「指向本 checkout 的技能符号链接」，其他条目一律保留并报告。判定方式是解析链接目标：路径落在 `<墨子>/skills/<分类>/` 且名字与链接名一致。

```text
$ ln -s /tmp .agents/skills/other-tool
$ python3 mozi.py unlink -t .agents
skip: <目标>/.agents/skills/other-tool 不是指向本 checkout 的技能链接   # 走 stderr
unlink: <目标>/.agents/skills/mozi-mode
done: 解除 1 项，保留 1 项
```

`unlink` 不碰知识层。要连知识层一起退出，手工删除 `<目标>/docs/mozi/`、`<目标>/AGENTS.md`、`<目标>/CLAUDE.md` 与 `<目标>/.mozi/`。

## 3 场景手册

下面每个场景都是可执行的完整序列，按需复制；每个块都自带 `M=`，单独复制也能跑。

### 3.1 接入一个新项目（core profile）

```bash
cd ~/code/my-project
M=~/tools/mozi/mozi.py
python3 $M link -t .agents --profile core
python3 $M copy -t .agents
python3 $M doctor -t .agents          # 期望：结论：通过，退出码 0
```

接着在项目里补 `docs/mozi/local/` 的四份知识：`USER.md`（沟通人格与偏好）、`MEMORY.md`（环境事实与工具怪癖）、`ARCHITECTURE.md`（稳定架构事实）、`LESSONS.md`（一行式教训）。它们是模板，内容归你；改完跑 `python3 docs/mozi/scripts/check.py` 确认形态没坏（`check.py` 随 `copy` 落地在目标上）。

### 3.2 Unity / skynet 项目换 profile

```bash
M=~/tools/mozi/mozi.py                        # 每个块都自带这一行，单独复制也能跑
python3 $M link -t .agents --profile unity    # mozi-mode + mozi-improve + unity-mode + unity-cli + unity-pipeline + ui-ugui + 4 个 office 技能
python3 $M link -t .agents --profile skynet   # mozi-mode + skynet-mode + 4 个 office 技能
python3 $M link -t .agents --profile engineering # mozi-mode + mozi-improve
python3 $M status -t .agents                  # profile 行取决于最后一条 link 的 profile
```

要点：模式技能没有自己的 playbook，跨技能引用 `../mozi-mode/playbooks/…` 要靠 `mozi-mode` 的 sibling 链接解析。`link` 用带模式技能的 profile 时会把 `mozi-mode` 一起链接；漏了它 `doctor` 会报 sibling 死链。

### 3.3 日常门禁（本地与 CI 用同一条）

```bash
M=~/tools/mozi/mozi.py
python3 $M status -t .agents              # 0 干净；1 漂移
python3 $M status -t .agents --format json | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(d["exit_code"])'
```

GitHub Actions 片段（目标项目侧）：

```yaml
- name: mozi 发布面
  run: |
    python3 ~/tools/mozi/mozi.py status -t .agents
```

本仓库自己的 CI 见 `.github/workflows/check.yml`。

### 3.4 升级到新的墨子版本

```bash
cd ~/tools/mozi && git pull            # 技能是链接，pull 完立即生效
cd ~/code/my-project
M=~/tools/mozi/mozi.py
TO=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' ~/tools/mozi/manifest.json)
python3 $M migrate -t .agents --from 4.3.0 --to "$TO" --dry-run   # --to 必须等于当前 checkout 的 version
python3 $M copy    -t .agents                    # managed 覆盖；seeded 保留并报 stale
python3 $M link    -t .agents --profile core     # 技能目录有增删时补齐
python3 $M doctor  -t .agents
```

升级后必须逐个处置 `stale:` 提示：要么接受旧副本（目标项目自己维护，无需动作），要么对照上游模板手工合并。**不要**为消灭提示而跑 `--seeded=overwrite`——那会丢掉你写过的全部本地知识。

**5.0.0 破坏性变更：** `mozi-arch` 与 `mozi-ship` 已合并为 `mozi-improve`，`mozi-ship` 的上线检查清单不再存在。升级后重新跑 `link -t .agents --profile engineering`；`status` 会把旧技能链接报成 `broken`，`link` 会清理它们并建立 `mozi-improve` 链接。上线门禁改由项目自己的发布流程负责；`mozi-improve` 只做代码层质量证据与改进，不给上线批准。旧报告目录 `.mozi/artifacts/architecture-improvements/` 与 `.mozi/artifacts/ship-readiness/` 不再写入，历史文件保留。

**`.mozi/` 改为入库：** 交接包与证据要跟着仓库走，升级后检查目标项目的 `.gitignore`——仍含 `/.mozi/` 或 `.mozi/*` 就删掉该行，再 `git add .mozi`；否则 `handoff` 写出的交接包会被 git 拒绝，换机器就整包消失。`copy` 不改目标项目的 `.gitignore`，这一步要手工做。

### 3.5 本地改了 managed 文件

managed 归上游，`copy` 默认覆盖。两条正路：

```bash
# A. 改动值得保留成上游知识 → 去墨子仓库改源，再 copy
M=~/tools/mozi/mozi.py
cd ~/tools/mozi && $EDITOR docs/mozi/AGENTS.md && git commit -am 'docs: …'
cd ~/code/my-project
python3 $M copy -t .agents

# B. 只是想先保住本地内容 → 拦下覆盖，人工合并
python3 $M copy -t .agents --managed=fail          # 退出 1，列冲突项
python3 $M copy -t .agents --managed=preserve-local # 保留目标内容，继续发布其余条目
```

`status` 会把本地改动报成 `differs`，`doctor` 会给出「要保留本地改动先手工合并，或加 `--managed=preserve-local`」。

### 3.6 修漂移（文件被删、被占、旧位置残留）

```bash
M=~/tools/mozi/mozi.py
python3 $M status -t .agents     # 先看缺什么、哪个是 foreign / 残留
python3 $M doctor -t .agents     # 看建议动作
python3 $M copy   -t .agents     # 绝大多数情况一条 copy 就够
python3 $M status -t .agents     # 复验回到 0
```

三类的处置边界：

- **missing（被删）**：`copy` 补回；技能用 `link` 补回。
- **foreign（被真实目录/文件占着）**：发布器不擅自删，先移走占用，再 `copy`/`link --force`。`copy` 遇到 `directories` 被非目录占用时，按 managed 策略处理（默认覆盖并打印说明）。
- **retired 残留**：`status` 退出 1 并列出路径，跑一次 `copy` 清理。

### 3.7 已退役的位置

`retired` 里的路径是「曾经发布过、现在搬到别处」的目标路径。演示：

```bash
M=~/tools/mozi/mozi.py
mkdir -p .agents/docs/mozi && echo '# 旧位置' > .agents/docs/mozi/MEMORY.md
python3 $M status -t .agents      # 退出 1
# error: 目标上还留着已退役的位置：docs/mozi/MEMORY.md（跑一次 copy 清理）
python3 $M copy -t .agents        # 退出 0
# remove: <目标>/.agents/docs/mozi/MEMORY.md（已退役的位置）
```

### 3.8 解除接入

```bash
M=~/tools/mozi/mozi.py
python3 $M unlink -t .agents      # 只删指向本 checkout 的技能链接
rm -rf .agents/docs/mozi .agents/AGENTS.md .agents/CLAUDE.md .agents/.mozi
```

## 4 `manifest.json` 完整字段

清单是发布契约，也是版本元数据的唯一来源。

| 字段 | 类型 | 作用 |
| --- | --- | --- |
| `schema` | 整数 | 清单结构版本 |
| `version` | `x.y.z` | 发布版本；`migrate --to` 必须等于它 |
| `min_compatible` | `x.y.z` | 最低兼容版本；`migrate --from` 低于它时报 `manual:` |
| `profiles` | 对象 | 技能 bundle：`core` / `engineering` / `unity` / `skynet` / `photocraft` / `all`，由 `link --profile` 消费 |
| `managed` | 仓库相对路径数组 | 上游所有：`status` 比内容，`copy` 覆盖 |
| `seeded` | 仓库相对路径数组 | 目标项目所有：只写一遍，`status` 只比存在性 |
| `retired` | 仓库相对路径数组 | 退役的旧目标位置；`copy` 删目标上的旧副本，`status` 报残留 |
| `directories` | 仓库相对路径数组 | 发布后目标上必须存在的目录；`copy` 建，`status`/`doctor` 比存在性 |

规则细节：

- 条目可以是文件或目录；目录按整棵树展开并跳过隐藏文件（`.DS_Store` 不会被发布）。
- 清单与实际文件**双向**一致：漏声明 `docs/mozi/` 下的 `.md` 会被 `status`/`doctor` 报出；声明的条目不存在时命令直接报错（退出 2）。
- 技能不进清单——`link` 按 `skills/<分类>/<技能>/SKILL.md` 自动发现。跨分类重名会报错。
- `seeded` 的知识文件必须放在 `docs/mozi/local/` 下（目标项目靠目录判断「这里归我改」）；`retired` 不能与现行条目重叠。
- `seeded` 里的 `<!-- seed:cut -->` / `<!-- /seed:cut -->` 块是上游专有内容，`copy` 写入前剪掉；标记不配对时报错，不写半份。
- profile 自洽由 `doctor`/`status`/`link --profile` 共同校验：引用的技能必须存在，有 `../<技能>/playbooks/` 引用的技能其依赖必须同组，`all` 必须覆盖全部技能。

当前清单发布 12 个技能、8 份 managed 文件、8 份 seeded 文件、2 个目录。改清单的正确姿势：改完先 `python3 mozi.py status -t .agents`（判双向一致）+ `python3 docs/mozi/scripts/check.py`，再 `copy` 到真实目标。

## 5 知识层怎么用（代理侧）

`docs/mozi/` 是代理开机加载的知识，分为三块。

### 5.1 加载顺序

目标项目的 `AGENTS.md`（或 `docs/mozi/AGENTS.md`）指定顺序，默认是：`local/USER.md` → `local/MEMORY.md` → `local/ARCHITECTURE.md` → `local/LESSONS.md` → `agent-notes/README.md`。**`local/` 归目标项目所有**，其余 `docs/mozi/` 归上游；上游升级会覆盖后者。

四份 `local/` 文件的分工，写错地方等于白写：

| 文件 | 写什么 | 不写什么 |
| --- | --- | --- |
| `USER.md` | 沟通人格、语言、答复偏好 | 环境事实、技术决策 |
| `MEMORY.md` | 环境事实、路径与版本号、工具怪癖、跨会话约定 | 事件叙事、方案权衡 |
| `ARCHITECTURE.md` | 模块所有权、依赖方向、长期不变式、验证入口 | 调用链与签名（源码里有） |
| `LESSONS.md` | `现象 -> 正确做法`，一行一条，带执行者 | 需要长篇论证的经验 |

### 5.2 Agent Notes（决策记录）

路径编码两个维度：`{lifecycle}/{class}/yyyy-mm-dd-topic.md`。

- **生命周期**：`proposed`（提案）、`implemented`（已交付）、`rejected`（否决）、`archived`（归档，仅 implemented 可入）。
- **分类**：`feature`、`bug-fix`、`simplification`、`architecture`、`process`、`testing`。
- **头部**：首行 `# Agent Note: <中文动作导向标题>`，第三行 `Status: proposed|implemented|rejected — <中文原因>`（`archived` 另加 `Archived: YYYY-MM-DD`）。
- **固定章节**：`proposed` 需 `## 问题`/`## 提案`/`## 曾考虑的替代方案`/`## 验收标准`/`## 风险`；`implemented` 与 `archived` 需 `## 问题`/`## 决策`/`## 曾考虑的替代方案`/`## 后果`。
- **取代而不是改写**：换决策时新建记录，用 `> 取代：[标题](<相对链接>) — 范围` 与 `> 被取代：[标题](<相对链接>) — 范围` 互链。
- **归档是人的决定**：`check.py` 只列候选（满 60 天、30 天未动、无入站链接），不自动处置。

完整规范在 `docs/mozi/agent-notes/README.md`，那里是唯一权威。

### 5.3 `LESSONS.md` 条目

```markdown
- [YYYY-MM-DD｜来源] **简题：** 发生了什么 -> 正确做法 ｜ 执行者: <check|test|type|doc|无>
```

- 来源闭集：`用户纠正`、`命令失败`、`缺陷`、`更优做法`、`用户偏好`。
- 执行者按可靠性：`check` > `test` > `type` > `doc` > `无`。能写成检查/测试的，不留成文字。
- 容量：活跃条目 ≤ 15 条，单条 ≤ 200 字；超了先合并相近条目。
- 只判 `- [` 开头的行，说明性列表不参与。

### 5.4 `check.py` — 知识层自检

```bash
python3 docs/mozi/scripts/check.py                 # 全部检查
python3 docs/mozi/scripts/check.py lessons         # 只跑一项
python3 docs/mozi/scripts/check.py --project-root /path/to/project
```

`--project-root` 指定判哪棵树，缺省时按脚本自身位置上溯三层推断项目根（发布后在 `<目标>/docs/mozi/scripts/check.py`，上溯三层就是 `<目标>`）。

五项检查：

| 检查项 | 判什么 |
| --- | --- |
| `links` | `docs/mozi/` 下 Markdown 的相对链接是否可解析 |
| `knowledge` | 正文不出现已移除的机制（`decisions.tsv`）与只在墨子仓库成立的路径（`tests/`、`mozi.py`）；`seed:cut` 标记配对 |
| `notes` | Agent Note 的路径、生命周期、分类、文件名日期、Status 与固定章节 |
| `notes-candidates` | 归档候选清单（只提示，不处置） |
| `lessons` | 条目格式、来源与执行者闭集、条数与长度 |

输出两行：逐条 `FAIL [项] 路径:行 原因`，末行 `check: N 项违规（通过 M 项）` 或 `check: 全部通过（M 项）`。退出码 0/1/2。

```text
$ python3 docs/mozi/scripts/check.py
FAIL [links] docs/mozi/local/MEMORY.md:… -> missing.md
FAIL [lessons] docs/mozi/local/LESSONS.md:… 条目不符合格式：- [YYYY-MM-DD｜来源] **标题：** 现象 -> 做法 ｜ 执行者: <check|test|type|doc|无>
check: 2 项违规（通过 … 项）
# 退出码 1
```

行号与「通过」项数刻意留成省略号：它们随文件内容与知识层规模变化，写死就一定会过期。稳定的部分（`FAIL [项]` 前缀、原因文案、`2 项违规`）由 `tests/usage_drill.py` 逐字核对。

管辖边界：它只判目标上 `docs/mozi/` 这棵树。目标项目自己的 `skills/`、`manifest.json`、根 `AGENTS.md` 不归它判（那些由 `status`/`doctor` 与本仓库的测试判）。

## 6 技能怎么用（代理侧）

技能以平铺链接落在 `<目标>/skills/`，harness 扫这一层就能发现。

### 6.1 技能清单

| 技能 | 作用 | 属于哪些 profile |
| --- | --- | --- |
| `mozi-mode` | 工作流库：路由表、原则、13 个 playbook、`GATES.md`、`PARALLEL.md`、`scripts/` | 全部 |
| `mozi-improve` | 代码库改进：按架构与质量/对标两条 lens 列出缺陷、能力缺失与深化候选，等确认后按切片执行 | `engineering`、`unity`、`all` |
| `unity-mode` | Unity 客户端模式：复用 playbook，叠加编辑器/真机验证增量 | `unity`、`all` |
| `skynet-mode` | skynet 服务端模式：复用 playbook，叠加服务实跑验证增量 | `skynet`、`all` |
| `unity-cli` | 命令行驱动 Unity Editor 与项目 | `unity`、`all` |
| `unity-pipeline` | Unity Pipeline 包相关操作 | `unity`、`all` |
| `ui-ugui` | uGUI 界面开发 | `unity`、`all` |
| `pdf` / `docx` / `xlsx` / `pptx` | 办公文档读写 | `unity`、`skynet`、`all` |
| `photocraft` | 驱动 PhotoCraft：无头转换与批处理、引擎命令、控制通道与截图、MCP | `unity`、`photocraft`、`all` |

### 6.2 一次任务的最小流程

1. **路由**：按 `skills/mozi/mozi-mode/SKILL.md` 的触发表匹配**恰好一个** playbook。
2. **抄步骤**：把该 playbook 的步骤原文复制进待办清单；不执行的步骤标 `skip: <理由>`，不删除。
3. **补判据**：没有可判定通过/失败的完成判据就先确认，再动手。
4. **执行闭环**：失败证据 → 最小改动 → 同一命令复验 → 独立验收 `B` → 独立审查 `C` → 证据门禁 `D`（交付类）。
5. **收尾**：按切片本地提交；报告带 `实测`/`推断`/`猜测` 标签；不 push（push 需用户确认）。

### 6.3 13 个 playbook

| playbook | 什么时候走 |
| --- | --- |
| `bug-fix` | 东西坏了、报错、回归 |
| `feature` | 加新行为 |
| `investigate` | 只问「为什么/在哪/怎么实现」，不动代码 |
| `review` | 复审现有改动，要判决 |
| `hillclimb` | 某个数字必须变好（帧率、耗时、内存、包体） |
| `refactor` | 零行为变化的结构调整 |
| `handoff` | 把半路工作交给下一个会话 |
| `session-pickup` | 接手别人的半路工作（跨 harness/跨机器时先看交接文件头的基线与交接 SHA） |
| `commit` | 整理提交 |
| `correct` | 同一类错误第二次，把教训变成结构 |
| `eval` | 验证路由表是否把请求落到对的 playbook |
| `authoring-a-skill` | 给本项目加技能、改技能结构 |
| `clarify` | 任务模糊、缺判据，先谈清楚 |

路由冲突时按**完成条件的归属**选：用户要的是「能用的修复」还是「可核验的解释」。选定后用一行话说明理由。

### 6.4 两份按需规程

- `skills/mozi/mozi-mode/GATES.md`：交付证据合同（四段、分级、判据载体、门禁出口；预算 ≤45 行 / 2600 字符）。交付行为或结构变更时**必须**读；receipt 字段归 `gate.py schema`。
- `skills/mozi/mozi-mode/PARALLEL.md`：并行切片的七项 brief、两道准入、隔离与清理。

子 agent 的四种委托（只读调查、可并行切片、独立验收 `B`、冷眼审查 `C`）与三种不委托（同文件并发写、连续调试、纯检索）都写在 `SKILL.md`。

## 7 交付证据门禁

合同全文 45 行，见 `skills/mozi/mozi-mode/GATES.md`；本节只给命令与一个能跑通的例子。

### 7.1 四段与分级

| 段 | 谁做 | 带回什么 |
| --- | --- | --- |
| A 自测 | 作者 | 先红后绿的同一命令、逐条判据结果、基线与交回 SHA |
| B 验收 | 父级派发的非作者 agent | 每条判据 `PASS/FAIL/BLOCKED` + 命令与输出，另加一项边界或反向检查 |
| C 审查 | 另一个非作者 agent，不看 B 的结论 | `coverage`、`residual_risk` 与 finding 处置 |
| D 门禁 | `gate.py`，只读 | `PASS` 或一个原因码 |

| `grade` | 需要 | 何时用 |
| --- | --- | --- |
| `full` | A+B+C+D | 高风险、安全、协议、数据、持久化、并发，或用户要求完整闭环 |
| `acceptance` | A+B+D | 普通行为修改 |
| `review` | A+C+D | 结构复杂、行为面窄 |
| `minimal` | A+D | 低风险、无行为变化 |

`grade != full` 必须写 `downgrade_by`（授权人）。`skip: <理由>` 不等于门禁通过。判据默认只在会话内（receipt 的 `criteria`）；仓库里已有持久判据载体时用 `judgement` 绑定它。

### 7.2 receipt 形态

字段表、取值闭集与拒绝原因由 `gate.py schema` 打印，是唯一事实源；本文不再抄一份。

```bash
python3 skills/mozi/mozi-mode/scripts/gate.py schema | python3 -m json.tool | head -40
```

`gate.py check --repo <仓库> --receipt <路径或 ->` 读一个 JSON 对象。最小骨架（`schema: 3`，值按实际填）：

```json
{
  "schema": 3,
  "task": "给 USAGE.md 补完整接口示例",
  "parent_session": "<父级会话 id>",
  "grade": "acceptance",
  "grade_reason": "文档交付，无行为变化",
  "downgrade_by": "<授权人>",
  "judgement": null,
  "base": {"sha": "<40 位>"},
  "candidate": {"sha": "<40 位>", "scope": ["docs/USAGE.md"]},
  "criteria": [{"id": "c1", "text": "会话内确认的判据原文"}],
  "records": {"A": {"stage": "final", "actor": "author", "base": "<40 位>", "candidate": "<40 位>",
                     "method": "…", "environment": "…",
                     "results": [{"id": "c1", "result": "PASS", "method": "command",
                                   "command": "python3 -m unittest discover -s tests",
                                   "exit_code": 0, "evidence": "Ran 361 tests ... OK"}],
                     "gaps": []},
              "B": {"stage": "acceptance", "…": "…"},
              "C": {"stage": "review", "coverage": ["docs/USAGE.md"], "residual_risk": "…", "…": "…"}},
  "sources": [],
  "dispatch": {"B": {"run_id": "…", "worktree": "/abs/path/b", "dispatched_at": "2026-10-24T10:00:00Z"},
               "C": {"run_id": "…", "worktree": "/abs/path/c", "dispatched_at": "2026-10-24T10:00:01Z"}},
  "findings": []
}
```

关键判定点：

- `candidate.sha` 必须等于当前 `HEAD`；`scope` 必须覆盖 `base..candidate` 的全部改动，范围内不能有未提交改动。
- `judgement` 可选：省略或写 `null` 表示判据只在会话内，receipt 的 `criteria` 就是判据清单；写了就必须是仓库内相对路径，判据取**候选提交里**那份内容并与 `criteria` 逐条比对，改写、放宽或删项即新判据。
- 证据至少 12 个字符，不能是 `PASS`/`OK`/`通过` 这类填充词，也不能与 `command` 相同。
- 否定式检查（确认缺陷不再出现）用 `expect: "failure"` 表达「正常应以失败结束」，不必写 `false`。
- `P0/P1` 必须带 `reproduction`（`reproduced: true` 表示已复现并修好；`舍弃` 要 `false` 且附 `reason`/`evidence`）。

### 7.3 跑门禁

```bash
python3 <技能目录>/scripts/gate.py check --repo . --receipt path/to/receipt.json
python3 <技能目录>/scripts/gate.py check --repo . --receipt -    # 从 stdin
```

stdout 恒为一个 JSON 对象：通过时含 `ok`、`verb`、`verdict`、`grade`、`base`、`candidate`、`judgement`（无载体时为 `null`）、`independence`（固定 `声明级`）、`checks`；失败时 `ok: false` 加 `reason`、`message`。退出码 `0` 通过、`1` 证据不成立或仓库不可用、`2` 用法错误。

```text
$ echo '{"schema":2,"task":"demo"}' | python3 skills/mozi/mozi-mode/scripts/gate.py check --repo .
{"ok": false, "verb": "check", "reason": "missing-field", "message": "receipt 缺必填字段：parent_session、grade、grade_reason、downgrade_by、base、candidate、criteria、records、dispatch、findings"}
# 退出码 1
```

门禁判的是声明与记录的一致性：不执行 receipt 里的命令，也不证明记录未被伪造，独立性固定为「声明级」。

### 7.4 `worktree.py` — 并行切片的隔离

```bash
python3 <技能目录>/scripts/worktree.py check  --repo <主工作树>
python3 <技能目录>/scripts/worktree.py create --repo <主工作树> --slice <id> --base <SHA> [--location inside|outside]
python3 <技能目录>/scripts/worktree.py audit  --repo <主工作树> --base <SHA>
python3 <技能目录>/scripts/worktree.py status --repo <主工作树> --path <worktree> --base <SHA>
python3 <技能目录>/scripts/worktree.py remove --repo <主工作树> --path <worktree> [--verified] [--delete-branch] [--allow-ignored]
```

stdout 恒为一个 JSON 对象；退出码 `0` 就绪/成功、`1` 拒绝（带 `reason`）、`2` 用法错误。`--repo` 必须是**主工作树**，指到链接 worktree 会被拒（`not-main-worktree`）。

```text
$ python3 .../worktree.py check --repo .
{"ok": true, "verb": "check", "repo_root": "<仓库>", "head": "0ccfc1a51d2bfeebd88fbe5205851f14c533a65b", "branch": "main", "dirty": false, "problems": []}

$ python3 .../worktree.py create --repo . --slice feat-a --base HEAD
{"ok": true, "verb": "create", "slice": "feat-a", "path": "<仓库>/.worktrees/feat-a", "branch": "mozi-feat-a", "base": "0ccfc1a5…", "location": "inside", "ignored_by": "repository"}

$ python3 .../worktree.py audit --repo . --base HEAD
{"ok": true, "verb": "audit", "repo_root": "<仓库>", "base": "0ccfc1a5…", "head": "0ccfc1a5…", "worktrees": [{"path": "…/feat-a", "slice": "feat-a", "branch": "mozi-feat-a", "head": "0ccfc1a5…", "commits": 0, "clean": true, "ignored": false, "merged": true, "managed": true, "removable": true}], "cleanup": ["…/feat-a"]}

$ python3 .../worktree.py status --repo . --path <仓库>/.worktrees/feat-a --base HEAD
{"ok": true, "verb": "status", "path": "…/feat-a", "branch": "mozi-feat-a", "head": "0ccfc1a5…", "base": "0ccfc1a5…", "commits": 0, "dirty": false}

$ python3 .../worktree.py remove --repo . --path <仓库>/.worktrees/feat-a
{"ok": false, "verb": "remove", "reason": "not-verified", "message": "父级尚未验收：确认范围检查、集成复验与审查都已通过后再加 --verified"}
# 退出码 1

$ python3 .../worktree.py remove --repo . --path <仓库>/.worktrees/feat-a --verified --delete-branch
{"ok": true, "verb": "remove", "path": "…/feat-a", "branch": "mozi-feat-a", "branch_deleted": true}
```

规矩：`create` 要求主工作树干净、分支不存在、路径不存在；默认落在**树内容器** `<仓库>/.worktrees/<id>`，容器不存在就建（必须是普通目录：符号链接或同名文件一律拒绝），仓库没忽略它时由容器自己写 `.worktrees/.gitignore` 忽略，不替你改入库的 `.gitignore`；容器里已有你自己的忽略文件时一律不覆写。**切片有没有被忽略，工具只报告、不裁决**：建完之后用 `git check-ignore -v` 看来源，判得出来就给出 `ignored_by`——`repository`（`.gitignore`、`.git/info/exclude` 或全局排除文件）或 `container`（容器自己的 `.gitignore`）；判不出来（否定规则把切片重新纳入、`!.worktrees/<id>/` 这类仅目录负则、切片已被跟踪）就报 `ignored_by: "none"`，并在 `warnings` 里写清后果与补法（补一行 `*` 到 `.worktrees/.gitignore`）。**警告不是失败**：切片照样建好、可用，`ok` 仍为 `true`。`ignore_source` 对否定匹配也返回 0，读到 `!` 模式一律当「没被忽略」。脏改动判据显式带 `-uall`：`status.showUntrackedFiles=no`（大仓库常见的省时设置）会把未跟踪项整体隐掉，不看它就会把「脏」读成「干净」。`git worktree add` 失败（钩子非零、中断、ENOSPC）按 `unlock → worktree remove --force → prune → branch -D` 回滚；回收不掉时 message 里列残留（`未收干净（需要人工清理）：…`），不假装已回滚。`--location outside` 才落在树外同级 `<仓库>.worktrees/<id>`。容器或树外目录的真实落点不在仓库内（符号链接）时拒绝。`audit` 只读列出所有切片 worktree 的 `clean`/`ignored`/`merged`/`managed`/`removable`；`removable` 只是机械条件，不是验收。`remove` 要求工作树干净、显式 `--verified`；含被忽略文件（构建产物、本地缓存）时先归档，再加 `--allow-ignored` 删除；`--delete-branch` 只删本工具建的 `mozi-<id>` 分支，且必须已合入当前 `HEAD`。收尾时对 `removable` 且已验收的逐片清理，最后 `git worktree prune`；切片刻度清完后 `.worktrees/.gitignore` 会留着，容器继续被忽略，主工作树不会变脏。

## 8 自检与 CI

本仓库（维护墨子本身）改 `skills/**`、`docs/mozi/**`、`mozi.py` 或 `manifest.json` 后跑：

```bash
python3 docs/mozi/scripts/check.py            # 知识层形态
python3 mozi.py status -t .agents             # 清单与文件双向一致 + 目标漂移
python3 mozi.py doctor -t .agents             # 发布链诊断
python3 -m unittest discover -s tests         # 发布面、发布器、门禁、worktree 的行为
python3 tests/gate_drill.py                   # 门禁行为试跑：候选失效、判据放宽、降级、派发冲突
python3 tests/parallel_drill.py               # 并行切片：建/集成/冲突/清理
python3 tests/usage_drill.py                  # 本文示例的端到端复跑
```

本仓库 CI（`.github/workflows/check.yml`）跑前四条中的 `check.py` 与 `unittest`。`tests/test_usage_guide.py` 把本文与本仓库的 CLI 钉在一起：`mozi.py`、`check.py`、`gate.py`、`worktree.py` 的每个子命令与选项、每个 profile、每个 playbook 都必须在本文出现，缺一个就失败。

目标项目侧只需要（前提：`.agents/` 已接入过——它是本地目录、通常不进 Git，新 clone 上 `status`/`doctor` 会如实报「全部 missing」）：

```bash
python3 docs/mozi/scripts/check.py            # 知识层形态
python3 ~/tools/mozi/mozi.py doctor -t .agents
```

## 9 故障排查

| 症状 | 原因 | 处置 |
| --- | --- | --- |
| `error: 目标已存在且与源不一致：<路径>` | 目标位置是真实文件/目录/指向别处的链接 | managed 加 `--managed=overwrite`；技能加 `--force`；先确认没丢本地内容 |
| `error: 找不到技能目录 …/skills` / `找不到 …/manifest.json` | 在错误的 checkout 里执行 | 用 `<墨子>/mozi.py` 的绝对路径，或 `cd` 到 checkout |
| `error: 未知 profile：xxx（可用：…）` | profile 名写错 | 取值只能是 `core`/`engineering`/`unity`/`skynet`/`photocraft`/`all`，定义在 `manifest.json` |
| `error: --seeded=… 与 --strategy=… 冲突` | 同时给了两组策略 | 只用一个；想按归属分别处理就用分组开关 |
| `error: migrate 目前只支持 --dry-run` | 忘了 `--dry-run` | 补上；`migrate` 只预览，真正升级用 `copy` + `link` |
| `error: --to x 不是当前发布版本 y` | 目标版本与 checkout 不一致 | `--to` 取 `manifest.json` 的 `version`；要升到别的版本先切 checkout |
| `manual: --from 2.0.0 低于最低兼容版本 3.0.0：需要人工迁移` | 跨过兼容边界 | 按目标项目文档人工迁移，不要指望自动预览 |
| `error: 目标上还留着已退役的位置：…（跑一次 copy 清理）` | `retired` 残留 | `python3 mozi.py copy -t <目标>` |
| `error: 正文提到只在墨子仓库成立的路径：tests/`（`check.py`） | 发布出去的文档写了仓库侧命令 | 把该命令移进根 `AGENTS.md`（seeded，发布时会被剪掉）或在 `seed:cut` 块里 |
| `error: 条目不符合格式：- [YYYY-MM-DD｜来源] …`（`check.py lessons`） | 教训条目缺来源/箭头/执行者 | 按 §5.3 格式重写；来源与执行者只能取闭集值 |
| `error: 技能名重名：x 同时在 …` | 两个分类下有同名技能 | 改名；profile 与 sibling 引用只认技能名 |
| `doctor` 报 `sibling 死链` | 只链接了模式技能，`mozi-mode` 不在目标上 | `link --profile <模式>`（会带上 `mozi-mode`） |
| `doctor` 报 `check.py 退出 1：…` | 目标知识层形态坏了 | 按 `docs/mozi/scripts/check.py` 的 `FAIL` 行修，或 `copy` 覆盖 managed 部分 |
| `status` 报 `profile: custom` | 目标链接集合与任何 profile 都不一致 | 用 `link --profile <想要的那个>` 对齐；`status` 的 `next:` 行已给出命令 |
| `gate.py` 返回 `stale-candidate` | 旧 receipt 对新候选 | 旧证据只是历史，重跑 A/B/C/D |
| `gate.py` 返回 `bad-criteria` | `criteria` 与判据载体对不上（改写、放宽、删项），或载体不在候选提交树里 | 把载体的判据小节与 `criteria` 改成同一份文本，并让载体随候选提交；改判据即新版本，旧证据作废 |
| `gate.py` 返回 `dirty-criteria` | 判据载体在工作区有未提交改动 | 先提交或还原载体：作者取证读的是工作区那份，它与候选不一致时两条记录说的不是同一版判据 |
| `gate.py` 返回 `dispatch-conflict` | B/C 用了同一 worktree/run_id/时间 | 两次不同派发，`run_id`、`worktree`、`dispatched_at` 三者互不相同 |
| `worktree.py` 返回 `dirty-worktree` | 主工作树或切片有未提交改动 | 先提交或回收成果；`.mozi/` 入库，未提交的交接包与证据也算脏 |
| `worktree.py` 返回 `location-not-ignored` | 落点本身不合格：`.worktrees/` 是符号链接、被同名文件占用、或建不了/写不了（权限）；`--location outside` 的落点穿过符号链接进了仓库工作树 | 把 `.worktrees/` 换成仓库内的普通目录，或修权限；树外落点改用树内位置或修正链接 |
| `create` 返回 `ignored_by: "none"` 与 `warnings` | 没有任何忽略规则管住这个切片（否定规则把它重新纳入、仅目录负则、或它已被跟踪） | 补一行 `*` 到 `.worktrees/.gitignore`，或让仓库规则忽略 `.worktrees/`；警告不影响切片可用，但此时 `git add -A` 会把它收成 gitlink |
| `message` 含 `未收干净（需要人工清理）` | 回滚被文件系统挡住（目录只读、`worktree lock`、EBUSY）：残留路径已列出，注册与分支通常已收掉 | 按列出的路径人工删除，再 `git worktree prune`；不要以为工具已回收 |
| `message` 含 `刚刚被别的进程写入` | 创建容器忽略文件时被并发抢先（O_EXCL） | 重跑一次 `create`；或先确认该文件忽略整个 `.worktrees/` |
| 未跟踪文件明明存在却报「干净」 | 环境里设了 `status.showUntrackedFiles=no` | `create` 的脏改动判据已带 `-uall`，不受它影响；**已知缺口**：`audit`/`remove` 的「含被忽略文件」判据（`has_ignored_files`）还没带，这条配置下会把带构建产物的切片报成 `removable`，`remove --verified` 不加 `--allow-ignored` 也照删。该配置存在时先手动加 `--allow-ignored` 并先归档，或临时设回 `normal` 再跑 `audit` |

## 10 速查表

退出码：`0` 通过 · `1` 违规/漂移/拒绝（可修）· `2` 用法错误（参数、清单、版本号）。

输出行前缀（`mozi.py`）：

| 前缀 | 命令 | 含义 |
| --- | --- | --- |
| `link:` / `would link:` | `link` | 建立链接（dry-run 时带 `would`） |
| `unlink:` / `unlink broken:` / `unlink (not in profile):` | `link` / `unlink` | 删除链接及原因 |
| `skip:` | `unlink` | 不是本 checkout 的链接，保留 |
| `copy:` / `would copy:` | `copy` | 写入一份文件 |
| `overwrite:` / `would overwrite:` | `copy` | 覆盖已有 managed 文件（或非目录占位） |
| `keep:` | `copy` | `preserve-local` 策略下保留目标内容 |
| `stale:` | `copy` | seeded 副本与当前模板不同，保留目标内容 |
| `remove:` / `would remove:` | `copy` | 清理退役位置 |
| `create:` | `copy` | 建立 `directories` 目录 |
| `seed:` / `preserve:` | `migrate` | seeded 缺失将写入 / 已存在不动（预览） |
| `mkdir:` | `migrate` | 将建立 `directories` 目录（预览） |
| `manual:` | `migrate` | 需要人工处理的项（foreign 占位、低于 `min_compatible`、profile 不一致、sibling 死链） |
| `done:` | 全部写命令 | 摘要（动作数、跳过数、清理数） |
| `error:` | 全部 | 失败原因（stderr） |
| `next:` | `status` | 建议的下一条命令（stderr） |

`status` 状态：`same` / `missing` / `differs` / `foreign` / `broken`。`doctor` 行：`OK` / `FAIL` + `建议：`。

常用命令：

```bash
python3 mozi.py link   -t .agents --profile core
python3 mozi.py copy   -t .agents
python3 mozi.py status -t .agents [--format json]
python3 mozi.py doctor -t .agents
python3 mozi.py migrate -t .agents --from 4.2.0 --to 5.0.0 --dry-run   # --to 必须是 manifest.json 的 version
python3 mozi.py unlink -t .agents
python3 docs/mozi/scripts/check.py [lessons|links|notes|knowledge|notes-candidates]
python3 skills/mozi/mozi-mode/scripts/gate.py schema
python3 skills/mozi/mozi-mode/scripts/gate.py check --repo . --receipt -
python3 skills/mozi/mozi-mode/scripts/worktree.py check --repo .
```

## 11 设计边界（不做什么）

- **不做一次性集成安装。** 六条命令各自只做一件事，接入顺序与回滚都由你决定。
- **不静默覆盖。** managed 覆盖逐条打印；seeded 一律保留；`--force` 会连 seeded 一起覆盖，名字里就写着危险。
- **不证明证据为真。** `gate.py` 判 receipt 的一致性，独立性固定输出「声明级」；它不执行 receipt 里的字符串，也不证明记录未被伪造。
- **不替人决策。** Agent Note 归档、finding 处置、push 到共享分支都要人确认。
- **规则要有执行者。** 能用检查或测试钉住的不留成文字；只有文字约束的，在 `local/LESSONS.md` 标 `执行者: doc` 或 `无`，让读者一眼看出这条规则没有失败信号。
