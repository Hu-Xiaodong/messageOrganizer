"""系统健康（A-18）。

健康页和 /health/ready 的区别：
- /health/ready 给负载均衡看，只回答“能不能接流量”，失败就返回 503；
- 本接口给人和值班看，回答“每个依赖具体什么状态、队列积压多少、配置是什么版本”。

为什么健康页不直接复用 /health/ready：
ready 必须轻量且稳定，不能因为某个统计查询失败就把整台机器摘掉。
健康页可以查更多表、给更多细节，失败时也能展示部分结果。
"""

import os
import time
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import utc_now
from app.db.models import User
from app.db.models_ai import ConfigPrompt, ConfigThreshold, ModelRegistry, ModelRouting
from app.db.models_content import Topic
from app.db.models_ops import AlertEvent
from app.db.models_wechat import MessageAttachment, WechatBinding, WechatMessage
from app.db.redis import check_redis
from app.db.session import check_database
from app.modules.ai.worker import get_ai_worker
from app.modules.attachments.service import storage_root
from app.modules.wechat.poller import get_poller

settings = get_settings()

# 进程启动时间。模块第一次被导入时记录，健康页用它计算运行时长。
PROCESS_STARTED_AT = utc_now()


async def health(db: AsyncSession) -> dict:
    """汇总服务、依赖、队列与配置状态。"""
    now = utc_now()
    database_ok, database_ms = await check_database()
    redis_ok, redis_ms = await check_redis()

    storage_ok = False
    storage_error = None
    try:
        root = storage_root()
        root.mkdir(parents=True, exist_ok=True)
        storage_ok = os.access(root, os.W_OK)
        storage_path = str(root)
    except Exception as exc:  # 目录权限问题需要展示给值班，而不是抛 500
        storage_path = str(storage_root())
        storage_error = str(exc)[:200]

    poller_running = get_poller().is_running
    worker_running = get_ai_worker().is_running

    active_bindings = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatBinding)
            .where(WechatBinding.status == "active")
        )
        or 0
    )
    stale_cutoff = now - timedelta(minutes=5)
    stale_bindings = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatBinding)
            .where(
                WechatBinding.status.in_(("active", "pending_verify")),
                (WechatBinding.last_poll_at.is_(None))
                | (WechatBinding.last_poll_at < stale_cutoff),
            )
        )
        or 0
    )
    pending_ai = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.sort_state == "pending_ai")
        )
        or 0
    )
    review_backlog = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.sort_state == "review")
        )
        or 0
    )
    attachment_count = int(
        await db.scalar(
            select(func.count())
            .select_from(MessageAttachment)
            .where(MessageAttachment.purge_state != "purged")
        )
        or 0
    )
    attachment_bytes = await db.scalar(
        select(func.coalesce(func.sum(MessageAttachment.file_size), 0)).where(
            MessageAttachment.purge_state != "purged"
        )
    )
    active_users = int(
        await db.scalar(
            select(func.count()).select_from(User).where(User.status == "active")
        )
        or 0
    )
    deleting_users = int(
        await db.scalar(
            select(func.count()).select_from(User).where(User.status == "deleting")
        )
        or 0
    )
    active_topics = int(
        await db.scalar(
            select(func.count())
            .select_from(Topic)
            .where(Topic.archived_at.is_(None))
        )
        or 0
    )
    open_alerts = int(
        await db.scalar(
            select(func.count())
            .select_from(AlertEvent)
            .where(AlertEvent.status == "open")
        )
        or 0
    )

    threshold = await db.scalar(
        select(ConfigThreshold).where(ConfigThreshold.label == "production")
    )
    prompt = await db.scalar(
        select(ConfigPrompt).where(ConfigPrompt.label == "production")
    )
    routing = await db.scalar(
        select(ModelRouting).where(ModelRouting.ability == "sort.classify")
    )
    primary_model = (
        await db.get(ModelRegistry, routing.primary_model_id) if routing else None
    )

    ai_ok = bool(
        primary_model
        and primary_model.status == "enabled"
        and primary_model.schema_verified
    )

    uptime_seconds = int((now - PROCESS_STARTED_AT).total_seconds())
    return {
        "generated_at": now,
        "service": {
            "status": "ok" if database_ok and redis_ok else "degraded",
            "version": settings.app_version,
            "environment": settings.environment,
            "started_at": PROCESS_STARTED_AT,
            "uptime_seconds": uptime_seconds,
            "uptime_human": _human_duration(uptime_seconds),
        },
        "dependencies": {
            "database": {"ok": database_ok, "latency_ms": database_ms},
            "redis": {"ok": redis_ok, "latency_ms": redis_ms},
            "storage": {
                "ok": storage_ok,
                "path": storage_path,
                "error": storage_error,
            },
            "ai": {
                "ok": ai_ok,
                "provider": primary_model.provider if primary_model else None,
                "model": primary_model.display_name if primary_model else None,
                "status": primary_model.status if primary_model else "unconfigured",
                "routing": routing.ability if routing else None,
            },
            "wechat": {
                "adapter": settings.wechat_adapter,
                "poller_enabled": settings.wechat_poller_enabled,
                "poller_running": poller_running,
                "worker_id": get_poller().worker_id,
                "active_bindings": active_bindings,
                "stale_bindings": stale_bindings,
            },
            "ai_worker": {
                "enabled": settings.ai_worker_enabled,
                "running": worker_running,
            },
        },
        "queues": {
            "pending_ai": pending_ai,
            "review_backlog": review_backlog,
            "deleting_users": deleting_users,
            "open_alerts": open_alerts,
        },
        "data": {
            "active_users": active_users,
            "active_topics": active_topics,
            "attachment_count": attachment_count,
            "attachment_bytes": int(attachment_bytes or 0),
        },
        "config": {
            "threshold": (
                {
                    "version": threshold.config_version,
                    "auto_sort_threshold": float(threshold.auto_sort_threshold),
                    "auto_new_topic_threshold": float(threshold.auto_new_topic_threshold),
                    "published_at": threshold.published_at,
                }
                if threshold
                else None
            ),
            "prompt": (
                {
                    "version": prompt.prompt_version,
                    "eval_score": (
                        float(prompt.eval_score) if prompt.eval_score is not None else None
                    ),
                    "created_at": prompt.created_at,
                }
                if prompt
                else None
            ),
            "model": (
                {
                    "model_id": primary_model.model_id,
                    "display_name": primary_model.display_name,
                    "status": primary_model.status,
                }
                if primary_model
                else None
            ),
        },
        "release": {
            "version": settings.app_version,
            "started_at": PROCESS_STARTED_AT,
            "note": (
                "本环境未接入独立发布系统，展示当前进程版本与启动时间；"
                "生产部署记录由 CI/CD 维护。"
            ),
        },
    }


def _human_duration(seconds: int) -> str:
    """把秒数转成“3 天 4 小时”这种易读格式。"""
    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)
    parts = []
    if days:
        parts.append(f"{days} 天")
    if hours:
        parts.append(f"{hours} 小时")
    if minutes and not days:
        parts.append(f"{minutes} 分钟")
    return " ".join(parts) or "不到 1 分钟"


async def measure_query_latency(db: AsyncSession) -> float:
    """测一次简单查询的耗时，供健康页展示“数据库查询延迟”。

    与 check_database 的区别：这里走 ORM 会话，能反映应用实际使用的连接池状态。
    """
    started = time.perf_counter()
    await db.scalar(select(func.count()).select_from(User))
    return round((time.perf_counter() - started) * 1000, 2)
