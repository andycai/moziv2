# 服务端（skynet）：第二套实现与外网契约

**读它的时机**：要给 `skynet/` 加一条协议实现、引擎构建失败、节点起不来、端口冲突、Lua 侧与 C# 侧行为不一致。
**不要读它**：skynet 领域机制（服务生命周期、`call`/`send`、cluster、socket、sharedata）归 [`../../skynet-dev/SKILL.md`](../../skynet-dev/SKILL.md)。

## 定位

`skynet/` 与 `Server/` 实现同一份外网契约：协议源仍是 `Server/protocol/`，线格式逐字节相同，端口同为 `20000`（不能同时起）。哪套是生产实现尚未定 —— 新增协议必须先改协议源，再各自实现，不允许任一侧自行加协议号。

```text
skynet/
├── app/
│   ├── main.lua        入口装配：lobby → gateway
│   ├── gateway.lua     外网 Gate：socket、拆帧、编解码、分发
│   ├── dispatch.lua    协议号 → 处理函数（本工程加协议的位置）
│   ├── lobby.lua       业务：账号 → PlayerId 在线登记
│   ├── protocol.lua    protobuf 编解码与协议名解析（PACKAGE = "Nextmvp.Message."）
│   ├── wire.lua        20 字节包头（与 Server/ 逐字节相同）
│   ├── generated/opcode.lua   生成物（入库）
│   └── proto/outer.pb         生成物（入库）
├── config/{config,config.path} 启动配置与路径装配（运维契约）
├── build.sh / start.sh  引擎构建 / 前台启动
└── Tests/smoke.sh       端到端冒烟
```

## 加一条协议实现（顺序固定）

```text
1. 先改 Server/protocol/Outer/*.proto 并跑 tools/proto/gen.sh
   → skynet/app/generated/opcode.lua 与 app/proto/outer.pb 同时更新
2. app/dispatch.lua 的 handlers 加一条：
      handlers[protocol.opcode.<消息名>] = { request = "...", response = "...", run = function(ctx, request) ... end }
   返回 { 响应表 }, { 推送列表 }；消息名必须与 .proto 里逐字相同
3. 需要跨服务状态时放业务服务（lobby）里，用 skynet.call/skynet.retpack，不要把状态塞进连接上下文
4. tools/proto/gen.sh --check 确认生成物不陈旧；skynet/Tests/smoke.sh 跑端到端
```

- `dispatch.lua` 里消息名只出现一次，协议号键就是消息名。
- 业务错误（账号为空这类）走响应字段；**抛 error 会让客户端收到框架级失败**。当前协议还没有错误码字段，`dispatch` 对失败只能回空响应并写日志 —— 要加错误码就改 `.proto`，不要在 Lua 里编一个。
- 协议里没有的字段、没有的协议号：不猜，先查 `generated/opcode.lua` 与 `protocol.name_of`。

## 线格式

`app/wire.lua`：20 字节包头（小端，体长 / 协议号 / RpcId / 地址），体长 `-1` 表示空体；单条消息体上限 `MAX_BODY = 1 MB`，超限断开而不是先分配再读（包头来自对端，不可信）。

改线格式 = 改双端契约：`Server/`、`skynet/`、`Server/Tests/SmokeClient` 三处一起改，并重跑两侧冒烟。

## 引擎是构建输入，不入库

- `skynet/engine/` 由 `tools/skynet/sync-engine.sh` 按脚本顶部 pin 的 commit 拉取；`skynet/build.sh` 缺引擎会自动调用。
- `skynet/vendor/lua-protobuf/` 相反入库（单文件、无发行包，pin 在它的 `VERSION`）。
- 两边都不就地改：引擎会在下次同步时被整体覆盖。
- 手边已有源码时：`SKYNET_ENGINE_SRC=<本地 skynet checkout> skynet/build.sh` 跳过网络。
- `build.sh` 会先 `unset CPPFLAGS/CFLAGS/LDFLAGS/...`：本机 shell 常带指向系统 lua 的头文件路径，会让引擎拿错头文件编自带 lua（编得过、ABI 错）。手工 `make` 时自己清。

## 启动

```bash
skynet/build.sh          # 产出 engine/skynet 与 luaclib/pb.so；缺一个即非 0
skynet/start.sh          # 前台启动，Gate 监听 config/config 的 gate_port
SKYNET_GATE_PORT=20001 skynet/start.sh    # 临时换端口（app/main.lua 读环境变量）
```

- `config` 在引擎的配置沙箱里执行，那里没有 `os` 库：不能写 `os.getenv`。
- `start.sh` 会 `cd skynet/`：`config.path` 的相对路径都按这个工作目录解析。
- `logger = nil` 表示日志走 stdout，由调用方重定向；换成 logger 服务会多一层缓冲，冒烟脚本容易读到空日志。

## 服务边界

- 连接与会话状态归 `gateway.lua`；账号登记归 `lobby.lua`（独立服务，断线重连要拿回同一个 PlayerId）。
- `lobby.lua` 用 `skynet.register ".lobby"` 注册；`skynet.manager` 要显式 `require`（`skynet.register` 不在 `skynet.lua` 里）。
- Token 只是内存会话标识，进程重启即失效；要对外发号时换共享密钥 + hmac，别继续加长字符串。

## 判据

```bash
skynet/Tests/smoke.sh        # 0；日志 tools/_out/skynet-server.log
```

断言与 `Server/` 那套相同（`ErrorCode=0`、`PlayerId>0`、`Token` 非空、收到 `G2C_Welcome`），因为它们共用同一份冒烟客户端与同一线格式。引擎起不来、端口占用、`pb.so` 缺失时，结论标 `推断`，附日志末尾。
