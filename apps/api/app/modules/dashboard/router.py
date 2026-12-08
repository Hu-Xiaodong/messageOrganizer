"""后台总览、指标看板与判定热力图接口。

接口清单（前缀 /api/admin/v1）：
- GET /dashboard/overview        首页 KPI、趋势、告警、生产配置
- GET /dashboard/metrics         M1–M9 / A-M1–A-M6 指标板
- GET /dashboard/metrics/export  指标 CSV 导出
- GET /dashboard/heatmap         置信度 × 分类热力图

权限：
- 读取：所有后台角色。总览和指标不包含用户正文，属于运营公共数据。
- 导出：产品、数据、管理员。客服日常不需要批量导出，减少数据外带风险。
"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.csv_export import csv_response
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.session import get_db
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.dependencies import AdminContext, require_roles
from app.modules.dashboard import service

settings = get_settings()

dashboard_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/dashboard",
    tags=["admin-dashboard"],
)

READ_ROLES = ("product", "algorithm", "support", "data", "admin")
EXPORT_ROLES = ("product", "data", "admin")


@dashboard_router.get("/overview")
async def dashboard_overview(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """后台首页数据。一次请求返回所有区块，避免首屏并发多个接口。"""
    return await service.overview(db)


@dashboard_router.get("/metrics")
async def dashboard_metrics(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """指标看板。未接入的指标会明确返回 collected=false。"""
    return await service.metrics(db)


@dashboard_router.get("/metrics/export")
async def export_metrics(
    request: Request,
    ctx: AdminContext = Depends(require_roles(*EXPORT_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """导出指标 CSV。

    导出属于“把数据带离系统”的动作，必须写审计：
    谁、什么时候、导出了哪份数据。
    审计只记录数据集名称，不记录文件内容。
    """
    data = await service.metrics(db)
    rows = []
    for group_name, items in (("业务指标", data["business"]), ("后台指标", data["admin"])):
        for item in items:
            rows.append(
                [
                    group_name,
                    item["key"],
                    item["name"],
                    item["value"],
                    item["unit"],
                    item["target"],
                    "已采集" if item["collected"] else "待采集",
                    item["definition"],
                    item["note"],
                ]
            )

    write_audit(
        db,
        action="dashboard.metrics_export",
        admin_id=ctx.admin.admin_id,
        target_type="dataset",
        target_id="metrics",
        after_value={"row_count": len(rows)},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()

    return csv_response(
        filename="指标看板.csv",
        headers=[
            "分组",
            "指标编号",
            "指标名称",
            "当前值",
            "单位",
            "目标值",
            "采集状态",
            "计算口径",
            "备注",
        ],
        rows=rows,
    )


@dashboard_router.get("/heatmap")
async def dashboard_heatmap(
    days: int = Query(default=7, ge=1, le=30),
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """置信度 × 分类热力图。只统计微信来源的推理记录。"""
    return await service.heatmap(db, days=days)
