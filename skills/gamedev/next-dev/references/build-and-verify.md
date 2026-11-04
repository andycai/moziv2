# 构建与验证：本仓库的可复跑命令

**读它的时机**：交付前、准备说「完成」、要出三包、怀疑生成物陈旧。
**不要读它**：正在排查具体症状 → [`troubleshooting.md`](troubleshooting.md)。

本仓库没有统一的 `make test`：判据是下面这些脚本与命令的组合。每条都给判定标准。

## 按改动类型选判据

| 改了什么 | 必跑 | 判定 |
| --- | --- | --- |
| `Server/protocol/**` | `tools/proto/gen.sh` | 四处生成物更新；`git status` 里能看到 |
| 服务端代码 | `dotnet build Server/Server.sln` + `Server/Tests/smoke.sh` | 0；0；日志 `tools/_out/smoke-server.log` |
| `skynet/app/**` | `skynet/Tests/smoke.sh` | 0；日志 `tools/_out/skynet-server.log` |
| `Configs/**` | `tools/config/gen.sh` | 字节与 `Config/Generated/` 更新；`--check` 通过 |
| 客户端代码 | Unity 编译 + EditMode | `failed="0"`，日志无 `error CS` |
| 启动链 / 应用事实 | PlayMode | `failed="0"`；日志出现 `[EnterLogin]` |
| 客户端网络 | 先起一套服务端 → PlayMode | 三条日志：`已连接` / `登录成功 PlayerId=` / `收到推送 G2C_Welcome` |
| 收集器/资源目录 | 三包出包（`--skip-art` 先跑） | 退出码 0；产物落在 `Build/<版本>/` |
| 纯文档 | 无 | 说明「只改文档」即可，不假装跑过 |

## 命令

```bash
# --- 协议 / 配置表 ---
tools/proto/gen.sh                 # 生成（会调 dotnet + protoc）
tools/proto/gen.sh --check         # 只验证能生成，不写产物
tools/config/gen.sh
tools/config/gen.sh --check

# --- 服务端 ---
dotnet build Server/Server.sln
Server/Tests/smoke.sh
SMOKE_PORT=20001 Server/Tests/smoke.sh

# --- skynet ---
skynet/build.sh                    # 引擎/模块缺失时先跑；耗时较长
SMOKE_PORT=20001 skynet/Tests/smoke.sh

# --- 客户端 ---
UNITY=/Applications/Unity/Unity.app/Contents/MacOS/Unity

# 只求编译
rm -f /tmp/nextmvp-compile.log
"$UNITY" -batchmode -quit -nographics -projectPath UnityProject -logFile /tmp/nextmvp-compile.log
grep -c 'error CS' /tmp/nextmvp-compile.log      # 必须是 0

# EditMode（先删旧结果）
rm -f /tmp/nextmvp-editmode.xml
"$UNITY" -batchmode -nographics -projectPath UnityProject -runTests \
  -testPlatform EditMode -testResults /tmp/nextmvp-editmode.xml -logFile /tmp/nextmvp-editmode.log
grep -o 'failed="[0-9]*"' /tmp/nextmvp-editmode.xml | head -1

# PlayMode（同上，换 -testPlatform 与结果路径）
rm -f /tmp/nextmvp-playmode.xml
"$UNITY" -batchmode -nographics -projectPath UnityProject -runTests \
  -testPlatform PlayMode -testResults /tmp/nextmvp-playmode.xml -logFile /tmp/nextmvp-playmode.log
grep -o 'failed="[0-9]*"' /tmp/nextmvp-playmode.xml | head -1

# --- 三包 ---
tools/build/build.sh --version <x.y.z> --skip-art      # Code + Config（热更验证，最快）
tools/build/build.sh --version <x.y.z> --deploy-code   # 先编译部署热更 DLL 再出包
tools/build/build.sh --version <x.y.z>                 # 完整三包（Art 最慢）
```

## 陷阱

- `-runTests` 不得与 `-quit` 同用：退出码 0、测试不执行、结果文件不写 = 假绿。
- `-logFile` 必须是真实文件路径；不删旧结果文件会把上一次的绿读成本次。
- 两套服务端同为 `20000`，冒烟与客户端验收时只起一套；换端口要三处同步（服务端配置、冒烟脚本的 `SMOKE_PORT`、客户端 `FantasyClient.Port`）。
- `tools/build/build.sh` 的前置：`Game.Res/Config` 已导表；Code 包需要热更 DLL（`--deploy-code` 或编辑器菜单 `Game/Build/刷新热更 DLL`）；AOT 元数据必须来自同一份 IL2CPP 构建。
- `Unity` 装在 `/Applications/Unity/Unity.app/Contents/MacOS/Unity`（不在 Hub 子目录）；`build.sh` 可用 `UNITY_BIN` 指定。
- 构建/测试产物落 `tools/_out/`（已忽略），不要放进仓库其他位置。

## 报告里的写法

跑过的写 `实测` + 命令 + 关键输出行；没跑的写 `推断` 并说缺哪一步（无 Unity、无 protoc、端口占用）。结论不能靠「代码看起来对」。
