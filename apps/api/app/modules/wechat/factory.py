"""微信适配器工厂。

上层的绑定服务与轮询器只依赖 WechatAdapter 接口，不关心当前是 fake 还是真实平台。
具体用哪一个由配置 WECHAT_ADAPTER 决定。

为什么用工厂函数而不是在业务代码里 if/else：
- 以后新增平台只需要改这一个文件；
- 业务代码拿到的始终是同一个接口，测试时替换实现也方便。
"""

from functools import lru_cache

from app.core.config import get_settings
from app.db.redis import redis_client
from app.modules.wechat.adapter import WechatAdapter
from app.modules.wechat.fake_adapter import FakeClawbotAdapter


@lru_cache(maxsize=1)
def get_wechat_adapter() -> WechatAdapter:
    """返回全局唯一的适配器实例。

    lru_cache 保证只创建一次，避免每个请求都新建对象。
    配置在进程启动后不会变化，所以缓存是安全的。
    """
    settings = get_settings()
    if settings.wechat_adapter == "fake":
        return FakeClawbotAdapter(
            redis=redis_client,
            qr_ttl_seconds=settings.wechat_qr_ttl_seconds,
        )

    # 真实 ClawBot 适配器尚未实现：协议中的绑定确认、错误码仍在核验。
    # 这里显式报错，而不是悄悄退回 fake，避免生产环境“以为接了真平台”。
    raise RuntimeError(
        f"不支持的微信适配器：{settings.wechat_adapter}。"
        "当前只实现了 fake；真实 ClawBot 适配器待平台协议核验后接入。"
    )
