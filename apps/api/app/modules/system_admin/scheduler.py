"""轻量定时调度循环（A-17）。

为什么不用 Celery Beat / APScheduler：
本项目的定时任务只有固定 9 个，单机内测，任务之间没有分布式协调需求。
引入独立调度中间件会增加部署组件、配置项和排障成本。
这里用 asyncio 每 60 秒检查一次“哪些任务到点了”，
配合数据库里的 last_run_at 做幂等，已经足够。

局限（必须在面试时能说清）：
- 只适合单实例。多实例部署时每个实例都会跑一遍，需要分布式锁或独立调度器；
- 精度是分钟级，不适合秒级任务；
- 进程重启后，错过的每日任务不会补跑，只会等下一个周期。

如果以后要多实例，替换点很明确：把 _loop 里的“直接执行”改成
“抢 Redis 分布式锁成功后再执行”，或者整体换成 Celery Beat。
"""

import asyncio
import logging
from contextlib import suppress

from sqlalchemy import select

from app.core.security import utc_now
from app.db.models_ops import ScheduledJob
from app.db.session import AsyncSessionFactory
from app.modules.system_admin.jobs_service import ensure_jobs, run_job

logger = logging.getLogger(__name__)

# 固定间隔任务：单位秒。
INTERVAL_JOBS = {
    "wechat.cursor_check": 5 * 60,
    "user.purge": 15 * 60,
    "alerts.evaluate": 10 * 60,
}

# 每天固定时刻任务：(小时, 分钟)，UTC。
DAILY_JOBS = {
    "eval.regression": (3, 0),
    "dedupe.cleanup": (4, 0),
    "attachment.purge": (5, 0),
    "classification.growth_check": (8, 0),
}

# 每月固定时刻任务：(日, 小时, 分钟)，UTC。
MONTHLY_JOBS = {
    "audit.archive": (1, 2, 0),
}

_scheduler_task: asyncio.Task | None = None
_running_jobs: set[str] = set()


def _is_due(job: ScheduledJob, now) -> bool:
    """判断任务此刻是否应该执行。"""
    if not job.enabled:
        return False

    interval = INTERVAL_JOBS.get(job.job_key)
    if interval is not None:
        if job.last_run_at is None:
            return True
        return (now - job.last_run_at).total_seconds() >= interval

    daily = DAILY_JOBS.get(job.job_key)
    if daily is not None:
        hour, minute = daily
        # 只在目标时刻后 5 分钟内触发，且当天没有跑过。
        # 5 分钟窗口是为了容忍调度循环每次 60 秒的检查间隔。
        if not (now.hour == hour and minute <= now.minute < minute + 5):
            return False
        if job.last_run_at is None:
            return True
        return job.last_run_at.date() < now.date()

    monthly = MONTHLY_JOBS.get(job.job_key)
    if monthly is not None:
        day, hour, minute = monthly
        if not (
            now.day == day
            and now.hour == hour
            and minute <= now.minute < minute + 5
        ):
            return False
        if job.last_run_at is None:
            return True
        return (
            job.last_run_at.year,
            job.last_run_at.month,
        ) < (now.year, now.month)

    # manual 任务永远不会被调度器触发。
    return False


async def _tick() -> None:
    """一次检查：找出到点的任务并逐个执行。"""
    now = utc_now()
    async with AsyncSessionFactory() as db:
        await ensure_jobs(db)
        jobs = (await db.scalars(select(ScheduledJob))).all()

    for job in jobs:
        if job.job_key in _running_jobs or not _is_due(job, now):
            continue
        _running_jobs.add(job.job_key)
        try:
            async with AsyncSessionFactory() as job_db:
                logger.info("scheduled_job_trigger", extra={"job_key": job.job_key})
                await run_job(
                    job_db,
                    job_key=job.job_key,
                    trigger="scheduled",
                    operator="scheduler",
                )
        except Exception:
            # 单个任务失败不能杀死调度循环。
            logger.exception("scheduled_job_tick_failed", extra={"job_key": job.job_key})
        finally:
            _running_jobs.discard(job.job_key)


async def _loop() -> None:
    """每 60 秒检查一次。启动时先等 10 秒，避免和 API 启动争抢数据库连接。"""
    await asyncio.sleep(10)
    while True:
        try:
            await _tick()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("scheduler_tick_failed")
        await asyncio.sleep(60)


async def start_scheduler() -> None:
    """启动调度循环。重复调用不会创建多个任务。"""
    global _scheduler_task
    if _scheduler_task is not None:
        return
    _scheduler_task = asyncio.create_task(_loop(), name="admin-job-scheduler")
    logger.info("admin_scheduler_started")


async def stop_scheduler() -> None:
    """停止调度循环。"""
    global _scheduler_task
    if _scheduler_task is None:
        return
    _scheduler_task.cancel()
    with suppress(asyncio.CancelledError):
        await _scheduler_task
    _scheduler_task = None
    logger.info("admin_scheduler_stopped")
