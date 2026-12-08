"""后台账号、角色与会话管理（A-15）。

后台账号和普通用户账号是两套体系：
- 普通用户：邮箱验证码登录，数量多，权限只有自己的数据；
- 后台管理员：密码 + TOTP 双因素，数量少，权限能影响所有用户。

本文件负责后者的“创建、禁用、重置密码、重置验证器、强制下线”。
三条安全规则：
1. 不开放自助注册，只能由管理员在后台创建；
2. 管理员不能禁用自己、不能修改自己的角色，避免把自己锁在门外；
3. 禁用、重置密码、重置验证器都会撤销全部会话，
   否则旧令牌在有效期内仍然能用，“禁用”和“重置”就失去意义。
"""

import secrets
import string
import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import hash_password, utc_now
from app.db.models import AdminUser
from app.db.models_auth import (
    AdminPasswordHistory,
    AdminRecoveryCode,
    AdminSession,
)
from app.db.models_ops import AdminApiKey
from app.modules.admin_auth.service import ADMIN_ROLES

# 临时密码字符集：去掉 0/O、1/l/I 这类容易看错的字符，
# 因为管理员需要把临时密码口头或截图转交给同事。
_TEMP_PASSWORD_ALPHABET = (
    "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")
    + "!@#$%"
)


def generate_temp_password(length: int = 16) -> str:
    """生成一次性临时密码。"""
    return "".join(secrets.choice(_TEMP_PASSWORD_ALPHABET) for _ in range(length))


def _active_session_count_subquery():
    """每个管理员当前有效会话数。"""
    return (
        select(func.count())
        .select_from(AdminSession)
        .where(
            AdminSession.admin_id == AdminUser.admin_id,
            AdminSession.revoked_at.is_(None),
            AdminSession.expires_at > utc_now(),
        )
        .scalar_subquery()
    )


def admin_to_public(admin: AdminUser, active_sessions: int = 0) -> dict:
    """把管理员行转成前端结构。不返回密码哈希与 TOTP 密钥。"""
    return {
        "admin_id": str(admin.admin_id),
        "email": admin.email,
        "display_name": admin.display_name,
        "role": admin.role,
        "status": admin.status,
        "totp_bound": admin.totp_bound,
        "last_login_at": admin.last_login_at,
        "created_at": admin.created_at,
        "active_sessions": active_sessions,
    }


async def list_admins(db: AsyncSession) -> list[dict]:
    """列出全部后台账号。"""
    session_count = _active_session_count_subquery().label("active_sessions")
    rows = (
        await db.execute(select(AdminUser, session_count).order_by(AdminUser.created_at))
    ).all()
    return [admin_to_public(admin, int(count or 0)) for admin, count in rows]


async def create_admin(
    db: AsyncSession,
    *,
    email: str,
    display_name: str | None,
    role: str,
    password: str,
) -> AdminUser:
    """创建后台账号。"""
    if role not in ADMIN_ROLES:
        raise AppError("ADMIN_ROLE_INVALID", "角色不合法", 400)
    if len(password) < 12:
        raise AppError("ADMIN_PASSWORD_WEAK", "密码至少 12 位", 400)

    normalized_email = email.strip().lower()
    exists = await db.scalar(
        select(AdminUser).where(AdminUser.email == normalized_email)
    )
    if exists is not None:
        raise AppError("ADMIN_EMAIL_DUPLICATE", "该邮箱已存在后台账号", 409)

    password_hash = hash_password(password)
    admin = AdminUser(
        email=normalized_email,
        display_name=display_name.strip() if display_name else None,
        password_hash=password_hash,
        role=role,
        status="active",
        totp_bound=False,
    )
    db.add(admin)
    await db.flush()
    # 初始密码也写入历史：以后改密码时不能改回初始密码。
    db.add(AdminPasswordHistory(admin_id=admin.admin_id, password_hash=password_hash))
    await db.flush()
    return admin


async def update_admin(
    db: AsyncSession,
    *,
    admin_id: uuid.UUID,
    current_admin_id: uuid.UUID,
    display_name: str | None,
    role: str | None,
    status: str | None,
) -> tuple[AdminUser, dict]:
    """修改账号资料、角色或状态。"""
    admin = await db.get(AdminUser, admin_id, with_for_update=True)
    if admin is None:
        raise AppError("ADMIN_NOT_FOUND", "后台账号不存在", 404)
    if admin_id == current_admin_id:
        if role is not None and role != admin.role:
            raise AppError("ADMIN_SELF_ROLE", "不能修改自己的角色", 409)
        if status == "disabled":
            raise AppError("ADMIN_SELF_DISABLE", "不能禁用自己的账号", 409)

    before = {"display_name": admin.display_name, "role": admin.role, "status": admin.status}

    if display_name is not None:
        admin.display_name = display_name.strip() or None
    if role is not None:
        if role not in ADMIN_ROLES:
            raise AppError("ADMIN_ROLE_INVALID", "角色不合法", 400)
        admin.role = role
    if status is not None:
        admin.status = status
        if status == "disabled":
            await revoke_all_sessions(db, admin_id)
            # 禁用离职账号时，把它创建的 API Key 一起撤销，
            # 避免人已经离开、脚本还能继续调用后台接口。
            await db.execute(
                update(AdminApiKey)
                .where(
                    AdminApiKey.created_by.in_(
                        [value for value in (admin.email, admin.display_name) if value]
                    ),
                    AdminApiKey.revoked_at.is_(None),
                )
                .values(revoked_at=utc_now())
            )

    await db.flush()
    return admin, before


async def revoke_all_sessions(db: AsyncSession, admin_id: uuid.UUID) -> int:
    """撤销某个管理员的全部有效会话。"""
    result = await db.execute(
        update(AdminSession)
        .where(AdminSession.admin_id == admin_id, AdminSession.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )
    # 运行时对象是 CursorResult，有 rowcount；类型标注写的是通用 Result，mypy 看不到。
    return int(getattr(result, "rowcount", 0) or 0)


async def reset_password(db: AsyncSession, admin_id: uuid.UUID) -> tuple[AdminUser, str]:
    """重置密码：生成临时密码、记录旧哈希、撤销全部会话。"""
    admin = await db.get(AdminUser, admin_id, with_for_update=True)
    if admin is None:
        raise AppError("ADMIN_NOT_FOUND", "后台账号不存在", 404)

    old_hash = admin.password_hash
    temp_password = generate_temp_password()
    admin.password_hash = hash_password(temp_password)
    db.add(AdminPasswordHistory(admin_id=admin.admin_id, password_hash=old_hash))
    await revoke_all_sessions(db, admin_id)
    await db.flush()
    return admin, temp_password


async def reset_totp(db: AsyncSession, admin_id: uuid.UUID) -> AdminUser:
    """重置验证器：清除绑定、删除旧恢复码、撤销全部会话。

    重置后管理员下次登录会进入绑定向导，重新生成新的恢复码。
    """
    admin = await db.get(AdminUser, admin_id, with_for_update=True)
    if admin is None:
        raise AppError("ADMIN_NOT_FOUND", "后台账号不存在", 404)

    admin.totp_secret = None
    admin.totp_bound = False
    await db.execute(
        delete(AdminRecoveryCode).where(AdminRecoveryCode.admin_id == admin_id)
    )
    await revoke_all_sessions(db, admin_id)
    await db.flush()
    return admin


async def list_sessions(db: AsyncSession) -> list[dict]:
    """查看当前在线的后台会话。"""
    rows = (
        await db.execute(
            select(AdminSession, AdminUser.email, AdminUser.display_name)
            .join(AdminUser, AdminUser.admin_id == AdminSession.admin_id)
            .where(
                AdminSession.revoked_at.is_(None),
                AdminSession.expires_at > utc_now(),
            )
            .order_by(AdminSession.created_at.desc())
            .limit(200)
        )
    ).all()
    return [
        {
            "session_id": str(session.session_id),
            "admin_id": str(session.admin_id),
            "admin_email": email,
            "admin_name": display_name,
            "ip_hash": session.ip_hash,
            "user_agent": session.user_agent,
            "created_at": session.created_at,
            "expires_at": session.expires_at,
        }
        for session, email, display_name in rows
    ]


async def force_logout(db: AsyncSession, session_id: uuid.UUID) -> AdminSession:
    """强制下线一个后台会话。"""
    session = await db.get(AdminSession, session_id)
    if session is None:
        raise AppError("ADMIN_SESSION_NOT_FOUND", "会话不存在", 404)
    if session.revoked_at is not None:
        raise AppError("ADMIN_SESSION_REVOKED", "会话已失效", 409)
    session.revoked_at = utc_now()
    await db.flush()
    return session
