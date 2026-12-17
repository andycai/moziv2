# Agent Note: 发布出去的东西里不留仓库侧指令

Status: implemented

## 问题

技能与知识层都随发布到达目标项目，但两者的文档里反复出现只有墨子 checkout 才有的路径：`tests/test_release_surface.py`、`python3 -m unittest discover -s tests`、`tests/routing_cases.tsv`、裸 `check.py`。目标项目的 agent 读到「跑一次 `python3 -m unittest discover -s tests`」时，那条命令必然报错；它要么停下来问，要么自己发明一个降级动作，两条路都比不写这句差。上一轮只给这些命令加了「墨子仓库：」的括注，等于承认路径不可用却没有移走——括注不是条件分支，读者仍要先判断「我是不是墨子仓库」，而这个判断依据正是它被告知要去跑的东西。

## 决策

- **发布面只写目标项目能执行的东西。** 技能里的自检改成四件可逐项核的事（frontmatter 齐全、行数在预算内、触发表与 `playbooks/` 双向一致、相对链接打得开），不再点名任何测试路径；`eval.md` 的回归集改成「放在你下次改触发表时真会再看到的位置」（该 playbook 后来在[删除 eval playbook](../simplification/2026-12-18-remove-eval-playbook.md) 中删除）。
- **上游命令搬进根 `AGENTS.md`。** 它随 `copy` 以 seeded 形式进目标项目，但进目标前会被剪掉，所以上游读者看得到、目标读者看不到。
- **seeded 条目引入剪裁标记。** `<!-- seed:cut -->` 与 `<!-- /seed:cut -->` 之间的内容在 `copy` 时整块删除（`mozi.py` 的 `seed_text`）；标记不配对直接报错退出 2，不写半份。剪掉的是上游的具体条目：`LESSONS.md` 的教训行、`MEMORY.md` 的偏好条目、`ARCHITECTURE.md` 的稳定事实。目标项目因此拿到的是只剩「写什么/怎么写/不写什么/格式」的模板。
- **给这条规则装上执行者，而不是再写一遍提醒。** `tests/test_release_surface.py` 的 `publish_leak_problems` 扫 `skills/**`，出现 `tests/`、`mozi.py`、`manifest.json` 即失败；`check.py` 的 `knowledge` 检查扫 `docs/mozi/**` 里 `seed:cut` 块之外的正文，出现 `tests/`、`mozi.py` 即失败。两处都只看「发布出去之后读者真能看到的文本」，所以标记块内的上游路径合法。
- **`AGENTS.md`、`CLAUDE.md` 进 `seeded`。** 这两个入口文件到目标项目后归目标项目所有：`status` 只比存在性，`copy` 只在缺失时写入。

## 曾考虑的替代方案

**保留括注「墨子仓库：…」：** 落选。读者要先识别自己是不是上游仓库，而这个识别没有可执行的判据；写出来的命令仍然跑不动。

**给每处命令加条件分支（「存在 `tests/` 才跑」）：** 落选。每加一条上游命令就要多一句条件，技能会被上游细节持续污染；而「有没有 `tests/`」本来就不该是技能读者的判断负担。

**把 seeded 模板另存为 `*.template.md`：** 落选。模板与正文分成两份文件后，上游改动要在两处同步，漂移概率比标记块高；标记块就在正文里，写的人和读的人看的是同一份。

**把根 `AGENTS.md` 留在 `managed`：** 落选。它的内容必然含本仓库入口细节，`managed` 会在目标项目里覆盖掉目标自己写的入口。

## 后果

发布面与上游面的边界现在是机械可判的：`skills/**` 与 `docs/mozi/**.md`（标记块外）不出现仓库侧路径，出现就红。代价有三个：`copy` 多了一遍文本处理（`seed_text` 读文件、剪块、压空行），标记写错会让 `copy` 直接失败（有意的，比发布半份模板好），以及根 `AGENTS.md` 变成「上游入口 + 维护须知」的混合体——它同时是上游 agent 的必读入口与目标项目的 seeded 模板，剪裁标记是这两重身份的唯一分隔。
