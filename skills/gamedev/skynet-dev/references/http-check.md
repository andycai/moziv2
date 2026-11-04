# HTTP 复审清单

读它的时机：改 HTTP 接口、HTTP 客户端调用之后。观测口相关见 [debug/debug-check.md](debug/debug-check.md)。

## 服务端

- [ ] `httpd.read_request` 设了请求体上限。
- [ ] 每个 fd 都有 `socket.close`，异常路径也一样。
- [ ] 慢接口不在 accept 的那个服务里直接处理。
- [ ] agent 数量或并发有上限，不是无限制 fork。
- [ ] 客户端断连（`sockethelper.socket_error`）走正常分支，不打错误日志刷屏。
- [ ] `code ~= 200` 的分支回了对应错误码，不是当成成功处理。
- [ ] 监听地址显式指定，不是依赖默认。

## 客户端

- [ ] 调用带超时，失败有重试上限。
- [ ] 调用被 `pcall` 包住（`httpc` 失败直接 `error`，不返回 nil）。
- [ ] 响应头取自已传入的 `recvheader` 表，不是当成返回值。
- [ ] `httpc.timeout` 已显式赋值（默认 `nil` = 不设超时，慢接口会无限挂）。
- [ ] 高频调用有连接复用或批量方案。
- [ ] HTTP 调用不阻塞玩家状态服务（放在独立服务里）。
- [ ] HTTPS 依赖的 TLS 支持在目标环境确实编译进去了。
- [ ] 响应体大小有上限（大响应走 `request_stream`）。

## WebSocket

- [ ] WS 帧与 2 字节长度头不混用。
- [ ] 握手失败与正常断开都有关闭清理。
