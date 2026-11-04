# 服务端（Fantasy.Net）：分层、Handler、配置

**读它的时机**：`Server/` 加 Handler/Entity、改 `Fantasy.config`、消息收不到处理器、热重载、启动失败。
**不要读它**：Entity/事件/协议/Address 这些框架语义归 [`../../fantasy-net/SKILL.md`](../../fantasy-net/SKILL.md)；两套服务端的契约关系归 [`protocol.md`](protocol.md)。

## 三个程序集与依赖方向

```text
Server/
├── App/Entity/    数据层：Entity/Component、Fantasy.config、Generate/NetworkProtocol/、AssemblyHelper
├── App/Hotfix/    逻辑层：Handler、System（AssemblyName 固定 Hotfix，可从独立 ALC 整体卸载重载）
├── App/Main/      入口层：Program.cs 只做初始化
├── protocol/      协议源（唯一来源，见 protocol.md）
└── Tests/         SmokeClient + smoke.sh
```

依赖方向 `Main → Hotfix → Entity → Fantasy-Net`，单向。

- **`Entity` 不得引用 `Hotfix`**：Hotfix 由 `Entity/AssemblyHelper.cs` 按程序集名从输出目录加载，这是热重载的前提。
- **`Main` 不写业务**：`Program.cs` 只做 `AssemblyHelper.Initialize()` + `Entry.Start()`。
- **`AssemblyHelper` 必须留在 `Entity`**：它靠 `typeof(AssemblyHelper).Assembly` 拿到 Entity 程序集。
- .NET 是延迟加载的：未加载的程序集不会执行 `ModuleInitializer`，而实体系统、Handler、SceneType 的注册全在里面。漏掉这一步的表象是「服务器起来了，但任何消息都收不到处理器」。

## 加一个消息 Handler

文件位置 `Server/App/Hotfix/<Scene>/Handler/<消息名>Handler.cs`；现网唯一范式是 `Gate/Handler/C2G_LoginRequestHandler.cs`。

```csharp
public sealed class C2G_LoginRequestHandler : MessageRPC<C2G_LoginRequest, G2C_LoginResponse>
{
    protected override async FTask Run(Session session, C2G_LoginRequest request,
                                       G2C_LoginResponse response, Action reply)
    {
        // 业务错误一律走 response.ErrorCode；0 表示成功
        response.PlayerId = 10000;
        response.Token = "…";
        await FTask.CompletedTask;
    }
}
```

- **类名必须是「消息名 + Handler」**：SourceGenerator 按这个约定把处理器注册到协议号上。
- 业务失败走 `response.ErrorCode`，不要抛异常：抛异常会让客户端拿到框架级错误，而不是可判定的业务错误码。
- 服务器主动推送：`session.Send(G2C_Welcome.Create())`；消息体字段直接赋值，`Create()` 来自生成代码。
- 生成代码在 `App/Entity/Generate/NetworkProtocol/`，入库且禁止手改。

## 加一个 Entity / Component

- 放 `Hotfix/<Scene>/<用途>/`（现网 `Gate/Player/PlayerRegistryComponent.cs`），继承 `Entity`。
- 场景级状态用 `session.Scene.GetOrAddComponent<T>()` 挂到 Scene 上（现网理由：断线重连要能拿回同一个 PlayerId，而 Session 有生死）。
- 只写内存时在注释里说清「重启即丢」；接存档时换成数据库实体或独立存档服务，不要就地加持久化代码。

## `Fantasy.config` 是运维契约

`Server/App/Entity/Fantasy.config` 描述进程/World/Scene 拓扑、端口与超时：

| 项 | 现值 | 改动后果 |
| --- | --- | --- |
| Gate `outerPort` / `innerPort` | `20000` / `11001` | 客户端 `FantasyClient.Port` 与 `skynet/config/config` 的 `gate_port` 要同步 |
| `network maxMessageSize` | `1048560` | 必须与客户端一致，否则大消息被静默丢弃 |
| `session idleTimeout` | `30000` | 与客户端心跳间隔成比例 |
| `world/database dbConnection` | 空 | 空 = 不连 MongoDB；填了才建连接 |

- 改完必须重新编译：`SceneType` 由 SourceGenerator 从该文件生成。
- `--RuntimeMode` 是必填参数：`Develop` 启动配置里的全部 Process，`Release` 要配 `--pid`；不带参数启动直接报错退出。
- 同一端口不能同时起两套服务端（`Server/` 与 `skynet/`）。

## 版本成对

`App/Entity/Entity.csproj` 的 `Fantasy-Net` 包版本必须等于 `tools/fantasy-exporter/` 的来源版本（当前 `2026.1.2003`，目标框架 `net8.0`）。不一致的表象不是编译失败，而是「消息发出去对端按未知协议号丢弃」。

## 判据

```bash
dotnet build Server/Server.sln                                   # 0
Server/Tests/smoke.sh                                            # 0；日志 tools/_out/smoke-server.log
SMOKE_PORT=20001 Server/Tests/smoke.sh                           # 改过端口时
dotnet run --project Server/App/Main -- --RuntimeMode Develop    # 手工观察用
```

`Server/Tests/smoke.sh` 起真实进程 → 冒烟客户端按线格式登录 → 断言 `ErrorCode=0`、`PlayerId>0`、`Token` 非空、收到 `G2C_Welcome` → 关进程。它不是单元测试：验的是「编译出来的进程能不能按线格式说话」。

## 反例

- 在 `Main` 里写业务，或在 `Entity` 里引用 `Hotfix`。
- 用异常代替 `ErrorCode`；用日志代替响应。
- 手改 `Generate/NetworkProtocol/` 或 `OpCode.Cache`。
- 只改 `Entity.csproj` 的 `Fantasy-Net` 版本而不换 `tools/fantasy-exporter/`。
- 不给 `--RuntimeMode` 就启动，然后把「进程立刻退出」当成框架问题。
