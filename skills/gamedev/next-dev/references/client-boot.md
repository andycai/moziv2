# 客户端启动链与应用事实

**读它的时机**：`Boot` 跑不到 `[EnterLogin]`、启动抛「未注册 IAppProfile」、改热更入口名、给启动期加一步职责。
**不要读它**：连接/登录/推送的细节归 [`client-network.md`](client-network.md)。

## 链条

```text
Boot 场景 (Assets/Game.Res/Scene/Boot.unity)
  → AOT 侧框架启动（Next.Core 的流程）
  → [RuntimeInitializeOnLoadMethod(BeforeSceneLoad)] GameAppProfile.Install()
        AppProfileRegistry.Register(new GameAppProfile())
  → 「加载程序集」阶段读应用事实：热更程序集名 / 入口全名 / 预载全名
  → 加载热更程序集（编辑器里按 GameAppProfile 的清单，播放器里来自 Code 包）
  → 反射创建 Game.HotUpdate.Base.GameApp（IGameApp，需要无参构造）
  → GameApp.InitializeAsync()
        配置预载（IConfigPrelude）
        资源预载
        FantasyClient.StartAsync(account)     # 发起，不等待结果
  → 流程推进到登录阶段，日志出现 [EnterLogin]
```

## 应用事实（唯一声明处）

`UnityProject/Assets/Game.AOT/Runtime/GameAppProfile.cs`：

| 事实 | 当前值 | 谁读 |
| --- | --- | --- |
| `HotUpdateEntryTypeName` | `Game.HotUpdate.Base.GameApp` | 框架反射创建入口 |
| `ConfigPreludeTypeName` | `Game.HotUpdate.Config.ConfigPrelude` | 启动期配置预载 |
| `HotUpdateAssemblyNames` | `Game.HotUpdate` | 编辑器里按清单登记热更程序集 |

- 这些是**字符串**：写错一个字母不报编译错，只在启动时静止或抛错。
- 框架只读，不猜；业务事实不许下沉到 `com.andycai.next`。
- 拆热更程序集时三处同改：`HotUpdateAssemblyNames`、该程序集的 `csc.rsp`、`GameEditorLayout` 的路径约定。

## 加一步启动期职责

- 放 `GameApp.InitializeAsync()` 里，按依赖顺序 `await`，返回 `NextTask`。
- 用 `NextTask`（项目门面），不用 `async void`、不 `fire-and-forget`；异常要能看到（`Logger` 或 `UnityEngine.Debug`），不要静默吞。
- 需要配置表时可读 `IConfigPrelude` 已加载的桶，不要在 `GameApp` 里再解析 bytes。
- 网络是「发起」：`FantasyClient.StartAsync` 不阻塞启动链，失败只记录（服务器没起是开发期常态）。

## 编译宏：`FANTASY_UNITY`

`UnityProject/Assets/Game.HotUpdate/csc.rsp` 里只有一行 `-define:FANTASY_UNITY`。

- 它决定 Fantasy 的 SourceGenerator 是否为该程序集生成注册代码；**缺了不报编译错**，表象是 Handler 写了但从不被调用。
- rsp 只对所在程序集生效：以后新建的、要用 Fantasy 生成代码的程序集都要自带一份。
- rsp 里不能写 `#` 注释（csc 会当源文件路径，报 CS2001/CS2007）；理由写在文档与提交说明里。
- 验收方式是 `grep` 生成的类型名在产物 DLL 里存在，而不是看编译有没有报错。

## 判据

```bash
# 编译（无 error CS 才算过）
"$UNITY" -batchmode -quit -nographics -projectPath UnityProject -logFile /tmp/compile.log

# 端到端启动：Boot → [EnterLogin]（60 秒内）
"$UNITY" -batchmode -nographics -projectPath UnityProject -runTests \
  -testPlatform PlayMode -testResults /tmp/play.xml -logFile /tmp/play.log
grep -o 'failed="[0-9]*"' /tmp/play.xml | head -1     # failed="0"

# 应用事实三件套（编辑模式）
#   热更入口类型可解析、实现 IGameApp、有无参构造
#   预载类型可解析、实现 IConfigPrelude
#   注册钩子存在（[RuntimeInitializeOnLoadMethod]）
```

- `BootSceneSmokeTests` 断言日志出现 `[EnterLogin]`：它是唯一覆盖「框架启动链 + 本工程应用事实」的端到端用例。
- `AppProfileTests` 用 `new GameAppProfile()`，不依赖注册表：`[RuntimeInitializeOnLoadMethod]` 不进播放模式就不执行，编辑模式里注册表通常是空的（实测）。注册这条路径由 PlayMode 的 `StartupRegistrationTests` 守。
- 只编辑纯文本时，Unity 未刷新不算验证；序列化资产（场景/Prefab）必须走 `unity-pipeline`，不得用文件工具改。
