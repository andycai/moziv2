# Agent Note: status 点名目标里上游已不再发布的文件

Status: implemented

## 问题

`publish` 只有三条写入动作：建技能链接、升级 managed、补缺 seeded。**没有任何删除路径**——这不是遗漏，`retired` 机制在 f462588 里被明确删掉了，理由是「升级路径上的自动删除」风险高于收益。

代价在目标侧累积，而没有人看得见。v6 删掉 `docs/mozi/scripts/check.py` 之后重新发布过三个真实目标项目（psd2ui、nexttask、nextasset），三份旧脚本都原样留着，**而且继续能跑通、退出 0**：nexttask 的 GitHub Actions 与 `scripts/ci.sh` 每次都执行它，于是「知识层自检通过」这个绿灯由一份没人维护、判的也不是现行规则的旧脚本提供。三份文件与上游最后一版字节相同——冻结在删除那一刻，再怎么发布都不会更新。

`status` 对此一字不报。它判的 `undeclared_knowledge_files` 扫的是**源仓**的 `docs/mozi/`（清单的反方向：源里每份知识文件都必须已声明），对目标侧的残留没有管辖权。于是同一个不变量——「`docs/mozi/` 下不该有清单之外的文件」——只在源侧成立，目标侧靠人记得。人没记得，三个仓库都没记得。

## 决策

`status` 增加目标侧判定 `undeclared_target_files(project, *groups)`：扫 `<目标>/docs/mozi/`，凡不在 `manifest.managed` / `manifest.seeded` 展开结果里的文件，点名报出并计入退出码。

边界由归属决定，不由后缀决定：

- **`local/` 与 `agent-notes/` 不判**（`PROJECT_OWNED_DIRS`）。前者是项目自有的稳定事实，后者是项目的决策记录；项目在这两个命名空间里加文件是合法的，判它只会产生误报。
- **不按后缀过滤。** 判据是「清单里有没有」——`check.py` 是 `.py` 只是这一次的样子，下一个被删的机制可能是 `.sh`、`.json` 或一份旧目录。
- **跳过隐藏文件、`SKIP_PARTS`（`.git`、`node_modules`、`__pycache__`）与符号链接。** `.DS_Store` 不是残留，链接不归发布器管。
- **JSON 里是裸相对路径**（`undeclared_target`，与 `broken_links` 同形），人读的输出才加前缀与处置建议；处置是手工 `git rm`，且先改引用再删文件。

`publish` 仍然不删任何东西。判定与处置分离：`status` 负责让人看见，删除留给知道「这些引用还在哪」的人。

## 验证

```bash
python3 mozi.py status -t ../psd2ui    # 点名 docs/mozi/scripts/check.py，退出 1（nexttask/nextasset 同）
python3 mozi.py status -t .            # same 39，退出 0：自发布未新增误报，.DS_Store 被跳过
```

临时目录（`publish --profile core` 后）逐项反向检查：

| 造的东西 | 结果 |
| --- | --- |
| `docs/mozi/scripts/check.py` | 点名，退出 1 |
| `.DS_Store` + 符号链接 | 不误报，退出 0 |
| `docs/mozi/local/EXTRA.md` + `agent-notes/proposed/x.md` | 不误报，退出 0 |
| 删掉残留后重跑 | `same 16`，退出 0 |
| 没有 `docs/mozi` 的空目录 | 不崩，退出 1（`missing 27`） |

`publish --dry-run` 与 `--only link` 的输出不变（改动只在 `status` 的读路径上）。

## 曾考虑的替代方案

**给 `publish` 加回删除能力（`retired` 复活）。** 落选。f462588 删它的理由仍然成立：目标 `docs/mozi/` 里「上游删掉的」与「项目自己加的」在文件系统上无差别，自动删除必须依赖一份人维护的名单，而名单本身会漂移。更根本的是这类删除不可逆——发布器删错一次，用户手写的知识就没了。

**只判可疑后缀（`.py`、`.sh`）。** 落选。后缀是对「被删机制长什么样」的猜测，而判据本来就能精确表达（不在清单里）。三个目标仓库这次恰好都是 `.py`，下一个不是。

**判整个 `docs/mozi/`，包括 `local/` 与 `agent-notes/`。** 落选。`local/EXTRA.md` 是合法的项目自有知识，判它等于要求项目为自己的文件申请上游登记；那是把归属搞反。

**只写进文档提醒「升级后手工清残留」。** 落选。这句话从 f462588 起就写在 USAGE 里（§7 故障表「目标上有旧版本残留文件 → 需手工删除」），三个目标仓库仍然全中，其中一个还在 CI 里跑它。提醒不是执行者。

## 后果

- **`status` 的退出码契约变宽**：目标里多一份上游不再发布的文件就会红。这对本轮之前就已经红的仓库是加噪声（未迁移的 v1 仓库 `unity-mass-kit` 因此多 9 行，退出码不变，本来也是 1）；对已经绿的仓库是新增唯一的红源。
- **`publish` 与 `status` 的职责仍不对称**：发布只加不删，判定会点名。要恢复对称就得回到「自动删除」，见上面的替代方案。
- **判定依赖 `docs/mozi/` 这个硬编码的落点**（`KNOWLEDGE_REL`）。它同时是发布落点，所以两者一起变；如果有人给知识层加第二个落点，这里要跟着改。
- 项目现在必须为「上游删掉的机制」安排一次人工收尾：`status` 指出文件，人决定何时删、先改哪些引用。
