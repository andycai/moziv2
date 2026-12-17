# Agent Note: 删除 skynet profile

Status: implemented

> 取代：[core 与 skynet 携带 mozi-improve，engineering 退休](../process/2026-11-02-core-carries-improve.md) — 部分取代：`skynet` profile 的存在与成员作废；`core` 携带改进技能、`engineering` 退休与按链接反推 profile 仍有效。
> 取代：[发布诊断、profile 与显式升级策略](../process/2026-10-21-publish-diagnostics-and-profiles.md) — 部分取代：初始 `profiles` 中 `skynet` 成员作废；其余 `doctor`、`profiles` 机制、`status --format json` 等仍有效。

## 问题

`manifest.json` 中 `product-engineer` 与 `skynet` 的技能列表逐项相同（均为 `mozi-mode`、`mozi-overhaul`、`mozi-prd`、`pdf`、`docx`、`xlsx`、`pptx`）。`mozi.py` 的 `profile_problems` 对非 `all` 的重复 profile 报错，导致目标 `status` 报：

```text
error: profile product-engineer 与 skynet 内容相同，无法从目标推断当前 profile
```

并退出 1；按链接集合反推 profile 在内容相同的两组之间不唯一。

## 决策

删除 `manifest.json` 中的 `skynet` profile，保留 `product-engineer`；同步清理 `mozi.py` 用法行、`README.md`、`USAGE.md` 与 `docs/mozi/local/ARCHITECTURE.md` 中对 `profile skynet` 的引用。`skynet-dev` 技能以及 `all` 中的 `skynet-dev` 保留（`gamedev-fullstack` 后来在[删除 gamedev-fullstack profile](2026-12-18-remove-gamedev-fullstack-profile.md) 中删除）。`--profile skynet` 此后是未知 profile（退出 2）。

## 曾考虑的替代方案

**删除 `product-engineer`、保留 `skynet`。** 不采用：用户明确要求删除 `skynet`；两者技能集完全相同，保留哪一个不影响技能面。

**保留两个重名 profile，放松重复检查。** 不采用：按链接集合反推 profile 会退化成按字典序命中，同一组链接无法判定发布时用的是哪个名字；`profile_problems` 的重复检查正是为避免这个不可判定。

**给 `skynet` 增加 `skynet-dev` 使其与 `product-engineer` 有差异。** 不采用：这改变了 profile 的技能面，超出本次删除请求，且会让既有 `skynet` 目标在下次发布时多出技能。

## 后果

- `profile_problems` 不再报告这对重复 profile；`status`/`publish`/`link --profile` 恢复校验。
- 既有目标的版本戳若记录 `skynet`：`status` 会按链接集合反推为 `product-engineer`；不带 `--profile` 的 `publish` 会因戳里的旧 profile 已不存在而报错，需显式 `--profile product-engineer`。
- 活文档不再宣传 `--profile skynet`；`skynet-dev` 技能不受影响。

## 验证

2026-12-17 实测：

```bash
tmp=$(mktemp -d)
python3 mozi.py publish -t "$tmp" --profile core
python3 mozi.py status -t "$tmp"
python3 -m py_compile mozi.py
grep -rnE 'chec[k]\.py|gat[e]\.py|test[s]/' skills docs/mozi --include=*.md \
  | grep -vE 'agent-notes|docs/mozi/local/'
```

`status` 退出 0；`publish --profile skynet` 退出 2，报 `error: 版本戳记的 profile 已不在 manifest.json 里：skynet（用 --profile 指定）`。
