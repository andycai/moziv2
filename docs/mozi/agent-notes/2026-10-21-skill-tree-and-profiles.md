# Agent Note: 技能树分层、共享 playbook 与 profile

## 问题

十三个技能若平铺在 `skills/` 下，自研与上游副本分不开，也就无法说清哪些文件可以改写。模式技能（unity/skynet）与 mozi-mode 的路由表几乎相同，各存一份 playbook 就会有三份会漂移的副本。

## 决策

- **一层分类目录：`skills/<分类>/<技能>/SKILL.md`。** 本期分类 `mozi`（工作流库与模式技能）、`unity`、`office`、`craft`。按分类发现技能，但**目标上不镜像分类层级**：`link` 建的是 `skills/<技能>` → 具体技能目录的平铺链接。
- **平铺不是审美选择，是 harness 约束。** 镜像层级下的链接在实测中 `skill://` 解析不到；平铺链接直达具体技能目录，同分类 sibling 引用 `../<技能>/playbooks/…` 在源树与目标树解析到同一路径。
- **playbook 只存一份。** 共享工作流库放在 `skills/mozi/mozi-mode/playbooks/`；模式技能只写薄 `SKILL.md`（触发表 + 模式增量 + 边界），用 `../mozi-mode/playbooks/<name>.md` 跨技能引用。前提是 mozi-mode 与模式技能一起 link——单独 link 模式技能，其触发表全是死链。
- **依赖从引用推导，不新增字段。** skill 对 `../<技能>/playbooks/` 的引用就是发布依赖；不给技能加 `requires`。
- **profile 是清单数据，不是脚本常量。** 定义写在 `manifest.json` 的 `profiles`，`link`/`status` 读同一份。校验三条：引用的技能必须存在；有共享 playbook 引用的技能其依赖必须同组；`all` 必须覆盖全部技能。
- **vendored 分类只豁免预算，不豁免形态。** `skills/unity/`、`skills/office/` 是上游技能仓库的原样副本，不改写上游内容：行数、description 预算与「仓库侧路径」检查对它们豁免，frontmatter 名一致、入口存在、相对链接完整性仍全树检查。

## 曾考虑的替代方案

**目标上镜像分类层级（`skills/mozi/mozi-mode`）。** 落选：实测链接解析不到，harness 只扫目标 `skills/` 顶层。

**把 playbook 复制进每个模式技能。** 落选：三份副本会漂移，而三条路由表本来就只差模式增量那几行。

**给技能加显式 `requires` 字段。** 落选：字段与真实引用是两份真相，忘记同步就漏报；从引用推导，改引用即改依赖。代价是「边界」一节的纯说明性链接不能算依赖，所以匹配限定在 `playbooks/` 路径。

**profile 写成脚本常量或 CLI 白名单。** 落选：`status` 也要判 profile 定义，定义放清单才能让发布器与门禁读同一份数据；清单本身就是发布合同。

**单独建一个 `doctor` 脚本做诊断。** 落选：它需要 `manifest_paths`、`expand_entry`、`link_state`、`file_state` 这些判定，独立脚本会复制一份并在两处漂移；发布器已经拥有全部输入。诊断因此并进 `status`。

**`game` 单独成一类。** 落选：模式技能的工作流复用本来就指向 mozi-mode，单独成类没有存在价值。

## 后果

收益：自研与上游副本在路径上分得开，playbook 只有一份，profile 只有一处定义。

代价：目标 `skills/` 下多一层分类目录，已接入的目标必须重跑 `link`；分类内技能重名会让 `link` 直接报错（这是有意的——profile 与 sibling 引用只用技能名）。
