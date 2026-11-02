# Agent Note: 合并审计技能为 mozi-improve

Status: implemented

> 被取代：[合并 mozi-improve 为 mozi-overhaul 的体检模式](../architecture/2026-11-02-merge-improve-into-overhaul.md) — 部分取代：「两条 lens 合为一个技能、一份清单」仍有效；技能名改为 `mozi-overhaul`，清单模式降为按需触发。

> 取代：[新增架构审计与上线检查两个审计技能](2026-10-25-architecture-and-launch-audit-skills.md) — 部分取代：技能形态、命名与质量 lens；确认门与“先列全再执行”的决策仍有效。
> 取代：[收窄上线检查到代码层并改名两个审计技能](2026-10-25-rename-audit-skills-and-narrow-ship.md) — 部分取代：上线检查的范围与技能边界；删除运维组、代码层取证与确认门仍有效。

## 问题

`mozi-arch` 与 `mozi-ship` 都要求“先列全、停下确认、再切片执行”，却把同一个改进闭环拆成两个技能。`mozi-ship` 的第二版仍是发布门禁思路：按构建、配置、密钥、迁移、上线判定分组，回答“能不能发”；用户要的是“以顶级项目为参照，把代码库的正确性、稳定性、可靠性、可用性、自诊断、性能与兼容性做上去”。两个技能会抢“提升代码库”的请求，发布清单也无法承载质量模型与对标协议。

## 决策

- 合并为一个 `mozi-improve`，内部两条 lens：架构 lens 与质量/对标 lens；输出一份清单，每项标 `lens: architecture | quality | both`。
- 架构 lens 保留原来的深化候选协议：模块、接口、接缝、深度、依赖类别、接口设计两次。
- 质量 lens 使用 9 组 45 条基线：正确性、稳定性、可靠性、可用性与自诊断、性能与资源、兼容与迁移、可维护与可测试、安全、对标与改进判定。状态五选一，没有证据不得写通过，未知不等于通过。
- 对标按 `BENCHMARK.md`：1 个主参照（必要时 0–2 个辅参照），固定版本/commit/许可证，同 workload、同硬件、同 runtime；先列 parity，再列最多 3 项差异化阈值；允许差分测试、参照测试套件与宿主回归。
- 删除 `mozi-ship` 与它的上线检查清单；部署、部署顺序、DNS/证书、容量、备份/恢复、预发冒烟、值班、客服、法务、产品范围全部移出。生产替换只做到代码改进、兼容层、迁移方案、宿主回归与回滚步骤，真正部署归项目发布流程。
- `manifest.json` 版本升 `5.0.0`；`engineering` 变为 `mozi-mode + mozi-improve`；`all` 覆盖 11 个技能；`core` 仍只有 `mozi-mode`。目标需要重新 `link --profile engineering`。

## 曾考虑的替代方案

**保留两个技能，只把 `mozi-ship` 改成质量审计。** 落选。两个技能仍会抢“提升代码库”的请求，确认门、清单格式与执行映射要维护两份；架构与质量又经常落在同一条 finding 上。

**合并成一个技能，但保留发布门禁。** 落选。发布门禁回答“能不能发”，质量改进回答“哪里还不够好”；混在一起会让 45 条质量项再次被上线判定淹没，也会把部署与组织流程带回技能。

**只做一个质量清单，不再分 lens。** 落选。结构瓶颈与质量缺陷需要不同的证据与执行方式；没有 lens 标签，排序时会把“接口太浅”和“p95 延迟超标”混成一类，报告无法指导切片。

**继续用 `mozi-improve` 作为唯一名字，但不合并内容。** 落选。名字相同不等于工作流相同；两个技能仍会重复确认门与路由。

## 后果

收益：一个入口覆盖“架构改进、质量提升、对标、替换”；一份清单能同时排结构项与质量项；质量模型与对标协议有独立 reference，不挤占 SKILL.md；发布门禁退出技能，范围声明不再与证据冲突。

代价：`mozi-ship` 被删除，原来依赖它的目标要改用项目发布流程；`mozi-arch` 改名，旧链接要重新 `link`；技能数从 12 降到 11，`engineering` 从 3 个技能降到 2 个；质量基线需要按项目类型补组，不能靠一份清单覆盖所有项目。

风险：合并后触发面变宽，可能把“只修一个 bug”误吸进来；`SKILL.md` 用“不用于”与相邻技能边界约束。质量指标不可能真正完整；基线 + 补组 + 未知记录是唯一诚实的做法。对标结论容易被“参照最好成绩”误导；`BENCHMARK.md` 要求固定版本、同 workload 与分布。

## 判据

- e1：只剩 `skills/mozi/mozi-improve/` 一个活跃改进技能；`mozi-arch`/`mozi-ship` 不再作为技能路径存在；`engineering` 为 `mozi-mode + mozi-improve`，`all` 为 11 项，版本 5.0.0。
- e2：`SKILL.md` 有架构与质量/对标两条 lens、统一清单格式、硬确认门；执行映射到 refactor/feature/bug-fix 与 GATES。
- e3：`CHECKLIST.md` 为 9 组 45 条，覆盖正确性、稳定性、可靠性、可用性与自诊断、性能与资源、兼容与迁移、可维护与可测试、安全、对标判定。
- e4：`BENCHMARK.md` 含参照固定、公平性、workload、parity/差异化、差分测试与宿主回归；技能不再有上线检查清单。
- e5：路由回归集包含架构改进、同类项目参考、替换、质量审查，均期望 `mozi-improve`。
- e6：`check.py`、`status -t .agents`、`doctor -t .agents`、`unittest`、`usage_drill.py` 全部通过。
- e7：两份旧 Note 与新 Note 交叉链接；旧 Note 保留历史决策，新 Note 说明合并与删除范围。
- e8：技能文档不含只在墨子仓库成立的 `tests/`、`mozi.py`、`manifest.json`；相对链接可解析；SKILL.md ≤150 行，reference ≤200 行。

## 验证

- `python3 docs/mozi/scripts/check.py`：知识层形态、Agent Note 交叉链接。
- `python3 mozi.py status -t .agents`：profile、版本与目标链接双向一致。
- `python3 mozi.py doctor -t .agents`：清单、技能树与发布面。
- `python3 -m unittest discover -s tests`：技能契约、路由、确认门、profile 与预算。
- `python3 tests/usage_drill.py`：命令示例与事实行复跑。
- 人工复核：9 组 45 条逐条看证据是否能在代码/CI 取得；参考/替换场景是否能按 BENCHMARK 落成 workload 与 parity 矩阵。
