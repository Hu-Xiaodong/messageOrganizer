"""Redis 连接管理。

Redis 在本项目里的用途：
- 配置缓存：阈值、Prompt、模型路由读多写少。
- 分布式锁：同一个微信 bot 只能有一个 Poller 在拉消息。
- 限流：验证码 60 秒一次、IP 24 小时 50 次。
- Celery 的任务队列中间人。

注意：Redis 不是数据库，不能当唯一数据源。
队列丢了可以从数据库补偿；锁丢了最多重复执行一次，业务必须幂等。
"""

import logging
import time

from redis.asyncio import Redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

# from_url 不会立刻建立连接，第一次执行命令时才连。
# decode_responses=True：把 Redis 返回的字节转成字符串，业务代码不用手动 decode。
redis_client: Redis = Redis.from_url(settings.redis_url, decode_responses=True)


async def check_redis() -> tuple[bool, float]:
    """检查 Redis 是否可用，返回 (是否可用, 耗时毫秒)。"""
    started = time.perf_counter()
    try:
        await redis_client.ping()
        elapsed_ms = (time.perf_counter() - started) * 1000
        return True, round(elapsed_ms, 2)
    except Exception:
        logger.warning("redis_health_check_failed", exc_info=True)
        elapsed_ms = (time.perf_counter() - started) * 1000
        return False, round(elapsed_ms, 2)


async def close_redis() -> None:
    """关闭 Redis 连接。应用退出时调用。"""
    await redis_client.aclose()
