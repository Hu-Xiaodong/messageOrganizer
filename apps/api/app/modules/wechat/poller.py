"""微信收件轮询器（Poller）。

它解决的问题：
微信 ClawBot 没有 webhook，服务端只能主动长轮询“有没有新消息”。
于是需要一个常驻后台任务，按 bot 维度持续拉取、入库、推进游标。

四个必须讲清楚的设计点：

1. 分布式锁
   同一 bot 只能有一个 worker 拉取，否则两个 worker 各自拿到游标，
   消息会重复或乱序。锁放在 Redis，键是 bot_id，过期时间 60 秒；
   worker 崩溃后锁自动释放，其他实例可以接手。

2. 游标持久化
   游标（get_updates_buf）是不透明字符串，只存数据库、不解析。
   只有“消息入库 + 游标更新”在同一个事务提交后，游标才算前进；
   如果入库失败，游标不动，下次会重新拉到同一批消息，由唯一索引去重。

3. 退避与限流
   普通失败连续 3 次 → 退避 30 秒（官方协议）。
   命中 -14 → 该 bot 暂停 1 小时，期间不发起任何请求，后台单独统计。

4. 轮询事件与指标
   失败原因、去重命中、测试消息匹配都写 wechat_poll_events；
   成功/失败次数写 Redis 小时级计数器，后台用来画健康度柱状图。
   为什么成功次数不逐条写数据库：每 2 秒一次、每个 bot 一行，量会非常大，
   而健康度只需要聚合值，Redis 计数器足够。
"""

import asyncio
import logging
import os
import secrets
import socket
import time
import uuid
from contextlib import suppress
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.security import utc_now
from app.db.models_wechat import MessageAttachment, WechatBinding, WechatMessage, WechatPollEvent
from app.db.redis import redis_client
from app.db.session import AsyncSessionFactory
from app.modules.wechat import service
from app.modules.wechat.adapter import (
    InboundMessage,
    WechatAdapter,
    WechatAuthInvalidError,
    WechatRateLimitedError,
)

logger = logging.getLogger(__name__)
settings = get_settings()

# 附件保留 14 天（数据库设计 D-10）。
ATTACHMENT_RETENTION_DAYS = 14

# 并发处理多个绑定的上限。fake 拉取很快，10 个并发足够；
# 真实长轮询下应改为“每个 bot 一个常驻任务”，这里保留信号量防止任务爆炸。
MAX_CONCURRENT_BINDINGS = 10

# 锁释放脚本：只有锁的值还是自己的 token 时才删除，
# 防止“自己的锁已过期、别人拿到锁”后误删别人的锁。
_RELEASE_LOCK_LUA = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
"""


class WechatPoller:
    """后台轮询任务。进程内单例，由应用启动时创建。"""

    def __init__(
        self,
        adapter: WechatAdapter,
        session_factory: async_sessionmaker[AsyncSession] = AsyncSessionFactory,
    ) -> None:
        self._adapter = adapter
        self._session_factory = session_factory
        self._task: asyncio.Task | None = None
        self._running = False
        # worker 标识：配置为空时自动生成。进程重启后会变化，
        # 后台可以据此看出“上一次是哪个 worker 在拉”。
        self.worker_id = settings.wechat_worker_id or (
            f"{socket.gethostname()}-{os.getpid()}-{secrets.token_hex(2)}"
        )

    @property
    def is_running(self) -> bool:
        """后台轮询任务是否正在运行。供系统健康页展示。"""
        return self._running and self._task is not None and not self._task.done()

    async def start(self) -> None:
        """启动后台任务。重复调用不会创建多个任务。"""
        if self._task is not None:
            return
        self._running = True
        self._task = asyncio.create_task(self._run(), name="wechat-poller")
        logger.info("wechat_poller_started", extra={"worker_id": self.worker_id})

    async def stop(self) -> None:
        """停止后台任务。应用退出时调用。"""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        logger.info("wechat_poller_stopped", extra={"worker_id": self.worker_id})

    async def _run(self) -> None:
        """主循环：每隔几秒扫描一次需要轮询的绑定。

        一次 tick 的异常不能杀死整个循环，否则一次网络抖动就会让收件永久停止。
        """
        while self._running:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("wechat_poller_tick_failed")
            await asyncio.sleep(settings.wechat_poll_interval_seconds)

    async def tick(self) -> None:
        """扫描一轮所有可轮询的绑定。

        可轮询状态：qr_wait（等扫码确认）、pending_verify、active。
        限流中或退避中的绑定直接跳过，连数据库都不查。
        """
        now = utc_now()
        async with self._session_factory() as db:
            result = await db.execute(
                select(WechatBinding.binding_id)
                .where(
                    WechatBinding.status.in_(("qr_wait", "pending_verify", "active")),
                    (WechatBinding.rate_limited_until.is_(None))
                    | (WechatBinding.rate_limited_until <= now),
                    (WechatBinding.poll_backoff_until.is_(None))
                    | (WechatBinding.poll_backoff_until <= now),
                )
                .order_by(WechatBinding.last_poll_at.asc().nullsfirst())
                .limit(50)
            )
            binding_ids = list(result.scalars().all())

        if not binding_ids:
            return

        semaphore = asyncio.Semaphore(MAX_CONCURRENT_BINDINGS)

        async def guarded(binding_id: uuid.UUID) -> None:
            async with semaphore:
                try:
                    await self.process_binding(binding_id)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception(
                        "wechat_binding_process_failed",
                        extra={"binding_id": str(binding_id)},
                    )

        await asyncio.gather(*(guarded(binding_id) for binding_id in binding_ids))

    async def process_binding(self, binding_id: uuid.UUID) -> None:
        """处理单个绑定：拿锁 → 按状态拉取 → 更新游标 → 释放锁。"""
        async with self._session_factory() as db:
            binding = await db.get(WechatBinding, binding_id)
            if binding is None or binding.status not in {
                "qr_wait",
                "pending_verify",
                "active",
            }:
                return
            now = utc_now()
            if binding.rate_limited_until and binding.rate_limited_until > now:
                return
            if binding.poll_backoff_until and binding.poll_backoff_until > now:
                return
            bot_id = binding.bot_id

        lock_token = await self._acquire_lock(bot_id)
        if lock_token is None:
            # 其他 worker 正在处理这个 bot，本轮直接跳过。
            return

        try:
            async with self._session_factory() as db:
                binding = await db.get(WechatBinding, binding_id)
                if binding is None:
                    return
                if binding.status == "qr_wait":
                    await self._process_bind_session(db, binding)
                elif binding.status in {"pending_verify", "active"}:
                    await self._process_updates(db, binding)
        finally:
            await self._release_lock(bot_id, lock_token)

    # ===== 扫码会话 =====

    async def _process_bind_session(self, db: AsyncSession, binding: WechatBinding) -> None:
        """检查二维码是否已被微信确认或已过期。"""
        if not binding.bind_session_id:
            binding.status = "qr_expired"
            await db.commit()
            return

        state = await self._adapter.poll_bind_session(binding.bind_session_id)
        now = utc_now()

        if state.state == "confirmed":
            # 微信侧已确认：生成测试消息，进入待验证。
            binding.status = "pending_verify"
            binding.bound_at = now
            binding.wechat_account_id = state.wechat_account_id
            binding.verify_session_id = service.generate_verify_session_id()
            binding.test_message_text = service.generate_test_message_text()
            binding.verify_deadline = now + timedelta(
                minutes=settings.wechat_verify_timeout_minutes
            )
            # 二维码已完成使命，清掉内容，避免界面误显示。
            binding.qr_payload = None
            binding.qr_expires_at = None
            binding.last_poll_at = now
            binding.poll_worker_id = self.worker_id
            await db.commit()
            logger.info(
                "wechat_binding_confirmed",
                extra={"binding_id": str(binding.binding_id)},
            )
            return

        if state.state == "expired":
            binding.status = "qr_expired"
            binding.qr_payload = None
            binding.qr_expires_at = None
            await db.commit()
            return

        # waiting / pin_required：保持原状态。PIN 本期不启用，按等待处理。
        binding.last_poll_at = now
        binding.poll_worker_id = self.worker_id
        await db.commit()

    # ===== 消息拉取 =====

    async def _process_updates(self, db: AsyncSession, binding: WechatBinding) -> None:
        """拉取新消息、去重入库、推进游标。"""
        started = time.perf_counter()
        now = utc_now()

        try:
            result = await self._adapter.poll_updates(binding.bot_id, binding.poll_cursor)
        except WechatRateLimitedError as error:
            # -14：暂停 1 小时。期间每轮 tick 的 SQL 查询也会把它过滤掉。
            binding.rate_limited_until = now + timedelta(
                minutes=settings.wechat_rate_limit_minutes
            )
            binding.poll_fail_count = 0
            binding.poll_backoff_until = None
            self._record_event(
                db,
                binding,
                event_type="rate_limited",
                detail=str(error)[:200],
                latency_ms=_elapsed_ms(started),
            )
            await db.commit()
            await self._incr_stat("failure")
            logger.warning(
                "wechat_poll_rate_limited",
                extra={"binding_id": str(binding.binding_id)},
            )
            return
        except WechatAuthInvalidError as error:
            binding.poll_fail_count += 1
            self._record_event(
                db,
                binding,
                event_type="auth_invalid",
                detail=str(error)[:200],
                latency_ms=_elapsed_ms(started),
            )
            await self._incr_stat("failure")
            # 官方建议连续 3 次无效凭据才判定授权失效，避免一次网络抖动误判。
            if binding.poll_fail_count >= 3:
                binding.status = "expired"
                binding.poll_worker_id = None
                binding.poll_lock_until = None
            await db.commit()
            return
        except Exception as error:
            # 其余普通失败（网络超时、平台 5xx、未知异常）都走同一套退避策略。
            # 不区分具体类型，是为了保证“任何失败都不会让轮询线程停摆”。
            binding.poll_fail_count += 1
            if binding.poll_fail_count >= 3:
                binding.poll_backoff_until = now + timedelta(
                    seconds=settings.wechat_poll_backoff_seconds
                )
                binding.poll_fail_count = 0
            self._record_event(
                db,
                binding,
                event_type="timeout",
                detail=f"{type(error).__name__}: {error}"[:200],
                latency_ms=_elapsed_ms(started),
            )
            await db.commit()
            await self._incr_stat("failure")
            return

        # ===== 成功：逐条去重入库 =====
        inserted_count = 0
        duplicate_count = 0
        test_matched = False

        for message in result.messages:
            message_id = await self._insert_message(db, binding, message)
            if message_id is None:
                duplicate_count += 1
                self._record_event(
                    db,
                    binding,
                    event_type="dedupe",
                    detail=message.wechat_msg_id[:200],
                )
                continue

            inserted_count += 1

            if (
                binding.status == "pending_verify"
                and binding.test_message_text
                and message.body
                and message.body.strip() == binding.test_message_text
                and binding.bound_at is not None
                and message.occurred_at >= binding.bound_at
            ):
                binding.status = "active"
                binding.verify_deadline = None
                test_matched = True
                self._record_event(
                    db,
                    binding,
                    event_type="test_matched",
                    detail=binding.verify_session_id,
                    latency_ms=_elapsed_ms(started),
                    message_count=1,
                )

        binding.poll_fail_count = 0
        binding.poll_backoff_until = None
        binding.last_poll_at = now
        binding.poll_worker_id = self.worker_id
        binding.poll_lock_until = now + timedelta(
            seconds=settings.wechat_poll_lock_ttl_seconds
        )
        # 游标是“不透明字符串”，即使这轮没有新消息也把平台返回值存回去：
        # 1. 平台可能借返回的游标表达内部状态变化；
        # 2. 后台的“游标提交延迟”按最后提交时间计算，没有新消息时也应持续更新心跳。
        binding.poll_cursor = result.next_cursor
        binding.poll_cursor_at = now

        await db.commit()
        await self._incr_stat("success")

        if inserted_count or duplicate_count:
            logger.info(
                "wechat_poll_processed",
                extra={
                    "binding_id": str(binding.binding_id),
                    "inserted": inserted_count,
                    "duplicates": duplicate_count,
                    "test_matched": test_matched,
                },
            )

    async def _insert_message(
        self,
        db: AsyncSession,
        binding: WechatBinding,
        message: InboundMessage,
    ) -> uuid.UUID | None:
        """插入一条微信消息，重复时返回 None。

        使用 PostgreSQL 的 INSERT ... ON CONFLICT DO NOTHING：
        并发场景下两个 worker 同时插入同一条消息，只有一个能成功，
        另一个拿到空结果，不需要先查再插（先查再插存在竞态）。
        """
        dedupe_key = service.build_dedupe_key(
            binding.bot_id, message.from_user_id, message.wechat_msg_id
        )
        statement = (
            pg_insert(WechatMessage)
            .values(
                user_id=binding.user_id,
                binding_id=binding.binding_id,
                wechat_msg_id=message.wechat_msg_id,
                from_user_id=message.from_user_id,
                dedupe_key=dedupe_key,
                msg_type=message.msg_type,
                body=message.body,
                voice_transcript=message.voice_transcript,
                occurred_at=message.occurred_at,
                sort_state="pending_ai",
            )
            .on_conflict_do_nothing(index_elements=["dedupe_key"])
            .returning(WechatMessage.message_id)
        )
        result = await db.execute(statement)
        message_id = result.scalar_one_or_none()
        if message_id is None:
            return None

        # 附件元数据与消息在同一个事务里写入，避免“有消息没附件”。
        for attachment in message.attachments:
            attachment_id = uuid.uuid4()
            suffix = _suffix_for(attachment.file_name, attachment.mime_type)
            storage_key = f"{binding.binding_id}/{attachment_id}{suffix}"
            expires_at = utc_now() + timedelta(days=ATTACHMENT_RETENTION_DAYS)

            # fake 适配器直接带文件内容，这里同步落盘；
            # 真实适配器只给元数据，由下载队列异步拉取（M5 扩展）。
            if attachment.content is not None:
                await _write_attachment_file(storage_key, attachment.content)

            db.add(
                MessageAttachment(
                    attachment_id=attachment_id,
                    message_id=message_id,
                    storage_key=storage_key,
                    file_name=attachment.file_name,
                    mime_type=attachment.mime_type,
                    file_size=attachment.file_size,
                    checksum=attachment.checksum,
                    attachment_type=attachment.attachment_type,
                    expires_at=expires_at,
                )
            )

        return message_id

    # ===== 锁与指标 =====

    async def _acquire_lock(self, bot_id: str) -> str | None:
        """尝试获取某个 bot 的分布式锁。

        SET key value NX EX ttl 是原子操作：
        NX 表示键不存在才设置，EX 表示过期时间。两条命令合成一条，避免竞态。
        """
        token = f"{self.worker_id}:{uuid.uuid4().hex}"
        acquired = await redis_client.set(
            f"mo:wechat:lock:{bot_id}",
            token,
            nx=True,
            ex=settings.wechat_poll_lock_ttl_seconds,
        )
        return token if acquired else None

    async def _release_lock(self, bot_id: str, token: str) -> None:
        """释放锁，用 Lua 保证“只删自己的锁”。"""
        try:
            await redis_client.eval(
                _RELEASE_LOCK_LUA,
                1,
                f"mo:wechat:lock:{bot_id}",
                token,
            )
        except Exception:
            logger.warning("wechat_lock_release_failed", extra={"bot_id": bot_id})

    async def _incr_stat(self, field: str) -> None:
        """累加当前小时的轮询成功/失败次数。"""
        key = f"mo:wechat:poll_stats:{utc_now():%Y%m%d%H}"
        try:
            await redis_client.hincrby(key, field, 1)
            # 每次设置过期时间成本很低；保留 7 天足够后台查看近一周趋势。
            await redis_client.expire(key, 7 * 24 * 3600)
        except Exception:
            # 指标失败不能影响收件主流程。
            logger.warning("wechat_poll_stat_failed", extra={"field": field})

    def _record_event(
        self,
        db: AsyncSession,
        binding: WechatBinding,
        *,
        event_type: str,
        detail: str | None = None,
        latency_ms: int | None = None,
        message_count: int = 0,
    ) -> None:
        """写一条轮询事件，仅加入当前事务，由调用方提交。"""
        db.add(
            WechatPollEvent(
                binding_id=binding.binding_id,
                bot_id=binding.bot_id,
                worker_id=self.worker_id,
                event_type=event_type,
                detail=detail,
                message_count=message_count,
                latency_ms=latency_ms,
            )
        )


def _elapsed_ms(started: float) -> int:
    """把 perf_counter 的差值转成毫秒整数。"""
    return int((time.perf_counter() - started) * 1000)


def _suffix_for(file_name: str, mime_type: str) -> str:
    """给附件生成文件后缀。

    优先用原始文件名的后缀；没有就用 MIME 类型猜一个。
    后缀只影响本地打开方式，不参与业务判断。
    """
    suffix = Path(file_name).suffix
    if suffix:
        return suffix
    guessed = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "audio/mpeg": ".mp3",
        "audio/wav": ".wav",
        "video/mp4": ".mp4",
        "application/pdf": ".pdf",
    }.get(mime_type)
    return guessed or ".bin"


async def _write_attachment_file(storage_key: str, content: bytes) -> None:
    """把 fake 适配器提供的附件内容写到本地目录。

    用 asyncio.to_thread 包住同步文件写入：
    写文件是阻塞操作，直接写在事件循环里会卡住其他请求。
    """
    base = Path(settings.wechat_storage_dir)
    if not base.is_absolute():
        # 相对路径以 apps/api 为基准，和配置文件的定位方式保持一致。
        base = Path(__file__).resolve().parents[3] / base
    target = base / storage_key
    target.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(target.write_bytes, content)


# ===== 进程内单例 =====
# 为什么用模块级变量：FastAPI 的 lifespan 需要“启动时创建、退出时停止”，
# 但每次请求都创建新轮询器会重复拉消息。模块级单例保证一个进程只有一个轮询任务。
_poller: WechatPoller | None = None


def get_poller() -> WechatPoller:
    """获取（或创建）当前进程的轮询器。"""
    global _poller
    if _poller is None:
        from app.modules.wechat.factory import get_wechat_adapter

        _poller = WechatPoller(adapter=get_wechat_adapter())
    return _poller


async def start_wechat_poller() -> None:
    """应用启动时调用。"""
    if settings.wechat_poller_enabled:
        await get_poller().start()


async def stop_wechat_poller() -> None:
    """应用退出时调用。"""
    global _poller
    if _poller is not None:
        await _poller.stop()
        _poller = None
