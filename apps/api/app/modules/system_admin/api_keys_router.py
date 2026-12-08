"""后台接口密钥接口（A-16）。

接口清单：
- GET  /api/admin/v1/system/api-keys            密钥列表与用量
- POST /api/admin/v1/system/api-keys            创建密钥（明文只返回一次）
- POST /api/admin/v1/system/api-keys/{id}/revoke 撤销密钥
- GET  /api/admin/v1/open/evals/latest          脚本读取评测结果（需 eval:read）
- GET  /api/admin/v1/open/metrics               脚本读取指标（需 metrics:read）

管理接口只允许管理员；开放接口不要求后台登录，但必须携带 X-API-Key。
"""

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.models_ai import ConfigPrompt, ConfigThreshold
from app.db.models_ops import AdminApiKey
from app.db.session import get_db
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.dependencies import AdminContext, require_roles
from app.modules.admin_utils import operator_name
from app.modules.ai import admin_service as ai_admin_service
from app.modules.dashboard import service as dashboard_service
from app.modules.system_admin import api_keys_service as service
from app.modules.system_admin.schemas import ApiKeyCreateRequest

settings = get_settings()

api_keys_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/system/api-keys",
    tags=["admin-api-keys"],
)
open_api_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/open",
    tags=["admin-open-api"],
)


@api_keys_router.get("")
async def list_api_keys(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles("admin")),
) -> dict:
    """密钥列表。"""
    return await service.list_api_keys(db)


@api_keys_router.post("")
async def create_api_key(
    payload: ApiKeyCreateRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """创建密钥。

    返回体里的 plaintext 是唯一一次能看到完整密钥的地方。
    前端必须提示用户立即保存，关掉弹窗后无法再次查看。
    """
    row, plaintext = await service.create_api_key(
        db,
        name=payload.name,
        scopes=payload.scopes,
        expires_days=payload.expires_days,
        ip_whitelist=payload.ip_whitelist,
        created_by=operator_name(ctx),
    )
    write_audit(
        db,
        action="api_key.create",
        admin_id=ctx.admin.admin_id,
        target_type="api_key",
        target_id=row.key_id,
        after_value={
            "name": row.name,
            "scopes": row.scopes,
            "expires_at": str(row.expires_at) if row.expires_at else None,
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {"key": service.api_key_to_public(row), "plaintext": plaintext}


@api_keys_router.post("/{key_id}/revoke")
async def revoke_api_key(
    key_id: str,
    request: Request,
    ctx: AdminContext = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """撤销密钥。"""
    row = await service.revoke_api_key(db, key_id)
    write_audit(
        db,
        action="api_key.revoke",
        admin_id=ctx.admin.admin_id,
        target_type="api_key",
        target_id=key_id,
        after_value={"revoked_at": str(row.revoked_at)},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return service.api_key_to_public(row)


@open_api_router.get("/evals/latest")
async def open_latest_evals(
    db: AsyncSession = Depends(get_db),
    _key: AdminApiKey = Depends(service.require_api_scope("eval:read")),
) -> dict:
    """脚本读取最近评测结果与当前生产配置。

    这个接口只读、不包含用户正文，适合算法同学做趋势分析。
    """
    evals = await ai_admin_service.list_eval_runs(db, limit=10)
    prompt = await db.scalar(
        select(ConfigPrompt).where(ConfigPrompt.label == "production")
    )
    threshold = await db.scalar(
        select(ConfigThreshold).where(ConfigThreshold.label == "production")
    )
    return {
        "production": {
            "prompt_version": prompt.prompt_version if prompt else None,
            "prompt_eval_score": (
                float(prompt.eval_score)
                if prompt is not None and prompt.eval_score is not None
                else None
            ),
            "threshold_version": threshold.config_version if threshold else None,
            "auto_sort_threshold": (
                float(threshold.auto_sort_threshold) if threshold else None
            ),
        },
        "evals": [
            {
                "eval_id": row.eval_id,
                "target_a": row.target_a,
                "accuracy": float(row.acc_a) if row.acc_a is not None else None,
                "schema_rate": (
                    float(row.schema_rate_a) if row.schema_rate_a is not None else None
                ),
                "created_at": row.created_at,
            }
            for row in evals
        ],
    }


@open_api_router.get("/metrics")
async def open_metrics(
    db: AsyncSession = Depends(get_db),
    _key: AdminApiKey = Depends(service.require_api_scope("metrics:read")),
) -> dict:
    """脚本读取指标看板数据。"""
    return await dashboard_service.metrics(db)
