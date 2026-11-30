# 墨子 v2

给编码 agent 的轻量工作流加一层可执行的知识体系：一个工作流库、两个代码改进技能、一个 PRD 技能、两个模式技能，加上 vendored 的 Unity/Office 技能与驱动 PhotoCraft 的 gamedev 技能；十三个 playbook、四份知识文件、两层决策记录。

发布器五条命令：`publish`（前门：一次发出技能与知识，并写版本戳）、`status`（唯一只读门禁）、`link`（技能符号链接）、`copy`（知识层真实副本）、`unlink`（回收链接）。

```bash
python3 mozi.py publish -t <项目根> --profile core            # 技能 → <项目根>/.agents/skills/，知识 → <项目根>，写 .mozi/publish.json
python3 mozi.py status  -t <项目根>                           # 只读门禁：清单、源技能树、两个根、版本戳
python3 mozi.py status  -t <项目根> --format json              # 机器可读，可当 CI 门禁
python3 mozi.py link    -t <技能根> --profile core             # 只重建技能链接
python3 mozi.py copy    -t <知识根>                            # 只升知识层
python3 mozi.py unlink  -t <技能根>                            # 只解除指向本 checkout 的链接
```

命令都支持 `--dry-run`；`publish` 额外支持 `--only link|copy`（只做一半）、`--no-stamp`；`--force` 覆盖目标里与源不一致的条目；`unlink` 只解除指向本 checkout 的符号链接。

## 两个根与版本戳

发布物落在两个根上：**知识**（`docs/mozi/`、`AGENTS.md`、`CLAUDE.md`）落**项目根**，**技能**落**技能根下的 `skills/`**，技能根默认 `<项目根>/.agents`，Claude Code 用 `--harness .claude`。v1 把两者叠在同一个目录（`-t .agents` 同时是两者），真实项目却多是「技能在 `.agents/skills`、知识在仓库根」——于是没有一个 `-t` 能让 `status` 判完两个根，门禁长期全红、没人再读它。分开之后 `publish -t <项目根>` 一条命令发完，`status -t <项目根>` 一条命令判完。

`publish` 末尾写 `.mozi/publish.json`（目标侧版本戳，跟着目标仓库入库）：版本号、源 checkout 的 HEAD 与是否 dirty、每个 managed 文件的指纹、每个 seeded 模板剪裁后的指纹，以及**每个 harness 一槽**的技能链接落点与 profile。指纹记的是**上游**内容，所以 `status` 能做三方比对（目标当前 / 戳里的上游版本 / 当前源），把四种以前混在一起的状态分开：

| 状态 | 含义 | 处置 |
| --- | --- | --- |
| `local-modified` | 目标改过这份 managed 文件 | 手工合并，或 `publish` 覆盖，或 `--managed=preserve-local` 长期保留 |
| `upstream-newer` | 目标还是我们发的原件，是上游前进了 | 跑 `publish`；不打戳就分不出来，这也是「技能已新版、知识还是旧版」的信号 |
| `checkout-mismatch` | 技能链接指向**另一份 checkout** | `publish --force`；v1 与 v2 并存时就是这个状态 |
| `stale:`（seeded） | 上游模板变了，目标副本没动 | 模板归你所有；需要重装才用 `--seeded=overwrite` |

技能是符号链接、锁不住内容，所以「技能是哪一版」由它指向的 checkout 的 HEAD 代言——版本戳记下这个 HEAD。想真锁死技能版本只能改成 vendored 拷贝，那会丢掉「改源头即生效」，本仓库不做。

**一个项目可以接多个 harness**（`.agents` 与 `.claude` 同时有 `skills/`）。戳按 harness 分槽记，`publish --harness X` 只改 X 那一槽；`status` 不带 `--harness` 时**把戳里记的每一槽都判一遍**，任一漂移即退出 1，逐条状态行用 `[.claude]` 这样的前缀标明是哪一槽。只判一槽是危险的：另一槽的技能被删掉，门禁会安静地退出 0。

## profile 与升级策略

`manifest.json` 的 `profiles` 决定 `link` 发布哪些技能：`core`（最小接入：工作流 + 代码库改进 + PRD）、`unity`、`skynet`、`photocraft`、`gamedev-fullstack`（客户端 + 服务端全域：`all` 的子集）、`all`。技能依赖共享的 `mozi-mode`，profile 定义缺了它由 `status` 与 `link --profile` 一起报错。

`gamedev-fullstack` 当前与 `all` 逐项相同。这是允许的（`profile_problems` 对 `all` 不做内容重复判定），但代价是 `infer_profile` 按字典序先命中 `all`：目标上没有版本戳时，这一组链接会被反推成 `all`。已发布过的目标不受影响，戳里记着真实 profile 名；手工新建链接的目标要判准，得跑一次 `publish --profile gamedev-fullstack`。技能依赖共享的 `mozi-mode`，profile 定义缺了它由 `status` 与 `link --profile` 一起报错。

`copy` 的升级策略按归属分成两个开关：`--managed` 与 `--seeded`，各取 `fail` / `preserve-local` / `overwrite`。默认值就是归属本身：managed 归上游，默认 `overwrite`，覆盖时逐条打印 `overwrite:`；seeded 归目标项目，存在即跳过，默认 `preserve-local`，上游模板已变时打印 `stale:`，重装用 `--seeded=overwrite`。有版本戳时 `status` 也能算出同一件事（比对戳里的模板指纹与当前模板），不必等下一次 `copy`。

`manifest.json` 分两层：`managed` 归上游所有（`docs/mozi/AGENTS.md`、`agent-notes/README.md`），`status` 比内容；`seeded` 归目标项目所有（`AGENTS.md`、`CLAUDE.md`、`docs/mozi/local/` 下的六份文件），`status` 只比存在性。`managed` 与 `seeded` 条目里的 `<!-- seed:cut -->` 块是上游专有的具体条目与仓库侧命令，`copy`/`publish` 发布时一律剪掉（标记说的是「不发给目标」，与归属无关）；标记不配对时 `copy` 报错，不写入半份。

`directories` 列出发布后目标上必须存在的目录，当前为 `.mozi/handoff` 与 `.mozi/reports`。`copy` 用 `mkdir -p` 建出来并计入摘要，`status` 把缺失或被文件占着报成漂移。目录内容归目标项目所有——上游只保证目录存在，不比内容、不清理。

技能根按 harness 选：pi、Codex 等用默认的 `.agents`，Claude Code 用 `--harness .claude`。只是升级已有 v1 目标时，仍可像从前那样把 `-t` 直接指向那个目录（`status` 的 `roots:` 行会说明这次用的是哪种布局）。

## 怎么验证

本仓库**没有测试目录**，也没有冒烟脚本。可复跑的检查只剩两条（CI 跑同一份）：

```bash
grep -rnE 'chec[k]\.py|gat[e]\.py|test[s]/' skills docs/mozi --include=*.md \
  | grep -vE 'agent-notes|docs/mozi/local/'                    # 活文档不许指向已删机制
python3 -m py_compile mozi.py                                        # 发布器语法
```

改动必须在回复里附上这两条的真实输出。`status` 顺带判清单与文件的双向一致：`docs/mozi/` 下漏声明或清单里多声明都会退出 1。

**发布器没有自动化回归。** 改 `mozi.py` 时自己搭临时目录，把受影响的路径逐条跑一遍再把输出贴进回复：两个根（知识落 `-t`、技能落 harness）、版本戳的三个状态（`local-modified`/`upstream-newer`/`checkout-mismatch`）、`--dry-run`/`--no-stamp`/`--harness`/`--only`、写入失败不写戳、版本戳坏掉时降级但不被静默覆盖、用户自己的 `skills/` 不被当成技能根。

## 目录

| 路径 | 作用 |
| --- | --- |
| `skills/<分类>/<技能>/` | 技能树：一层分类目录（mozi、gamedev、unity、office），发布为目标 `skills/<技能>` 的平铺链接 |
| `skills/mozi/mozi-mode/` | 工作流库：路由、原则、13 个 playbook、`GATES.md`（交付证据合同）、`PARALLEL.md`（并行切片） |
| `skills/mozi/mozi-overhaul/` | 全面代码改造：默认直接删减多余概念/层次/重复并实际改造；用户要方案时进体检模式，枚举候选后停下等确认 |
| `skills/mozi/mozi-prd/` | PRD 与实现要求：篇幅随复杂度调整、最多 6 条需求的 PRD 提示词 |
| `skills/gamedev/` | 游戏开发领域技能：`unity-mode`、`skynet-mode` 两个薄模式技能（触发表走 mozi-mode 的 playbook） |
| `skills/gamedev/photocraft/` | 驱动 PhotoCraft：无头转换与批处理、引擎命令、控制通道与截图、MCP |
| `skills/gamedev/fantasy-net/` | Fantasy.Net / Fantasy.Unity 框架参考（vendored：ECS、FTask、协议、Roaming/Address、服务发现、K8s 部署、Unity 接入） |
| `skills/gamedev/skynet-dev/` | skynet Lua 服务端开发与复审：服务模型、消息契约、cluster、socket 分包、sproto、sharedata、存储、debug_console |
| `skills/gamedev/next-dev/` | nextmvp 全栈开发入口：放置判定、协议/配置表流水线、双端 Handler、构建与冒烟判据 |
| `AGENTS.md` / `CLAUDE.md` | 代理入口（seeded：目标项目拿到后归自己） |
| `docs/mozi/` | 知识层：AGENTS（代理入口）与 `agent-notes/`，归上游所有 |
| `docs/mozi/local/` | 目标项目自己的知识库：USER、MEMORY、ARCHITECTURE、LESSONS，只写一遍，之后归目标项目改 |
| `docs/mozi/agent-notes/` | 决策记录：`{lifecycle}/{class}/yyyy-mm-dd-<slug>.md` |
| `mozi.py` | 发布器：`publish` / `status` / `link` / `copy` / `unlink` |
| `.pi-lens.json` | 把 vendored 的 `skills/unity`、`skills/office`、`skills/gamedev/fantasy-net` 排除在诊断之外 |

## 设计取向

**宁缺毋滥，规则要有执行者。** 能用类型或一条可复跑命令钉住的规则，不留成文字。

本版本删掉了三样曾经很重的东西，理由记在 Agent Note 里：

- `tests/`（6 078 行）——约一半在钉文档措辞，改了措辞就红，行为没变也红。
- `gate.py`（1 047 行）——它自己声明的保证是「声明级」，交付的证据是回复里的文字，不需要一个解析器。
- `check.py`（486 行）——它判的目录结构已被收成两层，其中 `notes-candidates` 按构造永不触发。

本版本又删掉了 `scripts/`（`smoke.sh` 412 行 + `mutation_check.sh` 77 行）。代价写在明处：**发布器现在完全没有自动化回归**，只有语法检查与死引用检查；`publish`/`status` 的状态机、两个根、版本戳降级这些约定，改一次就得人工在临时目录里核一次。文档漂移也不再有检测器。这是明知的取舍，不是遗漏。
