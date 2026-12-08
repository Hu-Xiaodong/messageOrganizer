"""M4 移动端增量同步

Revision ID: 0005_mobile_sync
Revises: 0004_ai
Create Date: 2026-12-03

新增内容：
1. wechat_messages.updated_at：同步游标。
   消息插入、AI 归类、人工决定都会刷新它。
   只按 occurred_at 拉取会漏掉“旧消息后来被 AI 处理”的状态变化。
2. idx_wmsg_sync：按用户 + 更新时间 + 消息 ID 的键集分页索引。
3. device_sync_state：每台设备最近同步到的位置与台账。

为什么用键集分页（keyset pagination）而不是 OFFSET：
OFFSET 翻到后面会越来越慢，而且翻页期间有新数据插入会导致重复/漏行。
键集分页用“上一页最后一行的排序值”作为下一页起点，稳定且能走索引。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_mobile_sync"
down_revision: str | None = "0004_ai"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ===== 1. 消息更新时间 =====
    op.add_column(
        "wechat_messages",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "idx_wmsg_sync",
        "wechat_messages",
        ["user_id", "updated_at", "message_id"],
    )

    # ===== 2. 设备同步位点 =====
    op.create_table(
        "device_sync_state",
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("synced_until_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("synced_until_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "archived_count", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["device_id"], ["devices.device_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("device_id"),
    )


def downgrade() -> None:
    op.drop_table("device_sync_state")
    op.drop_index("idx_wmsg_sync", table_name="wechat_messages")
    op.drop_column("wechat_messages", "updated_at")
