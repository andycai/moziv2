# Agent Note: 删除 gamedev-fullstack profile

Status: implemented

> 取代：[发布诊断、profile 与显式升级策略](../process/2026-10-21-publish-diagnostics-and-profiles.md) — 部分取代：其中 `gamedev-fullstack` 成员随 profile 删除作废；`profiles` 机制、`status`、`all` 仍有效。

## 问题

`manifest.json` 的 `gamedev-fullstack` 与 `all` 逐项相同（同为 12 个技能）。`profile_problems` 对 `all` 豁免重复判定，所以 `status` 不报错；但 `infer_profile` 按字典序先命中 `all`，没有版本戳的目标永远被反推成 `all`。README 已把这个代价写在明处，仍需要读者记住「两个名字、一组内容、推断只认 `all`」这条例外。

## 决策

删除 `manifest.json` 中的 `gamedev-fullstack` profile，统一使用 `all`；同步更新 `README.md`、`USAGE.md` 与两份提到它的已实施记录。`--profile gamedev-fullstack` 此后是未知 profile（退出 2）。

## 曾考虑的替代方案

**保留为 `all` 的别名。** 不采用：别名需要新的解析分支与文档解释，换来的只是旧名字继续可用；用户明确选择删除。

**让 `gamedev-fullstack` 与 `all` 有差异（例如不含某个技能）。** 不采用：这会改变两组 profile 的技能面，超出本次删除范围，也会让既有 `gamedev-fullstack` 目标的技能集合在下次发布时变化。

## 后果

- profile 从六个减为五个，不再存在「内容相同、推断只认 `all`」的例外。
- 既有目标的版本戳若记录 `gamedev-fullstack`：不带 `--profile` 的 `publish` 会报旧 profile 已不在清单里，需显式 `--profile all`（与删除 `skynet` 时的行为相同）。

## 验证

2026-12-18 实测：`python3 -m py_compile mozi.py`；临时目录 `publish --profile all` 后 `status` 退出 0；`grep -rn gamedev-fullstack` 只剩本记录与同步后的历史引用。
