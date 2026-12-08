"""用户管理接口（A-20）。

接口清单（前缀 /api/admin/v1/users）：
- GET  /overview                 顶部指标
- GET  /                         用户列表（邮箱默认脱敏）
- GET  /export                   CSV 导出
- GET  /{user_id}                用户详情
- POST /{user_id}/reveal-email   二次确认后查看完整邮箱（写审计）
- POST /{user_id}/status         禁用 / 恢复
- POST /{user_id}/delete         申请删除（异步清理）

权限：
- 列表、详情、禁用、删除：管理员、客服/运营；
- 导出、完整邮箱：管理员（减少批量带离数据的入口）。

本机数据边界：
所有统计只覆盖云端微信消息。本机新增内容不在数据库里，
接口返回的 note 会明确提示这一点，避免运营误判用户数据规模。
"""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.csv_export import csv_response
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.session import get_db
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.dependencies import AdminContext, require_roles
from app.modules.admin_utils import operator_name, parse_date
from app.modules.governance import user_admin_service as service
from app.modules.governance.schemas import UserDeleteRequest, UserStatusRequest

settings = get_settings()

user_admin_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/users",
    tags=["admin-users"],
)

READ_ROLES = ("support", "admin")
WRITE_ROLES = ("support", "admin")
EXPORT_ROLES = ("admin",)


@user_admin_router.get("/overview")
async def users_overview(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """用户管理顶部指标。"""
    return await service.overview(db)


@user_admin_router.get("/export")
async def export_users(
    request: Request,
    ctx: AdminContext = Depends(require_roles(*EXPORT_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """导出用户报表（邮箱仍脱敏）。"""
    rows = await service.export_rows(db)
    write_audit(
        db,
        action="user.export",
        admin_id=ctx.admin.admin_id,
        target_type="dataset",
        target_id="users",
        after_value={"row_count": len(rows)},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return csv_response(
        filename="用户列表.csv",
        headers=[
            "邮箱（脱敏）",
            "昵称",
            "账号状态",
            "注册时间",
            "上次登录",
            "登录间隔（秒）",
            "登录次数",
            "云端消息数",
            "分类数",
            "微信状态",
        ],
        rows=rows,
    )


@user_admin_router.get("")
async def list_users(
    status: str | None = Query(default=None, pattern=r"^(active|disabled|deleting|deleted)$"),
    wechat_status: str | None = Query(default=None, max_length=20),
    created_from: str | None = Query(default=None),
    created_to: str | None = Query(default=None),
    last_login_from: str | None = Query(default=None),
    last_login_to: str | None = Query(default=None),
    login_min: int | None = Query(default=None, ge=0),
    login_max: int | None = Query(default=None, ge=0),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """分页查询用户。

    created_to / last_login_to 如果只传日期，会自动包含当天 23:59:59，
    避免运营选择“截止 12 月 5 日”却查不到 5 日当天的数据。
    """
    items, total = await service.list_users(
        db,
        status=status,
        wechat_status=wechat_status,
        created_from=parse_date(created_from),
        created_to=parse_date(created_to, end_of_day=True),
        last_login_from=parse_date(last_login_from),
        last_login_to=parse_date(last_login_to, end_of_day=True),
        login_min=login_min,
        login_max=login_max,
        q=q,
        limit=limit,
        offset=offset,
    )
    return {"items": items, "total": total}


@user_admin_router.get("/{user_id}")
async def user_detail(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """用户详情。邮箱仍脱敏，完整邮箱需单独调用 reveal-email。"""
    return await service.user_detail(db, user_id)


@user_admin_router.post("/{user_id}/reveal-email")
async def reveal_email(
    user_id: UUID,
    request: Request,
    # 完整邮箱是个人敏感信息，只允许管理员查看；
    # 客服/运营在列表与详情里只能看到脱敏邮箱。
    ctx: AdminContext = Depends(require_roles(*EXPORT_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """查看完整邮箱。

    这是敏感操作：先查邮箱，再写审计，最后统一提交。
    如果审计写不进去，整个事务回滚，邮箱也不会返回给前端。
    """
    email = await service.reveal_email(db, user_id)
    write_audit(
        db,
        action="user.email_reveal",
        admin_id=ctx.admin.admin_id,
        target_type="user",
        target_id=str(user_id),
        after_value={"operator": operator_name(ctx)},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {"user_id": str(user_id), "email": email}


@user_admin_router.post("/{user_id}/status")
async def change_user_status(
    user_id: UUID,
    payload: UserStatusRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """禁用或恢复用户。禁用会同时撤销该用户全部移动端会话。"""
    result = await service.set_user_status(db, user_id, payload.action)
    write_audit(
        db,
        action=f"user.{payload.action}",
        admin_id=ctx.admin.admin_id,
        target_type="user",
        target_id=str(user_id),
        before_value={"status": result["before"]},
        after_value={"status": result["after"]},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return result


@user_admin_router.post("/{user_id}/delete")
async def delete_user(
    user_id: UUID,
    payload: UserDeleteRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """申请删除用户。

    流程：
    1. 校验完整邮箱；
    2. 状态改成 deleting，写审计，提交事务；
    3. 响应返回“已受理”；
    4. 后台任务再物理清理数据，完成后状态变 deleted。

    为什么第 4 步不在这里直接做：
    附件文件删除可能耗时几十秒，放在请求里会让后台页面一直转圈，
    还可能因为请求超时被浏览器中断，留下“删了一半”的状态。
    """
    result = await service.request_delete(
        db,
        user_id,
        payload.confirm_email,
        str(ctx.admin.admin_id),
    )
    write_audit(
        db,
        action="user.delete.requested",
        admin_id=ctx.admin.admin_id,
        target_type="user",
        target_id=str(user_id),
        after_value={
            "operator": operator_name(ctx),
            "impact": result["impact"],
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()

    # 事务提交后再投递后台任务，确保任务能读到 deleting 状态。
    background_tasks.add_task(service.purge_user_data, user_id)
    return result
