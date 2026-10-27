# Agent Note: seed:cut 按文本层生效，不再按归属层

Status: implemented

## 问题

`seed:cut` 标记块从一个条目第一次被发布起就只有一个用途：告诉发布器「这段不发给目标」。块里放的是上游专有的东西——本仓库自己的教训条目、只在墨子 checkout 成立的维护命令、用户偏好。目标项目拿到同一份模板，但不该继承这些。

但剪裁此前只作用在 `seeded` 条目上（`sync_knowledge` 只对 `seeds` 调 `seed_text`，managed 走 `copy2` 原样落盘）。`docs/mozi/AGENTS.md` 是 **managed**——上游所有、随每次发布覆盖——而它的「自检」一节恰恰带着 `<!-- seed:cut -->` 块，里面是 `grep ... 死引用` 与 `python3 -m py_compile mozi.py` 这类只在墨子仓库成立的命令。

于是标记变成纯装饰：**写进 managed 文件就不生效**。三个目标仓库的 `docs/mozi/AGENTS.md` 里因此长期躺着 `./scripts/smoke.sh  # 发布链冒烟`，而该脚本在 a74ba19 已整体删除。目标项目照着这份托管文档跑一条不存在的命令，上游完全看不见——这份文件归上游，没人会去读目标里的那一份，`status` 也不判它内容之外的东西。

这与「上游删掉的机制留在目标里」是同一个失效形状：**一条声明从未被执行，且没有任何信号说明它没被执行。**

## 决策

标记的语义按**文本层**解释，不按归属层：`<!-- seed:cut -->` 说的是「这段不发给目标」，与条目在 `manifest.json` 里属于 `managed` 还是 `seeded` 无关。所有发布文本都经过同一个函数：

- `published_text(source, rel)` — 发布给目标的文本（`seed_text` 的包装，签名带 rel 以便报错定位到完整相对路径）。
- `published_sha` / `published_state` — 该文本的指纹与「目标是否等于应发布文本」的判定。
- `sync_knowledge` 在**任何写入之前**把全部 managed 与 seeded 文本算完；任何一份标记不配对就在入口退出 1，不写半份。

由此得到三个必须一起成立的推论：

1. **`managed` 的 `same` 指「等于应发布的文本」，不是「与源文件字节相同」。** 直接比源字节会让每次 `publish` 都重写一遍（剪过之后永不相等），四条命令的幂等性就没了。
2. **版本戳里的 managed 指纹改记剪裁后文本。** 老目标的戳里是源文件原始 sha，于是它们被判 `upstream-newer`（目标还是我们发的原件）而不是 `local-modified`——迁移路径自带，不需要额外一步。
3. **自发布必须短路，但短路不能吞掉校验。** `project == ROOT` 时目标就是源，按剪裁后文本比对会判 `differs` 并把块从源文件里剪掉，上游永久丢掉那段命令。所以 `dest.resolve() == source.resolve()` 一律 `same`；同时**先解析一次文本再短路**，否则标记配对这条兜底在唯一有权限改源文件的地方恰好失效。

## 验证

```bash
T=$(mktemp -d); python3 mozi.py publish -t $T --profile core
grep -c seed:cut $T/docs/mozi/AGENTS.md        # 0（改前 2）
python3 mozi.py publish -t $T --profile core   # 拷贝 0 项：幂等
python3 mozi.py publish -t . --profile all --dry-run   # would 拷贝 0 项：自发布不动源
```

反向检查（把上游自己的树复制出去，删掉一个闭合标记）：

| 命令 | 结果 |
| --- | --- |
| `copy -t <空目录>` | 退出 1，`error: docs/mozi/AGENTS.md seed:cut 开始标记没有闭合`，目标文件数 0 |
| `status -t .`（自发布） | 退出 2，同一条 error，无 traceback |

伪造老目标（raw 副本 + 戳里 raw sha）：`status` 报 `upstream-newer`，`publish` 覆盖 1 项后回到 `same`。

## 曾考虑的替代方案

**把 `seed:cut` 块从 managed 文件里挪进 seeded 文件。** 落选。`docs/mozi/AGENTS.md` 的自检一节必须紧挨着它描述的那四条内容才有意义；挪走等于让目标读一份「自检」却没有自检命令。而且这只修好这一个文件——下一个在 managed 文件里写标记的人会踩同一个坑。

**`copy2` 之后再做一次原地剪裁（写两遍）。** 落选。发布器已经在 `copy_entry` 里有「写文本而不是字节」的路径（seeded 就用它），再发明一条两遍写的路径只会多一个可能半途失败的窗口。

**按 `manifest` 条目名硬编码「哪个文件要剪」。** 落选。那就是把标记系统换成第二个清单；标记的价值正在于它就地声明，读文件的人一眼看得见边界。

## 后果

- **`manifest.json` 的 `managed` 语义变窄**：managed 文件的源字节与目标字节可以合法地不相等。任何第三方工具若假设「managed 文件发布后与源逐字节相同」，会在 `docs/mozi/AGENTS.md` 上失败。
- **老目标的版本戳需要一次 `publish` 才对齐**（否则永远停在 `upstream-newer`）。这条是刻意选的：`upstream-newer` 的处置就是「直接覆盖」，不会诱导任何人去合并。
- **`seed_text` 的报错成为发布入口的硬失败**：标记写坏时 `copy`/`publish`/`status` 全都不干活。这是想要的——静默剪错与静默没剪一样难查。
- 上游自己的 `AGENTS.md` 现在同时是「模板」和「不发布的块」的持有者，读它的人需要知道看到的命令不一定会到达目标。
