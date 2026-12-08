"""后台 AI 配置接口。

路径前缀 /api/admin/v1：
- /ai/thresholds            阈值版本、发布、回滚、回放
- /ai/prompts               Prompt 版本、发布、回滚、渲染预览
- /ai/models                模型注册、测试、能力路由
- /ai/samples               评测样本
- /ai/evals                 评测运行与历史
- /ai/quality               判定质量台数据

权限：
- 读取：所有后台角色；
- 修改：产品、算法、管理员；
- 评测：算法、管理员。
"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.models_ai import ConfigPrompt, ConfigThreshold, EvalRun
from app.db.session import get_db
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.dependencies import AdminContext, require_roles
from app.modules.ai import admin_service
from app.modules.ai.schemas import (
    ModelCreateRequest,
    PromptCreateRequest,
    PromptPublishRequest,
    PromptRenderRequest,
    RoutingUpdateRequest,
    ThresholdCreateRequest,
    ThresholdPublishRequest,
)

settings = get_settings()

ai_admin_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/ai",
    tags=["admin-ai"],
)

READ_ROLES = ("product", "algorithm", "support", "data", "admin")
WRITE_ROLES = ("product", "algorithm", "admin")
EVAL_ROLES = ("algorithm", "admin")


def _operator(ctx: AdminContext) -> str:
    """审计里记录操作人：优先显示名，没有就用邮箱。"""
    return ctx.admin.display_name or ctx.admin.email


def _threshold_public(row: ConfigThreshold) -> dict:
    return {
        "config_version": row.config_version,
        "auto_sort_threshold": float(row.auto_sort_threshold),
        "auto_new_topic_threshold": float(row.auto_new_topic_threshold),
        "max_suggestions": row.max_suggestions,
        "label": row.label,
        "rollout_percent": row.rollout_percent,
        "stop_rule": row.stop_rule,
        "operator": row.operator,
        "published_at": row.published_at,
    }


def _prompt_public(row: ConfigPrompt) -> dict:
    return {
        "prompt_version": row.prompt_version,
        "prompt_key": row.prompt_key,
        "body": row.body,
        "variables": row.variables,
        "output_schema": row.output_schema,
        "label": row.label,
        "commit_msg": row.commit_msg,
        "author": row.author,
        "eval_score": float(row.eval_score) if row.eval_score is not None else None,
        "parent_version": row.parent_version,
        "created_at": row.created_at,
    }


def _eval_public(row: EvalRun) -> dict:
    return {
        "eval_id": row.eval_id,
        "target_type": row.target_type,
        "target_a": row.target_a,
        "target_b": row.target_b,
        "sample_count": row.sample_count,
        "answered_count": row.answered_count,
        "accuracy": float(row.acc_a) if row.acc_a is not None else None,
        "schema_rate": float(row.schema_rate_a) if row.schema_rate_a is not None else None,
        "fixed_count": row.fixed_count,
        "broke_count": row.broke_count,
        "result_detail": row.result_detail,
        "operator": row.operator,
        "created_at": row.created_at,
    }


# ===== 阈值 =====


@ai_admin_router.get("/thresholds")
async def list_thresholds(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """阈值列表 + 当前生产/灰度版本 + 默认回放。"""
    rows = await admin_service.list_thresholds(db)
    production = next((row for row in rows if row.label == "production"), None)
    canary = next((row for row in rows if row.label == "canary"), None)

    replay = None
    if production is not None:
        replay = await admin_service.threshold_replay(
            db,
            auto_sort_threshold=float(production.auto_sort_threshold),
            auto_new_topic_threshold=float(production.auto_new_topic_threshold),
        )

    return {
        "items": [_threshold_public(row) for row in rows],
        "production": _threshold_public(production) if production else None,
        "canary": _threshold_public(canary) if canary else None,
        "replay": replay,
    }


@ai_admin_router.post("/thresholds")
async def create_threshold(
    payload: ThresholdCreateRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """新建并（可选）发布阈值。"""
    row = await admin_service.create_threshold(
        db,
        auto_sort_threshold=payload.auto_sort_threshold,
        auto_new_topic_threshold=payload.auto_new_topic_threshold,
        max_suggestions=payload.max_suggestions,
        rollout_percent=payload.rollout_percent,
        operator=_operator(ctx),
        publish=payload.publish,
    )
    write_audit(
        db,
        action="ai.threshold.publish" if payload.publish else "ai.threshold.create",
        admin_id=ctx.admin.admin_id,
        target_type="config_threshold",
        target_id=str(row.config_version),
        after_value={
            "config_version": row.config_version,
            "label": row.label,
            "rollout_percent": row.rollout_percent,
            "auto_sort_threshold": float(row.auto_sort_threshold),
            "auto_new_topic_threshold": float(row.auto_new_topic_threshold),
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return _threshold_public(row)


@ai_admin_router.post("/thresholds/rollback")
async def rollback_threshold(
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """紧急回滚到上一个归档版本。"""
    row = await admin_service.rollback_threshold(db, _operator(ctx))
    write_audit(
        db,
        action="ai.threshold.rollback",
        admin_id=ctx.admin.admin_id,
        target_type="config_threshold",
        target_id=str(row.config_version),
        after_value={
            "config_version": row.config_version,
            "auto_sort_threshold": float(row.auto_sort_threshold),
            "auto_new_topic_threshold": float(row.auto_new_topic_threshold),
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return _threshold_public(row)


@ai_admin_router.post("/thresholds/{config_version}/publish")
async def publish_threshold(
    config_version: str,
    payload: ThresholdPublishRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """把草稿发布为灰度（<100）或生产（=100）。"""
    row = await admin_service.publish_threshold(
        db, config_version, payload.rollout_percent, _operator(ctx)
    )
    write_audit(
        db,
        action="ai.threshold.publish",
        admin_id=ctx.admin.admin_id,
        target_type="config_threshold",
        target_id=config_version,
        after_value={
            "label": row.label,
            "rollout_percent": row.rollout_percent,
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return _threshold_public(row)


@ai_admin_router.get("/thresholds/replay")
async def replay_thresholds(
    auto_sort: float = Query(ge=0.5, le=0.95),
    auto_new: float = Query(ge=0.6, le=0.99),
    days: int = Query(default=7, ge=1, le=30),
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """按指定阈值回放最近 N 天的推理结果。"""
    return await admin_service.threshold_replay(
        db,
        auto_sort_threshold=auto_sort,
        auto_new_topic_threshold=auto_new,
        days=days,
    )


# ===== Prompt =====


@ai_admin_router.get("/prompts")
async def list_prompts(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """Prompt 版本列表与当前生产版本。"""
    rows = await admin_service.list_prompts(db)
    production = next((row for row in rows if row.label == "production"), None)
    return {
        "items": [_prompt_public(row) for row in rows],
        "production": _prompt_public(production) if production else None,
    }


@ai_admin_router.post("/prompts")
async def create_prompt(
    payload: PromptCreateRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """新建 Prompt 草稿，不覆盖任何历史版本。"""
    row = await admin_service.create_prompt_version(
        db,
        body=payload.body,
        commit_msg=payload.commit_msg,
        author=_operator(ctx),
        variables=payload.variables,
        output_schema=payload.output_schema,
    )
    write_audit(
        db,
        action="ai.prompt.create",
        admin_id=ctx.admin.admin_id,
        target_type="config_prompt",
        target_id=str(row.prompt_version),
        after_value={
            "prompt_key": row.prompt_key,
            "prompt_version": row.prompt_version,
            "commit_msg": row.commit_msg,
            "parent_version": row.parent_version,
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return _prompt_public(row)


@ai_admin_router.post("/prompts/rollback")
async def rollback_prompt(
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """紧急回滚到上一个归档 Prompt。"""
    row = await admin_service.rollback_prompt(db, _operator(ctx))
    write_audit(
        db,
        action="ai.prompt.rollback",
        admin_id=ctx.admin.admin_id,
        target_type="config_prompt",
        target_id=str(row.prompt_version),
        after_value={"label": row.label, "prompt_version": row.prompt_version},
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return _prompt_public(row)


@ai_admin_router.post("/prompts/{prompt_version}/publish")
async def publish_prompt(
    prompt_version: str,
    payload: PromptPublishRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """发布 Prompt 到 staging 或 production。"""
    try:
        row = await admin_service.publish_prompt(
            db,
            prompt_version,
            target_label=payload.target_label,
            operator=_operator(ctx),
            force_reason=payload.force_reason,
        )
    except AppError as exc:
        # 被评测门禁拦下同样要留痕：谁在什么时候尝试发布哪个版本、为什么被拦。
        # 这条审计是 A-M4“门禁拦截率”的数据来源。
        write_audit(
            db,
            action="ai.prompt.publish_blocked",
            admin_id=ctx.admin.admin_id,
            target_type="config_prompt",
            target_id=prompt_version,
            after_value={
                "target_label": payload.target_label,
                "reason": exc.message,
                "force_reason": payload.force_reason,
            },
            result="failure",
            ip_hash=hash_ip(get_client_ip(request)),
            request_id=get_request_id(request),
        )
        await db.commit()
        raise
    write_audit(
        db,
        action="ai.prompt.publish",
        admin_id=ctx.admin.admin_id,
        target_type="config_prompt",
        target_id=prompt_version,
        after_value={
            "label": row.label,
            "target_label": payload.target_label,
            "force_reason": payload.force_reason,
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return _prompt_public(row)


@ai_admin_router.post("/prompts/{prompt_version}/render")
async def render_prompt(
    prompt_version: str,
    payload: PromptRenderRequest,
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """用给定消息渲染最终 Prompt，供后台预览。"""
    return await admin_service.render_prompt_preview(
        db, prompt_version, payload.message_text
    )


# ===== 模型 =====


@ai_admin_router.get("/models")
async def list_models(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """模型列表与能力路由。"""
    rows = await admin_service.list_models(db)
    routing = await admin_service.get_routing(db)
    return {
        "items": [admin_service.model_to_public(row) for row in rows],
        "routing": {
            "ability": routing.ability,
            "primary_model_id": routing.primary_model_id,
            "fallback_model_id": routing.fallback_model_id,
        }
        if routing
        else None,
    }


@ai_admin_router.post("/models")
async def create_model(
    payload: ModelCreateRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """注册模型。新模型默认 disabled，测试通过后才可路由。"""
    row = await admin_service.create_model(
        db,
        display_name=payload.display_name,
        provider=payload.provider,
        base_url=payload.base_url,
        api_key=payload.api_key,
        context_window=payload.context_window,
        price_in=payload.price_in,
        price_out=payload.price_out,
        max_concurrency=payload.max_concurrency,
    )
    write_audit(
        db,
        action="ai.model.create",
        admin_id=ctx.admin.admin_id,
        target_type="model_registry",
        target_id=row.model_id,
        after_value={
            "display_name": row.display_name,
            "provider": row.provider,
            "status": row.status,
            # 只记录是否配置了密钥，绝不记录密钥本身。
            "api_key_configured": True,
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return admin_service.model_to_public(row)


@ai_admin_router.post("/models/{model_id}/test")
async def test_model(
    model_id: str,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*EVAL_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """测试模型连通性与输出 Schema。"""
    try:
        result = await admin_service.test_model(db, model_id)
    except AppError as exc:
        write_audit(
            db,
            action="ai.model.test",
            admin_id=ctx.admin.admin_id,
            target_type="model_registry",
            target_id=model_id,
            after_value={"ok": False, "error": exc.message},
            result="failure",
            ip_hash=hash_ip(get_client_ip(request)),
            request_id=get_request_id(request),
        )
        await db.commit()
        raise
    write_audit(
        db,
        action="ai.model.test",
        admin_id=ctx.admin.admin_id,
        target_type="model_registry",
        target_id=model_id,
        after_value={
            "schema_ok": result.get("schema_ok"),
            "topic_name": result.get("topic_name"),
            "latency_ms": result.get("latency_ms"),
        },
        result="success" if result.get("schema_ok") else "failure",
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return result


@ai_admin_router.put("/models/routing")
async def update_routing(
    payload: RoutingUpdateRequest,
    request: Request,
    ctx: AdminContext = Depends(require_roles(*WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """修改归类能力的主模型与备用模型。"""
    before = await admin_service.get_routing(db)
    row = await admin_service.update_routing(
        db,
        primary_model_id=payload.primary_model_id,
        fallback_model_id=payload.fallback_model_id,
    )
    write_audit(
        db,
        action="ai.model.routing_update",
        admin_id=ctx.admin.admin_id,
        target_type="model_routing",
        target_id=row.ability,
        before_value={
            "primary_model_id": before.primary_model_id if before else None,
            "fallback_model_id": before.fallback_model_id if before else None,
        },
        after_value={
            "primary_model_id": row.primary_model_id,
            "fallback_model_id": row.fallback_model_id,
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return {
        "ability": row.ability,
        "primary_model_id": row.primary_model_id,
        "fallback_model_id": row.fallback_model_id,
    }


# ===== 评测与质量 =====


@ai_admin_router.get("/samples")
async def list_samples(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """评测样本列表；首次访问会写入默认样本。"""
    rows = await admin_service.list_samples(db)
    return {
        "items": [
            {
                "sample_id": row.sample_id,
                "name": row.name,
                "values": row.values,
                "expect_topic_name": row.expect_topic_name,
                "expect_is_set": row.expect_is_set,
                "source": row.source,
                "created_at": row.created_at,
            }
            for row in rows
        ]
    }


@ai_admin_router.get("/evals")
async def list_evals(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """最近评测记录。"""
    rows = await admin_service.list_eval_runs(db)
    return {"items": [_eval_public(row) for row in rows]}


@ai_admin_router.post("/evals/run")
async def run_eval(
    request: Request,
    ctx: AdminContext = Depends(require_roles(*EVAL_ROLES)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """对当前生产 Prompt 跑一次评测。"""
    row = await admin_service.run_evaluation(db, _operator(ctx))
    write_audit(
        db,
        action="ai.eval.run",
        admin_id=ctx.admin.admin_id,
        target_type="eval_run",
        target_id=str(row.eval_id),
        after_value={
            "accuracy": float(row.acc_a) if row.acc_a is not None else None,
            "schema_rate": (
                float(row.schema_rate_a) if row.schema_rate_a is not None else None
            ),
            "sample_count": row.sample_count,
        },
        ip_hash=hash_ip(get_client_ip(request)),
        request_id=get_request_id(request),
    )
    await db.commit()
    return _eval_public(row)


@ai_admin_router.get("/quality")
async def quality_overview(
    db: AsyncSession = Depends(get_db),
    _ctx: AdminContext = Depends(require_roles(*READ_ROLES)),
) -> dict:
    """判定质量台数据。"""
    return await admin_service.quality_overview(db)
