"""系统路由：健康检查与服务信息。

两个健康检查的区别：
- /health/live（存活检查）：只证明进程还活着，不查数据库和 Redis。
  如果这里也查依赖，依赖一挂，负载均衡会以为整个服务挂了，把所有实例都摘掉。
- /health/ready（就绪检查）：检查数据库和 Redis 是否可用。
  依赖没准备好时返回 503，负载均衡就不会把用户流量打进来。
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Response

from app.core.config import get_settings
from app.db.redis import check_redis
from app.db.session import check_database

logger = logging.getLogger(__name__)

settings = get_settings()

# 健康检查放在根路径 /health 下，不放在 /api/v1 下。
# 因为它是给运维和负载均衡看的，不属于业务接口。
health_router = APIRouter(prefix="/health", tags=["health"])

# 服务信息放在业务前缀下，方便前端确认连的是哪个环境。
system_router = APIRouter(prefix=f"{settings.api_v1_prefix}/system", tags=["system"])


@health_router.get("/live")
async def health_live() -> dict:
    """存活检查：只要进程能响应，就返回 200。"""
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "timestamp": datetime.now(UTC).isoformat(),
    }


@health_router.get("/ready")
async def health_ready(response: Response) -> dict:
    """就绪检查：数据库和 Redis 都可用才算 ready。

    任意一个不可用，HTTP 状态码改成 503。
    返回体里保留每个依赖的耗时，方便排查是哪个依赖慢。
    """
    database_ok, database_ms = await check_database()
    redis_ok, redis_ms = await check_redis()

    ready = database_ok and redis_ok
    if not ready:
        response.status_code = 503

    return {
        "status": "ok" if ready else "degraded",
        "checks": {
            "database": {"ok": database_ok, "latency_ms": database_ms},
            "redis": {"ok": redis_ok, "latency_ms": redis_ms},
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }


@system_router.get("/info")
async def system_info() -> dict:
    """返回服务基础信息，前端可以用它确认环境。"""
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "debug": settings.debug,
    }
