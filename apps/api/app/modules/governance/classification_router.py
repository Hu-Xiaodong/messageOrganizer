"""分类治理接口（A-10）。

接口清单（前缀 /api/admin/v1/classification）：
- GET  /overview              分类总览 + 实时预警
- GET  /topics                分类列表（名称、来源、条数、改判率）
- GET  /growth                近 30 天分类增长
- GET  /suggestions           命名问题、合并建议、孤儿分类
- POST /topics/{id}/archive   归档单个孤儿分类
- POST /topics/archive-orphans 批量归档
- POST /merge                 合并两个分类
- GET  /export                CSV 导出

权限（对照 PRD 附录 D）：
- 产品：可读写；
- 算法：只读；
- 客服/运营：只读；
- 数据：只读；
- 管理员：可读写。
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.csv_export import csv_response
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.session import get_db
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.dependencies import AdminContext, require_roles
from app.modules.governance import classification_service as service
from app.modules.governance.schemas import TopicMergeRequest

settings = get_settings()

classification_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/classification",
    tags=["admin-classification"],
)

READ_ROLES = ("product", "algorithm", "support", "data", "admin")
WRITE_ROLES = ("product", "admin")


@classification_router.get("/overview")
async def classification_overview(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """分类总览与实时预警。"""
    data = await service.overview(db)
    data["warnings"] = await service.warnings(db)
    return data


@classification_router.get("/topics")
async def list_topics(
    q: str | None = Query(default=None, max_length=40),
    origin: str | None = Query(default=None, pattern=r"^(ai|manual)$"),
    status: str | None = Query(default="active", pattern=r"^(active|archived|all)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """分页查询分类。"""
    items, total = await service.list_topics(
        db, q=q, origin=origin, status=status, limit=limit, offset=offset
    )
    return {"items": items, "total": total}


@classification_router.get("/growth")
async def classification_growth(
    days: int = Query(default=30, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """近 N 天分类增长曲线。"""
    return await service.growth(db, days=days)


@classification_router.get("/suggestions")
async def classification_suggestions(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """命名问题、合并建议、孤儿分类。"""
    return await service.suggestions(db)


@classification_router.post("/topics/{topic_id}/archive")
async def archive_topic(
    topic_id: UUID,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """归档一个没有消息的孤儿分类。"""
    result = await service.archive_topic(db, topic_id)
    write_audit(
        db,
        action="classification.archive",
        admin_id=ctx.admin.admin_id,
        target_type="topic",
        target_id=str(topic_id),
        after_value=result,
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return result


@classification_router.post("/topics/archive-orphans")
async def archive_orphans(
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """批量归档所有孤儿分类。"""
    result = await service.archive_orphans(db)
    write_audit(
        db,
        action="classification.archive_orphans",
        admin_id=ctx.admin.admin_id,
        target_type="topic",
        target_id="orphans",
        after_value={"archived_count": result["archived_count"]},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return result


@classification_router.post("/merge")
async def merge_topics(
    payload: TopicMergeRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """合并两个分类。

    合并会改动消息归属，属于高风险写操作，前后值必须写审计。
    """
    result = await service.merge_topics(
        db,
        source_topic_id=payload.source_topic_id,
        target_topic_id=payload.target_topic_id,
    )
    write_audit(
        db,
        action="classification.merge",
        admin_id=ctx.admin.admin_id,
        target_type="topic",
        target_id=str(payload.source_topic_id),
        before_value={
            "source_topic_id": str(payload.source_topic_id),
            "target_topic_id": str(payload.target_topic_id),
        },
        after_value=result,
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return result


@classification_router.get("/export")
async def export_classification(
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """导出分类治理 CSV。"""
    rows = await service.export_rows(db)
    write_audit(
        db,
        action="classification.export",
        admin_id=ctx.admin.admin_id,
        target_type="dataset",
        target_id="classification",
        after_value={"row_count": len(rows)},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return csv_response(
        filename="分类治理.csv",
        headers=[
            "分类名",
            "来源",
            "消息条数",
            "近 7 天新增",
            "平均置信度",
            "改判率",
            "状态",
            "所属用户（脱敏）",
            "创建时间",
        ],
        rows=rows,
    )
