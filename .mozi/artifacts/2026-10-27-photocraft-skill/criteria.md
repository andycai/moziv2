# photocraft 技能交付判据

## 完成判据

- c1 入口形态：`skills/craft/photocraft/SKILL.md` 的 frontmatter 含 `name`（与目录同名）、`description`、`disable-model-invocation`（可缺省）之外的字段合规，且 `description` 不为空、≤200 字。
- c2 行数预算：`SKILL.md` ≤150 行；技能根的 `CLI.md` 与 `CONTROL.md` 各 ≤200 行。
- c3 路由不重叠：`SKILL.md` 同时链到 `./CLI.md` 与 `./CONTROL.md`，给出四行路由表与「CLI → serve → 控制通道」的选择顺序，并写明何时不该开控制端口。
- c4 运输事实准确：CLI 子命令与旗标、控制通道的 `auth` 握手与 `{id,ok,result|error}` 应答、`serve`/MCP 方法表，与实跑输出或上游文档一致，无编造字段。
- c5 权限模型写清：CLI 用普通 OS 路径不受根限制；`serve`/MCP/控制通道只认 read/write root，`file.*` 环境路径命令被拒并改用 `app.open`/`app.save` 或 `doc.open`/`doc.save`。
- c6 发布面自洽：清单 `all` 覆盖新技能并新增 `photocraft` profile；干净目标上 `link --profile photocraft` 后 `doctor` 退出 0。
- c7 仓库自检：`python3 -m unittest discover -s tests` 与 `python3 docs/mozi/scripts/check.py` 全绿。
- c8 试触发：一条真实请求（如「把这个 PSD 转成 PNG」「在打开的 PhotoCraft 里截图」）按 `SKILL.md` 路由到正确的参考文件。

## 排除项

- 不验证 skill 内容在真实编辑任务里的教学效果。
- 不覆盖 Windows/Linux 平台差异。
