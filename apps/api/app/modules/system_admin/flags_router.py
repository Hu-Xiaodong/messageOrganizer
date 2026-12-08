"""功能开关与灰度接口（A-13）。

接口清单（前缀 /api/admin/v1/system/flags）：
- GET   /                  开关列表与影响人数
- PATCH /{flag_key}        修改状态或灰度
- GET   /{flag_key}/evaluate 判断某个用户是否命中（用于测试与客户端配置）

权限：
- 读取：所有后台角色；
- 修改：产品、管理员。算法可以看，但不能直接改产品开关。
"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.session import get_db
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.dependencies import AdminContext, require_roles
from app.modules.admin_utils import operator_name
from app.modules.system_admin import flags_service as service
from app.modules.system_admin.schemas import FlagUpdateRequest

settings = get_settings()

flags_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/system/flags",
    tags=["admin-flags"],
)

READ_ROLES = ("product", "algorithm", "support", "data", "admin")
WRITE_ROLES = ("product", "admin")


@flags_router.get("")
async def list_flags(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """开关列表。"""
    return await service.list_flags(db)


@flags_router.get("/{flag_key}/evaluate")
async def evaluate_flag(
    flag_key: str,
    subject_id: str = Query(min_length=1, max_length=64),
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """判断某个用户是否命中开关（分桶结果稳定）。"""
    return await service.evaluate_flag(db, flag_key, subject_id)


@flags_router.patch("/{flag_key}")
async def update_flag(
    flag_key: str,
    payload: FlagUpdateRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """修改开关状态或灰度比例，并把前后值写入审计。"""
    result = await service.update_flag(
        db,
        flag_key=flag_key,
        enabled=payload.enabled,
        rollout_percent=payload.rollout_percent,
        confirm=payload.confirm,
        operator=operator_name(ctx),
    )
    write_audit(
        db,
        action="feature_flag.update",
        admin_id=ctx.admin.admin_id,
        target_type="feature_flag",
        target_id=flag_key,
        before_value=result["before"],
        after_value=result["after"],
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return result["flag"]
