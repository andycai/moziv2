# Agent Note: 新增架构审计与上线检查两个审计技能

Status: implemented

> 被取代：[合并为 mozi-improve](2026-10-25-merge-audit-skills-into-mozi-improve.md) — 部分取代：技能形态与质量 lens；引入审计与确认门的决策仍有效。
> 被取代：[收窄上线检查到代码层并改名两个审计技能](2026-10-25-rename-audit-skills-and-narrow-ship.md) — 部分取代：命名与上线清单范围；引入两个技能的决策仍有效。

## 问题

现有 mozi-mode 的 playbook 覆盖修缺陷、加功能、重构、复审、调查等单步任务，但没有一类工作流是「先对全库做一次审计，列出全部候选或缺口，停下来等用户确认，再按批准的切片执行」。用户提出两类这样的需求：架构改进（找出可深化的模块并排序）与上线生产环境检查（把上线条件逐项比对，找出缺陷与功能缺失）。直接套 refactor 或 feature 会在没确认范围前就动手，套 investigate 又不会落到执行；把两者写进现有 playbook 会让 40 行预算与路由表同时膨胀。

## 决策

新增两个技能，放在 `skills/mozi/`：

- `mozi-improve`：用模块、接口、实现、深度、接缝、适配器、杠杆、局部性这套词汇找深化机会；`SKILL.md` 规定「列全部候选 → 停下等确认 → 按切片执行」，另带 `LANGUAGE.md`（词汇与原则）、`DEEPENING.md`（依赖类别与测试策略）、`INTERFACE-DESIGN.md`（设计两次的并行比较）。项目知识入口改为 `docs/mozi/local/ARCHITECTURE.md`，不沿用上游的 `.mozi/knowledge/rules/ARCHITECTURE.md`。
- `mozi-production-readiness`：`SKILL.md` 规定「建检查表 → 收证据 → 分级 → 出报告并停下 → 按批准项修复 → 复验并给 go/no-go」；`CHECKLIST.md` 按发布定义、构建制品、配置密钥、安全合规、数据迁移、可靠性、可观测性、容量、部署回滚、产品完整性、文档运营、上线决策分组，每条给判定与证据。状态只能取 `通过 / 缺陷 / 缺失 / 不适用(理由) / 未知(缺什么证据)`；没有证据不得写通过，代理不自批 P0 豁免。

两个技能的确认门都是硬门：列出候选或报告后停止当前回合，等用户明确回复；确认前不改代码、不提交、不部署。执行阶段复用 mozi-mode 的 `refactor`、`feature`、`bug-fix` playbook 与 `GATES.md`，不为审计另造一套交付合同。

`manifest.json` 新增 `engineering` profile（`mozi-mode` + 两个审计技能），`all` 覆盖全部技能；`core` 保持只有 `mozi-mode`，最小接入不变。发布版本记为 4.4.0。README、USAGE 与仓库测试中的 profile 期望同步更新。确认门、description 触发词与技能级路由由 `tests/test_release_surface.py` 与 `tests/skill_routing_cases.tsv` 检查；根目录规程的 200 行预算也接进发布面，新增 `CHECKLIST.md` 超限会让测试失败。早停审计的未审组与 `未知` 一样进入判定表：没有逐组具名接受就不能给「可上线」；批准菜单把修复、P0/P1 豁免与 `未知`/未审接受分开，`全部执行` 不隐含后两类。

## 曾考虑的替代方案

**把两个审计流程写进 mozi-mode 的 playbook。** 落选。每个 playbook 有 40 行预算，且触发表要求「恰好一个」路由；两个审计各自带词汇表或几十条清单，塞进去会挤掉执行细节，也会让一张路由表同时承担「单步任务」和「多阶段审计」。

**直接复制上游的架构改进技能（上游名 `mozi-improve`）全文。** 落选。它引用 `.mozi/knowledge/rules/ARCHITECTURE.md`，本仓库的知识入口是 `docs/mozi/local/ARCHITECTURE.md`；它也没有「等确认再执行」的硬门与 mozi-mode 的交付门禁，照抄会让目标项目按不存在的路径找架构约定。

**把上线清单内联进 `SKILL.md`。** 落选。清单本身超过 100 行，内联会撞 150 行预算；按需加载的 `CHECKLIST.md` 让审计时才读，日常路由更轻。

**把两个技能放进 `core`。** 落选。`core` 的语义是「最小接入」，加两个审计技能会让每个目标默认多出两份长文档与两次可能的审计流程；需要的人用 `--profile engineering` 显式选择。

**只放进 `all`，不设 `engineering`。** 落选。使用 `core`、`unity`、`skynet` 的项目拿不到两个技能，只能用 `all` 把 vendored 的 Unity/Office 技能一起拉进来；独立 profile 让「要审计但不要游戏与文档技能」成为可表达的状态。（`unity` 已于同日纳入改进技能，见[Unity profile 纳入 mozi-improve](2026-10-25-unity-profile-carries-improve.md)。）

## 后果

收益：两类审计有了可复用的工作流与共同语言；「先列全、后确认、再执行」不再靠每次口头约定；执行阶段仍走同一套 TDD 与证据门禁，不新增第二份交付合同。

代价：技能数、profile 数与文档同步面增加；`engineering` 用户需要重新 `link` 才能拿到新技能；清单条目必须按项目类型逐项标不适用并写理由，不能靠删条目让报告变绿。

风险：清单容易被误读为「全部通过就等于安全」。`SKILL.md` 用「没有证据不得写通过」「未知不是通过」「代理不自批豁免」三条约束它；真实判断仍需复核证据。

## 判据

- c1：两个技能的 `SKILL.md` 存在，frontmatter 的 name 与目录一致，description 说明何时使用。
- c2：`mozi-improve` 的流程包含「列出全部候选 → 停下等确认 → 按切片执行」，并指向 mozi-mode 的 refactor/feature/bug-fix 与 GATES。
- c3：`mozi-production-readiness` 的流程包含「建检查表 → 收集证据 → 分级 → 报告并停下 → 确认后修复 → go/no-go」，`CHECKLIST.md` 覆盖 12 组上线条件。
- c4：清单新增 `engineering` profile（含 mozi-mode 与两个技能），`all` 覆盖全部技能，`core` 仍只有 mozi-mode。
- c5：`check.py`、`status -t .agents`、`unittest`、`usage_drill.py` 全部通过。
- c6：两条真实请求分别命中 `mozi-improve` 与 `mozi-production-readiness`，不落到 bug-fix/refactor/feature。
- c7：技能文档不含只在墨子仓库成立的 `tests/`、`mozi.py`、`manifest.json`，且技能树相对链接可解析。
- c8：确认门、description 触发词与技能路由有可复跑的检查，删掉「停下等确认」或触发短语会让测试失败。

## 验证

- `python3 docs/mozi/scripts/check.py`：知识层形态与 Agent Note 骨架。
- `python3 mozi.py status -t .agents`：清单、profile 与目标链接双向一致。
- `python3 -m unittest discover -s tests`：技能 frontmatter、行数预算、playbook 入口、相对链接与 profile 行为。
- `python3 tests/usage_drill.py`：USAGE 示例的端到端复跑，含新 profile 与版本号。
