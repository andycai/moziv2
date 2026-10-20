# 墨子 v2

给编码 agent 的轻量工作流加一层可执行的知识体系：一个技能、八个 playbook、四份知识文件、一套决策记录规范，全部由 `docs/mozi/scripts/check.py` 机械校验。

## 三条命令

```bash
python3 mozi.py link   -t <目标目录>   # 技能 → <目标>/skills/，符号链接；先清掉该目录里失效的旧链接
python3 mozi.py copy   -t <目标目录>   # 知识层 → <目标>/docs/mozi/，真实副本，归目标项目所有
python3 mozi.py status -t <目标目录>   # 只读比对，有漂移时退出码 1，可直接当门禁
```

四条命令都支持 `--dry-run`；`link`、`copy` 支持 `--force`（会丢掉目标本地改写）；`unlink` 只解除指向本 checkout 的符号链接。`link` 建立新链接前会先删掉 `<目标>/skills` 里指向已不存在路径的失效链接，仍有效的链接（包括指向别处的）一律不动。

## 自检

```bash
python3 docs/mozi/scripts/check.py     # 链接、frontmatter、发布面、知识层、Agent Note
python3 -m unittest discover -s tests  # 发布器与自检器的行为
```

`check.py` 随知识层发布，目标项目跑同一条命令即可自查。

## 目录

| 路径 | 作用 |
| --- | --- |
| `skills/mozi-mode/` | 唯一的技能：路由、原则、playbook |
| `docs/mozi/` | 知识层：SOUL、USER、ARCHITECTURE、MEMORY、LESSONS |
| `docs/mozi/agent-notes/` | 决策记录：proposed / implemented / rejected / archived |
| `docs/mozi/scripts/check.py` | 唯一自检入口 |
| `mozi.py` | 发布器 |
| `tests/` | 发布器与自检器的行为测试 |

## 设计取向

规则要有执行者。能用检查或测试钉住的规则不留成文字；只写成文字的，在 `LESSONS.md` 里标 `执行者: doc` 或 `无`，并由自检器统计出来。
