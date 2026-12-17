# Agent Note: core 与 skynet 携带 mozi-improve，engineering 退休

Status: implemented

> 取代：[Unity profile 纳入 mozi-improve](2026-10-25-unity-profile-carries-improve.md) — 部分取代：`core` 的成员、`engineering` 的存废与 `skynet` 是否扩散；`unity` 纳入改进技能、按 profile 反推当前技能集的决策仍有效。
> 被取代：[合并 mozi-improve 为 mozi-overhaul 的体检模式](../architecture/2026-11-02-merge-improve-into-overhaul.md) — 部分取代：`core`/`skynet` 携带改进技能、`engineering` 退休、按 profile 反推技能集仍有效；c1 的「不得删掉 `mozi-improve`」作废，技能已并入 `mozi-overhaul`。
> 被取代：[删除 skynet profile](../simplification/2026-12-17-remove-skynet-profile.md) — 部分取代：`skynet` profile 的存在与成员作废；其余决策仍有效。

## 问题

`mozi-mode/SKILL.md` 的触发表与「改进类请求」段落直接点名 `mozi-improve`，而只有 `engineering`、`unity`、`all` 三个 profile 携带它。按 `--profile core` 接入的目标读到两条指向未安装技能的路由：装的是最少技能集，却把「改善架构」「能不能上线」这类请求路由给一个不存在的技能，代理只能猜是降到 `refactor` 直接动手，还是干脆当成 `investigate`。

用户要求 `core` 与 `skynet` 都携带 `mozi-improve`：`core` 的语义从「只有工作流」改成「工作流 + 代码改进」，`skynet` 与 `unity` 对齐。

## 决策

- `manifest.json`：`core` = `mozi-mode` + `mozi-improve`；`skynet` 在 `mozi-mode` 之后加 `mozi-improve`；`unity`、`photocraft`、`all` 成员不变。
- **退休 `engineering`**。`core` 加上 `mozi-improve` 后与它逐项相同，而 `profile_problems` 拒绝两个内容相同的 profile（`status` 靠链接集合反推 profile，重名会让推断不再是函数）。`engineering` 存在的唯一理由就是「`core` 之外多一个改进技能」，这个差分被 `core` 吸收后它没有别的内容可承载。
- 版本 `6.0.0` → `6.1.0`：`core` 与 `skynet` 各多一个技能（target 侧重跑 `publish` 即补齐），`--profile engineering` 变成未知 profile（用法错误 `2`）。后来的 `mozi-prd` 切片把版本推到 `6.2.0` 并把该技能加进 `core`/`unity`/`skynet`/`all`；本记录不持有那一决策，但它没有回退本记录的任何一条。
- `mozi-mode/SKILL.md` 写明退路：技能根里没有 `mozi-improve`（`photocraft` profile）时，改进类请求不直接开工，先按 `clarify` 把「列全候选、停下等确认」写进待办，再按批准的切片走 `refactor`/`feature`/`bug-fix`，并在回复里写 `skip: 目标未装 mozi-improve`。

## 曾考虑的替代方案

**保留 `engineering`，`core` 不加 `mozi-improve`。** 落选。这正是本次要修的病：`core` 目标里的路由是死引用。

**保留 `engineering` 并让它多带一个技能，好与 `core` 区分。** 落选。没有第五个技能可带；为了满足「内容不同」而塞进一个用不到的技能，等于用清单噪音换一个能跑的推断。

**退休 `core` 而不是 `engineering`，把最小组改名。** 落选。`core` 是文档、示例与大多数目标的口径（`publish -t . --profile core`），改名会让所有既有接入重跑 `link`；要退休就该退休那个语义已空的组。

**让 `profile_problems` 放过内容相同的两组，`infer_profile` 按固定优先级挑一个。** 落选。目标上「按哪个 profile 发布」会变成不可判定，`status` 只能报 `custom`；用户看不出自己是不是还停在旧 profile 上。已发布的版本戳里记着 profile 名，旧 `engineering` 目标不会因此报错。

**改 `mozi-mode` 的文案来适配 `core`（不装 `mozi-improve` 就不提它）。** 落选。`core` 变成「工作流 + 改进」后，大多数目标都装有 `mozi-improve`，把路由从主路径挪走会让最常见的情况多一跳；文案改成条件式，两条路径都写明，才是对 `photocraft` 也成立的写法。

早先的两份记录都否决过「把改进技能放进 `core`」——[Unity profile 纳入 mozi-improve](2026-10-25-unity-profile-carries-improve.md) 与[新增架构审计与上线检查两个审计技能](2026-10-25-architecture-and-launch-audit-skills.md)——依据都是「`core` 的语义是最小接入」。那个依据成立的前提是 `core` 目标里的改进路由有别的落点；实际上 `mozi-mode` 直接点名 `mozi-improve`，不装它就是死引用，因此本次把「最小接入」重新定义为「工作流 + 代码改进」。

## 后果

收益：按 `core` 接入就等于拿到「工作流 + 代码改进」，`core` 与 `engineering` 之间那道只在文档里成立的差分消失；`skynet` 与 `unity` 在改进技能上一致，路由只需解释「谁不带它」；`mozi-mode` 的死引用变成有退路的条件分支。

代价：`core` 目标多 100 行 `SKILL.md` 与 318 行按需参考（技能是符号链接，不额外占盘）；profile 数从 6 降到 5，`USAGE.md`、`README.md`、`local/ARCHITECTURE.md` 与 `mozi.py` 的四处 `--profile` 文案都要同步；`publish -t . --profile core` 的示例输出从「链接 1 项 / same 16」变成「链接 2 项 / same 17」。

风险：`photocraft` 目标仍然没有 `mozi-improve`，条件文案是这条路径的唯一护栏，靠复审看；`skynet` 目标与本技能的边界（服务端仓库是否真要做架构审计）目前没有请求证据支撑，纳入是按用户要求而不是按证据。旧 `--profile engineering` 的脚本会以退出码 `2` 失败，错误行里会列出可用 profile，不会静默走成别的组。

## 判据

- c1：`manifest.json` 的 `core` 与 `skynet` 都含 `mozi-improve`；`profiles` 只剩 `core`、`unity`、`skynet`、`photocraft`、`all`（本切片落盘时为 `6.1.0`；后续切片可继续加技能与升版本，但不得删掉 `mozi-improve` 或重新引入 `engineering`）。
- c2：`python3 mozi.py status -t .` 退出 0，不再报「profile X 与 Y 内容相同」。
- c3：临时目录 `publish --profile core` 后 `status` 退出 0 且报 `profile: core`、`same 17`；`--profile skynet` 同样退出 0。
- c4：`publish --only link --profile engineering` 退出 2，报「未知 profile」并列出可用名。
- c5：`grep -rn "engineering" --include=*.md --include=*.json --include=*.py . | grep -vE 'agent-notes/|docs/mozi/local/'` 无命中；且发布面干净——`publish --profile core` 到临时目录后在目标上 `grep -rn engineering <目标> --include=*.md` 同样无命中（`local/ARCHITECTURE.md` 那句在 `seed:cut` 块内，发布时被剪掉）。`docs/mozi/local/` 与 `agent-notes/` 同口径排除：前者归目标项目所有且会随发布被剪裁，后者不随发布。
- c6：`mozi-mode/SKILL.md` 的改进路由带「没有 `mozi-improve` 时」的退路，且 `SKILL.md` 仍在 110 行预算内。

## 验证

```bash
python3 -m py_compile mozi.py                                  # 发布器语法
grep -rnE 'chec[k]\.py|gat[e]\.py|test[s]/' skills docs/mozi --include=*.md \
  | grep -vE 'agent-notes|docs/mozi/local/'                    # 活文档不许指向已删机制
grep -rn "engineering" --include=*.md --include=*.json --include=*.py . \
  | grep -vE 'agent-notes/|docs/mozi/local/'                   # 发布面不再有 engineering
python3 mozi.py status -t .                                    # 自身：退出 0
T=$(mktemp -d); python3 mozi.py publish -t $T --profile core; python3 mozi.py status -t $T
T=$(mktemp -d); python3 mozi.py publish -t $T --profile skynet; python3 mozi.py status -t $T
python3 mozi.py publish -t $(mktemp -d) --only link --profile engineering  # 期望退出 2
```

实测（2026-11-02）：`py_compile` 与死引用 `grep` 无输出；`engineering` 的 grep 排除 `agent-notes/` 与 `docs/mozi/local/` 后无输出，`publish --profile core` 到临时目录后在目标上 grep 也无输出（那句写在 `seed:cut` 块内，发布时被剪掉）；`status -t .` 退出 0；`core` 与 `skynet` 两个临时目标各退出 0（`core` 报 `same 17`）；`publish --only link --profile engineering` 退出 2。保留 `engineering` 与 `core` 并存时 `status -t .` 以 `error: profile core 与 engineering 内容相同，无法从目标推断当前 profile` 退出 1——这条是先复现到的失败证据。

判据 c5 的第一版写成「排除 `agent-notes/` 后全文无命中」，被独立验收判 FAIL：`local/ARCHITECTURE.md` 里就写着 `engineering` 退休这件事。第一版之所以当场报「无命中」，是那条 `grep` 与写入 `ARCHITECTURE.md` 的编辑并行发出，量到了改动前的树。
