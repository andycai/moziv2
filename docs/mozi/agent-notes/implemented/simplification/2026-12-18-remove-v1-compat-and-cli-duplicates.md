# Agent Note: 删除 v1 单根兼容与重复 CLI 入口

Status: implemented

> 取代：[publish 成为前门并写版本戳](../process/2026-10-27-publish-front-door-and-stamp.md) — 部分取代：`link`/`copy` 子命令与 v1 单根布局推定作废；`publish` 前门、两个根与版本戳仍有效。
> 取代：[按归属拆开 copy 的升级策略](../bug-fix/2026-10-22-copy-strategy-by-ownership.md) — 部分取代：`--strategy` 简写作废；`--managed`/`--seeded` 按归属分开与默认值仍有效。
> 取代：[清单分层——managed 归上游，seeded 归目标项目](../architecture/2026-10-21-manifest-layering.md) — 部分取代：旧形态 `files`/`knowledge.copied` 的读取作废；`managed`/`seeded` 两层仍有效。

## 问题

确认没有 v1 单根目标后，发布器里仍留着为它们准备的分支与重复入口：`looks_like_legacy_target` 按链接形态推断旧单根布局、`load_manifest` 兼容旧形态 `files`/`knowledge.copied`；`link`/`copy` 两个子命令在 `publish --only link|copy` 之后是重复入口；`--strategy` 是 `--managed`/`--seeded` 的简写，`--force` 是它的别名。这些兼容分支与别名让 CLI 面、帮助文本与文档同时维护两份说法。

## 决策

- 删除 v1 单根布局兼容（`LEGACY_SKILL`、`looks_like_legacy_target`、`resolve_roots` 的旧布局分支）与旧清单形态读取；`-t` 一律是项目根，技能根按 `--harness` → 版本戳 → `.agents` 推定。
- 删除 `link`、`copy` 子命令，保留 `unlink`；只做一半用 `publish --only link|copy`。
- 删除 `--strategy`，保留 `--force` 作为唯一的全局覆盖开关（链接冲突替换，知识层等价于 `--managed=overwrite` 与 `--seeded=overwrite`，与分组开关取值不同时报用法错误）。

## 曾考虑的替代方案

**保留 `link`/`copy`，只把文档降级。** 不采用：命令面与帮助文本仍要维护两套入口，且 `publish --only` 已覆盖全部功能。

**保留 `--strategy` 与 `--force` 两个开关。** 不采用：`--managed`/`--seeded` 已按归属命名，`--strategy` 只是把两组绑回同一根轴；保留一个全局覆盖开关 `--force` 即可表达「全部覆盖」。

**保留 v1 单根推断，仅删除旧清单形态。** 不采用：已确认没有 v1 目标；两处兼容同属 v1，留一半仍要维护分支与文档。

## 后果

- 既有目标若仍把 `-t` 指向 `.agents` 之类的技能根：不再按旧单根处理，需改传项目根（或用 `--project` 显式分开两个根）。
- 调用 `link`/`copy` 子命令或 `--strategy` 的旧脚本会得到 argparse 用法错误（退出 2）；`publish --only link|copy` 与 `--force` 保留原有能力。
- 发布器、帮助文本与文档只剩一套命令与开关说法。

## 验证

2026-12-18 实测：`python3 -m py_compile mozi.py`；临时目录 `publish --profile core` + `status` 退出 0；`publish --only link`、`publish --only copy`、`unlink` 分别退出 0；`link`/`copy` 子命令与 `--strategy overwrite` 退出 2；`--force` 可用、`--force --managed=preserve-local` 退出 2。
