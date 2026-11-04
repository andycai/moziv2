---
name: next-dev
description: nextmvp 全栈开发入口：Unity 客户端（Game.AOT/Game.HotUpdate、HybridCLR、YooAsset、FairyGUI、Next）、Fantasy.Net 服务端、skynet 服务端、Luban 配置表与协议双端生成。加功能/协议/Handler、判断代码放哪个程序集与目录、改配置表、查登录与推送不通、跑 EditMode/PlayMode、出三包时使用。
---

# next-dev

本技能是 nextmvp 的**操作顺序与边界索引**：改哪里、按什么顺序改、改完跑什么判据。

领域原语不在这里：框架语义走 [`../fantasy-net/SKILL.md`](../fantasy-net/SKILL.md)，skynet 机制走 [`../skynet-dev/SKILL.md`](../skynet-dev/SKILL.md)，编辑器操作走 `unity-pipeline` / `unity-mode`，流程、复审与提交走 `mozi-mode`。

## 权威分工

冲突时按这个顺序取：

| 想知道的 | 权威 |
| --- | --- |
| 目录、收集器、命名、文件卫生 | `docs/CodeAndAssetLayout.md`（改目录必须同一次变更更新它） |
| 稳定事实与验证入口 | `docs/mozi/local/ARCHITECTURE.md` |
| 环境事实、版本号、工具怪癖 | `docs/mozi/local/MEMORY.md` |
| 这个项目真实踩过的错 | `docs/mozi/local/LESSONS.md`（开工前先读） |
| 骨架代码 | 本技能 `templates/` |

## 开工顺序

1. **先定位**：这次改动落在哪个程序集、哪个目录、哪个包。用 [`references/placement.md`](references/placement.md) 判一次，不靠猜。
2. **改唯一源**：涉及协议或配置表时，先改 `Server/protocol/` 或 `Configs/`，跑生成脚本，再改业务代码。
3. **小步验证**：每一片结束跑一条「验证判据」里的命令，命令与输出留在回复里。
4. **生成物同提交**：协议生成代码、`OpCode.Cache`、`opcode.lua`、`outer.pb`、表类型与表字节，与源在同一提交里。

## 七条不可让步的规则

1. **协议只有一个来源：`Server/protocol/`。** 改 `.proto` → `tools/proto/gen.sh` → 双端与 skynet 生成物一起更新。手写协议号、单侧加协议、删 `OpCode.Cache` 都是改双端契约。
2. **两套服务端同一份外网契约。** `Server/`（C#）与 `skynet/`（Lua）实现同一份协议与逐字节相同的 20 字节包头，端口同为 `20000`，不能同时起。客户端只认线格式，不认实现。
3. **应用事实只在 `GameAppProfile`。** 热更入口全名、配置预载全名、热更程序集名是字符串：写错不报编译错，只在启动时静止或抛错。框架只读这份清单。
4. **分层与目录是约定，不是现状。** `Assets/` 只放 Unity 必须导入的文件；代码按程序集分层（AOT 不引用热更）；资源按收集器落 `Game.Res`；资源地址 = 文件名，全包唯一，改名即改协议。
5. **生成物只读。** 协议类、表类型与字节、`opcode.lua`、`outer.pb`、`.meta`、收集器配置都入库且禁止手改；改源再生成。
6. **判据必须跑出来。** 服务端至少 `dotnet build` + `Server/Tests/smoke.sh`；客户端至少编译 + PlayMode 用例或日志标记。没跑就标 `推断`，不写「应该没问题」。
7. **版本成对升级。** `Entity.csproj` 的 `Fantasy-Net` ↔ `tools/fantasy-exporter/`；Luban CLI（`tools/luban/`）↔ `com.code-philosophy.luban`。错配不报编译错，表象是「消息被对端按未知协议号丢弃」或「解析某张表就崩」。

## 参考文件导航

按问题类型取一份，不要整包读。

| 文件 | 读它的时机（触发词） |
| --- | --- |
| `references/placement.md` | 这段代码/这个资源该放哪、要不要新建目录、AOT 还是热更、进哪个包、要不要登记 |
| `references/feature-end-to-end.md` | 加一条完整功能：协议 → 服务端 Handler → 客户端 Handler/界面 → 判据；不确定顺序时先读这份 |
| `references/protocol.md` | 改 `.proto`、加请求/推送、协议号、线格式、双端生成物、兼容与版本错配 |
| `references/config-table.md` | 加表/改表/分桶、`config_tbitem` 名字对不上、`ConfigPrelude`、表加载失败、命名空间遮蔽 |
| `references/client-boot.md` | 启动链、`Boot` 场景、`IGameApp`、`IConfigPrelude`、`[EnterLogin]` 到不了、应用事实未注册 |
| `references/client-network.md` | 客户端连不上、登录失败、收不到推送、加推送 Handler、`FTask`↔`NextTask`、对象池 `Dispose` |
| `references/client-ui.md` | 加界面/面板、`UIManager`、FGUI 工程与 `Game.Res/UIPanel`、界面配置与桥接注册 |
| `references/server-fantasy.md` | `Server/` 加 Handler/Entity、`Fantasy.config`、热重载、`AssemblyHelper`、错误码与推送 |
| `references/server-skynet.md` | `skynet/` 侧实现同一条协议、`dispatch.lua`、引擎构建与启动、端口冲突 |
| `references/build-and-verify.md` | 交付前：编译、冒烟、EditMode/PlayMode、`--check`、三包出包的判据与顺序 |
| `references/troubleshooting.md` | 有报错/没反应/编译绿但跑不起来：先按症状查这张表，再进对应主题 |
| `references/review-check.md` | 复审前按改动类型过一遍清单（协议/表/客户端/服务端/构建/登记） |
| `templates/proto-messages.proto` | 真要写 `.proto` 时：三种消息声明的注释约定 |
| `templates/ClientHandler.cs` | 真要写客户端推送处理器时 |
| `templates/ServerHandler.cs` | 真要写服务端请求处理器时 |
| `templates/skynet-dispatch.lua` | 真要给 skynet 加一条协议实现时 |

## 验证判据

```bash
# 服务端：编译 + 端到端（起进程 → 登录往返 → 收推送 → 关进程）
dotnet build Server/Server.sln                     # 退出码 0
Server/Tests/smoke.sh                              # 退出码 0；日志 tools/_out/smoke-server.log
SMOKE_PORT=20001 Server/Tests/smoke.sh             # 改过端口时跟上

# skynet 侧端到端（引擎缺失先跑 skynet/build.sh）
skynet/Tests/smoke.sh                              # 退出码 0；日志 tools/_out/skynet-server.log

# 生成物是否陈旧
tools/proto/gen.sh --check                         # 只验证不写产物
tools/config/gen.sh --check

# 客户端编译 / 测试（先删旧结果，否则会读到上一次的绿）
UNITY=/Applications/Unity/Unity.app/Contents/MacOS/Unity
for PLATFORM in EditMode PlayMode; do
  rm -f "/tmp/nextmvp-$PLATFORM.xml"
  "$UNITY" -batchmode -nographics -projectPath UnityProject -runTests \
    -testPlatform "$PLATFORM" -testResults "/tmp/nextmvp-$PLATFORM.xml" \
    -logFile "/tmp/nextmvp-$PLATFORM.log"
  grep -o 'failed="[0-9]*"' "/tmp/nextmvp-$PLATFORM.xml" | head -1    # 必须 failed="0"
done

# 三包出包（--skip-art 只出 Code + Config）
tools/build/build.sh --version <x.y.z> [--skip-art] [--deploy-code]
```

- `-runTests` 不得与 `-quit` 同用：会退出码 0、测试不执行、结果不写。
- PlayMode 用例 `BootSceneSmokeTests` 断言 60 秒内出现 `[EnterLogin]`；客户端接入验收还要看到 `[FantasyClient] 已连接`、`[FantasyClient] 登录成功 PlayerId=`、`[FantasyClient] 收到推送 G2C_Welcome`。
- 两套服务端同端口，验收时只起一套。

## 边界

- `fantasy-net`：Entity/Component、事件、协议、Roaming/Address 等框架语义。本技能只说本工程把这些放在哪。
- `skynet-dev`：服务生命周期、`call`/`send`、cluster、socket、sharedata。本技能只说 `skynet/` 这一套的布局与契约。
- `unity-pipeline` / `unity-mode` / `unity-cli`：场景、Prefab、材质、导入设置与 Unity 命令。序列化资产不得用文件工具改。
- `ui-ugui`：uGUI。本工程界面走 FairyGUI，不适用。
- `mozi-mode` / `mozi-overhaul` / `mozi-prd`：流程路由、全仓改造、需求成文。

## 红线

- 不手写协议号，不单侧加协议，不删 `OpCode.Cache`。
- 不手改生成代码、`.meta`、`opcode.lua`、`outer.pb`、表字节。
- 不在 `Assets/` 里放 Excel、FGUI 工程或服务端代码；不在 `Art` 包里找 `Config`/`Code` 的资源。
- 不把「编译通过」当客户端验收：启动链的失败方式大多是绿编译 + 运行期静止。
