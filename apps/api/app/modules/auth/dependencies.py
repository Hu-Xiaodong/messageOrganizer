"""移动端鉴权依赖。

FastAPI 的“依赖注入”（Dependency Injection）可以理解为：
接口函数声明“我需要一个当前用户”，框架在调用接口前自动解析令牌、查数据库，
把结果作为参数传进来。这样每个接口不用重复写鉴权代码。

令牌放在 HTTP 请求头里：
    Authorization: Bearer <token>
Bearer 的意思是“持有者令牌”——谁拿到这串令牌，谁就被当作该用户。
所以令牌必须保存在手机的安全存储里，不能写日志、不能拼在网址上。
"""

from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import User
from app.db.models_auth import UserSession
from app.db.session import get_db
from app.modules.auth.service import verify_user_session

# auto_error=False：没有令牌时不由 FastAPI 直接返回 403，
# 而是交给我们返回统一的错误结构（code/message/request_id）。
_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    """一次已认证请求的上下文：当前用户 + 当前会话。"""

    user: User
    session: UserSession


async def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    """解析 Authorization 头并校验会话。

    任何需要登录的接口，只要声明 `ctx: AuthContext = Depends(get_auth_context)`，
    就自动获得鉴权能力。
    """
    if credentials is None or not credentials.credentials:
        raise AppError(
            code="AUTH_REQUIRED",
            message="请先登录",
            status_code=401,
        )

    user, session = await verify_user_session(db, credentials.credentials)
    return AuthContext(user=user, session=session)
