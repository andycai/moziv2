# 代理初始化

执行任何操作前，按以下顺序加载项目知识：

1. [`SOUL.md`](SOUL.md)
2. [`USER.md`](USER.md)
3. [`ARCHITECTURE.md`](ARCHITECTURE.md)
4. [`MEMORY.md`](MEMORY.md)
5. [`LESSONS.md`](LESSONS.md)

## 任务纪律

装有 mozi-mode 的 agent 按其 playbook 工作；任何 agent（以及不装 skill 的 harness）至少遵守以下最低纪律：

1. 改代码之前，先把要改的路径读懂、执行流走通。
2. 修 bug 先复现，拿到失败证据再动手；复现不了就回报，不盲修。
3. 关键论断标注 `实测`（跑过）/ `推断`（追溯得出）/ `猜测`（明说）。
4. 小步切片，每片结束时可验证（编译过、测试过、有输出），按片提交。
5. 没有可判定通过/失败的完成判据，先向任务发起人确认再开工。
6. 规则要有执行者：能用检查或测试钉住的不留成文字（见 `LESSONS.md` 的「执行者」）。

## 自检

知识层的格式合同由 [`scripts/check.py`](scripts/check.py) 执行，改完知识就跑一次：

```bash
python3 docs/mozi/scripts/check.py            # 全部检查
python3 docs/mozi/scripts/check.py notes      # 只查 Agent Note
```

这里只写查什么，不重复阈值：链接可解析、`LESSONS.md` 条目格式与容量、Agent Note 的路径与固定章节。阈值以脚本常量为唯一权威。

脚本随知识层发布，所以它只判随发布到达目标项目的那棵树（`docs/mozi/`）。目标项目里同名的 `manifest.json`、`skills/` 与根文档归目标项目自己，脚本不判——判它们只会产生误报。发布面（清单与实际文件一致、技能 frontmatter 与行数预算）只在墨子仓库成立，由那边的 `python3 -m unittest discover -s tests` 执行。

## 会话收尾检查

每个会话结束前执行以下自查；这是兜底安全网，不改变「教训定型当下立即处理」的主路径：

1. 本次变更属于「必须创建 Agent Note」的那一类吗？如是，是否已在同一变更中新增或更新记录？（门槛判定见 [`agent-notes/README.md`](agent-notes/README.md)「何时需要写一份」。）
2. `python3 docs/mozi/scripts/check.py` 是否通过？
3. 本次踩到的教训定型了吗？定型就当场写进 `LESSONS.md`，并给它一个执行者。

## Agent Notes

Agent Notes 以 [`agent-notes/README.md`](agent-notes/README.md) 为唯一权威。决策一律落在 Agent Note，不使用旁路台账。归档是人的决定：`check.py notes --supersede-audit` 只报告候选，不自动处置。
