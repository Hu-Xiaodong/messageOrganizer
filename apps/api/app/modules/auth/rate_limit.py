"""发送验证码的频率限制。

规则来自 PRD 2.12.4：
- 同一邮箱 60 秒内只能发 1 次；24 小时内最多 10 次。
- 同一 IP 24 小时内最多 50 次。

为什么用数据库而不是只用 Redis：
Redis 适合做“毫秒级、可丢失”的计数；但限流失效意味着邮箱配额可能被刷爆，
所以这里把每次发送写进 PostgreSQL，作为不可丢失的账本。
数据量很小（每个用户一天最多 10 行），查询成本可以忽略。
"""

import logging
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models_auth import LoginRateLimit

logger = logging.getLogger(__name__)

settings = get_settings()


async def check_send_allowed(db: AsyncSession, email: str, ip_hash: str) -> None:
    """检查是否允许发送验证码，不允许时直接抛出业务异常。

    检查顺序：先查 60 秒冷却，再查 24 小时上限。
    先查冷却是因为它是最常见的情况，报错信息也最具体（告诉用户还要等几秒）。
    """
    now = utc_now()
    normalized_email = email.strip().lower()

    # 1. 同一邮箱最近一次发送时间。
    last_sent = await db.scalar(
        select(LoginRateLimit.sent_at)
        .where(
            LoginRateLimit.scope == "email",
            LoginRateLimit.scope_key == normalized_email,
        )
        .order_by(LoginRateLimit.sent_at.desc())
        .limit(1)
    )
    if last_sent is not None:
        elapsed = (now - last_sent).total_seconds()
        if elapsed < settings.login_code_cooldown_seconds:
            retry_after = int(settings.login_code_cooldown_seconds - elapsed) + 1
            raise AppError(
                code="CODE_COOLDOWN",
                message=f"请等待 {retry_after} 秒后再获取验证码",
                status_code=429,
                details={"retry_after_seconds": retry_after},
            )

    # 2. 同一邮箱 24 小时发送次数。
    day_ago = now - timedelta(hours=24)
    email_count = await db.scalar(
        select(func.count())
        .select_from(LoginRateLimit)
        .where(
            LoginRateLimit.scope == "email",
            LoginRateLimit.scope_key == normalized_email,
            LoginRateLimit.sent_at >= day_ago,
        )
    )
    if (email_count or 0) >= settings.login_code_email_daily_limit:
        raise AppError(
            code="CODE_DAILY_LIMIT",
            message="该邮箱今日获取验证码次数已达上限，请明天再试",
            status_code=429,
        )

    # 3. 同一 IP 24 小时发送次数。
    ip_count = await db.scalar(
        select(func.count())
        .select_from(LoginRateLimit)
        .where(
            LoginRateLimit.scope == "ip",
            LoginRateLimit.scope_key == ip_hash,
            LoginRateLimit.sent_at >= day_ago,
        )
    )
    if (ip_count or 0) >= settings.login_code_ip_daily_limit:
        logger.warning("login_code_ip_daily_limit_hit", extra={"ip_hash": ip_hash})
        raise AppError(
            code="IP_DAILY_LIMIT",
            message="当前网络获取验证码次数过多，请明天再试",
            status_code=429,
        )


def record_send(db: AsyncSession, email: str, ip_hash: str) -> None:
    """记录一次成功发送。

    只记录发送成功的情况：如果邮件服务挂了，用户需要能立刻重试，
    不应该被 60 秒冷却拦住。
    """
    normalized_email = email.strip().lower()
    db.add(LoginRateLimit(scope="email", scope_key=normalized_email))
    db.add(LoginRateLimit(scope="ip", scope_key=ip_hash))
