using Fantasy;
using Fantasy.Async;
using Fantasy.Network;
using Fantasy.Network.Interface;

namespace Server.Gate;

/// <summary>
/// 请求 <c>C2G_QueryProfileRequest</c> 的处理：校验 → 取业务状态 → 填响应 →（可选）推送。
///
/// 类名必须是「消息名 + Handler」：SourceGenerator 按这个约定把处理器注册到协议号上。
/// 业务错误一律走 response.ErrorCode（0 表示成功），不要抛异常 ——
/// 抛异常会让客户端拿到框架级错误，而不是可判定的业务错误码。
///
/// 位置：Server/App/Hotfix/&lt;Scene&gt;/Handler/&lt;消息名&gt;Handler.cs
/// 依赖方向：Hotfix 可引用 Entity；Entity 不得引用 Hotfix。
/// </summary>
public sealed class C2G_QueryProfileRequestHandler : MessageRPC<C2G_QueryProfileRequest, G2C_QueryProfileResponse>
{
    protected override async FTask Run(
        Session session,
        C2G_QueryProfileRequest request,
        G2C_QueryProfileResponse response,
        Action reply)
    {
        if (string.IsNullOrWhiteSpace(request.Account))
        {
            response.ErrorCode = 1;
            await FTask.CompletedTask;
            return;
        }

        // 场景级状态挂在 Scene 上（而不是 Session）：断线重连要能拿回同一个 PlayerId。
        var registry = session.Scene.GetOrAddComponent<PlayerRegistryComponent>();

        response.PlayerId = registry.AddOrGet(request.Account);
        response.Level = 1;

        // 下行链路取证点：客户端收到这条推送，才说明服务器 → 客户端的协议号与序列化都对得上。
        var push = G2C_ProfileChanged.Create();
        push.PlayerId = response.PlayerId;
        push.Level = response.Level;
        session.Send(push);

        await FTask.CompletedTask;
    }
}
