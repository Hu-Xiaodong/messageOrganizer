"""滑块凭证与邮箱验证码的业务逻辑。

这个文件把 PRD 2.12.4、2.12.5 的规则翻译成代码：
- 滑块凭证 5 分钟有效、只能用一次、误差 ≤ 5 像素。
- 验证码 6 位、10 分钟有效、最多尝试 5 次、使用后立即失效。
- 发送前检查 60 秒冷却与每日上限。
- 同一个 request_id 重复请求不重复发邮件（幂等）。
"""

import logging
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.email import send_login_code_email
from app.core.errors import AppError
from app.core.security import (
    codes_equal,
    generate_numeric_code,
    generate_token,
    hash_login_code,
    hash_token,
    utc_now,
)
from app.db.models_auth import CaptchaToken, LoginCode
from app.modules.auth.captcha import is_offset_within_tolerance, render_captcha_data_url
from app.modules.auth.rate_limit import check_send_allowed, record_send
from app.modules.auth.service import mask_email

logger = logging.getLogger(__name__)

settings = get_settings()


async def issue_captcha(
    db: AsyncSession, email: str | None, ip_hash: str
) -> tuple[str, str, int]:
    """生成滑块验证码。

    返回 (明文 token, 图片 data URL, 有效秒数)。
    答案 answer_x 只写进数据库，响应里没有它。
    """
    data_url, answer_x = render_captcha_data_url()
    # 滑块凭证较短即可：它只活 5 分钟，且会被限流与一次性消费保护。
    token = generate_token(24)
    now = utc_now()
    expires_in = settings.captcha_ttl_minutes * 60

    db.add(
        CaptchaToken(
            token_hash=hash_token(token),
            answer_x=answer_x,
            email=email.strip().lower() if email else None,
            ip_hash=ip_hash,
            expires_at=now + timedelta(seconds=expires_in),
        )
    )
    await db.commit()
    return token, data_url, expires_in


async def verify_captcha(
    db: AsyncSession,
    token: str,
    offset_x: int,
    email: str | None,
    ip_hash: str,
) -> int:
    """校验滑块位置。

    返回凭证剩余有效秒数。通过后，同一个 token 才能用来发送验证码。

    幂等处理：如果同一个 token 已经验证通过但还没被消费，重复提交直接返回成功，
    避免前端网络重试被误判为失败。
    """
    now = utc_now()
    row = await db.scalar(
        select(CaptchaToken)
        .where(CaptchaToken.token_hash == hash_token(token))
        .with_for_update()
    )

    if row is None:
        raise AppError("CAPTCHA_INVALID", "验证已失效，请刷新后重试", 400)
    if row.consumed_at is not None:
        raise AppError("CAPTCHA_USED", "验证已使用，请刷新后重试", 400)
    if row.expires_at <= now:
        raise AppError("CAPTCHA_EXPIRED", "验证已过期，请刷新后重试", 400)

    # 绑定了邮箱的凭证，不允许换邮箱使用。
    if row.email and email and row.email.lower() != email.strip().lower():
        raise AppError("CAPTCHA_EMAIL_MISMATCH", "验证与邮箱不匹配，请刷新后重试", 400)

    if row.verified_at is None:
        if not is_offset_within_tolerance(offset_x, row.answer_x):
            logger.info(
                "captcha_verify_failed",
                extra={"ip_hash": ip_hash, "offset_x": offset_x},
            )
            raise AppError("CAPTCHA_FAILED", "验证未通过，请重试", 400)
        row.verified_at = now

    await db.commit()
    remaining = int((row.expires_at - now).total_seconds())
    return max(remaining, 0)


async def consume_captcha(
    db: AsyncSession, token: str, email: str, ip_hash: str
) -> None:
    """消费滑块凭证（发送验证码时调用）。

    一旦调用就立即提交 consumed_at：
    即使后续发邮件失败，这个凭证也不能再用（PRD E-L02）。
    """
    now = utc_now()
    row = await db.scalar(
        select(CaptchaToken)
        .where(CaptchaToken.token_hash == hash_token(token))
        .with_for_update()
    )

    if row is None:
        raise AppError("CAPTCHA_INVALID", "请先完成滑块验证", 400)
    if row.consumed_at is not None:
        raise AppError("CAPTCHA_USED", "验证已使用，请重新完成滑块验证", 400)
    if row.expires_at <= now:
        raise AppError("CAPTCHA_EXPIRED", "验证已过期，请重新完成滑块验证", 400)
    if row.verified_at is None:
        raise AppError("CAPTCHA_NOT_VERIFIED", "请先完成滑块验证", 400)
    if row.email and row.email.lower() != email.strip().lower():
        raise AppError("CAPTCHA_EMAIL_MISMATCH", "验证与邮箱不匹配，请重新验证", 400)

    row.consumed_at = now
    await db.commit()


async def find_code_request(db: AsyncSession, request_id: str) -> LoginCode | None:
    """按幂等键查找已经处理过的发送请求。

    前端网络重试时会带同一个 request_id；找到就直接返回成功，
    既不重复发邮件，也不消耗新的滑块凭证。
    """
    return await db.scalar(select(LoginCode).where(LoginCode.request_id == request_id))


async def send_login_code(
    db: AsyncSession,
    email: str,
    request_id: str,
    ip_hash: str,
    check_limits: bool = True,
) -> int:
    """生成并发送登录验证码，返回有效期秒数。

    步骤：
    1. 幂等检查：同一个 request_id 已经发过，直接返回，不重复发邮件。
    2. 限流检查：60 秒冷却、邮箱每日 10 次、IP 每日 50 次。
    3. 让该邮箱之前未使用的验证码全部作废，只保留最新一条。
    4. 生成 6 位码，存哈希，发邮件。
    5. 发送成功才记录限流流水。

    check_limits=False 表示调用方已经在更早的位置检查过限流
    （为了让“冷却中”的请求不消耗滑块凭证），这里就不重复查一遍。
    """
    normalized_email = email.strip().lower()
    ttl_seconds = settings.login_code_ttl_minutes * 60
    now = utc_now()

    existing = await find_code_request(db, request_id)
    if existing is not None:
        if existing.email.lower() != normalized_email:
            raise AppError(
                "REQUEST_ID_CONFLICT",
                "请求编号已被使用，请重试",
                409,
            )
        # 幂等：不重复发送，直接告诉前端继续倒计时即可。
        return ttl_seconds

    if check_limits:
        await check_send_allowed(db, normalized_email, ip_hash)

    # 旧验证码作废：用户以最新收到的验证码为准，避免旧码仍然可用造成混乱。
    await db.execute(
        update(LoginCode)
        .where(
            LoginCode.email == normalized_email,
            LoginCode.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )

    code = generate_numeric_code(6)
    record = LoginCode(
        email=normalized_email,
        code_hash=hash_login_code(code, normalized_email),
        expires_at=now + timedelta(seconds=ttl_seconds),
        request_id=request_id,
        ip_hash=ip_hash,
    )
    db.add(record)

    try:
        await send_login_code_email(normalized_email, code)
    except AppError:
        # 邮件失败：验证码立即作废并提交，用户需要重新走滑块流程。
        record.consumed_at = now
        await db.commit()
        raise

    record_send(db, normalized_email, ip_hash)
    await db.commit()
    logger.info(
        "login_code_sent",
        extra={"email": mask_email(normalized_email), "request_id": request_id},
    )
    return ttl_seconds


async def consume_login_code(db: AsyncSession, email: str, code: str) -> LoginCode:
    """校验并消费验证码。

    错误次数与作废状态都要立刻提交：
    AppError 会让请求事务回滚，如果不先提交，“失败次数 +1”就会丢失，
    攻击者可以无限次尝试。
    """
    normalized_email = email.strip().lower()
    now = utc_now()

    record = await db.scalar(
        select(LoginCode)
        .where(
            LoginCode.email == normalized_email,
            LoginCode.consumed_at.is_(None),
        )
        .order_by(LoginCode.created_at.desc())
        .limit(1)
        .with_for_update()
    )

    if record is None:
        raise AppError("CODE_NOT_FOUND", "请先获取验证码", 400)

    if record.expires_at <= now:
        record.consumed_at = now
        await db.commit()
        raise AppError("CODE_EXPIRED", "验证码已过期，请重新获取", 400)

    if record.attempts >= settings.login_code_max_attempts:
        raise AppError(
            "CODE_ATTEMPTS_EXCEEDED",
            "尝试次数过多，请重新获取验证码",
            400,
        )

    if not codes_equal(record.code_hash, hash_login_code(code, normalized_email)):
        record.attempts += 1
        remaining = max(settings.login_code_max_attempts - record.attempts, 0)
        if remaining == 0:
            record.consumed_at = now
            await db.commit()
            raise AppError(
                "CODE_ATTEMPTS_EXCEEDED",
                "尝试次数过多，请重新获取验证码",
                400,
                details={"remaining_attempts": 0},
            )
        await db.commit()
        raise AppError(
            "CODE_INVALID",
            f"验证码错误，还可尝试 {remaining} 次",
            400,
            details={"remaining_attempts": remaining},
        )

    # 验证通过：消费掉，调用方提交事务后生效。
    record.consumed_at = now
    return record
