"""FastAPI 应用入口。

启动命令（在 apps/api 目录）：
    uv run python -m scripts.run_dev --port 8000

为什么不用 `uvicorn app.main:app` 直接启动：
uvicorn 命令行会先创建事件循环、再导入应用，导致 Windows 上
psycopg 异步所需的 Selector 事件循环来不及切换（详见 scripts/run_dev.py）。

这个文件负责：
1. 创建 FastAPI 应用。
2. 配置日志、跨域、请求 ID。
3. 注册全局错误处理。
4. 挂载各业务模块的路由。
5. 应用退出时关闭数据库和 Redis 连接。
"""

import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.metrics import REQUEST_DURATION, REQUEST_TOTAL
from app.db.redis import close_redis
from app.db.session import close_database
from app.modules.admin_auth.router import admin_audit_router, admin_auth_router
from app.modules.ai.router import ai_admin_router
from app.modules.ai.worker import start_ai_worker, stop_ai_worker
from app.modules.attachments.router import attachments_router
from app.modules.auth.router import auth_router, devices_router
from app.modules.dashboard.router import dashboard_router
from app.modules.governance.classification_router import classification_router
from app.modules.governance.user_admin_router import user_admin_router
from app.modules.messages.router import messages_router
from app.modules.system.router import health_router, system_router
from app.modules.system_admin.accounts_router import accounts_router
from app.modules.system_admin.alerts_router import alerts_router
from app.modules.system_admin.api_keys_router import api_keys_router, open_api_router
from app.modules.system_admin.flags_router import flags_router
from app.modules.system_admin.health_help_router import system_info_router
from app.modules.system_admin.jobs_router import jobs_router
from app.modules.system_admin.scheduler import start_scheduler, stop_scheduler
from app.modules.wechat.admin_router import admin_wechat_router
from app.modules.wechat.poller import start_wechat_poller, stop_wechat_poller
from app.modules.wechat.router import wechat_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期。

    yield 之前是启动逻辑，yield 之后是关闭逻辑。
    这里不在启动时强制连接数据库：依赖没启动时，API 仍然可以启动，
    由 /health/ready 返回 503，方便本地先单独调前端。
    """
    settings = get_settings()
    # 生产配置门禁：不通过就直接退出，不允许带着不安全配置启动。
    # 放在 lifespan（应用启停钩子）里而不是模块顶层，是因为模块级代码
    # 在单元测试导入 app.main 时也会执行，那样测试环境会被门禁拦住。
    if settings.enforce_production_checks:
        from app.core.production import enforce

        enforce(settings)
    logger.info(
        "application_starting",
        extra={"environment": settings.environment, "version": settings.app_version},
    )
    # 启动微信收件轮询 worker。
    # 它不阻塞启动：任务在后台循环，Redis/数据库暂时不可用时只会记录错误，
    # 等依赖恢复后自动继续，不影响 API 先对外提供服务。
    await start_wechat_poller()
    # 再启动 AI 归类 Worker：它扫描 pending_ai 消息，调用归类器。
    await start_ai_worker()
    # M6 定时任务调度：附件清理、用户删除、告警检查等。
    await start_scheduler()
    yield
    logger.info("application_stopping")
    # 先停调度器，避免关闭过程中又触发新任务；
    # 再停 AI Worker，最后停微信轮询，保证生产端先停、消费端后停。
    await stop_scheduler()
    await stop_ai_worker()
    await stop_wechat_poller()
    # 再关 Redis，最后关数据库；顺序不影响正确性，但保持固定习惯。
    await close_redis()
    await close_database()
    logger.info("application_stopped")


def create_app() -> FastAPI:
    """创建并配置 FastAPI 应用。

    拆成函数而不是模块级 app，是为了测试时可以创建独立实例，
    也方便以后按环境加不同中间件。
    """
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="个人文档助手服务端",
        version=settings.app_version,
        description="账号、微信收件、AI 归类、后台管理接口",
        debug=settings.debug,
        lifespan=lifespan,
        # 生产环境关闭接口文档页（/docs、/redoc）和机器可读的 OpenAPI 描述。
        # 原因：接口文档会暴露全部路径、参数结构，等于把攻击面清单交给对手。
        # 放在 create_app 而不是 lifespan 里，是因为这三个参数只在创建应用时读取，
        # 之后再改 settings 也不会生效，所以门禁校验失败时进程反正起不来，
        # 不存在“先开文档再关”的窗口。
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    # 跨域：浏览器里的管理后台（localhost:5173）访问 API（localhost:8000）时，
    # 浏览器会先检查服务端是否允许。allow_origins 必须写具体地址，
    # 不能写 * 同时 allow_credentials=True，浏览器会拒绝。
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    # 生产环境拒绝接口文档页的访问。
    # docs_url=None 只是不挂载 /docs；/openapi.json 也不挂载。
    # 这里再加一道：即使将来有人误开了 openapi_url，文档页仍然拿不到。
    if settings.is_production:

        @app.middleware("http")
        async def block_docs(request: Request, call_next):
            """生产环境把文档相关路径直接拒掉。"""
            if request.url.path in {"/docs", "/redoc", "/openapi.json"}:
                return JSONResponse(
                    status_code=404, content={"detail": "Not Found"}
                )
            return await call_next(request)

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        """给每个请求生成一个编号，记录耗时，并采集监控指标。

        前端报错时把 X-Request-ID 发给开发，就能在日志里精确定位这一次请求。
        健康检查频率高，不记录日志，避免日志噪音。
        """
        request_id = request.headers.get("X-Request-ID") or f"req_{uuid4().hex}"
        request.state.request_id = request_id
        started = time.perf_counter()
        response = None
        # 指标里用的路径名。默认取“路由模板”，拿不到时退回真实路径。
        # 不用真实路径的原因见 app/core/metrics.py 的注释：
        # 路径里的 ID 会让时间序列数量无限增长。
        metric_path = request.url.path
        try:
            response = await call_next(request)
            return response
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)

            # call_next 执行完后，request.scope["route"] 才有值。
            route = request.scope.get("route")
            if route is not None:
                metric_path = getattr(route, "path", metric_path)

            if request.url.path not in {"/health/live", "/health/ready", "/metrics"}:
                REQUEST_TOTAL.labels(
                    method=request.method,
                    path=metric_path,
                    status=str(response.status_code if response else 500),
                ).inc()
                REQUEST_DURATION.labels(
                    method=request.method, path=metric_path
                ).observe(duration_ms / 1000)
                logger.info(
                    "request_completed",
                    extra={
                        "request_id": request_id,
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code if response else 500,
                        "duration_ms": duration_ms,
                    },
                )
            if response is not None:
                response.headers["X-Request-ID"] = request_id

    if settings.metrics_enabled:

        @app.get("/metrics", include_in_schema=False)
        async def metrics() -> Response:
            """Prometheus 抓取指标的入口，返回纯文本格式。"""
            return Response(
                content=generate_latest(),
                media_type=CONTENT_TYPE_LATEST,
            )

    register_exception_handlers(app)

    # 健康检查与系统信息
    app.include_router(health_router)
    app.include_router(system_router)

    # M1 移动端账号与会话
    app.include_router(auth_router)
    app.include_router(devices_router)

    # M1 后台账号、审计
    app.include_router(admin_auth_router)
    app.include_router(admin_audit_router)

    # M2 微信收件（移动端 + 后台监控）
    app.include_router(wechat_router)
    app.include_router(admin_wechat_router)

    # M3 AI 归类配置、评测与质量台
    app.include_router(ai_admin_router)

    # M4 移动端消息增量同步与未归类人工决定
    app.include_router(messages_router)

    # M5 微信附件下载（保留期与清理见 scripts/purge_attachments.py）
    app.include_router(attachments_router)

    # M6 后台运营：总览、指标、分类治理、用户管理
    app.include_router(dashboard_router)
    app.include_router(classification_router)
    app.include_router(user_admin_router)

    # M6 系统管理：开关、告警、账号、密钥、定时任务、健康、帮助
    app.include_router(flags_router)
    app.include_router(alerts_router)
    app.include_router(accounts_router)
    app.include_router(api_keys_router)
    app.include_router(open_api_router)
    app.include_router(jobs_router)
    app.include_router(system_info_router)

    @app.get("/", tags=["root"])
    async def root() -> dict:
        """根路径，返回服务名和文档地址，方便第一次访问确认服务已启动。"""
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "docs": "/docs",
            "health": "/health/ready",
        }

    return app


app = create_app()
