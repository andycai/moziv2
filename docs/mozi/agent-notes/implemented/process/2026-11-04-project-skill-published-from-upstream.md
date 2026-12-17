# Agent Note: 项目专属技能由上游发布，不落目标仓库自持

Status: implemented

## 问题

`next-dev` 写的是单个目标工程（nextmvp）的开发顺序：客户端两个程序集、两套服务端、配置表与协议的双端生成。这与 mozi 的既有界线冲突——领域技能归上游 `skills/`，项目私有知识归目标项目的 `docs/mozi/local/`。同生态的 `next` 仓库走另一条路：`skills/mozi-nextgame` 由仓库自持，`.agents/skills/mozi-nextgame` 是指回源码的相对链接。两种做法并存，下一个人会重新争论「这类技能放哪」。

## 决策

`next-dev` 放 `skills/gamedev/next-dev/`，按 `all` profile 发布（`gamedev-fullstack` 后来在[删除 gamedev-fullstack profile](../simplification/2026-12-18-remove-gamedev-fullstack-profile.md) 中删除）；目标侧 `.agents/skills/next-dev` 是指向上游 checkout 的符号链接，目标项目是只读消费者。

技能只承载「顺序与边界」：放置判定、协议/配置表流水线、双端 Handler、构建与冒烟判据、症状表。事实不复制——目录权威仍指向目标仓库的 `docs/CodeAndAssetLayout.md`，稳定事实指向 `docs/mozi/local/ARCHITECTURE.md`。

## 曾考虑的替代方案

**放 nextmvp 的 `skills/next-dev/`，仿 `next` 的 `mozi-nextgame`。** 落选：nextmvp 没有 `skills/` 目录，也没有「`.agents` 下相对链接指回源码」的约定；`mozi.py` 只发现上游 `skills/`，项目自持技能不会进入发布与 `status` 的判定，得手工维护第二套镜像。且它要与 `fantasy-net`、`skynet-dev` 交叉引用（`../../fantasy-net/SKILL.md`），项目自持时这类引用在目标树里点不开。

**把内容并进 `docs/mozi/local/` 的本地知识文件（如 `ARCHITECTURE.md`）。** 落选：这两份按「一行一条事实/操作边界」写，装不下按问题类型分流的 12 个参考页；且 local 是目标项目拥有的文件，与上游发版的节奏不同。

**作为 `fantasy-net` 的超集写。** 落选：框架语义与工程装配的读者不同。只想查 Fantasy API 的人会被迫读 300 行工程约定，而工程侧读者拿不到框架深度。

## 后果

- 收益：一条 `publish` 把技能送到目标，改上游即生效；与 `fantasy-net`、`skynet-dev` 同组发布，跨技能引用在平铺链接下可解析。
- 代价：nextmvp 不能就地改这份技能（改上游再发布）；目标是符号链接，锁不住内容，「技能是哪一版」由 `.mozi/publish.json` 记录的源 HEAD 代言，源有未提交改动时戳会写明。
- 归属待判：技能里的路径与命令随目标仓库演进会失真。失真只改事实（路径、命令、与仓库不符的合同），不改决策；目录约定仍以 `docs/CodeAndAssetLayout.md` 为准。
- 重新引入条件：若目标项目需要大量只对它成立的流程（例如它独有的结算、打包门禁），把那部分搬回目标 `skills/` 自持，上游只留通用放置与双端契约。
