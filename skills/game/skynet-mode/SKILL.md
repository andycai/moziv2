---
name: skynet-mode
description: skynet 服务端开发模式：工作流复用 mozi-mode 的 playbook，只叠加 skynet 服务端的验证与增量。用于 skynet-mode，或要求按 skynet 服务端上下文工作（Lua 服务、协议、数据库侧）。
disable-model-invocation: true
---

# skynet-mode

工作流不自带：修 bug、加功能、复审、提交等一律走 [mozi-mode](../../mozi/mozi-mode/SKILL.md) 的 playbook。先读 mozi-mode 的 SKILL.md（触发表、子 agent、收尾纪律都在那里），再用本文件的触发表把任务路由到对应 playbook，把 playbook 步骤原文复制进待办清单。若存在 `docs/mozi/local/SKYNET-GUIDE.md`，先读它：skynet 服务端的工具选择、操作边界与验证要求以它为准。

## 触发表

| 任务长什么样 | Playbook | 易混淆场景 |
| --- | --- | --- |
| 缺陷：服务逻辑不对、报错、协议对不上、回归 | [bug-fix](../../mozi/mozi-mode/playbooks/bug-fix.md) | 客户端与服务端表现不一致 → 证据分两侧截取，缺一侧不算复现 |
| 新行为：加服务、加消息、改协议、改存储 | [feature](../../mozi/mozi-mode/playbooks/feature.md) | 纯结构调整且零行为变化 → refactor |
| "为什么"、"在哪"、方案权衡，且没要求改代码 | [investigate](../../mozi/mozi-mode/playbooks/investigate.md) | 有明确缺陷的服务端 bug → bug-fix |
| 复审："看看我这堆服务端改动"、"能不能合" | [review](../../mozi/mozi-mode/playbooks/review.md) | 要的是修掉 → bug-fix |
| 吞吐、延迟、内存必须变好 | [hillclimb](../../mozi/mozi-mode/playbooks/hillclimb.md) | 只是 bug 表现成"慢" → 先走 bug-fix |
| 零行为变化的结构调整：拆服务、改名、移动模块 | [refactor](../../mozi/mozi-mode/playbooks/refactor.md) | 需要改变行为才能完成 → feature |
| 把半路工作交给下一个会话或另一个人 | [handoff](../../mozi/mozi-mode/playbooks/handoff.md) | 接手别人的半路工作 → session-pickup |
| 接手半路的分支/会话 | [session-pickup](../../mozi/mozi-mode/playbooks/session-pickup.md) | 全新任务 → 其他 playbook |
| 整理提交 | [commit](../../mozi/mozi-mode/playbooks/commit.md) | 提交里含本次没审过的改动 → 先 review |
| 同一类错误犯了第二次，要把教训变成结构 | [correct](../../mozi/mozi-mode/playbooks/correct.md) | 只是记一条新教训、没有第二次 → 直接改 `docs/mozi/local/LESSONS.md` |
| 给本项目加技能、改技能结构 | [authoring-a-skill](../../mozi/mozi-mode/playbooks/authoring-a-skill.md) | 只是用现有技能做事 → 其他 playbook |
| 任务很大、很模糊、或都不匹配 | [clarify](../../mozi/mozi-mode/playbooks/clarify.md) | 已有可判定的完成判据 → 直接走对应 playbook |

## 模式增量（相对 mozi-mode）

- **验证权威：** 服务端行为的 `实测` 以 skynet 服务实跑为准——本地把服务跑起来、走通涉及的消息路径，或跑该模块已有的测试；跑不起来的结论降级为 `推断`，附日志作证据。
- **领域落点：** 服务划分、消息号分配、持久化格式等约定以目标项目 `docs/mozi/local/ARCHITECTURE.md` 为准；本技能不抄写，发现失真就修那份文档，不改这里。

## 边界

- [mozi-mode](../../mozi/mozi-mode/SKILL.md)：工作流库与默认模式，不带 Unity/skynet 领域增量；
- [unity-mode](../unity-mode/SKILL.md)：Unity 客户端（编辑器、Prefab、真机、iOS/Android 包）；
- 客户端与服务端都碰的任务：按完成条件归属选一个模式路由，另一侧只取证据，不开两套待办。
