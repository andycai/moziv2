# 墨子 v2

给编码 agent 的轻量工作流加一层可执行的知识体系：一个技能、十三个 playbook、四份知识文件、一套决策记录规范。执行者有四个：`mozi.py status`（发布面）、`docs/mozi/scripts/check.py`（知识层形态）、`tests/`（前两者的行为）、技能里的行数预算。

## 四条命令

```bash
python3 mozi.py link   -t <目标目录>   # 技能 → <目标>/skills/，符号链接；先清掉该目录里失效的旧链接
python3 mozi.py copy   -t <目标目录>   # 知识层 → 目标，managed 升级到最新，seeded 只写一遍
python3 mozi.py status -t <目标目录>   # 只读比对，有漂移时退出码 1，可直接当门禁
```

四条命令都支持 `--dry-run`；`link`、`copy` 支持 `--force`（会丢掉目标本地改写）；`unlink` 只解除指向本 checkout 的符号链接。`link` 建立新链接前会先删掉 `<目标>/skills` 里指向已不存在路径的失效链接，仍有效的链接（包括指向别处的）一律不动。

`manifest.json` 把发布物分成两层。`managed` 归上游所有（`docs/mozi/AGENTS.md`、`agent-notes/` 各层 `AGENTS.md`、`scripts/check.py`）：`status` 比内容，`copy` 直接升级。`seeded` 归目标项目所有（`AGENTS.md`、`CLAUDE.md`，以及 `docs/mozi/local/` 下的 `ARCHITECTURE.md`、`MEMORY.md`、`LESSONS.md`）：`status` 只比存在性，`copy` 只在缺失时写入。目标项目看到一个 `local/` 目录就知道「这里归我改」，不用先读文档。seeded 条目里的 `<!-- seed:cut -->` 块是上游专有的具体条目与仓库侧命令，`copy` 发布时剪掉，目标项目拿到的是只剩说明性文字的模板；标记不配对时 `copy` 直接报错，不写入半份。`retired` 列出已退役的旧位置，`copy` 会把目标上的旧副本删掉，`status` 则把残留报成错误（退出 1）提示去跑一次 `copy`。

目标目录按 harness 选：Claude Code 用 `-t .claude`，其余 harness（含 pi）用 `-t .agents`。

## 自检

```bash
python3 docs/mozi/scripts/check.py     # 知识层：链接、已移除机制、Agent Note 形态
python3 mozi.py status -t <目标目录>    # 发布面：清单与知识文件双向一致 + 目标漂移
python3 -m unittest discover -s tests  # 自检器与发布器的行为
```

`check.py` 随知识层发布，目标项目跑同一条命令即可自查；正因为它跑在别人的仓库里，它只判 `docs/mozi/` 这棵树——目标项目自己的 `manifest.json`、`skills/` 与根文档不归它判。发布面契约在本仓库侧执行：清单与文件双向一致由 `mozi.py status` 判，技能 frontmatter、行数预算与根文档链接由 `tests/test_release_surface.py` 判。

只留在文字里的规则不被脚本校验：`local/LESSONS.md` 的条目格式与容量由写的人保证，因为校验空壳的成本高于它拦住的错误。

## 目录

| 路径 | 作用 |
| --- | --- |
| `skills/mozi-mode/` | 唯一的技能：路由、原则、playbook |
| `AGENTS.md` / `CLAUDE.md` | 代理入口（seeded：目标项目拿到后归自己） |
| `docs/mozi/` | 知识层：AGENTS（代理入口）与 `agent-notes/`、`scripts/`，归上游所有 |
| `docs/mozi/local/` | 目标项目自己的知识库：ARCHITECTURE、MEMORY、LESSONS，只写一遍，之后归目标项目改 |
| `docs/mozi/agent-notes/` | 决策记录：proposed / implemented / rejected / archived |
| `docs/mozi/scripts/check.py` | 知识层自检入口（随知识层发布） |
| `mozi.py` | 发布器；`status` 同时是发布面的门禁 |
| `tests/` | 发布器、自检器与发布面的行为测试 |

## 设计取向

规则要有执行者。能用检查或测试钉住的规则不留成文字；只写成文字的，在 `local/LESSONS.md` 里标 `执行者: doc` 或 `无`，让读者一眼看出这条规则没有失败信号。
