using Fantasy;
using Fantasy.Async;
using Fantasy.Network;
using Fantasy.Network.Interface;

namespace Game.HotUpdate.Network
{
    /// <summary>
    /// 服务器主动推送 <c>G2C_ProfileChanged</c> 的处理器。
    ///
    /// 客户端 Handler 由 SourceGenerator 按泛型参数注册，类名不参与寻址
    /// （服务器侧才是「消息名 + Handler」约定）。
    ///
    /// 前提：本程序集定义了 FANTASY_UNITY（见 Assets/Game.HotUpdate/csc.rsp）。
    /// 缺这个宏不报编译错，只是生成代码不生成、Handler 永不触发。
    /// </summary>
    public sealed class G2C_ProfileChangedHandler : Message<G2C_ProfileChanged>
    {
        protected override async FTask Run(Session session, G2C_ProfileChanged message)
        {
            // 本命名空间下没有 Debug 遮蔽问题；Game.HotUpdate.Debug 存在时要写 UnityEngine.Debug。
            UnityEngine.Debug.Log($"[FantasyClient] 收到推送 G2C_ProfileChanged：PlayerId={message.PlayerId} Level={message.Level}");

            // 需要通知界面时在这里改可观察状态或触发事件；
            // 不要在 Handler 里直接 Hold 住 message —— 它来自对象池，出了作用域即被回收。
            await FTask.CompletedTask;
        }
    }
}
