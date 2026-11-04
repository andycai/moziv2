# 客户端网络：Fantasy.Unity 与 Handler

**读它的时机**：客户端连不上、登录被拒、收不到推送、要加推送 Handler、`FTask` 与 `NextTask` 混用。
**不要读它**：协议怎么加归 [`protocol.md`](protocol.md)；服务端那一侧归 [`server-fantasy.md`](server-fantasy.md)。

## 唯一入口

客户端的网络栈是 Fantasy.Unity（`com.fantasy.unity`，`file:` 引入兄弟仓库），`Game.HotUpdate` 不引用 `Next.Network`。全部收口在 `Game.HotUpdate/Network/`：

| 文件 | 职责 |
| --- | --- |
| `FantasyClient.cs` | 初始化框架 → 建 Scene → 连接 Gate → 登录；对外暴露 `IsLoggedIn`/`PlayerId`/`Token`/`LastError`/`LoggedIn` 事件 |
| `<消息名>Handler.cs` | 服务器主动推送的处理器（`Message<T>`） |

Gate 端点常量写在 `FantasyClient` 里（`Host`/`Port`），必须与 `Server/App/Entity/Fantasy.config` 的 Gate `outerPort` 和 `skynet/config/config` 的 `gate_port` 一致（当前 `127.0.0.1:20000`）。

## 三段职责的边界

- **初始化**：`Fantasy.Platform.Unity.Entry.Initialize()` 建日志、序列化与逐帧驱动宿主；`Fantasy.Scene.Create(SceneRuntimeMode.MainThread)` 建客户端 Scene。心跳与重连由 Fantasy 自己的逐帧驱动维护，不经 `NetworkGateway.Tick`。
- **连接**：`Scene.Connect` 是回调式的，`FantasyClient` 把它包成可 `await` 的 `FTask<bool>`；超时 5 秒。**失败只记录不抛**：服务器没起是开发期常态，启动链不该因此失败。
- **登录**：发生成的扩展方法 `Session.C2G_LoginRequest(account, password)`；`ErrorCode != 0` 视为业务失败。

## 加一个推送 Handler

```csharp
using Fantasy;
using Fantasy.Async;
using Fantasy.Network;
using Fantasy.Network.Interface;

namespace Game.HotUpdate.Network
{
    public sealed class G2C_WelcomeHandler : Message<G2C_Welcome>
    {
        protected override async FTask Run(Session session, G2C_Welcome message)
        {
            UnityEngine.Debug.Log("[FantasyClient] 收到推送 G2C_Welcome：" + message.Content);
            await FTask.CompletedTask;
        }
    }
}
```

- 客户端 Handler 由 SourceGenerator 按泛型参数注册，**类名不参与寻址**（服务端才按「消息名 + Handler」）。
- 程序集必须定义 `FANTASY_UNITY`（`Assets/Game.HotUpdate/csc.rsp`），否则生成代码不生成、Handler 永不触发，且不报编译错。
- 播放器里热更程序集是运行时加载的，Fantasy 的 `RuntimeInitializeOnLoadMethod` 不会自动执行；`GameApp` 已手动补一次 `typeof(GameApp).Assembly.EnsureLoaded()`。新建热更程序集时同样要补。

## 发一个请求

- 用生成的扩展方法（`Session.C2G_X(...)`），不手写协议号，不手工拼 protobuf。
- 响应对象来自框架对象池：**用完必须 `Dispose()`**，否则每次请求漏一个实例；现网代码用 `try/finally` 归还。
- 错误统一走 `response.ErrorCode`，不要靠抛异常表达业务失败。

## `FTask` 与 `NextTask` 的桥

项目异步门面是 `NextTask`，Fantasy 是 `FTask`；两边没有官方适配器，现网在 `FantasyClient` 里用一个私有桥：

```csharp
await NextTask.WaitUntil(() => task.IsCompleted);   // 逐帧等
task.GetResult();                                    // 原异常原样重抛
```

规则：

- 桥只放在网络边界（`FantasyClient`），业务代码只见 `NextTask`。
- 不要在 `FTask` 上 `fire-and-forget`：异常会落到框架的异步路由里，调用方看不到。
- 不要写 `task.ToTask()`（不存在）；也不要 `async void`。

## 连接生命周期

- `StartAsync` 只发一次：重复调用直接返回，避免建出第二个 Scene。
- `Stop()` 释放 `Session` 与 `Scene`，清空登录状态；退出播放模式或重登时调用。
- 会话空闲超时由服务端 `Fantasy.config` 的 `session idleTimeout` 决定（当前 30s），客户端心跳间隔要与它成比例；改端口/超时两端一起看。

## 判据

```bash
# 1) 先起一套服务端（两套同端口，不能同时起）
Server/Tests/smoke.sh        # 或 skynet/Tests/smoke.sh（自起自停）

# 2) 再跑启动链（PlayMode），日志里必须依次出现：
#    [FantasyClient] 已连接 127.0.0.1:20000
#    [FantasyClient] 登录成功 PlayerId=<非 0>
#    [FantasyClient] 收到推送 G2C_Welcome：...
```

- 用例本身不依赖服务端：没有服务端时只记录 `连接失败`，不断言。所以「用例绿」不等于「网络通」，三次日志才是。
- 只改客户端代码时，先保证「服务端未起」路径也正常（不抛、不阻塞启动链）。
