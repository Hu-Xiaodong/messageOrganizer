"""M2 微信收件相关表

Revision ID: 0003_wechat
Revises: 0002_auth
Create Date: 2026-12-03

新增内容：
- topics：分类表。M2 先建，供 wechat_messages.topic_id 外键使用。
- wechat_bindings：用户与微信 bot 的绑定关系、轮询游标、锁与限流状态。
- wechat_messages：微信消息云端副本，dedupe_key 唯一索引保证重复投递只入库一条。
- message_attachments：附件元数据，14 天保留期。
- wechat_poll_events：轮询事件流水，后台监控的失败原因分布与去重命中统计来源。

设计说明：
- 所有时间使用 TIMESTAMPTZ（带时区），避免服务器时区变化导致排序错乱。
- 游标 poll_cursor 是不透明字符串，数据库只保存，不解析。
- 部分唯一索引（partial unique index）用于“只在特定状态下唯一”，
  例如同一用户只能有一个 active/pending_verify 绑定。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_wechat"
down_revision: str | None = "0002_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ===== 1. 分类表（M3 使用，M2 先建外键依赖）=====
    op.create_table(
        "topics",
        sa.Column(
            "topic_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=28), nullable=False),
        sa.Column(
            "origin", sa.String(length=8), server_default=sa.text("'manual'"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("origin IN ('ai','manual')", name="origin"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("topic_id"),
    )
    # 同一用户下分类名不区分大小写唯一。
    op.create_index(
        "uq_topic_name",
        "topics",
        ["user_id", sa.text("lower(name)")],
        unique=True,
    )
    op.create_index("idx_topic_user", "topics", ["user_id", "created_at"])

    # ===== 2. 微信绑定 =====
    op.create_table(
        "wechat_bindings",
        sa.Column(
            "binding_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("bot_id", sa.String(length=64), nullable=False),
        sa.Column("wechat_account_id", sa.String(length=64), nullable=True),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'unbound'"), nullable=False
        ),
        sa.Column("bind_session_id", sa.String(length=64), nullable=True),
        sa.Column("qr_payload", sa.Text(), nullable=True),
        sa.Column("qr_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verify_session_id", sa.String(length=64), nullable=True),
        sa.Column("test_message_text", sa.String(length=64), nullable=True),
        sa.Column("bound_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verify_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("poll_cursor", sa.Text(), nullable=True),
        sa.Column("poll_cursor_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("poll_worker_id", sa.String(length=64), nullable=True),
        sa.Column("poll_lock_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_poll_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "poll_fail_count", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("poll_backoff_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rate_limited_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('qr_wait','pin_wait','qr_expired','pending_verify',"
            "'active','expired','unbound')",
            name="status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("binding_id"),
    )
    op.create_index(
        "uq_binding_bot",
        "wechat_bindings",
        ["bot_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'unbound'"),
    )
    op.create_index(
        "uq_binding_user_active",
        "wechat_bindings",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('active','pending_verify')"),
    )
    op.create_index(
        "idx_binding_pollable",
        "wechat_bindings",
        ["last_poll_at"],
        postgresql_where=sa.text("status IN ('active','pending_verify','qr_wait')"),
    )

    # ===== 3. 微信消息 =====
    op.create_table(
        "wechat_messages",
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("binding_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("wechat_msg_id", sa.String(length=64), nullable=False),
        sa.Column("from_user_id", sa.String(length=64), nullable=False),
        sa.Column("dedupe_key", sa.String(length=200), nullable=False),
        sa.Column("msg_type", sa.SmallInteger(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("voice_transcript", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("topic_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "sort_state",
            sa.String(length=20),
            server_default=sa.text("'pending_ai'"),
            nullable=False,
        ),
        sa.Column("decision", sa.String(length=16), nullable=True),
        sa.Column("ai_confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("suggested_topic_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("suggestion_reason", sa.String(length=200), nullable=True),
        sa.Column("ai_run_id", sa.String(length=32), nullable=True),
        sa.Column("ai_threshold_version", sa.String(length=32), nullable=True),
        sa.Column("review_entered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "sort_state IN ('pending_ai','auto_sorted','manual_sorted','review','ignored')",
            name="sort_state",
        ),
        sa.CheckConstraint(
            "decision IS NULL OR decision IN ('accept','reselect','new_topic','ignore')",
            name="decision",
        ),
        sa.ForeignKeyConstraint(
            ["binding_id"], ["wechat_bindings.binding_id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.topic_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["suggested_topic_id"], ["topics.topic_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("message_id"),
    )
    op.create_index("uq_wechat_msg", "wechat_messages", ["dedupe_key"], unique=True)
    # 列表与详情查询都带 message_id 兜底，保证同一秒内的多条消息顺序稳定。
    op.create_index(
        "idx_wmsg_user_time",
        "wechat_messages",
        ["user_id", "occurred_at", "message_id"],
    )
    op.create_index(
        "idx_wmsg_topic_time",
        "wechat_messages",
        ["topic_id", "occurred_at", "message_id"],
        postgresql_where=sa.text("topic_id IS NOT NULL"),
    )
    op.create_index(
        "idx_wmsg_rerun",
        "wechat_messages",
        ["sort_state"],
        postgresql_where=sa.text("decision IS NULL"),
    )
    op.create_index(
        "idx_wmsg_review",
        "wechat_messages",
        ["user_id"],
        postgresql_where=sa.text("sort_state = 'review'"),
    )

    # ===== 4. 附件 =====
    op.create_table(
        "message_attachments",
        sa.Column(
            "attachment_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("attachment_type", sa.String(length=16), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "purge_state",
            sa.String(length=16),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "attachment_type IN ('audio','image','video','document','other')",
            name="attachment_type",
        ),
        sa.CheckConstraint(
            "purge_state IN ('active','soft_deleted','purged')", name="purge_state"
        ),
        sa.ForeignKeyConstraint(
            ["message_id"], ["wechat_messages.message_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("attachment_id"),
    )
    op.create_index("idx_att_message", "message_attachments", ["message_id"])
    op.create_index(
        "idx_att_purge", "message_attachments", ["purge_state", "expires_at"]
    )

    # ===== 5. 轮询事件 =====
    op.create_table(
        "wechat_poll_events",
        sa.Column("event_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("binding_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("bot_id", sa.String(length=64), nullable=True),
        sa.Column("worker_id", sa.String(length=64), nullable=True),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("detail", sa.String(length=200), nullable=True),
        sa.Column(
            "message_count", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN ('auth_invalid','rate_limited','timeout','dedupe',"
            "'test_matched','recovered')",
            name="event_type",
        ),
        sa.ForeignKeyConstraint(
            ["binding_id"], ["wechat_bindings.binding_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index("idx_poll_event_time", "wechat_poll_events", ["created_at"])
    op.create_index(
        "idx_poll_event_bot", "wechat_poll_events", ["bot_id", "created_at"]
    )


def downgrade() -> None:
    # 删除顺序与创建顺序相反，先删依赖别人的表。
    op.drop_index("idx_poll_event_bot", table_name="wechat_poll_events")
    op.drop_index("idx_poll_event_time", table_name="wechat_poll_events")
    op.drop_table("wechat_poll_events")

    op.drop_index("idx_att_purge", table_name="message_attachments")
    op.drop_index("idx_att_message", table_name="message_attachments")
    op.drop_table("message_attachments")

    op.drop_index("idx_wmsg_review", table_name="wechat_messages")
    op.drop_index("idx_wmsg_rerun", table_name="wechat_messages")
    op.drop_index("idx_wmsg_topic_time", table_name="wechat_messages")
    op.drop_index("idx_wmsg_user_time", table_name="wechat_messages")
    op.drop_index("uq_wechat_msg", table_name="wechat_messages")
    op.drop_table("wechat_messages")

    op.drop_index("idx_binding_pollable", table_name="wechat_bindings")
    op.drop_index("uq_binding_user_active", table_name="wechat_bindings")
    op.drop_index("uq_binding_bot", table_name="wechat_bindings")
    op.drop_table("wechat_bindings")

    op.drop_index("idx_topic_user", table_name="topics")
    op.drop_index("uq_topic_name", table_name="topics")
    op.drop_table("topics")
