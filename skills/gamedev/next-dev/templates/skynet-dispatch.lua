-- 在 app/dispatch.lua 的 handlers 表里加一条，即可让 skynet 侧实现同一条外网协议。
--
-- 本文件是片段，不是可独立运行的文件：handlers / lobby / protocol / skynet
-- 都来自 dispatch.lua 已有的作用域。
--
-- 前置：先改 Server/protocol/Outer/*.proto 并跑 tools/proto/gen.sh，
-- 否则 protocol.opcode 里没有这个键，app/proto/outer.pb 也没有这个消息。
--
-- 消息名必须与 .proto 里的 message 名逐字相同（协议号键就是消息名）。
-- 返回 { 响应帧 }, { 推送帧列表 }；业务错误见下方注释。

handlers[protocol.opcode.C2G_QueryProfileRequest] = {
	request = "C2G_QueryProfileRequest",
	response = "G2C_QueryProfileResponse",
	run = function(ctx, request)
		local account = request.Account
		if account == nil or account == "" then
			-- 协议里目前没有错误码字段：只能回空响应（PlayerId=0）并写日志。
			-- 要可判定的业务错误就先改 .proto 加字段，不要在 Lua 里编一个。
			error "账号为空"
		end

		local result = skynet.call(lobby, "lua", "login", account)
		ctx.account = account

		return { PlayerId = result.player_id, Level = 1 },
			-- 推送帧不带 rpcid（dispatch 只给响应帧填）。
			{ { name = "G2C_ProfileChanged", tbl = { PlayerId = result.player_id, Level = 1 } } }
	end,
}

-- 规则提醒（领域机制见 ../../skynet-dev/SKILL.md）：
--   · 时间单位是 1/100 秒；call 必须被回应恰好一次。
--   · 每个 call/sleep 之后状态可能已被改：重读，或整段放进 skynet.queue 临界区。
--   · 状态放业务服务（lobby），不要塞进 gateway 的连接上下文 —— 连接有生死。
--   · 抛 error 会让客户端收到空响应；需要业务错误码就先扩协议。
