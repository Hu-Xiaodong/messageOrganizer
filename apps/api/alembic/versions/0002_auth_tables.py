"""M1 账号与会话相关表

Revision ID: 0002_auth
Revises: 0001_initial
Create Date: 2026-12-03

新增内容：
- admin_users 增加 TOTP 绑定状态、失败次数、锁定时间、最近登录时间。
- 设备、登录历史、邮箱验证码、滑块凭证、发送限流、用户会话。
- 后台会话、密码历史、恢复码、审计日志。

说明：所有敏感值（验证码、会话令牌、滑块凭证）都只存哈希，不存明文。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_auth"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ===== 1. 后台管理员补充安全字段 =====
    op.add_column(
        "admin_users",
        sa.Column(
            "totp_bound",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "admin_users",
        sa.Column(
            "failed_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "admin_users",
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "admin_users",
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )

    # ===== 2. 用户设备 =====
    op.create_table(
        "devices",
        sa.Column(
            "device_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("anon_id", sa.String(length=32), nullable=False),
        sa.Column("platform", sa.String(length=16), nullable=False),
        sa.Column("app_version", sa.String(length=32), nullable=True),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("platform IN ('ios', 'android')", name="platform"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            name="fk_devices_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("device_id", name="pk_devices"),
    )
    op.create_index("uq_device_anon", "devices", ["anon_id"], unique=True)
    op.create_index("idx_device_user", "devices", ["user_id", "last_seen_at"])

    # ===== 3. 登录历史 =====
    op.create_table(
        "login_records",
        sa.Column("record_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "logged_in_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["devices.device_id"],
            name="fk_login_records_device_id_devices",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            name="fk_login_records_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("record_id", name="pk_login_records"),
    )
    op.create_index("idx_login_user_time", "login_records", ["user_id", "logged_in_at"])
    op.create_index("idx_login_recent", "login_records", ["logged_in_at"])

    # ===== 4. 邮箱验证码 =====
    op.create_table(
        "login_codes",
        sa.Column("code_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "attempts",
            sa.SmallInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("code_id", name="pk_login_codes"),
    )
    op.create_index("uq_code_request", "login_codes", ["request_id"], unique=True)
    op.create_index("idx_code_email", "login_codes", ["email", "created_at"])
    op.create_index(
        "idx_code_expire",
        "login_codes",
        ["expires_at"],
        postgresql_where=sa.text("consumed_at IS NULL"),
    )

    # ===== 5. 滑块验证凭证 =====
    op.create_table(
        "captcha_tokens",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("answer_x", sa.SmallInteger(), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=True),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("token_hash", name="pk_captcha_tokens"),
    )
    op.create_index(
        "idx_captcha_expire",
        "captcha_tokens",
        ["expires_at"],
        postgresql_where=sa.text("consumed_at IS NULL"),
    )

    # ===== 6. 发送验证码限流流水 =====
    op.create_table(
        "login_rate_limits",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("scope", sa.String(length=8), nullable=False),
        sa.Column("scope_key", sa.String(length=128), nullable=False),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("scope IN ('email', 'ip')", name="scope"),
        sa.PrimaryKeyConstraint("id", name="pk_login_rate_limits"),
    )
    op.create_index(
        "idx_rate_email",
        "login_rate_limits",
        ["scope", "scope_key", "sent_at"],
    )

    # ===== 7. 用户会话 =====
    op.create_table(
        "user_sessions",
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["devices.device_id"],
            name="fk_user_sessions_device_id_devices",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            name="fk_user_sessions_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("session_id", name="pk_user_sessions"),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
    )
    op.create_index(
        "idx_session_user",
        "user_sessions",
        ["user_id", "created_at"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index(
        "idx_session_expire",
        "user_sessions",
        ["expires_at"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    # ===== 8. 后台会话 =====
    op.create_table(
        "admin_sessions",
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("admin_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["admin_id"],
            ["admin_users.admin_id"],
            name="fk_admin_sessions_admin_id_admin_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("session_id", name="pk_admin_sessions"),
        sa.UniqueConstraint("token_hash", name="uq_admin_sessions_token_hash"),
    )
    op.create_index(
        "idx_admin_session_expire",
        "admin_sessions",
        ["expires_at"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    # ===== 9. 后台密码历史 =====
    op.create_table(
        "admin_password_history",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("admin_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["admin_id"],
            ["admin_users.admin_id"],
            name="fk_admin_password_history_admin_id_admin_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_admin_password_history"),
    )
    op.create_index(
        "idx_admin_password_history",
        "admin_password_history",
        ["admin_id", "created_at"],
    )

    # ===== 10. 后台恢复码 =====
    op.create_table(
        "admin_recovery_codes",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("admin_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["admin_id"],
            ["admin_users.admin_id"],
            name="fk_admin_recovery_codes_admin_id_admin_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_admin_recovery_codes"),
        sa.UniqueConstraint("code_hash", name="uq_admin_recovery_codes_code_hash"),
    )
    op.create_index("idx_admin_recovery", "admin_recovery_codes", ["admin_id"])

    # ===== 11. 审计日志 =====
    op.create_table(
        "audit_logs",
        sa.Column("audit_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("admin_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=True),
        sa.Column("target_id", sa.String(length=64), nullable=True),
        sa.Column("before_value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after_value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "result",
            sa.String(length=12),
            server_default=sa.text("'success'"),
            nullable=False,
        ),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "result IN ('success', 'failure', 'denied')",
            name="result",
        ),
        sa.PrimaryKeyConstraint("audit_id", name="pk_audit_logs"),
    )
    op.create_index("idx_audit_time", "audit_logs", ["created_at"])
    op.create_index("idx_audit_admin", "audit_logs", ["admin_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_audit_admin", table_name="audit_logs")
    op.drop_index("idx_audit_time", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("idx_admin_recovery", table_name="admin_recovery_codes")
    op.drop_table("admin_recovery_codes")

    op.drop_index("idx_admin_password_history", table_name="admin_password_history")
    op.drop_table("admin_password_history")

    op.drop_index("idx_admin_session_expire", table_name="admin_sessions")
    op.drop_table("admin_sessions")

    op.drop_index("idx_session_expire", table_name="user_sessions")
    op.drop_index("idx_session_user", table_name="user_sessions")
    op.drop_table("user_sessions")

    op.drop_index("idx_rate_email", table_name="login_rate_limits")
    op.drop_table("login_rate_limits")

    op.drop_index("idx_captcha_expire", table_name="captcha_tokens")
    op.drop_table("captcha_tokens")

    op.drop_index("idx_code_expire", table_name="login_codes")
    op.drop_index("idx_code_email", table_name="login_codes")
    op.drop_index("uq_code_request", table_name="login_codes")
    op.drop_table("login_codes")

    op.drop_index("idx_login_recent", table_name="login_records")
    op.drop_index("idx_login_user_time", table_name="login_records")
    op.drop_table("login_records")

    op.drop_index("idx_device_user", table_name="devices")
    op.drop_index("uq_device_anon", table_name="devices")
    op.drop_table("devices")

    op.drop_column("admin_users", "last_login_at")
    op.drop_column("admin_users", "locked_until")
    op.drop_column("admin_users", "failed_count")
    op.drop_column("admin_users", "totp_bound")
