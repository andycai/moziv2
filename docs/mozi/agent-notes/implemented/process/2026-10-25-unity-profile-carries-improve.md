# Agent Note: Unity profile 纳入 mozi-improve

Status: implemented

> 被取代：[core 与 skynet 携带 mozi-improve，engineering 退休](2026-11-02-core-carries-improve.md) — 部分取代：`core` 的成员、`engineering` 的存废与 `skynet` 是否扩散；`unity` 纳入改进技能、按 profile 反推当前技能集的决策仍有效。

## 问题

`mozi-improve` 只属于 `engineering` 与 `all`。Unity 项目用 `--profile unity` 接入，拿到的是模式技能、命令行工具与办公文档技能，拿不到架构与质量两条 lens。这些项目里同样有「找重构机会」「提升代码质量」「对标同类项目」的请求，缺少改进技能时它们只能落到 `mozi-mode` 的 `refactor` playbook：先动手改，没有「列全部候选、停下等确认」的硬门，也没有质量基线与对标协议。可选的两条绕路都要付代价——切到 `all` 会把 `skynet-mode` 一起带进 Unity 项目，切到 `engineering` 又会清掉 `unity-mode` 与办公技能。

## 决策

`manifest.json` 的 `unity` profile 在 `mozi-mode` 之后加入 `mozi-improve`，其余成员与顺序不变；`skynet` 暂不扩散，`core` 与 `engineering` 不动。于是 `unity` = `mozi-mode` + `mozi-improve` + `unity-mode` + `unity-cli` + `unity-pipeline` + `ui-ugui` + 四个办公技能。

理由是把「是不是 Unity 项目」和「要不要做代码改进」分开看不需要新 profile：Unity 项目的改进需求与 `engineering` 项目同类，真正区分它们的是模式技能；而 `engineering` 相对 `core` 增加的正好就是 `mozi-improve`，所以它在 `unity` 上与 `unity-mode` 并列才对称。`skynet` 保持原样的原因是它面向服务端仓库，当前没有对应的改进请求证据；需要时再按同一条理由加，而不是现在就替用户设想。

版本号不升：`5.0.0` 尚未发布（本地 `main` 领先 `origin/main`），目标项目还没有按旧版 `unity` 接入过。

## 曾考虑的替代方案

**新增一个 `unity-engineering` profile。** 落选。`profile_problems` 要求任意两个 profile 内容不同，而「unity 全部 + mozi-improve」与改动后的 `unity` 恰好相同，等于同一个集合挂两个名字；`status` 靠链接集合反推 profile，重名会让推断不再是函数。仓库测试也钉住了 profile 名闭集，新增一个只在语义上重复的成员只会扩大文档同步面。

**只手工补一条符号链接，不改清单。** 落选。目标的链接集合会与任何 profile 都不一致，`status` 报 `profile: custom` 并与源树全部技能比对，`doctor` 持续报漂移；下次 `publish --only link --profile unity` 还会把手工链接当 profile 外残留清掉。

**给两个项目改用 `--profile all`。** 落选。`all` 会把这批项目根本用不到的 `skynet-mode` 一起链接过去，等于用「多拿一个技能」换「多读一份无关工作流」；`all` 的语义是「发布全部」，不该被当成「Unity + 改进」的替代写法。

**把 `mozi-improve` 放进 `core`。** 落选。`core` 的语义是最小接入，加进去会让每个只用 `mozi-mode` 的目标默认多一份长技能文档；改进技能是显式选择。

## 后果

收益：Unity 项目跑一次 `publish --only link --profile unity` 就能同时拿到模式技能与改进技能，不需要在「丢掉 `unity-mode`」和「多拿 `skynet-mode`」之间选；`unity` 与 `engineering` 在改进技能上行为一致，路由与文档只需解释一条规则。

代价：`publish --only link --profile unity` 的链接数从 9 项变 10 项，示例与技能表都要同步改，`tests/usage_drill.py` 的事实对账随之变动；已按旧 `unity` 接入的目标重跑一次 `publish --only link` 会自动补上链接。原本只想拿 `mozi-mode` + `unity-mode` 的目标，现在需要接受多一个技能，或者退回 `core` 再手工选。

风险：Unity 项目里「改个 bug」的请求可能被更宽的改进技能抢走。边界仍由 `mozi-improve` 的「不用于」与 `mozi-mode` 路由表约束，本次不新增文案；若路由回归集出现误吸，再按 `authoring-a-skill` 的触发表流程收紧。

## 判据

- f1：`manifest.json` 的 `unity` 含 `mozi-mode` 与 `mozi-improve`，仍含 `unity-mode`、`unity-cli`、`unity-pipeline`、`ui-ugui` 与四个办公技能；`skynet` 不含 `mozi-improve`。
- f2：`python3 -m unittest discover -s tests` 失败于 `unity` profile 内容被改回或顺序漂移的位置（`tests/test_mozi.py` 的 `test_real_manifest_profiles_are_consistent`）。
- f3：`python3 tests/usage_drill.py` 通过，`--profile unity` 的链接数、裁剪数与 `profile: custom` 的缺失项与实测输出逐字一致。
- f4：对真实 Unity 项目跑 `python3 mozi.py publish -t <目标> --only link --profile unity` 后，`status` 报 `profile: unity` 且退出 0，`doctor` 通过（`link` 子命令后来删除，改用 `publish --only link`，见[删除 v1 单根兼容与重复 CLI 入口](../simplification/2026-12-18-remove-v1-compat-and-cli-duplicates.md)）。

## 验证

- `python3 docs/mozi/scripts/check.py`：知识层与 Agent Note 形态（实测，2026-10-25 通过 69 项）。
- `python3 -m unittest discover -s tests`：352 个测试通过（实测，2026-10-25）。
- `python3 tests/usage_drill.py`：55 步通过，24 条文档事实行与实测输出逐字一致（实测，2026-10-25）。
- `python3 mozi.py publish -t ../nexttask --only link --profile unity` 与 `-t ../nextasset --only link --profile unity`：两个目标各补 `mozi-improve` 链接，`status` 报 `profile: unity`（`link` 子命令后来删除，改用 `publish --only link`，见[删除 v1 单根兼容与重复 CLI 入口](../simplification/2026-12-18-remove-v1-compat-and-cli-duplicates.md)）。
