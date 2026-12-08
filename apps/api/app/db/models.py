"""核心数据库模型（用户与管理员）。

M0 建了两张基础表：
- users：移动端用户。邮箱登录后才创建，未登录用户没有这一行。
- admin_users：后台管理员。密码 + TOTP 二次验证。

M1 新增的会话、验证码、设备、审计等表放在 models_auth.py。
文件末尾会导入 models_auth，保证 SQLAlchemy 的 Base.metadata 能收集全部表；
Alembic 生成迁移时才能看到完整的表结构。
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    """移动端用户。

    这个对象对应数据库的 users 表。
    一行代表一个用邮箱登录过的用户；未登录用户没有这一行，符合“不登录也能用”的产品约束。
    """

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            # disabled 是 M6 用户管理新增的状态：运营可以先禁用观察，数据完整保留。
            "status IN ('active', 'disabled', 'deleting', 'deleted')",
            name="status",
        ),
        # 部分索引：只给活跃用户建索引，索引更小，登录查询更快。
        Index("idx_users_status", "status", postgresql_where=text("status = 'active'")),
        # 后台用户列表按注册时间、上次登录时间筛选，这两个索引避免全表扫描。
        Index("idx_users_created", "created_at"),
        Index("idx_users_last_login", "last_login_at"),
        # 待删除账号扫描：只给 deleting 状态建索引，清理任务能快速找到待处理行。
        Index(
            "idx_users_pending_delete",
            "deletion_requested_at",
            postgresql_where=text("status = 'deleting'"),
        ),
    )

    # 用户唯一标识。UUID 由数据库生成，避免多端生成冲突。
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )

    # 邮箱。CITEXT 是大小写不敏感的文本类型，Alice@example.com 和 alice@example.com 视为同一个。
    # 允许为空，是为了兼容未来可能出现的其他登录方式；当前邮箱登录一定会有值。
    email: Mapped[str | None] = mapped_column(CITEXT, unique=True, nullable=True)

    # 展示名称，用户可不填。
    display_name: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # 账号状态：active 正常，deleting 删除中，deleted 已删除。
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'active'"),
    )

    # 上一次登录时间，用于登录后的提示。
    previous_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 最近一次登录时间。
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 累计登录次数。
    login_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    # 用户申请删除账号的时间；异步清理任务会用到。
    deletion_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 发起删除的管理员标识。审计表里也有，这里保留一份方便从用户行直接追溯。
    deletion_requested_by: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    # 云端数据物理清除完成的时间。status 变成 deleted 时必须同时写入。
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    # onupdate=func.now() 表示通过 ORM 更新这一行时，自动刷新更新时间。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )


class AdminUser(Base):
    """后台管理员。

    后台是高价值目标，所以：
    - 密码只存 Argon2id 哈希，不存明文（M1 实现）。
    - 登录需要密码 + TOTP 二次验证（M1 实现）。
    - 角色决定能看哪些菜单、能调哪些配置。
    """

    __tablename__ = "admin_users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('product', 'algorithm', 'support', 'data', 'admin')",
            name="role",
        ),
        CheckConstraint(
            "status IN ('active', 'disabled')",
            name="status",
        ),
        Index("idx_admin_users_role", "role"),
    )

    admin_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    email: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Argon2id 哈希后的密码。长度留足，算法升级也不需要改表。
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    # 角色：产品、算法、客服/运营、数据、管理员。
    role: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'admin'")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'")
    )

    # TOTP 密钥。M1 绑定验证器时写入；未绑定为空。
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 是否已完成验证器绑定。未绑定时禁止进入后台业务页。
    totp_bound: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )

    # 连续登录失败次数。登录成功清零；达到上限后锁定一段时间。
    failed_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    # 锁定截止时间；为空表示未锁定。
    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 最近一次成功登录时间。
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )


# 放在文件最末尾导入，避免循环导入：
# models_auth / models_wechat 只依赖 Base，不依赖本文件的类；
# 导入后所有表都会注册到 Base.metadata，Alembic 才能看到完整结构。
from app.db import (  # noqa: E402  # 故意放在文件末尾，避免循环导入
    models_ai,  # noqa: F401  # M3 AI 归类配置与运行记录
    models_auth,  # noqa: F401
    models_content,  # noqa: F401  # M2 分类表（M3 使用）
    models_ops,  # noqa: F401  # M6 后台运营与系统管理
    models_wechat,  # noqa: F401  # M2 微信收件表
)
