"""后台接口密钥（A-16）。

为什么需要 API Key：
后台登录要求“密码 + 验证器动态码”，适合人操作，不适合脚本。
算法同学每天凌晨跑评测、数据同学定时导报表，都需要一种可撤销、可限权、
可单独统计用量的机器凭证，这就是 API Key。

安全设计：
- 明文只在创建时返回一次，之后数据库只有哈希；
- 可以设置过期时间，避免“一次创建永久有效”；
- 可以限制来源 IP，降低密钥被复制到其他机器使用的风险；
- 每个 Key 记录调用次数与失败次数，方便发现异常。
"""

import ipaddress
import secrets
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import hash_token, utc_now
from app.db.models_ops import AdminApiKey

# 允许的权限范围。范围做得越细，密钥泄露后的影响越小。
API_SCOPES = {
    "eval:read": "读取评测结果与生产配置",
    "metrics:read": "读取指标看板数据",
    "health:read": "读取系统健康状态",
}


def generate_api_key() -> tuple[str, str, str]:
    """生成 API Key。

    返回 (key_id, 明文密钥, 用于展示的前缀)。
    明文格式类似 mo_xxx，前缀保留前 10 位，列表里显示 mo_xxxx••••。
    """
    key_id = f"KEY{secrets.token_hex(4).upper()}"
    plain = f"mo_{secrets.token_urlsafe(24)}"
    return key_id, plain, plain[:10]


def api_key_to_public(row: AdminApiKey) -> dict:
    """把密钥行转成前端结构，永远不返回明文与哈希。"""
    now = utc_now()
    if row.revoked_at is not None:
        status = "revoked"
    elif row.expires_at is not None and row.expires_at <= now:
        status = "expired"
    else:
        status = "active"
    return {
        "key_id": row.key_id,
        "name": row.name,
        "key_masked": f"{row.key_prefix}••••",
        "scopes": row.scopes,
        "ip_whitelist": row.ip_whitelist,
        "expires_at": row.expires_at,
        "created_by": row.created_by,
        "created_at": row.created_at,
        "revoked_at": row.revoked_at,
        "last_used_at": row.last_used_at,
        "call_count": row.call_count,
        "failure_count": row.failure_count,
        "status": status,
    }


def _normalize_ip_whitelist(values: list[str]) -> list[str]:
    """校验并规范化 IP 白名单。

    支持单个 IP（192.168.1.10）和网段（10.0.0.0/8）。
    用 ipaddress 模块解析，非法值直接拒绝，避免把错误配置写进数据库。
    """
    normalized = []
    for value in values:
        text = value.strip()
        if not text:
            continue
        try:
            # strict=False 允许写 10.0.0.1/8 这种“主机地址 + 掩码”的简写。
            network = ipaddress.ip_network(text, strict=False)
        except ValueError as exc:
            raise AppError(
                "API_KEY_IP_INVALID",
                f"IP 白名单格式不正确：{text}",
                400,
            ) from exc
        normalized.append(str(network))
    return normalized


def _ip_allowed(client_ip: str, whitelist: list[str]) -> bool:
    """判断来源 IP 是否在白名单内。空名单表示不限制。"""
    if not whitelist:
        return True
    try:
        address = ipaddress.ip_address(client_ip)
    except ValueError:
        return False
    for item in whitelist:
        try:
            if address in ipaddress.ip_network(item, strict=False):
                return True
        except ValueError:
            continue
    return False


async def list_api_keys(db: AsyncSession) -> dict:
    """列出全部密钥（不返回明文）。"""
    rows = (
        await db.scalars(
            select(AdminApiKey).order_by(AdminApiKey.created_at.desc())
        )
    ).all()
    return {
        "items": [api_key_to_public(row) for row in rows],
        "scopes": [{"key": key, "description": text} for key, text in API_SCOPES.items()],
        "usage": await key_usage_summary(db),
    }


async def create_api_key(
    db: AsyncSession,
    *,
    name: str,
    scopes: list[str],
    expires_days: int | None,
    ip_whitelist: list[str],
    created_by: str,
) -> tuple[AdminApiKey, str]:
    """创建密钥，返回行与明文。明文只在这里出现一次。"""
    invalid_scopes = [scope for scope in scopes if scope not in API_SCOPES]
    if invalid_scopes:
        raise AppError(
            "API_KEY_SCOPE_INVALID",
            f"不支持的权限范围：{', '.join(invalid_scopes)}",
            400,
        )
    normalized_ips = _normalize_ip_whitelist(ip_whitelist)

    key_id, plain, prefix = generate_api_key()
    expires_at = None
    if expires_days is not None:
        expires_at = utc_now() + timedelta(days=expires_days)

    row = AdminApiKey(
        key_id=key_id,
        name=name.strip(),
        key_prefix=prefix,
        # 只存 HMAC 哈希，数据库泄露也拿不到可用密钥。
        key_hash=hash_token(plain),
        scopes=scopes,
        ip_whitelist=normalized_ips,
        expires_at=expires_at,
        created_by=created_by,
    )
    db.add(row)
    await db.flush()
    return row, plain


async def revoke_api_key(db: AsyncSession, key_id: str) -> AdminApiKey:
    """撤销密钥。撤销后立即失效，但保留行用于审计。"""
    row = await db.get(AdminApiKey, key_id)
    if row is None:
        raise AppError("API_KEY_NOT_FOUND", "密钥不存在", 404)
    if row.revoked_at is not None:
        raise AppError("API_KEY_REVOKED", "密钥已撤销", 409)
    row.revoked_at = utc_now()
    await db.flush()
    return row


async def authenticate_api_key(
    db: AsyncSession,
    *,
    raw_key: str | None,
    client_ip: str,
    required_scope: str,
) -> AdminApiKey:
    """校验 API Key。

    失败时尽量累计 failure_count，但只在能找到对应 Key 时累计；
    完全未知的密钥不会写入任何行，避免被随机字符串刷大表。
    """
    if not raw_key:
        raise AppError("API_KEY_REQUIRED", "请提供 X-API-Key 请求头", 401)

    row = await db.scalar(
        select(AdminApiKey).where(AdminApiKey.key_hash == hash_token(raw_key))
    )
    if row is None:
        raise AppError("API_KEY_INVALID", "API Key 无效", 401)

    async def fail(code: str, message: str, status_code: int = 401):
        row.failure_count += 1
        await db.commit()
        raise AppError(code, message, status_code)

    if row.revoked_at is not None:
        await fail("API_KEY_REVOKED", "API Key 已撤销")
    if row.expires_at is not None and row.expires_at <= utc_now():
        await fail("API_KEY_EXPIRED", "API Key 已过期")
    if not _ip_allowed(client_ip, row.ip_whitelist or []):
        await fail("API_KEY_IP_DENIED", "来源 IP 不在白名单内", 403)
    if required_scope not in (row.scopes or []):
        await fail("API_KEY_SCOPE_DENIED", "API Key 没有该接口的权限", 403)

    row.call_count += 1
    row.last_used_at = utc_now()
    await db.commit()
    return row


def require_api_scope(scope: str):
    """生成“要求某个权限范围”的 FastAPI 依赖。

    用法：
        dependencies=[Depends(require_api_scope("eval:read"))]

    与后台会话鉴权完全独立：API Key 请求不要求管理员登录，
    但只能访问明确开放给机器的只读接口。
    """
    from fastapi import Depends, Request
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.request import get_client_ip
    from app.db.session import get_db

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
    ) -> AdminApiKey:
        return await authenticate_api_key(
            db,
            raw_key=request.headers.get("X-API-Key"),
            client_ip=get_client_ip(request),
            required_scope=scope,
        )

    return dependency


async def key_usage_summary(db: AsyncSession) -> dict:
    """密钥总用量，用于后台概览。"""
    total_calls = await db.scalar(
        select(func.coalesce(func.sum(AdminApiKey.call_count), 0))
    )
    total_failures = await db.scalar(
        select(func.coalesce(func.sum(AdminApiKey.failure_count), 0))
    )
    active = await db.scalar(
        select(func.count())
        .select_from(AdminApiKey)
        .where(AdminApiKey.revoked_at.is_(None))
    )
    return {
        "active_keys": int(active or 0),
        "total_calls": int(total_calls or 0),
        "total_failures": int(total_failures or 0),
    }
