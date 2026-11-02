# CLI

适用于：一次性转换、导出、读图层树、跑引擎命令、批量套动作。

不适用：连打几十步不想冷启动 → `serve`（[CONTROL.md](./CONTROL.md)）；要动已打开窗口 → 控制通道。
完成判据：命令退出码 0，且输出文件能被 `info` 读回期望的尺寸/模式/图层。
证据：命令原文与 stdout/stderr。

## 安装

发行包里桌面应用与 `photocraft-cli` 一起发；源码构建时独立安装，别软链 `target/`：

```bash
cargo install --path apps/photocraft-cli --locked
command -v photocraft-cli && photocraft-cli --version
```

路径参数是**普通 OS 路径**，不受 automation root 限制。

## 六个干活子命令

```bash
photocraft-cli convert in.psd out.png          # 只转格式
photocraft-cli info in.psd --compact           # 尺寸/模式/位深/图层树 JSON
photocraft-cli run in.psd \
  --cmd filter.sharpen.smartSharpen --params '{"amount":80}' \
  --cmd layer.newAdjustmentLayer.curves \
  --params '{"points":[[0,0],[64,48],[192,212],[255,255]]}' \
  --out out.png                                # 顺序跑命令，可选存盘
photocraft-cli run --new '{"width":1920,"height":1080}' \
  --cmd layer.new.layer --out base.png         # 从新文档开始
photocraft-cli batch --actions grade.json --in ./raw --out ./graded
photocraft-cli droplet preset.pcdroplet shots/ --out out/
photocraft-cli commands --filter blur          # 查命令 id 与参数
```

规则：

- `run` 必须**恰好**给一个 `<FILE>` 或 `--new`，且至少一个 `--cmd` 或 `--out`。
- `--cmd` 与 `--params` 是唯一可重复的旗标；`--params` 属于它前面那个 `--cmd`，只取 `{}` 默认值之外的显式值。
- 命令 id 用 `commands` 查，别凭记忆。`--json` 给数组（`id`/`label`/`menu`/`shortcut`/`params`/`enabled`/`disabledReason`/`needsDocument`，与 `engine.commands` 同形），默认给可读表格；`--filter` 只在 `id`/`label`/`keywords` 上模糊匹配。
- 导出参数对 `convert`/`run`/`batch` 通用：`--format`（覆盖扩展名）、`--quality 1-100`、`--tiff-layers`、`--tiff-compression none|lzw|zip`、`--tga-bits 24|32`、`--dpx-bits 8|10|12|16`、`--dds-compression none|bc1|bc2|bc3`、`--dds-mipmaps`、`--jpeg-format baseline|optimized|progressive`。

## 覆盖原图要显式说

`convert`、`run` 拒绝 `OUT` 等于 `IN`；`batch` 拒绝 `--out` 等于 `--in`。两种情况都要 `--in-place`，被拒时退出码是 `1`，报错形如 `base.png is the input file, so the result would replace the original`。删除或覆盖是不可逆操作，先确认，不要用 `--in-place` 图省事。

## 批处理的动作文件

`--actions` 接受：JSON 步骤列表（`[id, params]` 对、`{"command": id, "params": {…}}` 对象，或裸 id），可裸列表或包在 `{"actions": …}` / `{"steps": …}` / 一个 droplet 里；Photoshop Actions 集 `.atn`；Actions 集（`{"actions": [{"name", "steps"}…]}`）。

Actions 集含多个动作时必须用 `--action <NAME>` 指定播放哪个，否则退出 `1` 并列出可选名字。这些文件会被当代码执行——来源不可信就在隔离账户里跑。

同一份动作也能作为引擎命令调，命名模板只能这样传给引擎（CLI 的 `batch` 子命令没有对应旗标）：

```bash
photocraft-cli run in.psd --cmd file.automate.batch \
  --params '{"input":["a.png","b.png"],"output":"exports","steps":[["image.adjustments.invert",{}]],"format":"png","naming":"{name}_{serial}","startingSerial":7}'
```

模板 token：`{name}` 原文件名去扩展名、`{serial}` 序号（输入位置加上 `startingSerial`，至少三位）、`{date}` 批次开始时的 UTC 日期。模板留空则沿用源文件名，撞名逐个报错。CLI 的 `batch` 子命令**没有**命名旗标：模板只能走 `file.automate.batch`（GUI 的 File › Automate › Batch 面板用同一组选项，可以直接拿它校模板）。

## 退出码与常见误判

| 码 | 含义 | 处理 |
| --- | --- | --- |
| `0` | 完成 | 仍要核输出，见 SKILL.md「成功不等于正确」 |
| `1` | 运行期失败：未知命令 id、I/O、自覆盖被拒、`--params` 没有前置的 `--cmd`、动作集未选 `--action` | 读 stderr 里的命令名与原因 |
| `2` | 用法错误：未知/重复旗标、越界值、坏 JSON、`<FILE>` 与 `--new` 同给 | 改命令行，不要重试 |

`--params` 少一个 `--cmd` 是 `1` 而不是 `2`——按退出码分支时别把这条算进用法错误。

- 值以 `-` 开头时写 `--out=-image.png` 或 `./-image.png`；`--filter -1` 这类负数仍然可用。
- `--version` / `-V` 有，没有 `version` 子命令。
- `convert`/`run` 遇到缺字体把警告写到 stderr 并继续导出；`info --compact` 把它放进 `warnings` 数组。别把回退渲染当成精确匹配——要么装字体，要么用 `type.resolveMissingFonts` 显式处理。
- `batch` 逐文件失败写 `FAIL  <file>: <原因>` 到 **stderr**，stdout 末尾给 `<n> succeeded, <m> failed`，有失败即退出 `1`；没有 JSON 输出，也没有 `errors` 字段（那个字段属于 `file.automate.batch` 与 droplet 的引擎结果）。
