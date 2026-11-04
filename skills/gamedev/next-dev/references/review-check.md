# 复审清单

**读它的时机**：要交付、要「审一下这堆改动」、提交前自查。
**不要读它**：只是在实现 → 对应的主题页。

按改动类型取一节，只过命中的那些。每条都要求能在 diff 或命令输出里指出来。

## 通用（每次都要）

- [ ] 改动只在应该改的层：AOT 不引用热更；`Game.HotUpdate` 不引用 `Next.Network`；业务事实没下沉进 `com.andycai.next`。
- [ ] 没有手改生成物：`Generate/`、`Proto/Generated/`、`Config/Generated/`、`*.bytes`、`opcode.lua`、`outer.pb`、任何 `.meta`。
- [ ] 目录/文件没变（或变了并在同一次变更里更新 `docs/CodeAndAssetLayout.md`）。
- [ ] 新增的源与它对应的生成物在同一个提交里。
- [ ] 回复里的结论带证据：命令 + 关键输出；没跑到的标 `推断` 并说明缺哪一步。

## 协议

- [ ] 只改了 `Server/protocol/` 作为源；没有在业务代码里出现协议号数字。
- [ ] `tools/proto/gen.sh` 跑过，四处生成物与 `OpCode.Cache` 一起在 diff 里。
- [ ] `tools/proto/gen.sh --check` 通过。
- [ ] 字段只增不改号、不改语义（破坏兼容要写明并说明为什么）。
- [ ] 两侧（`Server/` 与 `skynet/`）都实现了，或明确说明只实现一侧及理由。
- [ ] 线格式（20 字节包头）没变；若变了，三处一起改并有冒烟证据。

## 配置表

- [ ] `Configs/` 是唯一源；没有直接动 `Game.Res/Config/*.bytes`。
- [ ] schema 的 `module`、生成代码的 `loader()` 名、`*.bytes` 文件名三处逐字一致。
- [ ] 生成命名空间没落在 `Game.HotUpdate.*`。
- [ ] 分桶时 schema `group` 与桶清单一致。
- [ ] `tools/config/gen.sh --check` 通过；`tools/luban/` 版本与 `com.code-philosophy.luban` 匹配。

## 客户端

- [ ] 新程序集自带 `csc.rsp`（`-define:FANTASY_UNITY` 等），且 rsp 里没有注释。
- [ ] 推送 Handler 的泛型参数是生成的消息类型；请求走生成扩展方法。
- [ ] 响应对象用完 `Dispose()`（对象池）。
- [ ] 异步走 `NextTask`；`FTask` 只在网络边界用桥，没有 `fire-and-forget`、没有 `async void`。
- [ ] 资源句柄成对释放，`null` 表示未持有；没在 `Update` 里反复加载。
- [ ] 启动期新增步骤有失败可见性（日志/错误码），没有静默吞异常。
- [ ] 场景/Prefab/序列化资产是用 `unity-pipeline` 改的，不是文件工具。

## 服务端

- [ ] Handler 类名 = 消息名 + Handler；业务失败走 `response.ErrorCode`，不靠抛异常。
- [ ] 依赖方向 `Main → Hotfix → Entity`；`Entity` 没引用 `Hotfix`。
- [ ] 数据库/持久化没就地加在内存表旁（真要接档，先写 Agent Note 再改）。
- [ ] 改了 `Fantasy.config` 就重新编译（`SceneType` 是生成的），且端口三处同步。
- [ ] `Entity.csproj` 的 `Fantasy-Net` 与 `tools/fantasy-exporter/` 版本一致。

## skynet

- [ ] `dispatch.lua` 的消息名与 `.proto` 逐字一致；协议号来自 `generated/opcode.lua`。
- [ ] 业务错误没有用 `error` 冒充响应。
- [ ] 状态放在业务服务里，没塞进连接上下文。
- [ ] 没改 `engine/` 与 `vendor/`（要改就改 pin 并说明）。
- [ ] `skynet/Tests/smoke.sh` 退出码 0。

## 构建与产物

- [ ] 三包（或 `--skip-art`）能跑通，产物落在 `Build/<版本>/`。
- [ ] 热更 DLL 与 AOT 元数据来自同一次构建。
- [ ] 构建日志里没有新的编译告警/错误被忽略。

## 判词

- 有红项 → 不判通过；列出红项与需要补的命令。
- 只跑了部分判据 → 判「证据不足」，写明缺哪条命令，不算通过。
- 无法复跑（环境缺 Unity/protoc/端口）→ 结论标 `推断`，把可复跑命令留给下一个人。
