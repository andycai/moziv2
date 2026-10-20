# 代理初始化

执行任何操作前，按以下顺序加载项目知识：

1. [`docs/mozi/SOUL.md`](docs/mozi/SOUL.md)
2. [`docs/mozi/USER.md`](docs/mozi/USER.md)
3. [`docs/mozi/ARCHITECTURE.md`](docs/mozi/ARCHITECTURE.md)
4. [`docs/mozi/MEMORY.md`](docs/mozi/MEMORY.md)

## 任务纪律

装有 mozi-mode 的 agent 按其 playbook 工作；任何 agent（以及不装 skill 的 harness）至少遵守以下最低纪律：

1. 改代码之前，先把要改的路径读懂、执行流走通。
2. 修 bug 先复现，拿到失败证据再动手；复现不了就回报，不盲修。
3. 关键论断标注 `实测`（跑过）/ `推断`（追溯得出）/ `猜测`（明说）。
4. 小步切片，每片结束时可验证（编译过、测试过、有输出），按片提交。
5. 没有可判定通过/失败的完成判据，先向任务发起人确认再开工。

## 会话收尾检查

每个会话结束前执行以下自查；这是兜底安全网，不改变「教训定型当下立即处理」的主路径：

1. 本次变更属于「必须创建 Agent Note」的那一类吗？如是，是否已在同一变更中新增或更新记录？（门槛与豁免的判定见本文档末「Agent Notes」段，此处不复述。）
2. Agent Note 树是否产生明确归档候选？如有，记入复审入口（Agent Note 的只读候选报告）并说明候选分级，不自动处置；归档仍须经唯一入口技能的预览与显式应用。

## Agent Notes

Agent Notes 以 [`docs/mozi/agent-notes/README.md`](docs/mozi/agent-notes/README.md) 为唯一权威。
