"""AI 归类后台 Worker。

职责：扫描 `sort_state = 'pending_ai'` 且 `decision IS NULL` 的消息，
逐条执行归类。为什么用后台任务而不是在收消息时同步调用：
- 模型调用可能几秒到几十秒，不能让收件轮询被拖慢；
- 失败要能重试，不能把失败消息直接丢给用户；
- 评测、重跑也能复用同一套任务逻辑。

重试与熔断：
- 单条失败：Redis 记录尝试次数，5 秒、10 秒、15 秒后重试，最多 3 次；
- 连续失败 20 次：熔断 10 分钟，期间不再调用模型，避免雪崩；
- 成功一次：清空连续失败计数。
"""

import asyncio
import logging
from contextlib import suppress

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.db.models_wechat import WechatMessage
from app.db.redis import redis_client
from app.db.session import AsyncSessionFactory
from app.modules.ai import service

logger = logging.getLogger(__name__)
settings = get_settings()

# Redis 键。加 mo: 前缀，与微信收件的键区分。
_LOCK_KEY = "mo:ai:lock:{message_id}"
_RETRY_KEY = "mo:ai:retry:{message_id}"
_ATTEMPT_KEY = "mo:ai:attempts:{message_id}"
_FAILURE_KEY = "mo:ai:consecutive_failures"
_CIRCUIT_KEY = "mo:ai:circuit_open_until"

# 连续失败达到该值就熔断。
CIRCUIT_THRESHOLD = 20
# 熔断持续时间（秒）。
CIRCUIT_SECONDS = 600
# 单条消息最多尝试几次。
MAX_ATTEMPTS = 3


class AiSortWorker:
    """后台归类任务。与 WechatPoller 一样由应用启动时创建。"""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] = AsyncSessionFactory,
    ) -> None:
        self._session_factory = session_factory
        self._task: asyncio.Task | None = None
        self._running = False

    @property
    def is_running(self) -> bool:
        """归类 Worker 是否正在运行。供系统健康页展示。"""
        return self._running and self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self._task is not None:
            return
        self._running = True
        self._task = asyncio.create_task(self._run(), name="ai-sort-worker")
        logger.info("ai_worker_started")

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        logger.info("ai_worker_stopped")

    async def _run(self) -> None:
        """每 3 秒扫描一次。单次异常不能杀死循环。"""
        while self._running:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("ai_worker_tick_failed")
            await asyncio.sleep(3)

    async def tick(self) -> None:
        """取一批待归类消息，逐条处理。"""
        try:
            if await redis_client.exists(_CIRCUIT_KEY):
                return
        except Exception:
            # Redis 不可用时不做熔断判断，继续处理；数据库才是主依赖。
            logger.warning("ai_worker_redis_unavailable")

        async with self._session_factory() as db:
            result = await db.execute(
                select(WechatMessage.message_id)
                .where(
                    WechatMessage.sort_state == "pending_ai",
                    WechatMessage.decision.is_(None),
                )
                .order_by(WechatMessage.occurred_at.asc())
                .limit(20)
            )
            message_ids = list(result.scalars().all())

        for message_id in message_ids:
            await self.process_message(message_id)

    async def process_message(self, message_id) -> None:
        """处理一条消息。用 Redis 锁防止多实例重复归类。"""
        retry_key = _RETRY_KEY.format(message_id=message_id)
        lock_key = _LOCK_KEY.format(message_id=message_id)
        try:
            if await redis_client.exists(retry_key):
                return
            acquired = await redis_client.set(lock_key, "1", nx=True, ex=60)
            if not acquired:
                return
        except Exception:
            acquired = False
            logger.warning("ai_worker_lock_failed", extra={"message_id": str(message_id)})

        try:
            async with self._session_factory() as db:
                message = await db.get(WechatMessage, message_id)
                if (
                    message is None
                    or message.decision is not None
                    or message.sort_state != "pending_ai"
                ):
                    return
                outcome = await service.classify_message(db, message)
        except Exception:
            logger.exception("ai_classify_failed", extra={"message_id": str(message_id)})
            outcome = service.ClassificationOutcome(status="failed", fail_code="exception")

        await self._handle_outcome(message_id, outcome)

        if acquired:
            try:
                await redis_client.delete(lock_key)
            except Exception:
                logger.warning("ai_worker_unlock_failed")

    async def _handle_outcome(self, message_id, outcome) -> None:
        """根据归类结果更新重试计数与熔断状态。"""
        try:
            if outcome.status == "failed":
                attempts = await redis_client.incr(_ATTEMPT_KEY.format(message_id=message_id))
                await redis_client.expire(_ATTEMPT_KEY.format(message_id=message_id), 3600)
                # 5 秒、10 秒、15 秒；超过 3 次后等 5 分钟再试，避免空转。
                delay = min(5 * max(attempts, 1), 300)
                await redis_client.set(
                    _RETRY_KEY.format(message_id=message_id), "1", ex=delay
                )

                failures = await redis_client.incr(_FAILURE_KEY)
                await redis_client.expire(_FAILURE_KEY, 3600)
                if failures >= CIRCUIT_THRESHOLD:
                    await redis_client.set(_CIRCUIT_KEY, "1", ex=CIRCUIT_SECONDS)
                    logger.warning("ai_circuit_open", extra={"failures": failures})
                return

            # 成功或跳过都说明链路正常，清空连续失败计数与重试标记。
            await redis_client.delete(
                _FAILURE_KEY,
                _RETRY_KEY.format(message_id=message_id),
                _ATTEMPT_KEY.format(message_id=message_id),
            )
        except Exception:
            logger.warning("ai_worker_state_update_failed")


# ===== 进程内单例 =====
_worker: AiSortWorker | None = None


def get_ai_worker() -> AiSortWorker:
    global _worker
    if _worker is None:
        _worker = AiSortWorker()
    return _worker


async def start_ai_worker() -> None:
    if settings.ai_worker_enabled:
        await get_ai_worker().start()


async def stop_ai_worker() -> None:
    global _worker
    if _worker is not None:
        await _worker.stop()
        _worker = None
