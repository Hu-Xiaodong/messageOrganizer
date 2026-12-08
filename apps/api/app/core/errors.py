"""统一错误处理。

接口出错时，前端需要拿到稳定的结构：
- code：业务错误码，前端用它判断该提示什么。
- message：给用户看的文案。
- details：可选的补充信息，方便排查。
- request_id：请求编号，用户报错时把它发给客服或开发，能直接定位日志。

为什么不用直接抛 HTTPException：
HTTPException 只能表达“状态码 + 文案”，没有业务错误码，也没有统一结构。
自定义 AppError 可以把业务语义带出来，再由全局处理器统一转成响应。
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    """业务异常。

    使用示例：
        raise AppError(code="AUTH_CODE_EXPIRED", message="验证码已过期", status_code=400)

    参数：
    - code：业务错误码，建议全大写 + 下划线。
    - message：可展示的提示文案。
    - status_code：HTTP 状态码，默认 400。
    - details：额外信息，例如字段名、限制次数。
    """

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def _request_id(request: Request) -> str:
    """从请求上下文中取 request_id；取不到就返回 unknown。"""
    return getattr(request.state, "request_id", "unknown")


def register_exception_handlers(app: FastAPI) -> None:
    """把异常处理器注册到 FastAPI 应用上。

    这个函数在 main.py 创建应用时调用一次。
    """

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        """处理可预期的业务异常，不打印堆栈，避免日志噪音。"""
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
                "request_id": _request_id(request),
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        """处理未预期异常。

        这类异常说明代码有 bug 或依赖挂了，必须打印完整堆栈。
        但返回给前端的内容要模糊，不能把数据库地址、SQL 等内部信息暴露出去。
        """
        logger.exception(
            "unhandled_exception",
            extra={"request_id": _request_id(request), "path": request.url.path},
        )
        return JSONResponse(
            status_code=500,
            content={
                "code": "INTERNAL_ERROR",
                "message": "服务暂时不可用，请稍后重试",
                "details": {},
                "request_id": _request_id(request),
            },
        )
