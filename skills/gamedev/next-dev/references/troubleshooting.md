# 排错：按症状查

**读它的时机**：有报错、没反应、编译绿但跑不起来。
**不要读它**：正在设计新功能 → [`feature-end-to-end.md`](feature-end-to-end.md)。

顺序：先查这张表定位主题页，再进去看那一页的规则。不要一次读五个主题页。

## 客户端

| 症状 | 先查 | 主题页 |
| --- | --- | --- |
| 编译报 `CS2001`/`CS2007` 指向一个奇怪路径 | `csc.rsp` 里写了 `#` 注释（csc 当源文件路径） | [`client-boot.md`](client-boot.md) |
| 编译绿，但 Handler 从不执行 | 程序集是否定义 `FANTASY_UNITY`（`Assets/Game.HotUpdate/csc.rsp`） | [`client-boot.md`](client-boot.md)、[`client-network.md`](client-network.md) |
| 启动抛「未注册 IAppProfile」/ 启动链停在「加载程序集」 | `GameAppProfile.Install` 的 `[RuntimeInitializeOnLoadMethod]`、`GameEditorLayout` | [`client-boot.md`](client-boot.md) |
| `[EnterLogin]` 到不了（PlayMode 用例 60 秒超时） | 先看用例 dump 的日志；再查入口全名与无参构造 | [`client-boot.md`](client-boot.md) |
| `连接失败：127.0.0.1:20000` | 服务端没起、端口被另一套占着、`FantasyClient.Port` 与配置不一致 | [`client-network.md`](client-network.md) |
| 登录 `ErrorCode != 0` | 服务端 Handler 的校验分支；请求参数（账号为空会被拒） | [`server-fantasy.md`](server-fantasy.md) |
| 登录成功但收不到推送 | 推送 Handler 的宏、消息名、注册；服务端 `session.Send` 是否执行 | [`client-network.md`](client-network.md) |
| 包内文件报 `CS0103`（`DownloadHandlerTexture` 等） | `UnityProject/Packages/manifest.json` 缺 `unitywebrequesttexture`/`unitywebrequestaudio` | `docs/mozi/local/MEMORY.md` |
| `file:` 包路径解析失败（工作树里） | 相对路径按目录深度算；本机用同级符号链接拉平 | [`placement.md`](placement.md) |
| 运行时取不到资源（构建却成功） | 收集器/目录放错；地址 = 文件名，重名即冲突 | `docs/CodeAndAssetLayout.md` 6–7 节 |
| 解析某张表就崩 | Luban CLI 与 `com.code-philosophy.luban` 版本不匹配 | [`config-table.md`](config-table.md) |
| 启动报「缺少配置表：<表名>」 | 桶声明缺表名、产物名与 `loader()` 名不一致 | [`config-table.md`](config-table.md) |
| 生成代码报 `CS0234` 找不到 `System.*` | 生成命名空间落在 `Game.HotUpdate.*`（被 `Game.HotUpdate.System` 遮蔽） | [`config-table.md`](config-table.md) |
| 热更层里 `Debug` 找不到 `Log` | `Game.HotUpdate.Debug` 遮蔽了 `UnityEngine.Debug`，写全名 | [`placement.md`](placement.md) |

## 服务端（Fantasy.Net）

| 症状 | 先查 | 主题页 |
| --- | --- | --- |
| 启动立刻退出 | 没给 `--RuntimeMode`（必填） | [`server-fantasy.md`](server-fantasy.md) |
| 报端口占用 | 另一套服务端还活着（两套同为 20000） | [`server-skynet.md`](server-skynet.md) |
| 起来了但任何消息都没处理器 | `AssemblyHelper.Initialize()` 是否调用；`Entity` 是否引用了 `Hotfix`（反向依赖破坏加载） | [`server-fantasy.md`](server-fantasy.md) |
| 消息发出去对端按未知协议号丢弃 | `Fantasy-Net` 包版本 ≠ `tools/fantasy-exporter/`；或 `OpCode.Cache` 被删/分了新号 | [`protocol.md`](protocol.md) |
| 大消息被静默丢弃 | `Fantasy.config` 的 `maxMessageSize` 与客户端不一致 | [`server-fantasy.md`](server-fantasy.md) |
| Session 一会儿就掉 | `session idleTimeout` 与客户端心跳间隔不匹配 | [`client-network.md`](client-network.md) |
| Handler 改了不生效（热重载） | Hotfix 在可卸载 ALC 里加载；确认重新加载路径被调用 | [`server-fantasy.md`](server-fantasy.md) |

## skynet

| 症状 | 先查 | 主题页 |
| --- | --- | --- |
| `引擎未构建` / 缺 `luaclib/pb.so` | 跑 `skynet/build.sh` | [`server-skynet.md`](server-skynet.md) |
| 构建能过但运行崩（ABI 错） | 手工 `make` 时没清 `CPPFLAGS`/`LDFLAGS`（指向系统 lua） | [`server-skynet.md`](server-skynet.md) |
| bootstrap 失败 | `cpath` 未指向 `engine/cservice/`；或工作目录不是 `skynet/` | `skynet/config/config.path` |
| 打不开协议描述符 | `tools/proto/gen.sh` 没跑 / `protoc` 不在 PATH | [`protocol.md`](protocol.md) |
| `pb.decode` 失败 | 描述符陈旧（协议改了没重生成）→ `tools/proto/gen.sh --check` | [`protocol.md`](protocol.md) |
| `lobby 不认识的命令` | `dispatch.lua` 的调用名与 `lobby.lua` 的 `command` 分支不一致 | [`server-skynet.md`](server-skynet.md) |
| 日志读不到（冒烟读到空） | `logger` 换成了 logger 服务，多一层缓冲 | `skynet/config/config` |

## 生成物

| 症状 | 先查 |
| --- | --- |
| `gen.sh --check` 红 | 有源改了没重新生成；或生成物被手改 |
| 生成代码与 `OpCode.Cache` 不同步 | 协议改动没走 `tools/proto/gen.sh`，或只提交了一部分 |
| `.meta` 冲突 / GUID 复用 | 用了文件工具移动/复制 `Assets/` 下的资产；改走 `unity-pipeline` |
| diff 里全是无关改动 | 整目录重建丢了 GUID；生成脚本应只替换 `*.cs`/`*.bytes` 并保留 `.meta` |

## 通例

1. 报错先读**完整**首条错误：C# 的多条错误经常只有第一条是真的。
2. 日志按时间与本轮标记过滤，不要把历史日志当归因。
3. 复现不了就回报「复现不了」，附已尝试命令；不盲修。
4. 结论标 `实测` / `推断` / `猜测`；运行类结论没有日志就是 `推断`。
