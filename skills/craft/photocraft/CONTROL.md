# 控制通道、serve、MCP

适用于：在已打开的应用里做 UI 级操作与截图取证、长会话编辑、给客户端接 MCP。

不适用：一次性转换/批处理 → [CLI.md](./CLI.md)。
完成判据：请求回 `ok: true`，且状态已被核实：控制通道/bridge 用 `ui.inspect`（MCP 工具名 `ui_inspect`），`serve`/headless 用 `doc.inspect`（MCP 工具名 `doc_inspect`），或用截图。
证据：请求行、回复行、截图路径。

## 三个入口的关系

- `photocraft --control <port>`：桌面应用开一个 loopback JSON 行服务器。窗口、GPU、UI 状态都在。
- `photocraft-cli serve`：无窗口无 GPU 的 headless 会话，同样的 JSON 行协议，stdio 或 `--port`。
- `photocraft-cli mcp`：MCP 服务器。headless 模式是进程内会话；`--bridge 127.0.0.1:<port>` 把工具调用转给桌面应用。

只有 bridge 能看到 UI 方法（`ui.*`），且 `serve` 的 headless 会话不支持桌面专属方法。

## 控制通道：握手与应答

```bash
photocraft --control 7878 --control-token-file .private/control.token \
  --automation-read-root "$PWD" --automation-write-root "$PWD"
```

每条 TCP 连接的第一帧必须是 `auth`，成功件回 `{"authenticated":true}`；否认回 `{"ok":false,"error":"authentication required"}`。之后每个请求一行 JSON：

```text
{"id":"auth","method":"auth","params":{"token":"<64 hex>"}}
{"id":1,"method":"engine.execute","params":{"command":"layer.newAdjustmentLayer.hueSaturation","params":{"hue":30}}}
{"id":2,"method":"ui.screenshot","params":{"path":"evidence/shot.png"}}
```

每条回复带同 `id`：`{"id":1,"ok":true,"result":{…}}` 或 `{"id":1,"ok":false,"error":"…"}`。token 文件不存在时由应用生成一个 256 位 token（Unix 权限 0600）；不要把 token 写进命令行——`argv` 全机器可见。

每次 `--control` 启动都是独立进程：不会把请求转给已经在跑的窗口，所以两个实例可以各占一个端口。**端口被占用不是启动失败**：控制服务器绑不上时只往 stderr 打一行 `photocraft: control server failed to bind 127.0.0.1:<port>: Address already in use …`，应用照常开窗口、退出码仍是 `0`。所以“起没起来”不看退出码，看 stderr 那一行与 `nc -z 127.0.0.1 <port>`。

Preferences › Integrations 里的 `Allow Agent Control` 与 `Control Port` **在不同版本里作用不同**（0.16.0 实测：`Allow Agent Control` 关着也拦不住 `--control`，`Control Port` 非 0 也不会自己监听；当前 main 两种行为都已实现）。不要按文档猜这两个开关的效果：连不上就先用 `nc -z` 与 stderr 确认到底在不在听、听在哪个端口。`app.quit` 关闭控制端口并退出该实例。

**超时要分辨两种**：`timeout: not run` 表示还没派发，可安全重发；`timeout: no reply in 60s` 表示已派发、可能仍在跑并仍会生效——先查文档状态再决定重发。

macOS 不渲染被遮挡的窗口；`ui.screenshot` 默认 `focus: true` 会先把窗口抬起来，返回 `{path, width, height}`，尺寸是设备像素（Retina 上约两倍窗口）。其他视觉检查前先 `ui.focus`，否则可能拿到冻结帧。

## 方法分组

| 组 | 方法 |
| --- | --- |
| 执行 | `engine.execute {command, params?, wait?}`、`engine.commands`、`ui.menu.invoke {id, params?, wait?}`、`ui.menu.list` |
| 观察 | `ui.inspect`、`ui.screenshot {path?, focus?}`（`doc.render` / `doc.inspect` 是 headless 方法，在控制通道上报 `unknown method`） |
| 输入 | `ui.pointer {events, tool?, modifiers?, button?}`、`ui.click`、`ui.move`、`ui.key`、`ui.type {text}` |
| 窗口与状态 | `ui.window.open/close`、`ui.resize`、`ui.focus`、`ui.set {…}`、`ui.dialog.open {kind, fields?}` |
| 文件 | `app.open {path}`、`app.save {path?, …}`、`app.quit` |
| 后台作业 | `jobs.list`、`jobs.cancel {job}` |

`engine.execute` 不会打开对话框——它就是带默认参数直接跑。要点菜单项、让对话框弹出来，用 `ui.menu.invoke`（不给 `params` 时按菜单点击行为打开该命令的对话框）。`params` 写成数组或标量会被拒：`invalid parameters for \`image.adjustments.invert\`: params must be a JSON object`。

## 长命令与作业

`filter.*`、Content-Aware Fill/Scale、Photomerge、`brush.presets.importAbr`，以及桌面端的文件打开与交互保存，都跑成后台作业。默认等结果；`"wait": false` 立刻回 `{job, pending: true}`，之后 `jobs.list` 轮询 `state`（running/done/failed/cancelled）、`progress`、结果或错误，`jobs.cancel {job}` 停。

作业跑着时改同一文档的命令会失败并报「… is still running on this document」。`PHOTOCRAFT_INLINE_JOBS=1` 可强制全内联，只用于调试。

## 模态对话框会挡住所有菜单点击

Camera Raw 和全窗口工作区（Liquify、Content-Aware Fill、Filter Gallery、Adaptive Wide Angle）打开期间，`ui.menu.invoke` 只会接受该工作区自己的 `{"ui": {…}}` 请求。用 `{"ui":{"commit":true}}` 或 `{"ui":{"cancel":true}}` 收尾，或 `ui.dialog.open` 里对应的 `{"kind":…}`。被拒的操作要先解决阻塞状态，不要重试。`engine.execute` 不受这条门禁约束。

`ui.menu.list` 会把当前被拒的项标成 `enabled: false`——这是最省事的状态探测。

## 文件权限：根目录才是权限边界

`serve` / MCP / 控制通道只允许 `--automation-read-root` 与 `--automation-write-root` 之下的路径。缺省即该方向无权限。路径类命令（`file.open`、`file.save*`、`layer.exportAs {path}`、`filter.distort.displace {mapPath}`、预设导入、插件安装/重载）一律被拒并报 `automation command … uses ambient filesystem paths and is disabled; use capability-scoped document methods`；改用 `app.open` / `app.save`（桌面）或 `doc.open` / `doc.save` / `doc.exportLayers`（headless）。桌面端还拒 `image.mode.*`（它能加载偏好里的颜色配置）。

MCP bridge 模式下根目录配在**桌面应用**上；给 `mcp --bridge` 传根目录旗标是用法错误。

## 内建上限（撞上时不要靠重试绕过）

单行请求 1 MiB、单条 JSON 回复 8 MiB、每监听器 16 个并发连接、30 秒 socket 超时、headless `batch`/MCP `command_batch` 最多 256 步。

批处理不是事务：前面的成功步骤不回滚。回复预算耗尽时报错会说明「当前步可能已执行」——先看状态（headless 用 `doc.inspect`/`doc_inspect`，控制通道用 `ui.inspect`/`ui_inspect`）再决定重试或 `edit.undo`（每个可撤销的历史条目一次）。撤销不回滚已经写到磁盘的文件。

预览（`doc.render` / `doc_render_preview`）最长边上限 2048，源文档上限 67,108,864 像素，PNG 结果上限 5 MiB。

## serve：省掉冷启动

```bash
photocraft-cli serve --automation-read-root "$PWD" --automation-write-root "$PWD"
photocraft-cli serve --port 7878 --control-token-file .private/control.token
```

stdio 不需要 token（权限来自进程管道）；`--port` 是 TCP，握手与控制通道一样。方法（主要）：`engine.execute`、`engine.commands`、`batch`、`session.list`、`doc.open/new/place/replaceSmartObject/inspect/select/render/save/close`、`doc.exportLayers/exportDataSets/importDataSets`、`jobs.list/cancel`、`methods`——`methods` 回当前实例的完整表，比这份清单权威。

TCP 模式空闲 30 分钟自动退出并释放端口；活着时连接不断就不会退出。要长期用就由调用方负责重启。

## MCP：接客户端

```bash
claude mcp add photocraft -- photocraft-cli mcp \
  --automation-read-root /work/project --automation-write-root /work/project

photocraft-cli mcp --bridge 127.0.0.1:7878 --control-token-file .private/control.token
```

客户端配置里用**绝对**根路径（相对路径按客户端启动目录解析）。工具（主要）：`command_list`、`command_run`、`command_batch`、`doc_inspect`、`doc_new`、`doc_open`、`doc_save`、`render_preview`，bridge 下另有 `ui_inspect`、`ui_screenshot`、`ui_pointer`、`ui_menu_invoke`、`ui_set`、`control_call`。资源 `photocraft://document`、`photocraft://commands`。ui_* 在 headless 模式也注册但调用被拒（提示改用 bridge），不是不存在。

客户端报 `ENOENT` / 找不到可执行文件：先在**该客户端的环境**里跑 `command -v photocraft-cli`，改完环境要重启客户端。用绝对路径，不要写 `~` 或 `$HOME` 表达式。

凭据来源：`PHOTOCRAFT_CONTROL_TOKEN` / `PHOTOCRAFT_CONTROL_TOKEN_FILE` 与 `PHOTOCRAFT_CONTROL_PORT`（后者把 `serve` 切到 TCP、把 `mcp` 切到 bridge，并在 stderr 说明）。旗标优先于变量，空变量按未设置；显式 token 旗标只在真的会读 token 的模式下才校验冲突。

## 实验前先复制文档

要试一组不确定效果的编辑，先 `image.duplicate`（`{}` 参数）或 `history.newDocument`，在副本上改。两者都会新建活动文档并保留原件。
