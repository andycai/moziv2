# Agent Note: 收窄上线检查到代码层并改名两个审计技能

Status: implemented

> 被取代：[合并为 mozi-improve](2026-10-25-merge-audit-skills-into-mozi-improve.md) — 部分取代：技能命名与质量/对标范围；收窄到代码层的决策并入新记录。
> 取代：[新增架构审计与上线检查两个审计技能](2026-10-25-architecture-and-launch-audit-skills.md) — 部分取代：上线清单范围（12 组 → 9 组代码层）与技能命名；引入两个技能的决策仍有效。

## 问题

4.4.0 引入的上线检查把发布定义、部署回滚、容量、产品完整性、文档运营、法务与产品范围都放进同一份清单。清单膨胀到 12 组、约 80 条，审计者要逐项标不适用，报告被大量“不判”淹没；用户实际要的是“代码上还差什么”，运维与产品条件应由项目自己的发布流程判。4.4.0 时的两个技能名 `mozi-improve`、`mozi-production-readiness` 也偏长，不便在对话里引用。

## 决策

- 改名：`mozi-improve` → `mozi-arch`；`mozi-production-readiness` → `mozi-ship`。目录、frontmatter、manifest、profile、文档与路由用例同步。
- `mozi-ship` 只判代码层。`CHECKLIST.md` 收为 9 组 45 条：构建与依赖、配置与密钥、安全、数据与迁移、错误与资源、可观测性、测试与质量、API 与兼容性、上线判定。
- 删除的组与条目：发布定义、部署与回滚流程、容量规划、产品完整性、文档运营、法务与产品范围。备份/恢复、预发冒烟、部署顺序也在“不判运维层”里点名；这些由项目发布流程负责，需要时另开任务。
- 证据改为代码/CI 可取证物：回退开关写默认值与单测，迁移回滚写脚本与本地干跑，优雅启停写信号处理与排空，探针写处理器与集成测试，告警写规则文件与路由，回滚写脚本与干跑，观察窗口只列代码指标；演练、压测报告、runbook、发布计划不再作为清单证据。
- 分级表补一条：未列出的代码能力缺口默认按 P1 处理；演练、容量、部署等发布流程项不在本技能范围。`I3 回滚脚本` 只要求脚本存在且可执行，不要求演练。
- 触发词“发布前评审”加消歧：指代码层上线条件体检，不是代码改动复审；复审走 review。路由回归集保留“按生产条件过一遍”“发布前评审”这类自然措辞，期望仍落到 `mozi-ship`。
- 发布版本记为 4.5.0。旧报告目录 `.mozi/artifacts/production-readiness/` 不再写入，历史文件保留；新报告写 `.mozi/artifacts/ship-readiness/`。

## 曾考虑的替代方案

**保留 12 组，逐项标不适用。** 落选。用户要的是简化；清单越长，真正代码缺口的信号越弱，而且审计者仍会被要求判断运维与产品条件。

**把运维组拆成独立技能。** 落选。当前没有稳定的运维检查需求与证据来源；拆出去会让 `engineering` profile 再多一个技能，路由也更碎。需要时可以从旧 Note 与 git 历史恢复条目。

**只删产品与法务，保留部署、容量、备份。** 落选。用户明确说“只保留代码层面”；部署、容量、备份、预发冒烟都无法只靠仓库、构建、配置与测试证明，留下会让范围声明与证据要求继续冲突。

**保留旧名字，只改描述。** 落选。用户要求名字简洁易记；`mozi-arch` 与 `mozi-ship` 在仓库 12 个技能内唯一，且与 `mozi-mode` 前缀一致。

## 后果

收益：清单从 12 组约 80 条降到 9 组 45 条；每条证据都能在仓库、构建、配置或测试里取到；报告不再要求代理判断部署与组织流程；名字更短，路由与口头引用更直接。

代价：删掉的运维与产品条件没有本技能内的替代检查，项目发布流程必须自己覆盖；旧报告目录与新目录并存，历史查找要换路径；4.5.0 的目标需要重新 `link --profile engineering` 才能拿到新名字的链接。

风险：`mozi-ship` 的“ship”比实际范围宽，用户可能期待完整上线检查；`SKILL.md` 的范围声明、触发词消歧与报告结论必须持续说明“只判代码层”。清单仍可能被误读为“全部通过就等于安全”；没有证据不得写通过、未知不是通过、代理不自批豁免这三条约束不变。

## 判据

- d1：`skills/mozi/mozi-arch/SKILL.md` 与 `skills/mozi/mozi-ship/SKILL.md` 存在，frontmatter name 与目录一致；tracked 的技能路径不再有旧名字。
- d2：`mozi-ship` 范围声明排除部署、DNS/证书、容量、备份/恢复、预发冒烟、值班、客服、法务与产品范围；`CHECKLIST.md` 为 9 组 45 条，证据不含演练、压测报告、runbook 或发布计划。
- d3：分级表写明未列出的代码能力缺口默认 P1；`I3` 只要求回滚脚本可执行，不要求演练；`I4` 只列代码指标。
- d4：`发布前评审` 有“不是代码改动复审”的消歧；路由回归集含自然措辞并期望 `mozi-ship`。
- d5：旧 Note 保留 12 组决定并链接本记录；本记录写明删除组、理由与替代方案。
- d6：`manifest.json` 的 `engineering` 为 `mozi-mode + mozi-arch + mozi-ship`，`all` 覆盖 12 个技能，`core` 只有 `mozi-mode`，版本 4.5.0。
- d7：`check.py`、`status -t .agents`、`doctor -t .agents`、`unittest`、`usage_drill.py` 全部通过。
- d8：两个技能不含只在墨子仓库成立的 `tests/`、`mozi.py`、`manifest.json`；相对链接可解析；SKILL.md 与 CHECKLIST.md 在行数预算内。

## 验证

- `python3 docs/mozi/scripts/check.py`：知识层形态、Agent Note 骨架与相对链接。
- `python3 mozi.py status -t .agents`：profile、版本与目标链接双向一致。
- `python3 mozi.py doctor -t .agents`：清单与发布面可发布。
- `python3 -m unittest discover -s tests`：技能契约、路由回归、确认门与 profile 行为。
- `python3 tests/usage_drill.py`：USAGE 示例与版本事实行复跑。
- 人工复核：9 组 45 条逐条看证据是否都能在代码/CI 取得；旧 Note 与新 Note 的取代标记互链。
