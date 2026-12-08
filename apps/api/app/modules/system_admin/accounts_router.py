"""后台账号与权限接口（A-15）。

接口清单（前缀 /api/admin/v1/system）：
- GET   /admins                         后台账号列表
- POST  /admins                         创建账号
- PATCH /admins/{admin_id}              修改资料/角色/状态
- POST  /admins/{admin_id}/reset-password 重置密码（返回一次性临时密码）
- POST  /admins/{admin_id}/reset-totp   重置验证器
- GET   /admin-sessions                 在线会话
- POST  /admin-sessions/{id}/revoke     强制下线

全部接口仅管理员可访问。其他角色即使知道地址也会被 403 拦截并写审计。
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.session import get_db
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.dependencies import AdminContext, require_roles
from app.modules.admin_utils import operator_name
from app.modules.system_admin import accounts_service as service
from app.modules.system_admin.schemas import AdminCreateRequest, AdminUpdateRequest

settings = get_settings()

accounts_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/system",
    tags=["admin-accounts"],
)


@accounts_router.get("/admins")
async def list_admins(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles("admin")),
) -> dict:
    """后台账号列表。"""
    return {"items": await service.list_admins(db)}


@accounts_router.post("/admins")
async def create_admin(
    payload: AdminCreateRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """创建后台账号。不开放自助注册，只能在这里创建。"""
    admin = await service.create_admin(
        db,
        email=str(payload.email),
        display_name=payload.display_name,
        role=payload.role,
        password=payload.password,
    )
    write_audit(
        db,
        action="admin.account_create",
        admin_id=ctx.admin.admin_id,
        target_type="admin_user",
        target_id=str(admin.admin_id),
        after_value={
            "email": admin.email,
            "role": admin.role,
            "operator": operator_name(ctx),
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return service.admin_to_public(admin)


@accounts_router.patch("/admins/{admin_id}")
async def update_admin(
    admin_id: UUID,
    payload: AdminUpdateRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """修改账号资料、角色或状态。"""
    admin, before = await service.update_admin(
        db,
        admin_id=admin_id,
        current_admin_id=ctx.admin.admin_id,
        display_name=payload.display_name,
        role=payload.role,
        status=payload.status,
    )
    write_audit(
        db,
        action="admin.account_update",
        admin_id=ctx.admin.admin_id,
        target_type="admin_user",
        target_id=str(admin_id),
        before_value=before,
        after_value={
            "display_name": admin.display_name,
            "role": admin.role,
            "status": admin.status,
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return service.admin_to_public(admin)


@accounts_router.post("/admins/{admin_id}/reset-password")
async def reset_password(
    admin_id: UUID,
    request: Request,
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """重置密码。

    临时密码只在本响应里返回一次，审计只记录“发生了重置”，绝不记录密码本身。
    """
    admin, temp_password = await service.reset_password(db, admin_id)
    write_audit(
        db,
        action="admin.password_reset",
        admin_id=ctx.admin.admin_id,
        target_type="admin_user",
        target_id=str(admin_id),
        after_value={"operator": operator_name(ctx), "sessions_revoked": True},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {"admin_id": str(admin.admin_id), "temporary_password": temp_password}


@accounts_router.post("/admins/{admin_id}/reset-totp")
async def reset_totp(
    admin_id: UUID,
    request: Request,
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """重置验证器。重置后该账号下次登录需要重新绑定。"""
    admin = await service.reset_totp(db, admin_id)
    write_audit(
        db,
        action="admin.totp_reset",
        admin_id=ctx.admin.admin_id,
        target_type="admin_user",
        target_id=str(admin_id),
        after_value={"totp_bound": False, "sessions_revoked": True},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {"admin_id": str(admin.admin_id), "totp_bound": admin.totp_bound}


@accounts_router.get("/admin-sessions")
async def list_sessions(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles("admin")),
) -> dict:
    """查看当前在线的后台会话。"""
    return {"items": await service.list_sessions(db)}


@accounts_router.post("/admin-sessions/{session_id}/revoke")
async def revoke_session(
    session_id: UUID,
    request: Request,
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """强制下线一个会话。"""
    session = await service.force_logout(db, session_id)
    write_audit(
        db,
        action="admin.session_revoke",
        admin_id=ctx.admin.admin_id,
        target_type="admin_session",
        target_id=str(session_id),
        after_value={"revoked_at": str(session.revoked_at)},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {"session_id": str(session_id), "revoked": True}
