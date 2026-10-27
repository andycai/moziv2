# Agent Note: 把自检范围收窄到知识层自己拥有的那棵树

Status: implemented

> 取代：[把知识层合同收敛到一个可执行自检入口](../architecture/2026-10-20-single-check-entry.md) — 部分取代：检查项由五项收窄为三项，frontmatter 与清单一致性移出本脚本；「单一入口 + 随知识层发布 + 有行为测试」三条仍然有效
> 被取代：[删掉从未触发过的校验](2026-10-21-drop-untriggered-checks.md) — 部分取代：`knowledge` 进一步收窄为黑名单扫描，两个只读取代报告与 `LESSONS.md` 格式校验删除，清单一致性改由 `mozi.py status` 执行；「只判目标侧拥有的那棵树」仍然有效

## 问题

`check.py` 随知识层发布到目标项目，但它原本判的东西里有不属于目标侧所有权的部分：`skills/` 源树与 `manifest.json` 只存在于墨子仓库。目标项目里技能是通过符号链接落到 `.agents/skills`，`manifest.json` 不随发布，因此这两项在目标侧要么静默空转，要么更糟——目标项目自己的 `manifest.json`（任何 web 应用都有）与自己的 `skills/` 会被按墨子的合同判失败。实测：给一个已发布知识层的临时目标加上 `manifest.json` 与 `skills/mine/SKILL.md`，得到 `FAIL [manifest] manifest.json 缺少顶层 "files" 字符串数组` 与 `FAIL [skills] … name 与目录名不一致`。

同类问题不止这两项：`links` 与 `knowledge` 从项目根开始扫全部 Markdown，目标项目根上自己的 `NOTES.md` 里一条断链、一处 `.mozi/` 字样也会被算成墨子知识层的违规（实测同样复现）。

## 决策

自检器的管辖范围等于它随发布真正落地的那棵树：`docs/mozi/`。`check.py` 只保留三项——`links`、`knowledge`、`notes`，且都以 `docs/mozi/` 为扫描根；项目根以外的路径不看，`skills` 与 `manifest` 不再是可选的检查项（传进来是用法错误，不是静默跳过）。这不是「容忍目标侧缺席」，而是那条路径从来不归它管。

发布面合同仍然有执行者，只是换到只在墨子仓库成立的地方：`tests/test_release_surface.py`。它判 `manifest.json` 与实际文件双向一致、`skills/` 源树的 frontmatter 与行数预算、仓库根文档与技能树的相对链接，并以一条对真实仓库运行的用例收口，所以清单漂移与技能越界依旧会让 `python3 -m unittest discover -s tests` 失败。链接判定复用 `check.py` 的 `link_failures`，不复制第二份正则。

## 验证

```bash
python3 docs/mozi/scripts/check.py
python3 -m unittest discover -s tests
```

反向验证：`tests/test_check.py` 的 `test_target_owned_manifest_and_skills_are_not_judged` 钉住误报不再出现（目标自带 `manifest.json`、`skills/` 与根文档断链时仍退出 0），`test_release_surface_selectors_are_gone` 钉住两个检查项确实消失；`tests/test_release_surface.py` 为技能源树与根文档的每条规则各留一条会失败的用例，`test_this_repository_passes` 把真实仓库钉在绿线上；清单一致性后来移入 `mozi.py status`，用例在 `tests/test_mozi.py`。

## 曾考虑的替代方案

**保留这两个检查，只在缺少所有权时跳过：** 落选。现有跳过条件是「文件不存在」，而误报恰恰来自「文件存在但归目标项目」。靠路径猜测所有权，会让检查在目标项目里随仓库形态随机地失效或误报，比不判更坏。

**发布时给 `check.py` 换一份裁剪版：** 落选。发布器要多维护一份文件与一条替换规则，目标侧还会出现「文档写的入口与拿到的入口不是同一个」。

**把发布面检查留成 `mozi.py` 的子命令：** 落选。`mozi.py` 是发布器，门禁属于执行层；塞进发布器会抹掉「只管发布」这条边界，也用不上现有的 `tests/` 形态。

## 后果

收益是自检器在目标项目里不再产生对方修不了的失败，目标项目可以放心把它接进 CI。代价是墨子仓库自身的自检需要两条命令，阈值分住在 `check.py` 与 `tests/test_release_surface.py` 两处；文档不再声称「唯一入口」，改为按管辖范围分工写清谁判什么。
