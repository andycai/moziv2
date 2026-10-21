# 编写技能

适用于：给本项目加技能、改技能的结构，或修已发布技能里与仓库不符的内容。

1. 先确认落点与形态：技能目录 = `skills/<name>/`，入口 `SKILL.md`；只有需要脚本或长参考时才建 `scripts/`、`playbooks/`、`REFERENCE.md`。
2. 写 frontmatter 四项：`name`（必须与目录同名）、`description`（写"什么时候用"）、`disable-model-invocation`（只在必须显式调用时写 `true`），按需加 `output_path`。
3. 只写能改变行为的内容：读者是 agent，不是人。背景、动机、自己的偏好留在 Agent Note 或提交信息里。
4. 步骤要可判定：每一步要么产出可观察的东西（文件、命令、输出），要么给出通过/失败条件。禁止"确保质量""注意细节"这类没有失败信号的句子。
5. 控行数：`SKILL.md`、每个 playbook 与 `description` 的阈值以 `tests/test_release_surface.py` 顶部常量为唯一权威，这里不抄数值。超了先删，再拆到 `REFERENCE.md`；参考只允许一层跳转。
6. 路由不重叠：新技能要说明与相邻技能的边界（谁不做什么），否则两个都会半触发。
7. 改现有技能时只改失真部分：路径、命令、与仓库不符的合同。不顺手重写仍准确的章节。
8. 写完跑一次 `python3 -m unittest discover -s tests`：frontmatter、行数预算与技能树的相对链接由 `tests/test_release_surface.py` 判定；`python3 docs/mozi/scripts/check.py` 只判随知识层发布的 `docs/mozi/`，看不到技能源树。
9. 用一句真实的话试触发：它会命中这个技能吗？步骤在真实仓库里走得通吗？走不通就改，别靠想象验收。
