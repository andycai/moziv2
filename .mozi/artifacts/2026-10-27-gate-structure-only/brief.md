# 任务简报：交付门禁收缩为结构检查

- 状态：实施完成，待 B/C 与门禁
- 目标：把 `GATES.md` 从 117 行收到 45 行以内，让「一次交付什么时候算完成」成为它唯一职责；receipt 的字段、取值与拒绝原因由 `gate.py schema` 自述，删掉三类证明不了自身承诺的判定。

## 这次不做（exclude）

- 不改四段角色、分级表语义、候选 SHA 绑定与 P0/P1 处置规则。
- 不迁移历史 receipt（`.mozi/artifacts/2026-10-27-photocraft-skill/receipt.json` 留作历史证据，schema 1 明确以 `schema-unsupported` 拒绝）。
- 不引入宿主 trace 或新的证据真实性机制。

## 判据

- c1：`GATES.md` ≤45 行，且文档内抄录的拒绝原因码不超过 3 个、含 `gate.py schema` 指针
- c2：`gate.py schema` 打印的模板与实现常量一致，把占位符换成真实数据后能通过 `gate.py check`
- c3：已删除的三类判定不再存在于脚本中（空转启发式、判据内容哈希、预算计数器）
- c4：仓库自检全绿：知识层检查（`check.py`）与全量单元测试（含清单与发布面一致性）
- c5：文档不再描述已删机制（「已按豁免交付」、`exemption` 对象、`criteria-hash-mismatch`、`budget-exceeded`）
- c6：门禁自身行为试跑通过（`tests/gate_drill.py` 全部步骤按期望结束）
