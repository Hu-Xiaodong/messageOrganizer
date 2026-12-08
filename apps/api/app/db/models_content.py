"""内容归类相关的数据库模型（M3 完整实现）。

M2 先建 topics 表，因为 wechat_messages.topic_id 需要外键指向它。
表结构以《数据库设计》2.4 为准：

- 一个分类属于一个用户，名字在用户范围内不区分大小写唯一；
- origin 区分 AI 自动创建与用户手动创建，后台策略会用到。
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Topic(Base):
    """用户自定义或 AI 自动生成的分类。"""

    __tablename__ = "topics"
    __table_args__ = (
        CheckConstraint("origin IN ('ai','manual')", name="origin"),
        # 同一用户下分类名不区分大小写唯一。
        # 用表达式索引实现：lower(name) 相同就视为重名。
        Index("uq_topic_name", "user_id", text("lower(name)"), unique=True),
        Index("idx_topic_user", "user_id", "created_at"),
    )

    topic_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    # 分类名最长 28 个字符，与移动端输入限制一致。
    name: Mapped[str] = mapped_column(String(28), nullable=False)
    origin: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default=text("'manual'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    # 归档时间。M6 分类治理允许把“孤儿分类”或“已合并分类”归档：
    # 归档不是删除，历史消息仍然保留，只是分类列表默认不再展示它。
    # 用可空时间而不是布尔值，方便回答“什么时候归档的”。
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
