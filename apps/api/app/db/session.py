"""数据库连接与会话管理。

几个名词：
- Engine（引擎）：数据库连接池的管理者。应用启动时创建一次，不要每个请求都创建。
- Session（会话）：一次数据库操作的工作单元。它负责开启事务、提交、回滚。
- 连接池：提前建立一批数据库连接，请求来了直接取，避免每次连接都握手。

本项目 API 使用异步连接（async），因为 FastAPI 是异步框架；
Celery Worker 后续会使用同步连接，因为 Celery 任务是同步模型。
两种连接共用同一份模型定义。
"""

import logging
import time
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

# create_async_engine 不会立刻连接数据库，只创建连接池管理器。
# pool_pre_ping=True：每次从池里取连接前先 ping 一下，避免拿到已经断开的旧连接。
engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    echo=False,
)

# async_sessionmaker 是“会话工厂”：调用一次生成一个 AsyncSession。
# expire_on_commit=False：提交后对象仍然可读，不会因为会话关闭而失效。
AsyncSessionFactory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖注入用的数据库会话。

    用法：
        async def endpoint(db: AsyncSession = Depends(get_db)):
            ...

    请求成功：会话在 with 结束时自动关闭。
    请求异常：先回滚，再把异常抛给全局错误处理器。
    """
    async with AsyncSessionFactory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_database() -> tuple[bool, float]:
    """检查数据库是否可用，返回 (是否可用, 耗时毫秒)。

    这个函数只执行 SELECT 1，不查业务表。
    它被 /health/ready 使用：数据库连不上时，负载均衡不应该把流量打进来。
    """
    started = time.perf_counter()
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        elapsed_ms = (time.perf_counter() - started) * 1000
        return True, round(elapsed_ms, 2)
    except Exception:
        # 健康检查可能被高频调用；这里用 warning 而不是 exception，避免刷屏。
        logger.warning("database_health_check_failed", exc_info=True)
        elapsed_ms = (time.perf_counter() - started) * 1000
        return False, round(elapsed_ms, 2)


async def close_database() -> None:
    """关闭连接池。应用退出时调用，释放数据库连接。"""
    await engine.dispose()
