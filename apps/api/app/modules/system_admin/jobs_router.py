"""定时任务接口（A-17）。

接口清单（前缀 /api/admin/v1/system/jobs）：
- GET   /                 任务列表与最近执行历史
- POST  /{job_key}/run    立即执行
- PATCH /{job_key}        启用或暂停

权限：仅管理员。定时任务会直接改数据，不能让所有角色都能点。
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
from app.modules.system_admin import jobs_service as service
from app.modules.system_admin.schemas import JobToggleRequest

settings = get_settings()

jobs_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/system/jobs",
    tags=["admin-jobs"],
)


@jobs_router.get("")
async def list_jobs(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles("admin")),
) -> dict:
    """任务列表与历史。"""
    return await service.list_jobs(db)


@jobs_router.post("/{job_key}/run")
async def run_job(
    job_key: str,
    request: Request,
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """立即执行任务。

    任务失败不会抛 500：失败信息会写进执行记录，页面直接展示，
    这样运营能看到“为什么失败”，而不是只看到一个通用错误。
    """
    run = await service.run_job(
        db,
        job_key=job_key,
        trigger="manual",
        operator=operator_name(ctx),
    )
    write_audit(
        db,
        action="job.run",
        admin_id=ctx.admin.admin_id,
        target_type="scheduled_job",
        target_id=job_key,
        after_value={
            "run_id": run.run_id,
            "status": run.status,
            "duration_ms": run.duration_ms,
        },
        result="success" if run.status == "success" else "failure",
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {
        "run_id": run.run_id,
        "job_key": job_key,
        "status": run.status,
        "duration_ms": run.duration_ms,
        "detail": run.detail,
        "error": run.error,
    }


@jobs_router.patch("/{job_key}")
async def toggle_job(
    job_key: str,
    payload: JobToggleRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """启用或暂停任务。"""
    job = await service.toggle_job(db, job_key, payload.enabled)
    write_audit(
        db,
        action="job.toggle",
        admin_id=ctx.admin.admin_id,
        target_type="scheduled_job",
        target_id=job_key,
        after_value={"enabled": job.enabled},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return service.job_to_public(job)
