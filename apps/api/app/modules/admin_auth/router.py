"""后台账号接口。

接口清单（前缀 /api/admin/v1）：
- POST /auth/login        密码 + TOTP 登录
- POST /auth/totp/setup   首次获取验证器密钥
- POST /auth/totp/bind    确认绑定并领取恢复码
- GET  /auth/me           获取当前管理员信息
- POST /auth/logout       退出登录
- GET  /audit-logs        审计日志（仅 admin 角色）

为什么后台接口用独立前缀 /api/admin/v1：
移动端和后台的鉴权方式、限流策略、权限模型完全不同。
路径分开后，Nginx 可以单独限制后台只允许公司网络访问。
"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.csv_export import csv_response
from app.core.errors import AppError
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.models import AdminUser
from app.db.session import get_db
from app.modules.admin_auth import service
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.dependencies import (
    AdminContext,
    get_admin_context,
    parse_uuid,
    require_roles,
)
from app.modules.admin_auth.schemas import (
    AdminLoginRequest,
    AdminLoginResponse,
    AdminLogoutResponse,
    AdminOut,
    AuditLogListResponse,
    AuditLogOut,
    TotpBindRequest,
    TotpBindResponse,
    TotpSetupRequest,
    TotpSetupResponse,
)
from app.modules.admin_utils import parse_date

settings = get_settings()

admin_auth_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/auth",
    tags=["admin-auth"],
)
admin_audit_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/audit-logs",
    tags=["admin-audit"],
)


@admin_auth_router.post("/login", response_model=AdminLoginResponse)
async def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AdminLoginResponse:
    """后台登录。

    未绑定验证器的账号会被拒绝，并提示先完成绑定。
    账号不存在时统一返回 401，且与“密码错误”使用同一个错误码，
    防止攻击者通过响应差异枚举出有效邮箱。
    """
    try:
        token, session, admin = await service.authenticate_admin(
            db,
            email=str(payload.email),
            password=payload.password,
            totp_code=payload.totp_code,
            ip_hash=hash_ip(get_client_ip(request)),
            request_id=get_request_id(request),
            user_agent=request.headers.get("user-agent"),
        )
    except service.AdminNotFoundError:
        raise AppError("INVALID_CREDENTIALS", "邮箱或密码错误", 401) from None
    return AdminLoginResponse(
        token=token,
        expires_at=session.expires_at,
        admin=AdminOut.model_validate(admin),
    )


@admin_auth_router.post("/totp/setup", response_model=TotpSetupResponse)
async def setup_totp(
    payload: TotpSetupRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TotpSetupResponse:
    """首次绑定验证器：获取密钥与二维码链接。

    注意：这个接口返回的 secret 等价于第二把钥匙，
    只应展示给本人，不能写日志、不能存到浏览器本地存储。
    """
    secret, uri = await service.setup_totp(
        db,
        email=str(payload.email),
        password=payload.password,
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    return TotpSetupResponse(secret=secret, otpauth_uri=uri)


@admin_auth_router.post("/totp/bind", response_model=TotpBindResponse)
async def bind_totp(
    payload: TotpBindRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TotpBindResponse:
    """确认绑定验证器，返回 10 个一次性恢复码。

    恢复码只返回这一次，请让用户离线保存（打印或存进密码管理器）。
    """
    recovery_codes = await service.bind_totp(
        db,
        email=str(payload.email),
        password=payload.password,
        code=payload.code,
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    return TotpBindResponse(recovery_codes=recovery_codes)


@admin_auth_router.get("/me", response_model=AdminOut)
async def admin_me(
    ctx: AdminContext = Depends(get_admin_context),
) -> AdminOut:
    """返回当前管理员信息，前端用它渲染昵称与权限菜单。"""
    return AdminOut.model_validate(ctx.admin)


@admin_auth_router.post("/logout", response_model=AdminLogoutResponse)
async def admin_logout(
    request: Request,
    ctx: AdminContext = Depends(get_admin_context),
    db: AsyncSession = Depends(get_db),
) -> AdminLogoutResponse:
    """退出后台登录。"""
    await service.revoke_admin_session(db, ctx.session)
    write_audit(
        db,
        action="admin.logout",
        admin_id=ctx.admin.admin_id,
        ip_hash=hash_ip(get_client_ip(request)),
        result="success",
        request_id=get_request_id(request),
    )
    await db.commit()
    return AdminLogoutResponse(revoked=True)


async def _audit_response(db: AsyncSession, items) -> list[AuditLogOut]:
    """把审计行转成响应，并补上操作人邮箱。

    为什么不在 SQL 里 JOIN：
    审计表允许 admin_id 为空（系统任务、登录失败），
    用 LEFT JOIN 当然可以，但这里每次最多 100 行，
    单独查一次管理员表更直观，也不会影响审计查询本身的索引选择。
    """
    admin_ids = {item.admin_id for item in items if item.admin_id is not None}
    emails: dict = {}
    if admin_ids:
        rows = await db.execute(
            select(AdminUser.admin_id, AdminUser.email).where(
                AdminUser.admin_id.in_(admin_ids)
            )
        )
        emails = {admin_id: email for admin_id, email in rows.all()}
    return [
        AuditLogOut(
            audit_id=item.audit_id,
            admin_id=item.admin_id,
            admin_email=emails.get(item.admin_id),
            action=item.action,
            target_type=item.target_type,
            target_id=item.target_id,
            before_value=item.before_value,
            after_value=item.after_value,
            ip_hash=item.ip_hash,
            result=item.result,
            request_id=item.request_id,
            created_at=item.created_at,
        )
        for item in items
    ]


@admin_audit_router.get("", response_model=AuditLogListResponse)
async def list_audit_logs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None, max_length=64),
    action_prefix: str | None = Query(default=None, max_length=64),
    admin_id: str | None = Query(default=None),
    result: str | None = Query(default=None, pattern=r"^(success|failure)$"),
    target_type: str | None = Query(default=None, max_length=32),
    created_from: str | None = Query(default=None),
    created_to: str | None = Query(default=None),
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    """查看审计日志，只有 admin 角色可访问。

    支持按动作前缀、操作人、结果、对象类型、时间范围筛选，
    审计页可以先用 action_prefix=ai.threshold 看整个模块，再点具体动作下钻。
    """
    items, total = await service.list_audit_logs(
        db,
        limit=limit,
        offset=offset,
        action=action,
        action_prefix=action_prefix,
        admin_id=parse_uuid(admin_id),
        result=result,
        target_type=target_type,
        created_from=parse_date(created_from),
        created_to=parse_date(created_to, end_of_day=True),
    )
    return AuditLogListResponse(
        items=await _audit_response(db, items),
        total=total,
    )


@admin_audit_router.get("/export")
async def export_audit_logs(
    request: Request,
    action_prefix: str | None = Query(default=None, max_length=64),
    result: str | None = Query(default=None, pattern=r"^(success|failure)$"),
    created_from: str | None = Query(default=None),
    created_to: str | None = Query(default=None),
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    """导出审计日志 CSV（最多 5000 行）。

    审计导出本身也必须留痕：谁导出了审计数据，同样写一条审计。
    """
    items, _total = await service.list_audit_logs(
        db,
        limit=5000,
        offset=0,
        action_prefix=action_prefix,
        result=result,
        created_from=parse_date(created_from),
        created_to=parse_date(created_to, end_of_day=True),
    )
    rows = [
        [
            item.created_at,
            item.admin_id,
            item.action,
            item.target_type,
            item.target_id,
            item.result,
            item.before_value,
            item.after_value,
            item.ip_hash,
            item.request_id,
        ]
        for item in items
    ]
    write_audit(
        db,
        action="audit.export",
        admin_id=ctx.admin.admin_id,
        target_type="dataset",
        target_id="audit_logs",
        after_value={"row_count": len(rows)},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return csv_response(
        filename="变更审计.csv",
        headers=[
            "时间",
            "操作人 ID",
            "动作",
            "对象类型",
            "对象 ID",
            "结果",
            "变更前",
            "变更后",
            "IP 哈希",
            "请求 ID",
        ],
        rows=rows,
    )
