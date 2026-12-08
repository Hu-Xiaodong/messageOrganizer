"""后台账号的业务逻辑：登录、失败锁定、TOTP、会话、恢复码、审计查询。

后台与移动端的安全要求不同：
- 移动端是普通用户，邮箱验证码足够。
- 后台能改配置、看数据、删用户，属于高价值目标，所以要求“密码 + 动态验证码”双因素。
  双因素的意思是：即使密码泄露，攻击者没有你的手机（验证器）也进不来。
"""

import logging
import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    generate_recovery_code,
    generate_token,
    generate_totp_secret,
    hash_token,
    totp_provisioning_uri,
    utc_now,
    verify_password,
    verify_totp,
)
from app.db.models import AdminUser
from app.db.models_auth import AdminRecoveryCode, AdminSession, AuditLog
from app.modules.admin_auth.audit import write_audit

logger = logging.getLogger(__name__)

settings = get_settings()

# 后台角色，与数据库约束保持一致。
ADMIN_ROLES = ("product", "algorithm", "support", "data", "admin")


def _invalid_credentials() -> AppError:
    """统一的登录失败提示。

    不区分“邮箱不存在”和“密码错误”，防止攻击者用报错差异枚举出有效邮箱。
    """
    return AppError("INVALID_CREDENTIALS", "邮箱或密码错误", 401)


def _check_locked(admin: AdminUser) -> None:
    """检查账号是否处于锁定期。

    锁定已到期时顺手清零失败次数，用户可以直接重试。
    """
    now = utc_now()
    if admin.locked_until is None:
        return
    if admin.locked_until > now:
        remaining_minutes = int((admin.locked_until - now).total_seconds() // 60) + 1
        raise AppError(
            "ACCOUNT_LOCKED",
            f"登录失败次数过多，请 {remaining_minutes} 分钟后再试",
            423,
            details={"retry_after_minutes": remaining_minutes},
        )
    # 锁定已过期，恢复可用状态。
    admin.locked_until = None
    admin.failed_count = 0


async def _register_failure(
    db: AsyncSession,
    *,
    admin: AdminUser | None,
    action: str,
    ip_hash: str,
    request_id: str,
) -> None:
    """记录一次登录/验证失败。

    失败次数达到上限时锁定账号。
    审计与失败次数必须先提交，因为接下来会抛异常；
    如果放在同一个事务里，异常会让回滚把失败次数和审计一起抹掉。
    """
    now = utc_now()
    remaining = 0
    if admin is not None:
        admin.failed_count += 1
        remaining = max(settings.admin_login_max_failures - admin.failed_count, 0)
        if remaining == 0:
            admin.locked_until = now + timedelta(minutes=settings.admin_lock_minutes)

    write_audit(
        db,
        action=action,
        admin_id=admin.admin_id if admin else None,
        ip_hash=ip_hash,
        result="failure",
        request_id=request_id,
    )
    await db.commit()

    if admin is not None and remaining == 0:
        raise AppError(
            "ACCOUNT_LOCKED",
            f"登录失败次数过多，账号已锁定 {settings.admin_lock_minutes} 分钟",
            423,
            details={"retry_after_minutes": settings.admin_lock_minutes},
        )

    # 密码错误与动态码错误使用同一个错误码，前端提示“邮箱、密码或动态验证码错误”。
    raise AppError(
        "INVALID_CREDENTIALS",
        f"邮箱、密码或动态验证码错误，还可尝试 {remaining} 次",
        401,
        details={"remaining_attempts": remaining},
    )


async def _verify_password_or_fail(
    db: AsyncSession,
    admin: AdminUser,
    password: str,
    *,
    action: str,
    ip_hash: str,
    request_id: str,
) -> None:
    """校验密码，失败时累计次数并抛异常。"""
    if not verify_password(admin.password_hash, password):
        await _register_failure(
            db, admin=admin, action=action, ip_hash=ip_hash, request_id=request_id
        )


async def _create_admin_session(
    db: AsyncSession, admin: AdminUser, ip_hash: str, user_agent: str | None
) -> tuple[str, AdminSession]:
    """创建后台会话。返回明文令牌与数据库记录。"""
    now = utc_now()
    token = generate_token()
    session = AdminSession(
        admin_id=admin.admin_id,
        token_hash=hash_token(token),
        ip_hash=ip_hash,
        user_agent=user_agent,
        expires_at=now + timedelta(hours=settings.admin_session_ttl_hours),
    )
    db.add(session)
    await db.flush()
    return token, session


class AdminNotFoundError(Exception):
    """登录时邮箱查不到对应后台账号。

    单独定义异常而不是返回 None，是为了让类型标注明确：
    只要函数正常返回，admin 一定不是 None。
    由路由层翻译成统一的 401，避免通过响应差异探测账号是否存在。
    """


async def authenticate_admin(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    totp_code: str,
    ip_hash: str,
    request_id: str,
    user_agent: str | None,
) -> tuple[str, AdminSession, AdminUser]:
    """后台登录：密码 + TOTP 双重校验。

    失败会累计次数，连续失败 5 次锁定 15 分钟；每次失败都写审计。
    """
    normalized_email = email.strip().lower()
    admin = await db.scalar(
        select(AdminUser).where(AdminUser.email == normalized_email).with_for_update()
    )

    if admin is None:
        # 不知道账号是否存在，admin_id 为空，但依然记录这次尝试。
        await _register_failure(
            db,
            admin=None,
            action="admin.login",
            ip_hash=ip_hash,
            request_id=request_id,
        )
        # 交给路由层翻译成统一的 401，避免通过不同响应探测账号是否存在。
        raise AdminNotFoundError

    if admin.status != "active":
        write_audit(
            db,
            action="admin.login",
            admin_id=admin.admin_id,
            ip_hash=ip_hash,
            result="failure",
            request_id=request_id,
        )
        await db.commit()
        raise AppError("ACCOUNT_DISABLED", "该账号已被停用，请联系管理员", 403)

    _check_locked(admin)
    await _verify_password_or_fail(
        db,
        admin,
        password,
        action="admin.login",
        ip_hash=ip_hash,
        request_id=request_id,
    )

    # 未绑定验证器不允许登录业务，必须先完成绑定（PRD/M1 验收）。
    if not admin.totp_bound or not admin.totp_secret:
        write_audit(
            db,
            action="admin.login",
            admin_id=admin.admin_id,
            ip_hash=ip_hash,
            result="denied",
            request_id=request_id,
        )
        await db.commit()
        raise AppError(
            "TOTP_NOT_BOUND",
            "尚未绑定验证器，请先完成绑定",
            403,
            details={"setup_required": True},
        )

    if not verify_totp(admin.totp_secret, totp_code):
        await _register_failure(
            db,
            admin=admin,
            action="admin.login",
            ip_hash=ip_hash,
            request_id=request_id,
        )

    # 登录成功：清零失败次数，记录登录时间，创建会话。
    admin.failed_count = 0
    admin.locked_until = None
    admin.last_login_at = utc_now()
    token, session = await _create_admin_session(db, admin, ip_hash, user_agent)

    write_audit(
        db,
        action="admin.login",
        admin_id=admin.admin_id,
        ip_hash=ip_hash,
        result="success",
        request_id=request_id,
    )
    await db.commit()
    return token, session, admin


async def verify_admin_session(
    db: AsyncSession, token: str
) -> tuple[AdminUser, AdminSession]:
    """校验后台会话令牌。"""
    now = utc_now()
    session = await db.scalar(
        select(AdminSession).where(
            AdminSession.token_hash == hash_token(token),
            AdminSession.revoked_at.is_(None),
            AdminSession.expires_at > now,
        )
    )
    if session is None:
        raise AppError("ADMIN_SESSION_INVALID", "登录已失效，请重新登录", 401)

    admin = await db.get(AdminUser, session.admin_id)
    if admin is None or admin.status != "active":
        raise AppError("ADMIN_SESSION_INVALID", "登录已失效，请重新登录", 401)

    # 未绑定验证器不允许进入业务页；即使会话是绑定前创建的，也在这里兜底。
    if not admin.totp_bound:
        raise AppError(
            "TOTP_NOT_BOUND",
            "尚未绑定验证器，请先完成绑定",
            403,
            details={"setup_required": True},
        )
    return admin, session


async def revoke_admin_session(db: AsyncSession, session: AdminSession) -> None:
    """撤销后台会话（退出登录）。"""
    if session.revoked_at is None:
        session.revoked_at = utc_now()


async def get_admin_by_email(db: AsyncSession, email: str) -> AdminUser | None:
    """按邮箱查管理员。"""
    return await db.scalar(
        select(AdminUser).where(AdminUser.email == email.strip().lower())
    )


async def setup_totp(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    ip_hash: str,
    request_id: str,
) -> tuple[str, str]:
    """首次绑定验证器：生成密钥并返回 otpauth 链接。

    只允许“尚未绑定”的账号调用；已绑定的账号要走“更换验证器”流程（M6）。
    调用后密钥立即入库，但 totp_bound 仍为 false，直到用户提交正确的 6 位码。
    """
    admin = await get_admin_by_email(db, email)
    if admin is None:
        raise _invalid_credentials()

    if admin.status != "active":
        raise AppError("ACCOUNT_DISABLED", "该账号已被停用，请联系管理员", 403)
    _check_locked(admin)
    await _verify_password_or_fail(
        db,
        admin,
        password,
        action="admin.totp_setup",
        ip_hash=ip_hash,
        request_id=request_id,
    )

    if admin.totp_bound:
        raise AppError("TOTP_ALREADY_BOUND", "验证器已绑定，无需重复设置", 409)

    secret = generate_totp_secret()
    admin.totp_secret = secret
    uri = totp_provisioning_uri(secret, admin.email)

    write_audit(
        db,
        action="admin.totp_setup",
        admin_id=admin.admin_id,
        ip_hash=ip_hash,
        result="success",
        request_id=request_id,
    )
    await db.commit()
    return secret, uri


async def bind_totp(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    code: str,
    ip_hash: str,
    request_id: str,
) -> list[str]:
    """确认绑定验证器，并生成 10 个一次性恢复码。

    恢复码用于手机丢失、验证器卸载时登录；每个只能用一次。
    返回值是明文恢复码，只在这里出现一次，数据库只存哈希。
    """
    admin = await get_admin_by_email(db, email)
    if admin is None:
        raise _invalid_credentials()

    if admin.status != "active":
        raise AppError("ACCOUNT_DISABLED", "该账号已被停用，请联系管理员", 403)
    _check_locked(admin)
    await _verify_password_or_fail(
        db,
        admin,
        password,
        action="admin.totp_bind",
        ip_hash=ip_hash,
        request_id=request_id,
    )

    if admin.totp_bound:
        raise AppError("TOTP_ALREADY_BOUND", "验证器已绑定，无需重复设置", 409)
    if not admin.totp_secret:
        raise AppError("TOTP_SETUP_REQUIRED", "请先获取验证器密钥", 400)

    if not verify_totp(admin.totp_secret, code):
        await _register_failure(
            db,
            admin=admin,
            action="admin.totp_bind",
            ip_hash=ip_hash,
            request_id=request_id,
        )

    admin.totp_bound = True
    admin.failed_count = 0
    admin.locked_until = None

    plain_codes = [generate_recovery_code() for _ in range(10)]
    for plain_code in plain_codes:
        db.add(
            AdminRecoveryCode(
                admin_id=admin.admin_id,
                # 恢复码同样只存哈希，数据库泄露也拿不到可用码。
                code_hash=hash_token(f"recovery:{plain_code}"),
            )
        )

    write_audit(
        db,
        action="admin.totp_bind",
        admin_id=admin.admin_id,
        ip_hash=ip_hash,
        result="success",
        request_id=request_id,
    )
    await db.commit()
    return plain_codes


async def list_audit_logs(
    db: AsyncSession,
    *,
    limit: int,
    offset: int,
    action: str | None = None,
    action_prefix: str | None = None,
    admin_id: uuid.UUID | None = None,
    result: str | None = None,
    target_type: str | None = None,
    created_from=None,
    created_to=None,
) -> tuple[list[AuditLog], int]:
    """分页查询审计日志，按时间倒序。

    action 用于精确筛选（例如 admin.login）；
    action_prefix 用于按模块筛选（例如 ai.threshold 能查阈值相关全部动作）。
    两者同时存在时都要满足，便于从“模块”下钻到“具体动作”。
    """
    conditions = []
    if action:
        conditions.append(AuditLog.action == action)
    if action_prefix:
        conditions.append(AuditLog.action.like(f"{action_prefix}%"))
    if admin_id:
        conditions.append(AuditLog.admin_id == admin_id)
    if result in {"success", "failure"}:
        conditions.append(AuditLog.result == result)
    if target_type:
        conditions.append(AuditLog.target_type == target_type)
    if created_from:
        conditions.append(AuditLog.created_at >= created_from)
    if created_to:
        conditions.append(AuditLog.created_at <= created_to)

    total = await db.scalar(
        select(func.count()).select_from(AuditLog).where(*conditions)
    )
    items = (
        await db.scalars(
            select(AuditLog)
            .where(*conditions)
            .order_by(AuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return list(items), int(total or 0)
