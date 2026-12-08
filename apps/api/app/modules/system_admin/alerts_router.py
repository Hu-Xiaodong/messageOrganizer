"""告警与值班接口（A-14）。

接口清单（前缀 /api/admin/v1/system/alerts）：
- GET  /                  规则状态、最近告警、值班表
- POST /evaluate          立即执行规则检查并生成事件
- POST /{alert_id}/ack    认领告警
- POST /{alert_id}/resolve 标记解决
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
from app.modules.system_admin import alerts_service as service

settings = get_settings()

alerts_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/system/alerts",
    tags=["admin-alerts"],
)

READ_ROLES = ("product", "algorithm", "support", "data", "admin")
EVALUATE_ROLES = ("product", "algorithm", "admin")


@alerts_router.get("")
async def list_alerts(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """告警规则实时状态、最近事件与值班联系人。"""
    return await service.list_alerts(db)


@alerts_router.post("/evaluate")
async def evaluate_alerts(
    request: Request,
    ctx: AdminContext = Depends(require_roles(*EVALUATE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """立即检查所有规则。命中的规则会写入告警事件（1 小时内去重）。"""
    result = await service.evaluate_and_record(db)
    write_audit(
        db,
        action="alert.evaluate",
        admin_id=ctx.admin.admin_id,
        target_type="alert",
        target_id="rules",
        after_value={"created": result["created"]},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return result


@alerts_router.post("/{alert_id}/ack")
async def acknowledge_alert(
    alert_id: int,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """认领告警，表示已经有人开始处理。"""
    event = await service.acknowledge(db, alert_id, operator_name(ctx))
    write_audit(
        db,
        action="alert.acknowledge",
        admin_id=ctx.admin.admin_id,
        target_type="alert",
        target_id=str(alert_id),
        after_value={"status": event.status},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {"alert_id": alert_id, "status": event.status}


@alerts_router.post("/{alert_id}/resolve")
async def resolve_alert(
    alert_id: int,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """标记告警已解决。"""
    event = await service.resolve(db, alert_id)
    write_audit(
        db,
        action="alert.resolve",
        admin_id=ctx.admin.admin_id,
        target_type="alert",
        target_id=str(alert_id),
        after_value={"status": event.status},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {"alert_id": alert_id, "status": event.status}
