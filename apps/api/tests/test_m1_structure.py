"""M1 路由与数据库模型的“结构测试”。

这类测试不启动数据库，只确认：
- 接口确实注册到了应用里（路径拼写错误会被发现）。
- M1 需要的表都在 SQLAlchemy 元数据中（模型漏定义会被发现）。
"""

from app.db import models  # noqa: F401  导入后 M1 表才会注册到 Base.metadata
from app.db.base import Base
from app.main import app


def test_m1_routes_registered() -> None:
    """检查移动端与后台的 M1 接口路径都存在。"""
    paths = set(app.openapi()["paths"].keys())

    expected = {
        "/api/v1/auth/captcha",
        "/api/v1/auth/captcha/verify",
        "/api/v1/auth/code",
        "/api/v1/auth/login",
        "/api/v1/auth/session/verify",
        "/api/v1/auth/session/logout",
        "/api/v1/devices",
        "/api/admin/v1/auth/login",
        "/api/admin/v1/auth/totp/setup",
        "/api/admin/v1/auth/totp/bind",
        "/api/admin/v1/auth/me",
        "/api/admin/v1/auth/logout",
        "/api/admin/v1/audit-logs",
    }
    assert expected.issubset(paths)


def test_m1_tables_registered() -> None:
    """检查 M1 所有表都定义在模型元数据里。"""
    expected = {
        "devices",
        "login_records",
        "login_codes",
        "captcha_tokens",
        "login_rate_limits",
        "user_sessions",
        "admin_sessions",
        "admin_password_history",
        "admin_recovery_codes",
        "audit_logs",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_admin_users_has_m1_columns() -> None:
    """后台管理员必须补齐 TOTP 与锁定所需字段。"""
    columns = set(Base.metadata.tables["admin_users"].columns.keys())
    assert {"totp_bound", "failed_count", "locked_until", "last_login_at"} <= columns


def test_user_sessions_store_token_hash_only() -> None:
    """会话表必须存 token_hash，不能有明文 token 字段。"""
    columns = set(Base.metadata.tables["user_sessions"].columns.keys())
    assert "token_hash" in columns
    assert "token" not in columns


def test_captcha_tokens_store_hash_only() -> None:
    """滑块凭证必须存哈希，不能存明文 token（技术方案 DB-F05）。"""
    columns = set(Base.metadata.tables["captcha_tokens"].columns.keys())
    assert "token_hash" in columns
    assert "token" not in columns
