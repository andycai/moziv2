# 验收判据：墨子使用指南

交付物：`USAGE.md`（完整接口、场景与故障排查）、README 的入口链接、`tests/test_usage_guide.py`（指南与真实 CLI 的接口对齐）、`tests/usage_drill.py`（示例端到端复跑）。
判据载体必须随候选提交：`.mozi/` 被忽略，判据版本只能靠候选里的这份文件复核。本文件就是本次交付的判据版本。

## 判据

- c1：USAGE.md 覆盖 mozi.py 六个子命令、check.py、gate.py check、worktree.py 四条子命令的全部选项，以及四个 profile 与十三个 playbook；文档里出现的每个选项都真实存在
- c2：每个子命令都有可直接执行的示例，示例的退出码与实测一致，且由一条命令可复跑（tests/usage_drill.py 全步通过）
- c3：仓库自检全绿：check.py、status、doctor、unittest 四项均退出 0
- c4：USAGE.md 不进 manifest.json（不随发布出去），README 有入口链接，根文档的相对链接全部可解析
- c5：B 与 C 由父级在候选 SHA 上分别派发，派发记录互不相同，finding 全部有处置
- c6：证据门禁 gate.py 在本交付上退出 0，并如实标注独立性为声明级

## 范围

- 交付路径：`USAGE.md`、`README.md`、`tests/test_usage_guide.py`、`tests/usage_drill.py`、`tests/test_mozi.py`、`acceptance/2026-10-24-usage-guide.md`
- 不在范围内：`mozi.py` 的发布行为、`docs/mozi/` 知识层内容、`skills/` 技能文本。本次不改它们，只描述现状。
- 本次不做：把指南翻译成英文；把示例做成可执行 notebook；改动任何发布语义。

## 证据要求

- c1、c2、c3、c4 各给一条可复跑命令与退出码。
- c5 给派发记录（run id、worktree 绝对路径、派发时间）与 finding 的严重度/处置。
- c6 给 `gate.py check` 的 stdout 与退出码。
