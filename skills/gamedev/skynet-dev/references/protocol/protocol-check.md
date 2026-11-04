# 协议复审清单

读它的时机：加消息、改 schema、或改客户端-服务端契约之后。

- [ ] schema 改动是增量（加可选字段），没有改字段类型或语义。
- [ ] 命令/消息名改动有兼容期或版本号，客户端旧版本有明确行为。
- [ ] 回包结构稳定，错误通过字段表达而不是断开连接。
- [ ] `sprotoloader` 槽位号没有被挪动；加载服务不会 `skynet.exit()`。
- [ ] `host:dispatch` 的 `type`（REQUEST/RESPONSE）分支都处理了，未知 type 有日志。
- [ ] 分包逻辑在 `dispatch` 之前，字节流不会直接喂给 sproto。
- [ ] 客户端协议没用 `skynet.pack`。
- [ ] 自定义 `register_protocol` 的 id 与框架已用编号不冲突。
- [ ] 大包/超长字段有上限校验。
