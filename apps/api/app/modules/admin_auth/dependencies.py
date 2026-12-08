"""后台鉴权与角色权限（RBAC）。

RBAC（Role-Based Access Control，基于角色的访问控制）：
给每个管理员分配角色，接口声明“哪些角色可以访问”，而不是给每个人单独配权限。
好处：人员变动时只改角色，不用逐个接口调整。

本项目角色：
- product（产品）：看数据、调阈值、管 Prompt
- algorithm（算法）：管模型、跑评测
- support（客服/运营）：看用户、处理问题
- data（数据）：看报表
- admin（管理员）：全部权限，包括账号管理

M1 只落地“登录 + 角色校验 + 越权写审计”，具体每个接口允许哪些角色在 M6 补齐。
"""

import uuid
from dataclasses import dataclass

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.request import get_client_ip, get_request_id
from app.core.security import hash_ip
from app.db.models import AdminUser
from app.db.models_auth import AdminSession
from app.db.session import get_db
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_auth.service import verify_admin_session

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AdminContext:
    """一次已认证后台请求的上下文。"""

    admin: AdminUser
    session: AdminSession


async def get_admin_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AdminContext:
    """解析后台令牌并校验会话。"""
    if credentials is None or not credentials.credentials:
        raise AppError("ADMIN_AUTH_REQUIRED", "请先登录后台", 401)

    admin, session = await verify_admin_session(db, credentials.credentials)
    return AdminContext(admin=admin, session=session)


def require_roles(*allowed_roles: str):
    """生成一个“只允许指定角色访问”的依赖。

    用法：
        @router.get("/x", dependencies=[Depends(require_roles("admin"))])

    越权访问会返回 403，并写一条无法被回滚的审计记录。
    """

    async def dependency(
        request: Request,
        ctx: AdminContext = Depends(get_admin_context),
        db: AsyncSession = Depends(get_db),
    ) -> AdminContext:
        if ctx.admin.role not in allowed_roles:
            write_audit(
                db,
                action="rbac.denied",
                admin_id=ctx.admin.admin_id,
                target_type="route",
                target_id=f"{request.method} {request.url.path}",
                ip_hash=hash_ip(get_client_ip(request)),
                result="denied",
                request_id=get_request_id(request),
            )
            # 先提交审计，再抛异常；否则异常会让事务回滚，审计丢失。
            await db.commit()
            raise AppError(
                "FORBIDDEN",
                "没有权限执行该操作",
                403,
                details={"required_roles": list(allowed_roles)},
            )
        return ctx

    return dependency


def parse_uuid(value: str | None) -> uuid.UUID | None:
    """把查询参数里的字符串转成 UUID；非法值返回 None。

    审计查询允许按管理员筛选，但前端可能传空值或错误格式；
    与其让数据库报类型错误，不如宽松处理成“不筛选”。
    """
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError:
        return None
