"""定时任务定义、执行与历史（A-17）。

任务分成两类：
1. 真正改变数据的任务：附件清理、用户删除、存量重跑；
2. 只做检查/统计的任务：游标检查、分类膨胀检查、审计归档检查。

为什么要记录执行历史：
“昨晚清理任务跑了吗、删了多少、失败没有”不能靠翻应用日志回答。
每次执行写一行 scheduled_job_runs，后台页面可以直接展示。

为什么要区分 manual / scheduled：
运营手动点“立即执行”和调度器自动执行，排查问题时含义不同；
历史里保留 trigger 字段，能避免把人工操作误认为系统行为。
"""

import logging
import time
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.metrics import JOB_RUNS
from app.core.security import utc_now
from app.db.models import User
from app.db.models_content import Topic
from app.db.models_ops import AlertEvent, ScheduledJob, ScheduledJobRun
from app.db.models_wechat import WechatBinding, WechatMessage, WechatPollEvent
from app.modules.ai.admin_service import ensure_default_samples, run_evaluation
from app.modules.attachments.service import purge_expired_attachments
from app.modules.governance.user_admin_service import pending_deletions, purge_user_data
from app.modules.system_admin import alerts_service

logger = logging.getLogger(__name__)

# 与迁移里的默认任务保持一致。测试环境用 create_all 建表时靠这里补齐。
DEFAULT_JOBS = [
    (
        "eval.regression",
        "评测回归",
        "对当前生产 Prompt 跑一遍评测集，结果写入趋势。",
        "0 3 * * *",
        True,
    ),
    (
        "message.rerun",
        "存量重跑",
        "只对没有人工决定的消息重新排队归类，绝不覆盖人工结果。",
        "manual",
        False,
    ),
    (
        "wechat.cursor_check",
        "游标补拉检查",
        "检查超过 5 分钟没有心跳的微信绑定。",
        "*/5 * * * *",
        True,
    ),
    (
        "dedupe.cleanup",
        "去重缓存清理",
        "清理超过 24 小时的轮询去重事件。",
        "0 4 * * *",
        True,
    ),
    (
        "classification.growth_check",
        "分类膨胀检查",
        "统计本周新增分类，超过阈值时写告警事件。",
        "0 8 * * *",
        True,
    ),
    (
        "audit.archive",
        "审计归档检查",
        "统计超过 180 天的审计记录，提示归档。",
        "0 2 1 * *",
        True,
    ),
    (
        "attachment.purge",
        "云端附件过期清理",
        "14 天软删除、21 天物理清理，只删附件不动正文。",
        "0 5 * * *",
        True,
    ),
    (
        "user.purge",
        "用户异步删除清理",
        "处理 status=deleting 的账号，物理清除云端数据。",
        "*/15 * * * *",
        True,
    ),
    (
        "alerts.evaluate",
        "告警规则检查",
        "按 PRD 第 23 章规则检查并生成告警事件。",
        "*/10 * * * *",
        True,
    ),
]


async def ensure_jobs(db: AsyncSession) -> None:
    """补齐缺失的默认任务。"""
    existing = set((await db.scalars(select(ScheduledJob.job_key))).all())
    added = False
    for job_key, name, description, cron_expr, enabled in DEFAULT_JOBS:
        if job_key in existing:
            continue
        db.add(
            ScheduledJob(
                job_key=job_key,
                name=name,
                description=description,
                cron_expr=cron_expr,
                enabled=enabled,
            )
        )
        added = True
    if added:
        await db.commit()


def job_to_public(job: ScheduledJob) -> dict:
    """把任务定义转成前端结构。"""
    return {
        "job_key": job.job_key,
        "name": job.name,
        "description": job.description,
        "cron_expr": job.cron_expr,
        "enabled": job.enabled,
        "last_run_at": job.last_run_at,
        "last_status": job.last_status,
        "last_duration_ms": job.last_duration_ms,
        "last_detail": job.last_detail,
    }


async def list_jobs(db: AsyncSession) -> dict:
    """任务列表 + 最近执行记录。"""
    await ensure_jobs(db)
    jobs = (
        await db.scalars(select(ScheduledJob).order_by(ScheduledJob.job_key))
    ).all()
    runs = (
        await db.scalars(
            select(ScheduledJobRun)
            .order_by(ScheduledJobRun.started_at.desc())
            .limit(100)
        )
    ).all()
    return {
        "items": [job_to_public(job) for job in jobs],
        "runs": [
            {
                "run_id": run.run_id,
                "job_key": run.job_key,
                "trigger": run.trigger,
                "operator": run.operator,
                "status": run.status,
                "started_at": run.started_at,
                "finished_at": run.finished_at,
                "duration_ms": run.duration_ms,
                "detail": run.detail,
                "error": run.error,
            }
            for run in runs
        ],
    }


async def _run_eval_regression(db: AsyncSession) -> dict:
    """评测回归：对当前生产 Prompt 跑一遍固定评测集。"""
    await ensure_default_samples(db)
    row = await run_evaluation(db, "scheduler")
    return {
        "eval_id": row.eval_id,
        "accuracy": float(row.acc_a) if row.acc_a is not None else None,
        "schema_rate": (
            float(row.schema_rate_a) if row.schema_rate_a is not None else None
        ),
        "sample_count": row.sample_count,
    }


async def _run_message_rerun(db: AsyncSession) -> dict:
    """存量重跑：只把没有人工决定的消息重新排队。

    这是 R4 红线的代码落点：
    where decision IS NULL 是硬条件，人工决定过的消息永远不会被选中。
    """
    skipped_manual = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.decision.is_not(None))
        )
        or 0
    )
    result = await db.execute(
        update(WechatMessage)
        .where(
            WechatMessage.decision.is_(None),
            WechatMessage.sort_state != "pending_ai",
        )
        .values(sort_state="pending_ai", updated_at=utc_now())
        .returning(WechatMessage.message_id)
    )
    queued = len(result.all())
    await db.commit()
    return {"queued": queued, "skipped_manual": skipped_manual}


async def _run_cursor_check(db: AsyncSession) -> dict:
    """游标补拉检查：找出长时间没有心跳的有效绑定。"""
    cutoff = utc_now() - timedelta(minutes=5)
    active = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatBinding)
            .where(WechatBinding.status.in_(("active", "pending_verify")))
        )
        or 0
    )
    stale = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatBinding)
            .where(
                WechatBinding.status.in_(("active", "pending_verify")),
                (WechatBinding.last_poll_at.is_(None))
                | (WechatBinding.last_poll_at < cutoff),
            )
        )
        or 0
    )
    return {"active_bindings": active, "stale_bindings": stale}


async def _run_dedupe_cleanup(db: AsyncSession) -> dict:
    """清理 24 小时前的轮询去重事件。"""
    result = await db.execute(
        delete(WechatPollEvent).where(
            WechatPollEvent.event_type == "dedupe",
            WechatPollEvent.created_at < utc_now() - timedelta(hours=24),
        )
    )
    await db.commit()
    # 这里的 result 是 SQLAlchemy 的 CursorResult。类型标注写成通用的 Result，
    # mypy 看不到 rowcount，但运行时对象就是 CursorResult，删除行数可正常读取。
    return {"deleted_events": int(getattr(result, "rowcount", 0) or 0)}


async def _run_classification_growth(db: AsyncSession) -> dict:
    """分类膨胀检查：本周新增超过 10 个时写告警。"""
    new_topics = int(
        await db.scalar(
            select(func.count())
            .select_from(Topic)
            .where(
                Topic.archived_at.is_(None),
                Topic.created_at >= utc_now() - timedelta(days=7),
            )
        )
        or 0
    )
    alert_created = False
    if new_topics > 10:
        existing = await db.scalar(
            select(func.count())
            .select_from(AlertEvent)
            .where(
                AlertEvent.rule_key == "classification_growth",
                AlertEvent.status != "resolved",
                AlertEvent.triggered_at >= utc_now() - timedelta(hours=24),
            )
        )
        if not existing:
            db.add(
                AlertEvent(
                    rule_key="classification_growth",
                    level="warning",
                    title="分类膨胀",
                    detail=f"本周新增分类 {new_topics} 个，超过阈值 10 个",
                )
            )
            alert_created = True
    await db.commit()
    return {"new_topics": new_topics, "alert_created": alert_created}


async def _run_audit_archive(db: AsyncSession) -> dict:
    """审计归档检查。

    当前没有独立的归档存储，任务只统计超过 180 天的记录数，
    不直接删除：审计数据宁可多留，也不能因为自动任务误删。
    """
    from app.db.models_auth import AuditLog

    old_count = int(
        await db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.created_at < utc_now() - timedelta(days=180))
        )
        or 0
    )
    return {
        "older_than_180_days": old_count,
        "archived": 0,
        "note": "本期未配置外部归档存储，仅统计待归档数量，不物理删除。",
    }


async def _run_attachment_purge(db: AsyncSession) -> dict:
    """附件过期清理：循环执行直到没有可清理的行。"""
    soft_deleted = 0
    purged = 0
    rounds = 0
    for _ in range(20):
        result = await purge_expired_attachments(db)
        rounds += 1
        soft_deleted += result.soft_deleted
        purged += result.purged
        if result.soft_deleted == 0 and result.purged == 0:
            break
    return {"soft_deleted": soft_deleted, "purged": purged, "rounds": rounds}


async def _run_user_purge(db: AsyncSession) -> dict:
    """处理所有 deleting 用户。"""
    user_ids = await pending_deletions(db)
    # 先结束当前只读事务，避免后台清理会话长时间等待。
    await db.commit()
    processed = 0
    for user_id in user_ids:
        await purge_user_data(user_id)
        processed += 1
    return {"processed": processed}


async def _run_alerts_evaluate(db: AsyncSession) -> dict:
    """执行告警规则检查。"""
    result = await alerts_service.evaluate_and_record(db)
    return {"created": result["created"]}


# 任务标识到执行函数的映射。
# 新增任务时，必须在 DEFAULT_JOBS 里登记，再在这里补一个函数；
# run_job 找不到函数会返回失败，而不是假装成功。
RUNNERS = {
    "eval.regression": _run_eval_regression,
    "message.rerun": _run_message_rerun,
    "wechat.cursor_check": _run_cursor_check,
    "dedupe.cleanup": _run_dedupe_cleanup,
    "classification.growth_check": _run_classification_growth,
    "audit.archive": _run_audit_archive,
    "attachment.purge": _run_attachment_purge,
    "user.purge": _run_user_purge,
    "alerts.evaluate": _run_alerts_evaluate,
}


async def run_job(
    db: AsyncSession,
    *,
    job_key: str,
    trigger: str,
    operator: str | None,
) -> ScheduledJobRun:
    """执行一个任务并记录历史。

    先提交“running”记录，再执行任务：
    如果任务执行到一半进程崩溃，历史里仍能看到一条 running 记录，
    排查时就知道“这次任务没有正常结束”，而不是完全找不到痕迹。
    """
    job = await db.get(ScheduledJob, job_key)
    if job is None:
        raise AppError("JOB_NOT_FOUND", "任务不存在", 404)
    runner = RUNNERS.get(job_key)
    if runner is None:
        raise AppError("JOB_RUNNER_MISSING", "任务没有对应的执行函数", 500)

    run = ScheduledJobRun(
        job_key=job_key,
        trigger=trigger,
        operator=operator,
        status="running",
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    run_id = run.run_id

    started = time.perf_counter()
    try:
        detail = await runner(db)
        duration_ms = int((time.perf_counter() - started) * 1000)
        run.status = "success"
        run.finished_at = utc_now()
        run.duration_ms = duration_ms
        run.detail = detail
        job.last_run_at = run.finished_at
        job.last_status = "success"
        job.last_duration_ms = duration_ms
        job.last_detail = detail
        await db.commit()
        # 监控指标：成功次数 +1。用 job_key 做标签，能按任务区分。
        JOB_RUNS.labels(job=job_key, result="success").inc()
        logger.info(
            "scheduled_job_success",
            extra={"job_key": job_key, "duration_ms": duration_ms},
        )
    except Exception as exc:
        # 任务内部可能已经改了一半数据；先回滚，再记录失败。
        await db.rollback()
        duration_ms = int((time.perf_counter() - started) * 1000)
        # 这里重新查出来的行可能是 None（行被并发删掉了），用新变量名承接，
        # 避免 mypy 误以为还是上面那个一定不为 None 的 run。
        failed_run = await db.get(ScheduledJobRun, run_id)
        failed_job = await db.get(ScheduledJob, job_key)
        if failed_run is not None:
            failed_run.status = "failed"
            failed_run.finished_at = utc_now()
            failed_run.duration_ms = duration_ms
            failed_run.error = str(exc)[:500]
        if failed_job is not None:
            failed_job.last_run_at = utc_now()
            failed_job.last_status = "failed"
            failed_job.last_duration_ms = duration_ms
            job.last_detail = {"error": str(exc)[:500]}
        await db.commit()
        JOB_RUNS.labels(job=job_key, result="failed").inc()
        logger.exception("scheduled_job_failed", extra={"job_key": job_key})
    await db.refresh(run)
    return run


async def toggle_job(db: AsyncSession, job_key: str, enabled: bool) -> ScheduledJob:
    """启用或暂停任务。"""
    job = await db.get(ScheduledJob, job_key)
    if job is None:
        raise AppError("JOB_NOT_FOUND", "任务不存在", 404)
    if job_key == "message.rerun" and enabled:
        # 存量重跑是手动任务，不允许被调度器自动开启，
        # 否则一次误操作可能让全量消息重新排队。
        raise AppError("JOB_MANUAL_ONLY", "该任务只能手动执行", 409)
    job.enabled = enabled
    await db.flush()
    return job


async def deleting_user_count(db: AsyncSession) -> int:
    """统计待清理用户数，供健康页与总览使用。"""
    return int(
        await db.scalar(
            select(func.count()).select_from(User).where(User.status == "deleting")
        )
        or 0
    )
