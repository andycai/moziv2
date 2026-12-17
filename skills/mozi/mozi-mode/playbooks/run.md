# 自主长跑

适用于：澄清后的需求交给 AI 自己切片、并行、跑到完成、可恢复，只在真正需要人类拍板时挂起。

不适用：单个切片/单个缺陷直接走 feature、bug-fix 等；只读调查走 investigate；只要方案走 clarify。

完成判据：运行到 `done` 或只停在待答决策票；恢复后不重问已答问题；git 漂移被报出而不是假装无事。

证据：`.mozi/run/<id>/events.jsonl`、`state.json`、`tickets/*.md`、git SHA 与分支，以及 `run_ledger.py` 的 `status/next/append/resume` 输出。

1. 先读 [RUN.md](../RUN.md) 的账本合同与挂起闭集；切片准入复用 [PARALLEL.md](../PARALLEL.md)，验收复用 [GATES.md](../GATES.md)，不另写一套。
2. 开工前只问一次授权包：目标、完成判据（≤7 条）、这次不做、自治政策（并行上限 2、重试预算 2、证据档位、挂起触发项）。用 `run_ledger.py append` 写首条 `run.created` 事件，之后可逆决定按默认值继续并记 `decision.recorded`。
3. 建 `.mozi/run/<run-id>/`：用 `run_ledger.py append` 追加状态迁移、决策、重试与挂起/回答；脚本自动填连续 `seq` 与写者 `lease`，禁止手写或改写 `events.jsonl` 行。只由 conductor 写账本，worker 只交代码和结构化 report；`state.json` 由脚本派生，不手写。
4. 切片按 [PARALLEL.md](../PARALLEL.md) 六项声明依赖、写入范围、判据与复验命令；状态闭集 `blocked → ready → dispatched → verifying → accepted`，旁路 `failed / needs_human / abandoned`。代码进度以 git 分支、worktree、SHA 为锚，账本只存意图、决策、待决问题与重试计数。
5. 用 `<技能目录>/scripts/run_ledger.py next|append|resume --run-dir .mozi/run/<id> --actor <lease>` 算就绪集、追加受校验事件与恢复断点；有界窗口内派发（≤2）。中断或换人后先 `status` 对账 git 出漂移报告，有 `DRIFT` 就停下修漂移，不推进状态。
6. 遇到挂起闭集（不可逆/对外动作、判据缺失或冲突、真实方案分歧、重试预算耗尽无新证据、超出 exclude）才出票：运行级转 `waiting_human` 并停；票写问题、选项、推荐加一句理由、按推荐后的动作、被阻塞切片与恢复点。其余继续并记事件。
7. 票已答（人类改票文件 `回答：` 或 `--answer`）后 `resume` 记一次 `ticket.answered` 并重算；已答问题不重问。全部切片 `accepted` 或 `abandoned` 后运行到 `done`。
8. 交付前按 [GATES.md](../GATES.md) 定档并派非作者角色；每片 `verifying → accepted` 要有四段证据，缺独立角色就标 `推断` 记缺口。按 [PARALLEL.md](../PARALLEL.md) 清理已验收/已合入的 worktree；`done` 后仍残留会被 `status` 报 `DRIFT`。收尾把 `.mozi/run/` 与代码一起提交，按 [handoff](./handoff.md) 留断点；未纳入的切片与未答票写清。
