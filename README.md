# 墨子 v2

给编码 agent 的轻量工作流加一层可执行的知识体系：一个工作流库、两个模式、一个改进技能，加上 vendored 的 Unity/Office 技能与驱动 PhotoCraft 的 craft 技能；十三个 playbook、四份知识文件、一套决策记录规范。执行者有六个：`mozi.py doctor`（发布状态诊断）、`mozi.py status`（发布面门禁）、`docs/mozi/scripts/check.py`（知识层形态）、技能里的 `scripts/gate.py`（交付证据一致性）、`tests/`（前四者的行为）、技能里的行数预算。

完整接口、逐条示例与故障排查见 [USAGE.md](docs/USAGE.md)。

## 六条命令

```bash
python3 mozi.py doctor -t <目标目录>                          # 只读诊断：清单、技能树、目标链接、知识层、check.py
python3 mozi.py link   -t <目标目录> --profile core           # 技能 → <目标>/skills/，符号链接
python3 mozi.py copy   -t <目标目录>                          # 知识层 → 目标：managed 升版并打印 overwrite:，seeded 存在即跳过
python3 mozi.py status -t <目标目录> --format json            # 只读比对，可当门禁或喂给脚本
python3 mozi.py migrate -t <目标目录> --from 4.0.0 --to 4.1.0 --dry-run   # 只读迁移预览
python3 mozi.py unlink -t <目标目录>                          # 只解除指向本 checkout 的链接
```

发布命令都支持 `--dry-run`；`link` 支持 `--force`（覆盖目标里与源不一致的条目）；`unlink` 只解除指向本 checkout 的符号链接。`link` 建立新链接前会先删掉 `<目标>/skills` 里指向已不存在路径的失效链接，仍有效的链接（包括指向别处的）一律不动。`migrate` 目前只做预览，必须带 `--dry-run`。

`doctor` 只读，退出码 0/1/2 区分通过、违规、用法错误；每条失败项给出路径、原因与建议动作，输出末尾统一是「结论 / 证据等级 / 证据 / 剩余不确定性」四行。`status --format json` 输出同样的判定，供 CI 消费：技能与知识层逐项状态、归属（linked / managed / seeded）、失效链接、当前 profile、建议动作、总体退出状态。

## profile 与升级策略

`manifest.json` 的 `profiles` 决定 `link` 发布哪些技能：`core`（mozi-mode）、`engineering`（mozi-mode + 代码库改进）、`unity`（Unity 与 office 技能 + mozi-improve + photocraft）、`skynet`（skynet 与 office 技能）、`photocraft`（mozi-mode + PhotoCraft 驱动），都加上 mozi-mode，`all` 覆盖全部。5.0.0 把 `mozi-arch` 与 `mozi-ship` 合并为 `mozi-improve`；升级后重新跑 `link --profile engineering`，`status` 会把旧链接报成 `broken`，`link` 会清理。有 `../mozi-mode/playbooks/` 引用的技能依赖共享的 `mozi-mode`，profile 定义缺了它就由 `doctor`、`status` 与 `link --profile` 一起报错；带 `--profile` 的 `link` 还会清掉本 checkout 在 profile 外的链接。不指定 profile 时行为与从前一致：全部链接。

`copy` 的升级策略按归属分成两个开关：`--managed` 与 `--seeded`，各取 `fail`（冲突即失败）/ `preserve-local`（保留目标内容）/ `overwrite`（覆盖）。默认值就是归属本身：managed 归上游，默认 `overwrite`，覆盖时逐条打印 `overwrite:`，不静默替换；seeded 归目标项目，存在即跳过，默认 `preserve-local`，上游模板已变时打印 `stale:` 提示——这是唯一能让目标看见模板演进的信号，重装用 `--seeded=overwrite`。`--strategy` 是同时设定两组的简写，与分组开关取值不同时报用法错误；`--force` 是 `--strategy=overwrite` 的兼容别名，会连 seeded 一起覆盖。

目标项目看到的版本与最低兼容版本（`version` / `min_compatible`）同样来自清单，`migrate` 用它们列出会变更的文件、冲突与需人工处理的项目。

`manifest.json` 把发布物分成两层。`managed` 归上游所有（`docs/mozi/AGENTS.md`、`agent-notes/` 各层 `AGENTS.md`、`scripts/check.py`）：`status` 比内容，内容不同即 `differs`；`copy` 默认用上游版本覆盖，并把每一处覆盖打印出来。`seeded` 归目标项目所有（`AGENTS.md`、`CLAUDE.md`，以及 `docs/mozi/local/` 下的 `USER.md`、`MEMORY.md`、`ARCHITECTURE.md`、`LESSONS.md`）：`status` 只比存在性，`copy` 只在缺失时写入，已存在一律不动。目标项目看到一个 `local/` 目录就知道「这里归我改」，不用先读文档。seeded 条目里的 `<!-- seed:cut -->` 块是上游专有的具体条目与仓库侧命令，`copy` 发布时剪掉，目标项目拿到的是只剩说明性文字的模板；标记不配对时 `copy` 直接报错，不写入半份。`retired` 列出已退役的旧位置，`copy` 会把目标上的旧副本删掉，`status` 则把残留报成错误（退出 1）提示去跑一次 `copy`。

目标目录按 harness 选：Claude Code 用 `-t .claude`，其余 harness（含 pi）用 `-t .agents`。

清单还有一个 `directories` 数组：发布后目标项目上必须存在的目录，当前是 `.mozi/artifacts` 与 `.mozi/handoff`。`copy` 用 `mkdir -p` 建出来并计入摘要（`创建目录 N 项`），已存在则跳过；`status`/`doctor` 把缺失或位置被文件占着报成漂移；`migrate` 预览里是 `mkdir:` 行。目录内容归目标项目所有——上游只保证目录存在，不比内容、不清理。`tests/test_release_surface.py` 反过来钉住一点：发布出去的文档里提到的 `.mozi/<目录>` 必须在清单里声明，否则 `handoff` playbook 让接手人写文件的指令在目标项目上落不了地。

## 自检

```bash
python3 docs/mozi/scripts/check.py     # 知识层：链接、已移除机制、Agent Note 形态、教训条目
python3 mozi.py doctor -t <目标目录>    # 发布诊断：清单、技能树、链接（含 sibling 死链）、知识层、check.py
python3 mozi.py status -t <目标目录>    # 发布面：清单与知识文件双向一致 + 目标漂移 + profile
python3 -m unittest discover -s tests  # 自检器、发布器与证据门禁的行为
python3 tests/parallel_drill.py        # 执行 PARALLEL.md 那段隔离配方，含四个失败现场
python3 tests/gate_drill.py            # 交付门禁的 C0/C1/C2、豁免与预算行为试跑
```

`check.py` 随知识层发布，目标项目跑同一条命令即可自查；正因为它跑在别人的仓库里，它只判 `docs/mozi/` 这棵树——目标项目自己的 `manifest.json`、`skills/` 与根文档不归它判。发布面契约在本仓库侧执行：清单与文件双向一致、profile 定义与 sibling 依赖由 `mozi.py status` / `doctor` 判，技能 frontmatter、行数预算（含技能根目录规程）、playbook 契约（不适用 / 完成判据 / 证据）、审计技能的确认门与触发词、技能级路由用例与根文档链接由 `tests/test_release_surface.py` 判。

`local/LESSONS.md` 的条目格式、来源与执行者闭集、活跃条数与单条长度也由 `check.py` 的 `lessons` 项执行——这套契约原本只写在文档里，靠写的人自觉；校验器把它变成了失败信号。仍然只留在文字里的，是「什么时候写」这类需要人的判断：条目值不值得写、该不该合并，复审时看。

## 目录

| 路径 | 作用 |
| --- | --- |
| `skills/<分类>/<技能>/` | 技能树：一层分类目录（mozi、unity、office、craft），发布为目标 `skills/<技能>` 的平铺链接，指向具体技能目录 |
| `skills/mozi/mozi-mode/` | 工作流库：路由、原则、playbook、`GATES.md`（交付证据合同）、`PARALLEL.md`（并行切片）与 `scripts/gate.py` |
| `skills/mozi/mozi-improve/` | 代码库改进：用架构与质量/对标两条 lens 列出缺陷、能力缺失与深化候选，等确认后按切片执行 |
| `skills/craft/photocraft/` | 驱动 PhotoCraft：无头转换与批处理、引擎命令、控制通道与截图、MCP |
| `AGENTS.md` / `CLAUDE.md` | 代理入口（seeded：目标项目拿到后归自己） |
| `docs/mozi/` | 知识层：AGENTS（代理入口）与 `agent-notes/`、`scripts/`，归上游所有 |
| `docs/mozi/local/` | 目标项目自己的知识库：USER、MEMORY、ARCHITECTURE、LESSONS，只写一遍，之后归目标项目改 |
| `docs/mozi/agent-notes/` | 决策记录：proposed / implemented / rejected / archived |
| `docs/mozi/scripts/check.py` | 知识层自检入口（随知识层发布） |
| `mozi.py` | 发布器：`link` / `copy` / `unlink` / `status` / `doctor` / `migrate`；`status` 同时是发布面的门禁 |
| `tests/` | 发布器、自检器与发布面的行为测试 |

## 设计取向

规则要有执行者。能用检查或测试钉住的规则不留成文字；只写成文字的，在 `local/LESSONS.md` 里标 `执行者: doc` 或 `无`，让读者一眼看出这条规则没有失败信号。
