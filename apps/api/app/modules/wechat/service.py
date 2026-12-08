"""微信绑定状态机与消息去重的业务逻辑。

状态机（与 PRD 2.5 一致）：
    unbound ──开始绑定──> qr_wait ──微信确认──> pending_verify ──测试消息到达──> active
       ▲                    │                        │
       │                    ├─二维码过期──> qr_expired ──重新获取──> qr_wait
       │                    └─取消────────> unbound
       └────断开/重新授权──── expired <──授权失效── active

关键约束：
- 同一用户同时只能有一个 active / pending_verify 绑定（数据库部分唯一索引兜底）。
- 同一 bot 同时只能属于一个有效绑定，避免两个用户抢同一个 bot。
- 二维码过期是“右开区间”：now >= qr_expires_at 即过期。
- 测试消息必须晚于 bound_at，且文本完全一致，才把状态推进到 active。
"""

import logging
import secrets
import uuid
from datetime import timedelta
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models import User
from app.db.models_wechat import WechatBinding
from app.modules.wechat.adapter import WechatAdapter, WechatAdapterError
from app.modules.wechat.factory import get_wechat_adapter
from app.modules.wechat.schemas import BindingStatus

logger = logging.getLogger(__name__)
settings = get_settings()


def generate_bot_id() -> str:
    """生成 fake 适配器使用的 bot 标识。

    真实平台会下发 bot_id。这里加随机后缀，保证同一台开发机上多个用户不冲突。
    """
    return f"bot_{secrets.token_hex(6)}"


def generate_test_message_text() -> str:
    """生成测试消息文本。

    格式固定为“收件测试 + 四位数”，与原型一致；随机数避免多个用户互相匹配。
    文本必须唯一且容易复制，用户要在微信里原样发给 ClawBot。
    """
    return f"收件测试 {1000 + secrets.randbelow(9000)}"


def generate_verify_session_id() -> str:
    """生成待验证会话 ID，用于埋点与问题排查。"""
    return f"VFY{secrets.token_hex(12)}"


def build_dedupe_key(bot_id: str, from_user_id: str, wechat_msg_id: str) -> str:
    """构造消息去重键。

    用冒号拼接三件套，长度上限 64 + 1 + 64 + 1 + 64 = 194，符合字段 200 的限制。
    不直接哈希，是为了排查问题时能一眼看出是哪条消息重复。
    """
    return f"{bot_id}:{from_user_id}:{wechat_msg_id}"


def mask_bot_id(bot_id: str | None) -> str | None:
    """脱敏 bot 标识，返回给后台与移动端。

    保留前 8 位、后 2 位，中间用圆点代替。原型里显示为 bot_7f3a••。
    """
    if not bot_id:
        return None
    if len(bot_id) <= 10:
        return f"{bot_id[:6]}••"
    return f"{bot_id[:8]}••{bot_id[-2:]}"


async def get_binding(db: AsyncSession, user_id: uuid.UUID) -> WechatBinding | None:
    """取用户最近一次的绑定记录。

    一个用户可能有多条历史记录（例如多次断开重绑），当前有效状态只会落在最新一条。
    """
    result = await db.execute(
        select(WechatBinding)
        .where(WechatBinding.user_id == user_id)
        .order_by(WechatBinding.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def refresh_binding_state(db: AsyncSession, binding: WechatBinding) -> WechatBinding:
    """处理依赖时间的状态变化。

    两类“到点自动变化”：
    - qr_wait 且二维码已过期 → qr_expired；
    - active 且限流已到期 → 清空 rate_limited_until。

    为什么不在数据库里用定时任务做：
    状态只在被读取或轮询时才有意义，惰性更新更简单，也不会让定时任务成为单点。
    """
    now = utc_now()
    changed = False

    if (
        binding.status == "qr_wait"
        and binding.qr_expires_at is not None
        and now >= binding.qr_expires_at
    ):
        binding.status = "qr_expired"
        changed = True

    if (
        binding.rate_limited_until is not None
        and now >= binding.rate_limited_until
    ):
        binding.rate_limited_until = None
        changed = True

    if changed:
        await db.commit()
        await db.refresh(binding)
    return binding


async def start_binding(db: AsyncSession, user: User) -> WechatBinding:
    """开始（或继续）微信绑定。

    幂等策略：
    - 已经 active / pending_verify：直接返回，不重复建二维码；
    - qr_wait 且未过期：返回同一个二维码，用户连点不会刷掉旧码；
    - 其他情况：复用历史行，生成新的绑定会话。

    复用历史行而不是每次新建，有两个好处：
    1. 绑定历史不会无限膨胀；
    2. bot_id 保持不变，重新授权后消息游标仍能续用。
    """
    binding = await get_binding(db, user.user_id)
    now = utc_now()

    if binding is not None and binding.status in {"active", "pending_verify"}:
        return binding

    if (
        binding is not None
        and binding.status == "qr_wait"
        and binding.qr_expires_at is not None
        and now < binding.qr_expires_at
    ):
        return binding

    adapter: WechatAdapter = get_wechat_adapter()
    session = await adapter.start_bind_session()

    if binding is None:
        binding = WechatBinding(
            user_id=user.user_id,
            bot_id=generate_bot_id(),
            status="qr_wait",
        )
        db.add(binding)
    else:
        # 重新授权沿用原 bot；但如果历史 bot_id 为空（极端数据），补一个。
        binding.bot_id = binding.bot_id or generate_bot_id()
        binding.status = "qr_wait"

    binding.bind_session_id = session.session_id
    binding.qr_payload = session.qr_payload
    binding.qr_expires_at = session.expires_at
    # 清空上一轮验证信息，避免旧测试消息误匹配。
    binding.verify_session_id = None
    binding.test_message_text = None
    binding.verify_deadline = None
    binding.bound_at = None
    binding.wechat_account_id = None
    # 重新授权时清掉限流与退避，让轮询器立刻恢复工作。
    binding.rate_limited_until = None
    binding.poll_backoff_until = None
    binding.poll_fail_count = 0

    await db.commit()
    await db.refresh(binding)
    return binding


async def cancel_binding(db: AsyncSession, user_id: uuid.UUID) -> WechatBinding | None:
    """取消尚未完成的扫码流程，回到 unbound。

    只允许在 qr_wait / pin_wait / qr_expired 调用；
    已经 active 的连接必须走“断开微信收件”，避免误触后丢失收件通道。
    """
    binding = await get_binding(db, user_id)
    if binding is None:
        return None

    if binding.status in {"active", "pending_verify"}:
        raise AppError(
            "WECHAT_BINDING_ACTIVE",
            "已绑定微信收件，请使用断开操作",
            409,
        )

    binding.status = "unbound"
    binding.bind_session_id = None
    binding.qr_payload = None
    binding.qr_expires_at = None
    binding.verify_session_id = None
    binding.test_message_text = None
    binding.verify_deadline = None
    binding.bound_at = None
    binding.wechat_account_id = None
    await db.commit()
    await db.refresh(binding)
    return binding


async def disconnect_binding(db: AsyncSession, user_id: uuid.UUID) -> WechatBinding | None:
    """断开微信收件。

    先通知平台解绑，再清本地状态。平台调用失败不阻塞用户：
    本地必须立即停止轮询，否则用户会以为已经断开但服务器还在拉消息。
    失败只记日志，后续由平台侧过期或人工清理兜底。
    """
    binding = await get_binding(db, user_id)
    if binding is None:
        return None

    adapter = get_wechat_adapter()
    try:
        await adapter.unbind(binding.bot_id)
    except WechatAdapterError:
        logger.warning("wechat_unbind_failed", extra={"bot_id": binding.bot_id})

    binding.status = "unbound"
    binding.bind_session_id = None
    binding.qr_payload = None
    binding.qr_expires_at = None
    binding.verify_session_id = None
    binding.test_message_text = None
    binding.bound_at = None
    binding.verify_deadline = None
    binding.wechat_account_id = None
    binding.poll_cursor = None
    binding.poll_cursor_at = None
    binding.poll_worker_id = None
    binding.poll_lock_until = None
    binding.last_poll_at = None
    binding.rate_limited_until = None
    binding.poll_backoff_until = None
    binding.poll_fail_count = 0
    await db.commit()
    await db.refresh(binding)
    return binding


async def regenerate_test_message(
    db: AsyncSession, user_id: uuid.UUID
) -> WechatBinding:
    """重新生成测试消息文本。

    使用场景（PRD E-14）：用户发错文本、或 30 分钟没收到，需要重新验证。
    旧文本立即失效，验证截止时间从现在重新计算；绑定关系本身不受影响。
    """
    binding = await get_binding(db, user_id)
    if binding is None or binding.status != "pending_verify":
        raise AppError(
            "WECHAT_NOT_PENDING",
            "当前不处于待验证状态",
            409,
        )

    binding.verify_session_id = generate_verify_session_id()
    binding.test_message_text = generate_test_message_text()
    binding.verify_deadline = utc_now() + timedelta(
        minutes=settings.wechat_verify_timeout_minutes
    )
    await db.commit()
    await db.refresh(binding)
    return binding


def effective_status(binding: WechatBinding | None) -> BindingStatus:
    """把数据库状态转换成接口返回的状态。

    未登录由接口层用 guest 表示；这里只处理已登录用户。
    二维码过期在 refresh_binding_state 里已经落库，这里直接返回即可。
    """
    if binding is None:
        return "unbound"
    return cast(BindingStatus, binding.status)
