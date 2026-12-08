"""M1 账号与会话相关的数据库模型。

本文件从 models.py 拆出来，避免单个文件过长。所有模型都继承同一个 Base，
Alembic 把 Base.metadata 里的表结构与数据库对比，生成迁移脚本。

表的职责（一张表只干一件事）：
- devices：记录“哪台手机属于哪个用户”。同步、清理、设备管理都要用它。
- login_records：每次成功登录写一行，用于统计活跃天数。
- login_codes：邮箱验证码。只存哈希，不存明文。
- captcha_tokens：滑块验证凭证。只存哈希，验证通过后可使用一次。
- login_rate_limits：发送验证码的频率流水，用于 60 秒冷却与每日上限。
- user_sessions：移动端登录会话。用不透明随机令牌，不用 JWT。
- admin_sessions：后台登录会话，同样存令牌哈希。
- admin_password_history：后台密码历史，防止改回旧密码。
- admin_recovery_codes：后台恢复码，验证器丢失时兜底。
- audit_logs：后台审计日志，所有敏感操作都要留痕。
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Device(Base):
    """用户设备。

    一台手机安装一次 App 生成一个 anon_id（匿名安装标识）。
    用户登录后，把设备与用户关联，后续增量同步用 device_id 记录游标。
    同一个 anon_id 只允许一行：换账号登录时更新 user_id，而不是新增一行，
    否则同一台手机在数据库里会出现多条重复设备。
    """

    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint("platform IN ('ios', 'android')", name="platform"),
        Index("uq_device_anon", "anon_id", unique=True),
        Index("idx_device_user", "user_id", "last_seen_at"),
    )

    device_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    # 设备安装标识。由 App 首次启动时随机生成并保存在本机，卸载重装会变化。
    anon_id: Mapped[str] = mapped_column(String(32), nullable=False)
    platform: Mapped[str] = mapped_column(String(16), nullable=False)
    app_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class DeviceSyncState(Base):
    """设备同步位点。

    一行对应一台设备，记录它最近一次成功同步到的位置。
    为什么需要这张表：
    - 服务端要能回答“这台设备是否已经拿到某条消息”，
      以后做云端附件过期清理时，可以判断是否还有设备没下载；
    - 后台需要显示每台设备的最近同步时间，排查“手机收不到消息”。

    客户端自己也会保存一份游标（SQLite 的 library_meta），
    两者不是重复设计：客户端游标用于断点续传，服务端这张表用于可观测与清理判断。
    """

    __tablename__ = "device_sync_state"

    device_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("devices.device_id", ondelete="CASCADE"),
        primary_key=True,
    )
    # 已同步到的消息时间与消息 ID。同一秒多条消息时，单靠时间会重复或漏拉。
    synced_until_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    synced_until_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), nullable=True
    )
    last_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 台账：该设备累计已保存的云端消息数。清理任务用它核对设备是否“看起来同步完了”。
    archived_count: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )


class LoginRecord(Base):
    """登录历史。每成功登录一次写一行，用于“近 30 天活跃天数”等统计。

    为什么单独一张表而不是只更新 users.last_login_at：
    后台需要按天去重统计活跃用户，只保留最后一次时间无法还原历史。
    """

    __tablename__ = "login_records"
    __table_args__ = (
        Index("idx_login_user_time", "user_id", "logged_in_at"),
        Index("idx_login_recent", "logged_in_at"),
    )

    record_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    # 设备被删除时，登录历史保留，只是不知道是哪台设备了，所以用 SET NULL。
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("devices.device_id", ondelete="SET NULL"),
        nullable=True,
    )
    # 不存明文 IP，只存加盐哈希：满足安全审计，又降低隐私风险。
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    logged_in_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class LoginCode(Base):
    """邮箱登录验证码。

    安全设计：
    - 只存 code_hash（带服务器密钥的哈希），数据库泄露也拿不到可用验证码。
    - consumed_at：使用一次后立即置位，防止同一个码重复登录。
    - attempts：错误次数，达到上限后这条码作废。
    - request_id 唯一：网络重试时同一个请求只发一封邮件（幂等）。
    """

    __tablename__ = "login_codes"
    __table_args__ = (
        Index("uq_code_request", "request_id", unique=True),
        Index("idx_code_email", "email", "created_at"),
        Index(
            "idx_code_expire",
            "expires_at",
            postgresql_where=text("consumed_at IS NULL"),
        ),
    )

    code_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(CITEXT, nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("0")
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class CaptchaToken(Base):
    """滑块验证凭证。

    流程：
    1. 客户端请求 /auth/captcha，服务端生成一张带缺口的图片，随机决定缺口横坐标
       answer_x，把 token 哈希与 answer_x 存入本表。
    2. 客户端把拼图拖到缺口处，提交 offset_x；服务端比较两者误差。
    3. 验证通过后写 verified_at；这个 token 还能再用一次——发送验证码时消耗。
    4. 发送验证码成功或失败，都写 consumed_at，保证“一次性”。

    注意：数据库主键存的是 token 的哈希，不存明文 token（技术方案 DB-F05）。
    """

    __tablename__ = "captcha_tokens"
    __table_args__ = (
        Index(
            "idx_captcha_expire",
            "expires_at",
            postgresql_where=text("consumed_at IS NULL"),
        ),
    )

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    # 缺口左侧的横坐标（像素）。这是“答案”，绝不能返回给客户端。
    answer_x: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # 可选绑定邮箱：防止 A 邮箱通过验证后把凭证给 B 邮箱使用。
    email: Mapped[str | None] = mapped_column(CITEXT, nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 滑块验证通过的时间；为空表示还没通过。
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class LoginRateLimit(Base):
    """发送验证码的频率记录。

    Redis 也能做限流，这里同时落库的原因：
    - Redis 重启会丢数据，限流就会失效；数据库是最后一道账本。
    - 被恶意刷邮件时，可以查到具体时间线。
    这条表只追加、不更新；按时间范围 COUNT 即可判断是否超限。
    """

    __tablename__ = "login_rate_limits"
    __table_args__ = (
        CheckConstraint("scope IN ('email', 'ip')", name="scope"),
        Index("idx_rate_email", "scope", "scope_key", "sent_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # email 表示按邮箱限流，ip 表示按来源 IP 限流。
    scope: Mapped[str] = mapped_column(String(8), nullable=False)
    # 邮箱原文（大小写不敏感）或 IP 的哈希值。
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class UserSession(Base):
    """移动端登录会话。

    为什么不用 JWT（JSON Web Token，一种自包含的签名令牌）：
    JWT 一旦签发，在过期前无法作废；用户点“退出登录”后旧令牌仍然能用。
    本产品要求退出即失效、最多 5 个会话，所以用“随机不透明令牌 + 数据库记录”。

    token_hash 是令牌的哈希。客户端保存明文令牌，服务端只存哈希：
    数据库泄露时，攻击者拿到的哈希不能直接当令牌用。
    """

    __tablename__ = "user_sessions"
    __table_args__ = (
        Index(
            "idx_session_user",
            "user_id",
            "created_at",
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index(
            "idx_session_expire",
            "expires_at",
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("devices.device_id", ondelete="SET NULL"),
        nullable=True,
    )
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # 固定为“登录时间 + 180 天”，不做滑动续期：PRD 要求 180 天后必须重新登录。
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AdminSession(Base):
    """后台管理员登录会话。

    与移动端会话同理：随机令牌 + 哈希入库，可随时撤销。
    后台会话有效期更短（默认 12 小时），因为后台权限更大。
    """

    __tablename__ = "admin_sessions"
    __table_args__ = (
        Index(
            "idx_admin_session_expire",
            "expires_at",
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    admin_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("admin_users.admin_id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AdminPasswordHistory(Base):
    """后台密码历史。

    改密码时检查新密码是否与最近几次重复，避免“改回旧密码”绕过历史泄露风险。
    M1 只建表，M6 的账号管理接口会写入。
    """

    __tablename__ = "admin_password_history"
    __table_args__ = (Index("idx_admin_password_history", "admin_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    admin_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("admin_users.admin_id", ondelete="CASCADE"),
        nullable=False,
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AdminRecoveryCode(Base):
    """后台恢复码。

    管理员丢失验证器（换手机、卸载 App）时，用一次性恢复码登录。
    与验证码一样只存哈希；生成时返回明文一次，之后无法再查看。
    """

    __tablename__ = "admin_recovery_codes"
    __table_args__ = (Index("idx_admin_recovery", "admin_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    admin_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("admin_users.admin_id", ondelete="CASCADE"),
        nullable=False,
    )
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AuditLog(Base):
    """后台审计日志。

    审计日志的原则：
    - 只追加，不修改、不删除。
    - 记录“谁、在什么时间、做了什么、结果如何”。
    - 敏感值不写明文，例如密码、令牌、验证码。
    本表不建指向 admin_users 的外键：管理员被删除后，历史审计仍要保留。
    """

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(
            "result IN ('success', 'failure', 'denied')",
            name="result",
        ),
        Index("idx_audit_time", "created_at"),
        Index("idx_audit_admin", "admin_id", "created_at"),
    )

    audit_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    admin_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    # 动作名，例如 admin.login、admin.logout、rbac.denied。
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 修改前后的值，用 JSONB 存储，方便后台直接展示差异。
    before_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    after_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result: Mapped[str] = mapped_column(
        String(12), nullable=False, server_default=text("'success'")
    )
    # 请求编号：把同一次请求产生的多条审计串起来。
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
