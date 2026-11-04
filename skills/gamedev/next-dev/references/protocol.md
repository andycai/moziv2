# 协议：唯一源、双端生成、线格式

**读它的时机**：加/改协议、协议号对不上、消息发出去没反应、要改线格式、版本错配。
**不要读它**：只想写一条 Handler —— 消息体形状与 Handler 约定归 [`../../fantasy-net/SKILL.md`](../../fantasy-net/SKILL.md)。

## 唯一源与产物

```text
Server/protocol/
├── Outer/*.proto                 # 外网：客户端 ↔ Gate（含服务器主动推送）
├── Inner/                        # 内网：Gate ↔ Map（尚未建立）
├── ExporterSettings.json         # 导出目录与 ExportType
└── OpCode.Cache                  # 协议号缓存（入库；协议号由它分配）
        │ tools/proto/gen.sh
        ├──> Server/App/Entity/Generate/NetworkProtocol/                        (服务端 C#)
        ├──> UnityProject/Assets/Game.HotUpdate/Proto/Generated/NetworkProtocol/ (客户端 C#，随热更包)
        ├──> skynet/app/generated/opcode.lua                                    (skynet 协议号表)
        └──> skynet/app/proto/outer.pb                                          (protoc 描述符)

UnityProject/Assets/Game.HotUpdate/Proto/Generated/NetworkProtocol/NetworkProtocolHelper.cs  (仅客户端)
```

- 四个产物全部入库，与 `.proto` 同一个提交。`--check` 只验证能生成、不写产物。
- 协议号由 `OpCode.Cache` 分配并入库：**删掉它等于重新分配所有协议号**，也就是单方面改双端契约。
- 业务代码不手写协议号数字：C# 用生成的 `OuterOpcode` 常量 / 生成的扩展方法；Lua 用 `generated/opcode.lua`。
- `skynet/app/proto/outer.pb` 需要 `protoc` 在 PATH 上（生成期；运行期不需要）。
- 客户端生成代码只对定义了 `FANTASY_UNITY` 的程序集生效 —— 本工程那份定义在 `Assets/Game.HotUpdate/csc.rsp`。

## 线格式（两套服务端逐字节相同）

20 字节包头，小端，随后是 protobuf 消息体：

| 偏移 | 类型 | 含义 |
| --- | --- | --- |
| 0 | `int32` | 体长；`-1` 表示空体（protobuf 对全默认值对象什么都不写） |
| 4 | `uint32` | 协议号 |
| 8 | `uint32` | RpcId（请求应答配对；服务器主动推送填 0） |
| 12 | `int64` | 地址（Fantasy 用它放 Actor 地址；本工程恒 0） |

`skynet/app/wire.lua` 与 Fantasy 那套逐字节相同，这是 `Server/Tests/SmokeClient` 手写帧就能同时验两套服务端的前提。改线格式 = 同时改两侧 + 冒烟客户端。

## 消息声明的注释约定

导出工具按行尾注释决定生成什么接口，注释写错的表现是「生成了多余的 Request 配对」或「Handler 不被注册」。

```proto
message C2G_LoginRequest // IRequest,G2C_LoginResponse   ← 请求，Response 必须紧邻且标 IResponse
message G2C_LoginResponse // IResponse
message G2C_Welcome // IMessage                          ← 单向/推送
```

命名 `{发起方}2{目标方}_{功能}`：`C2G_`（客户端→Gate）、`G2C_`（Gate→客户端）。现网唯一一份可参照的例子是 `Server/protocol/Outer/OuterMessage.proto`。

## 加一条协议的固定顺序

```text
1. 改 Server/protocol/Outer/*.proto（消息名 + 字段 + 行尾注释）
2. tools/proto/gen.sh                    # 协议号写进 OpCode.Cache，四个产物一起更新
3. 服务端：Server/App/Hotfix/<Scene>/Handler/<消息名>Handler.cs
4. 客户端：Game.HotUpdate/Network/<消息名>Handler.cs（只管推送；请求走生成扩展方法）
5. skynet（若两套都要支持）：skynet/app/dispatch.lua 加一条 handlers[协议号]
6. dotnet build Server/Server.sln && Server/Tests/smoke.sh
   skynet/Tests/smoke.sh（起前确认 20000 端口空闲）
7. git add .proto + 四处生成物 + 两侧实现：同一提交
```

漏掉第 2 步的症状：编译通过、消息发出去对端按未知协议号丢弃。漏掉第 7 步的症状：别人拉代码后生成物与协议源不一致，`--check` 红。

## 版本错配（不报编译错的一类）

| 两处必须一致 | 不一致的表象 |
| --- | --- |
| `Server/App/Entity/Entity.csproj` 的 `Fantasy-Net` ↔ `tools/fantasy-exporter/` 来源版本 | 消息发出去对端按未知协议号丢弃；序列化字段对不上 |
| `Configs` 的 Luban CLI（`tools/luban/`）↔ `com.code-philosophy.luban` | 运行时解析某张表就崩（调用了运行时没有的 `ByteBuf` 方法） |
| `Server/protocol/` ↔ 各处生成物 | `--check` 红；或客户端与服务端协议号错位 |

升级时两处一起换，不要只换一半。

## 兼容与分叉

- 字段只增不改号、不改语义；服务端不因为本侧改动隐性破坏老客户端。
- 两套服务端并存期间，谁的实现是生产实现尚未定：**新增协议必须先改 `Server/protocol/`，再各自实现**，不允许任一侧自行加协议号。
- 内网协议（`Inner/`）尚未建立；做 Gate→Map 路由时先建源，不要在 Gate 里手写内部消息。

## 判据

```bash
tools/proto/gen.sh --check        # 能生成、不写产物
dotnet build Server/Server.sln    # 0
Server/Tests/smoke.sh            # 0；断言在 Server/Tests/SmokeClient/Program.cs
skynet/Tests/smoke.sh            # 0（换端口用 SMOKE_PORT）
```

冒烟客户端的断言是登录响应 `ErrorCode=0`、`PlayerId>0`、`Token` 非空、并收到 `G2C_Welcome` —— 这四条同时覆盖了上行、下行与协议号。
