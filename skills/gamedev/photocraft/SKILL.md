---
name: photocraft
description: 用 PhotoCraft 改图与批处理——无头转换、动作批处理、命令行跑引擎命令、驱动已打开的应用窗口并截图取证，或给客户端接 MCP。用户提到 PhotoCraft、photocraft-cli、PhotoCraft 的 PSD 图层/滤镜/调整层编辑、--control 端口时使用。
---

# PhotoCraft

PhotoCraft 是 ArtCraft 的 Rust 图像编辑器：图层、蒙版、文字与真正的 PSD。它对外开放三个入口，全部落回**同一个命令注册表**——不是三套 API，是同一批命令的三种运输方式。

## 先选入口

| 任务 | 入口 | 参考 |
| --- | --- | --- |
| 转换格式、导出、读图层树、批量套动作 | `photocraft-cli convert` / `info` / `run` / `batch` | [CLI.md](./CLI.md) |
| 连续几十步编辑，不想每次冷启动 | `photocraft-cli serve` | [CONTROL.md](./CONTROL.md) |
| 在**已经打开**的应用里点菜单、拖指针、开对话框、截图取证 | `photocraft --control <port>` | [CONTROL.md](./CONTROL.md) |
| 客户端本身说 MCP | `photocraft-cli mcp`（headless 或 `--bridge`） | [CONTROL.md](./CONTROL.md) |

选择顺序是成本从小到大：**一次性 CLI → `serve` → 控制通道**。控制通道要求桌面上真的跑着一个 GUI 进程，还要一个 token 文件和一个 loopback 端口；只有「需要看 UI 状态」或「需要截图作为证据」时才值得付这个成本。不要为了跑一批 `filter.*` 而开控制端口。

## 命令只有一个来源

- 命令 id 与参数不要凭记忆写。先查：

  ```bash
  photocraft-cli commands --filter blur     # 人是可读表格
  photocraft-cli commands --json            # 带摘要的 JSON
  ```

  控制通道与 `serve` 用 `engine.commands`，MCP 用 `command_list`。三者回同一份注册表，带 `enabled` / `disabledReason` / `needsDocument`。
- `params` 必须是 JSON 对象。数组、字符串、数字在**每个**传输里都被拒绝，并报出命令名。
- `enabled: false` 有两种意思，不要混用。**服务端会话的真实状态**（`engine.commands`、`command_list`）反映当前窗口或会话：模态对话框挡着、当前工具不支持，就读 `disabledReason` 换个做法。但 `photocraft-cli commands` 跑在**空会话**上，几乎每条编辑类命令都会回 `enabled:false, needsDocument:true`（`no document open`）——这**不妨碍** `run --cmd <同一个 id>`：`run` 先开文档。不要拿 CLI 的 `enabled` 列当能力清单筛。
- 上游文档里的面板、菜单名会随版本漂移；命令 id 不会。写脚本用 id，不用菜单路径。

## 成功不等于正确

命令回 `ok: true` 只证明它跑完了，不证明画面或文件是你想要的。每次改动至少在一条通道上核一次：

```bash
photocraft-cli info out.png --compact        # 尺寸、模式、位深、图层树
```

控制通道用 `ui.inspect`（工具与面板状态）与 `ui.screenshot {path}`（像素证据）；headless 用 `doc.inspect` 与 `doc.render`。判据写成「`info` 里的 width/height/layers 是这些值」，不要写成「命令没报错」。

## 两条不同的信任模型

| 入口 | 文件路径怎么算 | 怎么开/存 |
| --- | --- | --- |
| `photocraft-cli convert` / `run` / `batch` / `droplet` | 普通 OS 路径，**不受根目录限制**；headless 注册表里根本没有 `file.open`/`file.save`/`file.saveAs`（它们桌面专属）——路径直接交给子命令旗标 | `run <file>` / `--out` / `convert in out`；另有 `file.openAs`、`file.saveACopy` |
| `serve` / MCP / `--control` | 只认 `--automation-read-root` 与 `--automation-write-root` 之下的路径；缺省即拒绝 | `app.open` / `app.save`（桌面）、`doc.open` / `doc.save`（headless） |

后三者拒绝一切「用环境文件路径」的命令：`file.*` 里除 `file.new`、`file.close*` 与少数无路径命令外全部失败，报 `automation command \`…\` uses ambient filesystem paths and is disabled`。桌面端还额外拒绝 `image.mode.*`。**看到一个路径类命令莫名被拒（或“不存在”），先看是不是这条，而不是换写法重试。**

read root 与 write root 分别授权：只给 read root 时存取会被拒并明确说缺哪个方向（`automation filesystem access is not granted: write authority is absent`）；跑出根目录的绝对路径报 `automation path rejected: absolute paths must be inside the automation root`。看到这两句不要重试，改权限或改路径。

## 安全默认

- token 走 `--control-token-file`（Unix 0600），不要写进命令行、日志、截图或参数里——`argv` 全机器可见。变量 `PHOTOCRAFT_CONTROL_TOKEN` 只适合一次性会话。
- 监听固定为 `127.0.0.1`。不要把控制端口常开，也不要做端口转发。
- 动作文件（`.json`、`.atn`、`.pcdroplet`）会被当作代码执行。来源不可信的批处理在隔离账户里跑；CLI 没有沙箱，`--in-place` 会覆盖原图。
- 别把秘密写进文档元数据、文件名或 `params`——它们会进日志和 PSD。

## 不做什么

- 不构建、不修改 PhotoCraft 源码：那是上游仓库的贡献流程，本技能只管调用。
- 不承担工作流纪律：任务路由、切片、交付门禁归 `mozi-mode`；本技能只提供接口事实。
- 不猜协议。任何一条拿不准的字段，先用 `engine.commands` / `--help`（`photocraft-cli <subcommand> --help` 是权威）核对；对不上就报告版本差异，不要编一个看起来合理的字段名。

版本会漂移：先跑 `photocraft-cli --version`，用 `--help` 与 `commands` 校准后再动手。
