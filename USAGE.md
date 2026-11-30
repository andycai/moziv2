# 墨子（mozi）使用指南

面向两类人：把墨子接入自己项目的人，和在本仓库里维护墨子的人。全文命令都能直接复制执行。

一句话：`publish` 一次把技能发布成符号链接（源码只有一份，改源头即生效）、把知识层发布成真实副本（目标项目拥有并改写），并写下版本戳；`status` 是唯一的只读门禁，`link`/`copy`/`unlink` 保留给只动一半的场合。

> 本文终端输出取自一次真实运行（macOS，Python 3.14）。两个绝对路径前缀缩写成 `<墨子>`（本仓库 checkout）与 `<目标>`（目标目录），除此之外逐字保留，包括退出码。

## 0 概念模型

墨子发布两类东西，规则相反，混起来就会丢工作：

| | 技能（skills） | 知识层（knowledge） |
| --- | --- | --- |
| 发布方式 | 符号链接 `<技能根>/skills/<技能>` | 真实文件副本，落在 `<项目根>/` 下的仓库相对路径 |
| 源码份数 | 只有一份（`skills/<分类>/<技能>/`），改源头即生效 | 每个项目一份自己的副本 |
| 归属 | 上游（本仓库） | 目标项目 |
| `status` 怎么判 | 链接是否指向本 checkout：`same / missing / foreign / broken / checkout-mismatch`（后者指指向另一份 checkout） | managed 三方比对：`same / missing / foreign`；有戳时内容不同的那一项分成 `local-modified`（目标改过）与 `upstream-newer`（上游前进过），没有戳时统一报 `differs`。seeded 只比存在性 |
| `publish` 默认怎么升 | 重建链接 | managed 覆盖并打印 `overwrite:`；seeded 存在即跳过 |
| 想改内容 | 改 `skills/` 源树 | 直接改目标项目里的副本 |

三条贯穿全部命令的约定：

1. **日常一条 `publish`。** 它做三件事，但属于同一次发布：重建技能链接、升级知识层、写版本戳。需要只做一半时用 `--only link|copy`，或直接用 `link`/`copy`。
2. **退出码只有三种。** `0` 通过；`1` 发现违规、漂移或写入失败（可修）；`2` 用法错误（参数、清单结构、版本号）。写入失败也算 1——退出 0 加一份新戳，等于把「没发出去」记成「已发布」。
3. **两个根。** `-t` 给 `publish`/`status` 时是**项目根**：技能落到 `<项目根>/.agents/skills/`（或 `--harness .claude`），知识落到 `<项目根>/docs/mozi/`。把 `-t` 直接指向 v1 的技能目录（那里已有 `skills/`）仍按旧单根布局处理，`status` 的 `roots:` 行会写明这次用的是哪种。

前置条件：Python ≥ 3.10（`mozi.py` 使用 `X | None` 注解）、能跑 `git`（并行切片隔离需要）。

## 1 五分钟接入

```bash
git clone <墨子仓库> ~/tools/mozi          # 拿到 checkout，之后所有命令都用它的绝对路径
cd ~/code/my-project                        # 你的项目
python3 ~/tools/mozi/mozi.py publish -t . --profile core   # 一条命令发完两个根
python3 ~/tools/mozi/mozi.py status  -t .                  # 期望退出码 0
```

`publish` 与 `status` 的真实输出（节选）：

```text
roots:   project=<目标> harness=<目标>/.agents（默认 .agents）
profile: core
link: <目标>/.agents/skills/mozi-mode -> <墨子>/skills/mozi/mozi-mode
link: <目标>/.agents/skills/mozi-overhaul -> <墨子>/skills/mozi/mozi-overhaul
link: <目标>/.agents/skills/mozi-prd -> <墨子>/skills/mozi/mozi-prd
链接: 3 项，跳过 0 项，清理失效链接 0 项，清理 profile 外链接 0 项
create: <目标>/.mozi/handoff
create: <目标>/.mozi/reports
copy: <墨子>/docs/mozi/AGENTS.md -> <目标>/docs/mozi/AGENTS.md
copy: <墨子>/AGENTS.md -> <目标>/AGENTS.md
copy: <墨子>/docs/mozi/local/USER.md -> <目标>/docs/mozi/local/USER.md
拷贝: 15 项，跳过 0 项，创建目录 2 项
stamp: <目标>/.mozi/publish.json（6.2.0 @ <commit>，profile core）

$ python3 ~/tools/mozi/mozi.py status -t .
profile: core（version 6.2.0，schema 6）
roots:   project=<目标> harness=<目标>/.agents（版本戳记录）
publish: 6.2.0 @ <commit>（<时间>，profile core）
status: same 18
        seeded 本地所有：8 项只比存在性，改内容不算漂移
```

接入后的目标树（知识落项目根，技能落技能根）：

```text
<目标>/
├── AGENTS.md                     # seeded 模板（已剪掉上游专有片段）
├── CLAUDE.md                     # seeded 模板
├── .agents/
│   └── skills/
│       └── mozi-mode -> <墨子>/skills/mozi/mozi-mode
├── docs/mozi/
│   ├── AGENTS.md                 # managed：代理入口
│   ├── agent-notes/README.md     # managed：决策记录规范
│   └── local/                    # seeded：USER / MEMORY / ARCHITECTURE / LESSONS / UNITY-GUIDE / SKYNET-GUIDE
└── .mozi/
    ├── handoff/                  # 交接文件落盘处（内容归目标项目）
    ├── reports/                  # mozi-overhaul 的方案/报告（内容归目标项目）
    └── publish.json              # 版本戳：这一版发了什么（发布器写，跟着仓库入库）
```

技能根按 harness 选，用 `--harness` 指定（默认 `.agents`）：

| harness | `--harness` | 技能可见位置 |
| --- | --- | --- |
| pi、Codex 等其余 harness | `.agents`（默认） | `<项目根>/.agents/skills/` |
| Claude Code | `.claude` | `<项目根>/.claude/skills/` |

v1 的 `-t .agents` 用法仍然成立：`-t` 指向的目录里已有 `skills/` 时按旧单根布局处理，知识也落在那个目录里（`status` 的 `roots:` 行会写明来源）。

## 2 命令参考

`python3 mozi.py --help` 打印命令清单与易错开关；`python3 mozi.py <命令> --help` 打印该命令的参数。脚本以自身所在目录为源，因此在任意 cwd 下都能执行。

| 命令 | 作用 |
| --- | --- |
| `publish -t <项目根> [--harness <名>] [--profile <名>] [--only link/copy] [--no-stamp] [策略开关]` | 一次发布：技能链到 `<技能根>/skills`、知识拷到 `<项目根>`、写 `.mozi/publish.json` 版本戳 |
| `status -t <项目根> [--harness <名>] [--format json]` | 只读门禁：清单与文件双向一致、源技能树、技能根与 sibling 死链、知识层、当前 profile、版本戳 |
| `link -t <技能根> [--profile <名>] [--force]` | 只建技能符号链接；`--profile` 只链接该 bundle 并清掉 profile 外的本 checkout 链接 |
| `copy -t <知识根> [--managed 或 --seeded <策略>] [--strategy <策略>] [--force]` | 只发知识层：managed 升级、seeded 只补缺、`directories` 建目录 |
| `unlink -t <技能根>` | 只删指向本 checkout 的技能符号链接 |

通用参数：

| 参数 | 含义 |
| --- | --- |
| `-t, --target` | 必填。`publish`/`status` 收**项目根**，`link`/`copy`/`unlink` 收各自的根；`link`/`copy`/`publish` 会创建它，`status` 只读、不创建 |
| `--dry-run` | 只打印将要做的动作，不落盘 |
| `--format` | `status` 的输出格式：`text`（默认）或 `json` |
| `--project` | 知识根，默认与 `-t` 相同。给出且与 `-t` 不同时，**`-t` 就是技能根**（不再做推定），适合 `-t .claude --project .` 这种「技能在 harness 目录、知识在仓库根」的布局 |
| `--harness` | 技能根的相对路径（`.agents` / `.claude`），相对 `-t`，**必须落在项目根之内**（`../shared` 或指到项目外一律退出 2，因为槽键会写进目标仓库的戳）。`publish` 可省略——推定顺序是 显式开关 → 版本戳记的最近一槽（或唯一槽）→ 旧单根布局 → `.agents`；`status` 不给时**判戳里记的每一槽**，给了才只判那一槽，结果打印在 `roots:` 行 |
| `--only` | `publish` 只做 `link` 或 `copy` 一段 |
| `--no-stamp` | `publish` 不写版本戳 |

`status` 是唯一的只读判定入口：它同时报漂移与「下一步跑什么」（`next:` 行）。有漂移、漏声明或源技能树不合规时退出 1。

### 2.1 升级策略

`copy` 的两个开关按归属分开，默认值就是归属本身：

| 策略 | `--managed`（默认 `overwrite`） | `--seeded`（默认 `preserve-local`） |
| --- | --- | --- |
| `fail` | 目标内容与源不同即失败 | 目标已存在即失败 |
| `preserve-local` | 保留目标内容并打印 `keep:` | 保留目标内容；上游模板变了打印 `stale:` |
| `overwrite` | 用上游版本覆盖，逐条打印 `overwrite:` | 用上游模板覆盖 |

`--strategy` 是同时设定两组的简写，与分组开关取值不同时报用法错误（`2`），不让其中一个静默胜出。`--force` 是 `--strategy=overwrite` 的别名。

`stale:` 是「上游模板已演进」的信号：`copy` 在跳过一个已存在的 seeded 条目时打印它。有版本戳之后 `status` 也能算出同一件事（对比戳里记录的模板指纹与当前模板），不必等下一次 `copy`。目标副本的内容永远不判漂移——它归目标项目。要重装模板用 `--seeded=overwrite`。

### 2.2 profile

`manifest.json` 的 `profiles` 决定 `link` 发布哪些技能，定义见 [§4](#4-manifestjson-完整字段)。当前六个：`core`（最小接入：工作流 + 代码库改进 + PRD）、`unity`、`skynet`、`photocraft`、`gamedev-fullstack`（客户端 + 服务端全域）、`all`。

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
python3 mozi.py status  -t <项目根>                      # 先看落后了什么
python3 mozi.py publish -t <项目根> --profile <你的 profile>
python3 mozi.py status  -t <项目根>                      # 期望退出码 0
```

`status` 把落后分成两类：`upstream-newer`（目标还是我们发的原件，上游前进了，`publish` 直接覆盖）与 `local-modified`（目标改过，先手工合并，或加 `--managed=preserve-local` 保留）。`publish` 覆盖 managed 时逐条打印 `overwrite:`；seeded 已存在即跳过，模板变了打印 `stale:`。`publish` 末尾会重写版本戳，所以下一次 `status` 的基线就是你刚发布的这一版。

升级只加不删：上游删掉的机制不会随 `publish` 从目标消失，`status` 会把它们列为「目标里有多余的未声明文件」，要人手工 `git rm`。先改引用、再删文件，否则文档与 CI 会指向不存在的路径。

### 3.3 本地改了 managed 文件

有版本戳时 `status` 报 `local-modified`（没有戳时只能报 `differs`，两者混在一起），退出 1。三种处理：不要这些改动（跑 `publish` 覆盖）；要这些改动（先合到上游再发布）；暂时保留（`--managed=preserve-local`，`status` 会一直红着，这是有意的）。

### 3.4 修漂移

| 症状 | 处理 |
| --- | --- |
| `missing` | 跑 `publish`（两个根都补） |
| `differs` | 没有版本戳时的两方差异；跑 `publish`，或按 §3.3 决定保留 |
| `local-modified` | 目标改过 managed 文件；按 §3.3 三选一 |
| `upstream-newer` | 上游前进了；跑 `publish` |
| `checkout-mismatch` | 技能链接指向另一份 checkout（v1 与 v2 并存就是这样）；`publish --force` 换回本 checkout |
| `foreign` | 目标位置被非普通文件占着；移走占用后重跑 |
| `broken` | 链接指向已不存在的路径；`link`/`publish` 会自动清理失效链接 |
| `dead_links` | 技能引用了 `../<技能>/playbooks/`，但那个技能没发布；补进 profile |
| 目标里有多余的未声明文件 | 上游已不再发布的文件（例如 v6 删掉的 `docs/mozi/scripts/check.py`）留在目标里。`publish` 只建链接、升 managed、补 seeded，**没有删除路径**：先改掉引用它的命令与文档，再 `git rm` 掉。`local/` 与 `agent-notes/` 归目标项目所有，不在此判 |
| `stale:` | 上游 seeded 模板变了；目标副本归你，需要时 `--seeded=overwrite` 重装 |
| `warn: 版本戳被忽略` | `.mozi/publish.json` 坏了或是更高版本的 schema；本次降级成两方比对，`publish` 不会覆盖那份戳，要你先处置 |
| `版本戳记的 harness 在项目根之外` | 戳里的槽越界（手改或从别处拷来）；退出 2，改掉或删掉那份戳 |
| `目录存在但未记进版本戳` | 该 harness 目录里有指向本 checkout 的技能链接，却没有对应的戳记录；按 `all` 判，`publish --harness <它>` 可把它正式收进戳 |
| `[.claude]` 前缀 | 多 harness 时标明这条漂移属于哪一槽；修复命令是 `publish --harness .claude` |

### 3.5 解除接入

```bash
python3 ~/tools/mozi/mozi.py unlink -t .agents
```

只删指向本 checkout 的技能符号链接，别的一律不碰。知识层副本归目标项目所有，要删得自己删。

## 4 `manifest.json` 完整字段

```json
{
  "schema": 6,
  "version": "6.2.0",
  "profiles": { "core": ["mozi-mode", "mozi-overhaul", "mozi-prd"] },
  "managed": ["docs/mozi/AGENTS.md", "docs/mozi/agent-notes/README.md"],
  "seeded": ["AGENTS.md", "docs/mozi/local/USER.md"],
  "directories": [".mozi/handoff", ".mozi/reports"]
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

`managed` 与 `seeded` 条目里的 `<!-- seed:cut -->` 与 `<!-- /seed:cut -->` 之间的内容是上游专有的（具体条目、仓库侧命令），`copy`/`publish` 发布时一律剪掉——标记说的是「这段不发给目标」，与条目归谁所有无关。标记不配对时 `copy` 报错，不写半份。剪裁后的文本才是比对基准：`status` 拿目标与它比，所以 managed 的 `same` 指「等于应发布的文本」，不是「与源文件字节相同」。

## 5 知识层怎么用（代理侧）

### 5.1 加载顺序

`docs/mozi/AGENTS.md` 规定：`local/USER.md` → `local/MEMORY.md` → `local/ARCHITECTURE.md` → `local/LESSONS.md`。

`local/` 归目标项目所有（`copy` 只写一遍）；`local/` 之外的 `docs/mozi/` 归上游所有，下次升级会被覆盖。

### 5.2 Agent Notes（决策记录）

完整规范见 [`agent-notes/README.md`](docs/mozi/agent-notes/README.md)。要点：

- 路径是 `{lifecycle}/{class}/yyyy-mm-dd-<slug>.md`：生命周期分 `proposed` / `implemented` / `rejected` / `archived`，分类分 `feature` / `bug-fix` / `simplification` / `architecture` / `process` / `testing`。
- 必需四节：`## 问题`、`## 决策`、`## 曾考虑的替代方案`、`## 后果`。
- 写入门槛：同一变更最多新增一条记录，已有同类记录时改写它；普通实现、测试增补与无取舍的跨文件修改不建记录。
- 归档的处置权归人；候选条件与执行者见 README 的「归档与删除」。

### 5.3 `LESSONS.md` 条目

格式：`- [YYYY-MM-DD｜来源] **简要标题：** 发生了什么 -> 正确做法 ｜ 执行者: <check|test|type|doc|无>`。

执行者按可靠性从高到低：`check` > `test` > `type` > `doc` > `无`。规则的强度由执行者决定，不由措辞决定。**本仓库删掉了自检脚本与测试目录，所以 `check` 与 `test` 两级当前不可达**，能用的最高一级是 `type` 与可复跑命令。

条目上限 15 条、单条 200 字。同一条教训第二次复发，把执行者往上抬一级；抬不上去就承认它实际上没人执行。

### 5.4 自检

本仓库没有自检脚本。改完知识层按三条逐项核，并把命令与输出写进回复：相对链接打得开（跨技能 `../<技能>/playbooks/…` 除外——只在发布后的平铺链接下成立，由 `status` 的依赖检查判）；Agent Note 的路径与四个固定章节；`LESSONS.md` 的条目格式与容量。本仓库（有 `manifest.json` 与 `mozi.py` 的那份）再多一条：`docs/mozi/` 下的知识文件都在清单里声明，`status` 双向判——`manifest.json` 不随发布，目标项目只看得到前三条。

改发布器（`mozi.py`）或清单时，**没有冒烟脚本可跑**：自己在临时目录里跑受影响的路径（两个根、版本戳、四种漂移状态、`--dry-run`、`--only`、写入失败不写戳），把命令与输出附进回复。

## 6 技能怎么用（代理侧）

### 6.1 技能清单

| 技能 | 作用 |
| --- | --- |
| `mozi-mode` | 工作流库：路由、原则、13 个 playbook、`GATES.md`（交付证据合同）、`PARALLEL.md`（并行切片） |
| `mozi-overhaul` | 全面代码改造：默认直接执行；要方案/清单时进体检模式（9 组质量基线 + 对标），枚举后停下等确认 |
| `mozi-prd` | PRD 与实现要求：篇幅随复杂度调整、最多 6 条需求的 PRD 提示词 |
| `unity-mode` / `skynet-mode` | 薄模式技能：复用 mozi-mode 的 playbook，只叠加领域增量 |
| `unity-cli` / `unity-pipeline` / `ui-ugui` | Unity 编辑器与 uGUI 操作（vendored） |
| `docx` / `pdf` / `pptx` / `xlsx` | 办公文档读写（vendored） |
| `photocraft` | 驱动 PhotoCraft：无头转换、引擎命令、控制通道、MCP |
| `fantasy-net` | Fantasy.Net / Fantasy.Unity 框架参考（vendored）：ECS/Scene、FTask、协议、Roaming/Address、服务发现、K8s、Unity 接入 |
| `skynet-dev` | skynet Lua 服务端开发与复审：服务生命周期、消息契约、cluster、socket、sproto、sharedata、存储、观测 |
| `next-dev` | nextmvp 全栈开发入口：代码放置、协议/配置表流水线、双端 Handler、构建与冒烟 |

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
| `status` 报 `目标里有多余的未声明文件` | 上游已不再发布它（或曾经发过、已删）。`publish` 不会删，手工 `git rm`；先改掉引用它的命令与文档 |
| `status` 报 `profile ... 依赖 ... 未包含` | 该技能引用了 `../<技能>/playbooks/`，但 profile 没含那个技能 |
| `link` 后技能不可见 | 目标 `skills/` 里应是**平铺**链接；镜像层级解析不到 |
| `copy` 报 `seed:cut 标记不配对` | 检查 `<!-- seed:cut -->` 与 `<!-- /seed:cut -->` 是否成对 |
| 目标上有旧版本残留文件 | 本版本不再有 `retired` 清理机制，需手工删除；`status` 会列为「目标里有多余的未声明文件」 |
| 从 5.x 升级上来 | `doctor`/`migrate` 已删除；用 `status` 代替 `doctor`，迁移按 §3.2 手工做 |

## 9 速查表

```bash
python3 mozi.py publish -t <项目根> --profile <名>       # 一次发布：技能 + 知识 + 版本戳
python3 mozi.py status  -t <项目根> [--format json]      # 只读门禁，退出 1 = 有漂移
python3 mozi.py link    -t <技能根> --profile <名>       # 只重建技能链接
python3 mozi.py copy    -t <知识根>                      # 只升知识层（managed 覆盖，seeded 补缺）
python3 mozi.py unlink  -t <技能根>                      # 只删指向本 checkout 的链接
```

| 我想 | 命令 |
| --- | --- |
| 看会不会有改动 | 加 `--dry-run` |
| 只发一半（技能或知识） | `publish --only link` / `publish --only copy` |
| 技能根不是 `.agents` | `--harness .claude` |
| `-t` 指技能根、知识在别处 | `--project <知识根>` |
| 覆盖目标对 managed 的改动 | `--managed=overwrite`（默认） |
| 保留目标对 managed 的改动 | `--managed=preserve-local` |
| 重装 seeded 模板 | `--seeded=overwrite` |
| 冲突即失败（CI 用） | `--managed=fail` 或 `--seeded=fail` |
| 换掉指向别的 checkout 的技能链接 | `publish --force` |
| 不想要版本戳 | `--no-stamp` |

## 10 设计边界（不做什么）

- **`publish` 是唯一聚合，也只聚两件。** 它等于 `link` + `copy` + 写版本戳，没有装依赖、没有改 `.gitignore`、没有 `migrate`；`link`/`copy` 仍在，用于只动一半的场合。
- **不锁技能版本。** 技能是符号链接，内容随 checkout 走；版本戳只记下「发布时指向哪个 HEAD」，不改链接语义。真锁版本要 vendored 拷贝，会丢掉「改源头即生效」。
- **不做版本迁移工具。** `migrate`、`retired`、`min_compatible` 已删除；升级按 §3.2 手工做，旧文件手工删（`status` 会点名，不替你删）。
- **不做交付证据门禁。** 没有 receipt、没有 `gate.py`；证据写在回复里。
- **不做自检脚本。** 没有 `check.py`、没有 `tests/`、没有 `scripts/`；改完按 §5.4 的三条核（本仓库多一条清单声明），发布器行为靠人工核。
- **不做自动归档。** 只有条数上限会指出积压，处置权归人。
- **不改写 vendored 上游技能。** `skills/unity/`、`skills/office/` 是原样副本。
- **不替目标项目决定 `.gitignore`。**
