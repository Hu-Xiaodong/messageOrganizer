"""系统健康与帮助接口（A-18、A-19）。

- GET   /api/admin/v1/system/health       依赖、队列、配置、版本
- GET   /api/admin/v1/system/help         操作手册、生产配置、值班、反馈
- PATCH /api/admin/v1/system/feedback/{id} 更新反馈状态
"""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.session import get_db
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.dependencies import AdminContext, require_roles
from app.modules.admin_utils import operator_name
from app.modules.system_admin import health_service, help_service
from app.modules.system_admin.schemas import FeedbackStatusRequest

settings = get_settings()

system_info_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/system",
    tags=["admin-system"],
)

READ_ROLES = ("product", "algorithm", "support", "data", "admin")
FEEDBACK_ROLES = ("support", "admin")


@system_info_router.get("/health")
async def system_health(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """系统健康。所有角色都可以看，便于发现问题后快速判断影响范围。"""
    return await health_service.health(db)


@system_info_router.get("/help")
async def system_help(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """帮助与支持。"""
    return await help_service.help_content(db)


@system_info_router.patch("/feedback/{feedback_id}")
async def update_feedback(
    feedback_id: int,
    payload: FeedbackStatusRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*FEEDBACK_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """更新用户反馈处理状态。"""
    row = await help_service.update_feedback(
        db, feedback_id, payload.status, operator_name(ctx)
    )
    write_audit(
        db,
        action="feedback.update",
        admin_id=ctx.admin.admin_id,
        target_type="feedback",
        target_id=str(feedback_id),
        after_value={"status": row.status, "handled_by": row.handled_by},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {"feedback_id": feedback_id, "status": row.status}
