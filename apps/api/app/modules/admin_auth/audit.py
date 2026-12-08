"""后台审计日志的写入工具。

什么操作要写审计：
- 登录成功/失败、退出登录。
- 权限不足被拒绝（越权尝试必须留痕）。
- 后续所有“改数据”的操作：改阈值、换模型、改 Prompt、删用户等。

审计日志只追加，不修改、不删除；写入时不记录密码、令牌、验证码明文。
"""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models_auth import AuditLog


def write_audit(
    db: AsyncSession,
    *,
    action: str,
    admin_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    before_value: dict[str, Any] | None = None,
    after_value: dict[str, Any] | None = None,
    ip_hash: str | None = None,
    result: str = "success",
    request_id: str | None = None,
) -> None:
    """写一条审计记录。

    这个函数只把记录加入当前事务，不主动提交。
    由调用方决定何时提交：普通接口在成功时统一提交；
    如果是“先写审计再抛异常”的场景（例如越权），调用方必须先提交再抛异常，
    否则异常会让整个事务回滚，审计就丢了。
    """
    # target_id 在数据库里是 VARCHAR(64)。
    # 越权审计会把“请求方法 + 完整路径”写进 target_id，
    # 带 UUID 的路径很容易超过 64 个字符；如果直接插入，数据库报错会导致
    # 本来应该返回 403 的请求变成 500，审计也写不进去。
    # 这里统一截断，保证审计永远能落库。
    if target_id is not None and len(target_id) > 64:
        target_id = target_id[:64]

    db.add(
        AuditLog(
            admin_id=admin_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            before_value=before_value,
            after_value=after_value,
            ip_hash=ip_hash,
            result=result,
            request_id=request_id,
        )
    )
