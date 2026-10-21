# 编写技能

适用于：给本项目加技能、改技能的结构，或修已发布技能里与仓库不符的内容。

1. 先确认落点与形态：技能目录 = `skills/<name>/`，入口 `SKILL.md`；只有需要脚本或长参考时才建 `scripts/`、`playbooks/`、`REFERENCE.md`。
2. 写 frontmatter 四项：`name`（必须与目录同名）、`description`（写"什么时候用"）、`disable-model-invocation`（只在必须显式调用时写 `true`），按需加 `output_path`。
3. 只写能改变行为的内容：读者是 agent，不是人。背景、动机、自己的偏好留在 Agent Note 或提交信息里。
4. 步骤要可判定：每一步要么产出可观察的东西（文件、命令、输出），要么给出通过/失败条件。禁止"确保质量""注意细节"这类没有失败信号的句子。
5. 控行数：`SKILL.md` ≤150 行、每个 playbook ≤40 行、`description` ≤200 字。超了先删，再拆到 `REFERENCE.md`；参考只允许一层跳转。数值写在这里，因为技能随链接发布到拿不到仓库侧检查的项目；上游的发布检查反过来核对这三个数值与常量一致。
6. 路由不重叠：新技能要说明与相邻技能的边界（谁不做什么），否则两个都会半触发。
7. 改现有技能时只改失真部分：路径、命令、与仓库不符的合同。不顺手重写仍准确的章节。
8. 自检四件事：frontmatter 四项齐全、行数在预算内、`SKILL.md` 触发表与 `playbooks/` 目录双向一致、技能树里的相对链接都打得开。墨子仓库把这四条做成了 `tests/test_release_surface.py`（随仓库走，不随技能发布）：在本仓库跑 `python3 -m unittest discover -s tests`；目标项目没有它，按这四条逐项核。`python3 docs/mozi/scripts/check.py` 只判随知识层发布的 `docs/mozi/`，看不到技能源树。
9. 用一句真实的话试触发：它会命中这个技能吗？步骤在真实仓库里走得通吗？走不通就改，别靠想象验收。
