"""M2 微信收件相关的数据库模型。

四张表各管一件事：

1. wechat_bindings：一个用户与微信 ClawBot 的连接关系。
   绑定状态机、轮询游标、分布式锁、限流时间都记在这一行。
2. wechat_messages：从微信收进来的消息（云端中转副本）。
   正文永久保留，用于换设备恢复；附件有 14 天保留期，见附件表。
3. message_attachments：微信消息里的附件元数据。
   文件本身存在对象存储（生产）或本地目录（开发），表里只记路径与校验值。
4. wechat_poll_events：轮询事件流水。
   成功、失败、限流、去重命中都记一笔，后台“微信收件监控”靠它统计失败原因，
   否则只能翻应用日志，既慢又无法按 bot 聚合。

为什么消息去重用 dedupe_key 而不是只用 wechat_msg_id：
同一个微信消息 ID 在不同 bot 之间可能重复。产品需求要求用
（bot_id, from_user_id, msg_id）三件套做唯一键，所以这里把它们拼成一个字符串，
并在这个字符串上建唯一索引。这样即使同一时刻两个 worker 都拉到同一条消息，
数据库也只会保留一条。
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# 绑定状态全集，与数据库 CHECK 约束、接口返回、前端展示保持一致。
BINDING_STATUSES = (
    "qr_wait",
    "pin_wait",
    "qr_expired",
    "pending_verify",
    "active",
    "expired",
    "unbound",
)

# 消息归类状态。M2 只写入 pending_ai，M3/M4 会推进到其他状态。
SORT_STATES = ("pending_ai", "auto_sorted", "manual_sorted", "review", "ignored")

# 附件类型。决定前端用哪种预览方式，也决定哪些类型允许在线播放。
ATTACHMENT_TYPES = ("audio", "image", "video", "document", "other")


class WechatBinding(Base):
    """用户与微信 bot 的绑定关系。

    一行代表“某个用户连接了某个 bot”。
    轮询相关的字段（poll_cursor、poll_worker_id、poll_lock_until）
    看起来像“运行时状态”，却仍然放在数据库：
    - 游标必须持久化，worker 崩溃重启后才能从上次位置继续，不能丢消息；
    - 锁持有者写进库里，后台才能看到“现在是谁在拉这个 bot”；
    - 真正防止并发拉取靠 Redis 分布式锁，数据库字段只是可观测记录。
    """

    __tablename__ = "wechat_bindings"
    __table_args__ = (
        # 状态机约束：数据库层兜底，避免代码写错状态值。
        CheckConstraint(
            "status IN ('qr_wait','pin_wait','qr_expired','pending_verify',"
            "'active','expired','unbound')",
            name="status",
        ),
        # 一个 bot 同时只能属于一个有效绑定（unbound 的历史行不参与）。
        Index(
            "uq_binding_bot",
            "bot_id",
            unique=True,
            postgresql_where=text("status <> 'unbound'"),
        ),
        # 一个用户同时只能有一个“已绑定待验证”或“收件正常”的连接。
        Index(
            "uq_binding_user_active",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('active','pending_verify')"),
        ),
        # 轮询调度使用：先按最近轮询时间找最久没被处理的绑定，避免饿死。
        Index(
            "idx_binding_pollable",
            "last_poll_at",
            postgresql_where=text("status IN ('active','pending_verify','qr_wait')"),
        ),
    )

    binding_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    # 用户删除时绑定一起删除；绑定没有独立存在的意义。
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )

    # 微信 bot 标识。真实环境由平台下发，fake 适配器生成随机值。
    bot_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 绑定成功后，微信侧的用户账号标识，用于校验测试消息来源。
    wechat_account_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'unbound'")
    )

    # 本次扫码绑定的会话 ID。每次重新获取二维码都会换新值，旧值立即作废。
    bind_session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 二维码内容。真实平台通常是一段链接或一段不透明文本，App 渲染成二维码。
    qr_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    qr_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # 待验证阶段的会话 ID，与测试消息匹配、埋点关联。
    verify_session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 展示给用户的测试消息文本，例如“收件测试 1024”。
    test_message_text: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 绑定成功（微信侧确认）的时间。测试消息必须晚于这个时间才算有效。
    bound_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 测试消息建议等待截止时间；超过后页面给排障提示，但不解除绑定。
    verify_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ===== 轮询运行时字段 =====
    # 平台返回的不透明游标，服务端不解析，只原样保存并在下次请求时带回。
    poll_cursor: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 最近一次成功提交游标的时刻，用于后台计算“游标提交延迟”。
    poll_cursor_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 当前/最近持有锁的 worker 标识，仅用于展示。
    poll_worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 数据库里的锁截止时间，与 Redis 锁并存，方便后台展示“锁是否仍有效”。
    poll_lock_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 最近一次轮询时间，相当于心跳。
    last_poll_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 连续失败次数。连续 3 次后进入退避，成功一次立即清零。
    poll_fail_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    # 退避截止时间。退避期间跳过该绑定，避免频繁打平台接口。
    poll_backoff_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 命中平台 -14 限流后的恢复时间。期间绝不发起任何拉取请求。
    rate_limited_until: Mapped[datetime | None] = mapped_column(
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


class WechatMessage(Base):
    """微信消息的云端副本。

    设备端才是用户资料的主库，这张表的作用是：
    - 换设备登录后恢复历史微信消息；
    - M3 的 AI 归类在服务端跑，需要原文；
    - 后台统计只看微信来源，本机新增内容不上云。

    正文永久保存（D-07 修订），只有附件有 14 天保留期。
    """

    __tablename__ = "wechat_messages"
    __table_args__ = (
        # 去重键唯一：重复投递只入库一条。
        Index("uq_wechat_msg", "dedupe_key", unique=True),
        # 消息列表主查询：某用户按时间倒序。
        Index("idx_wmsg_user_time", "user_id", "occurred_at", "message_id"),
        # 归类详情：某个分类下按时间正序。
        Index("idx_wmsg_topic_time", "topic_id", "occurred_at", "message_id"),
        # AI 重跑：只处理没有人工决定的记录。
        Index("idx_wmsg_rerun", "sort_state", postgresql_where=text("decision IS NULL")),
        # 待审核计数。
        Index(
            "idx_wmsg_review",
            "user_id",
            postgresql_where=text("sort_state = 'review'"),
        ),
        # M4 增量同步：按用户 + 更新时间 + 消息 ID 做键集分页。
        # 加入 message_id 是为了同一微秒内多条记录也有稳定顺序，避免翻页重复或漏读。
        Index("idx_wmsg_sync", "user_id", "updated_at", "message_id"),
        CheckConstraint(
            "sort_state IN ('pending_ai','auto_sorted','manual_sorted','review','ignored')",
            name="sort_state",
        ),
        CheckConstraint(
            "decision IS NULL OR decision IN ('accept','reselect','new_topic','ignore')",
            name="decision",
        ),
    )

    message_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )
    # 绑定被删除时消息保留，只是失去来源关联。
    binding_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("wechat_bindings.binding_id", ondelete="SET NULL"),
        nullable=True,
    )

    # 平台侧的消息 ID。
    wechat_msg_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 发送方在微信侧的标识。
    from_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # 三段拼接后的唯一键，见文件顶部说明。
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)

    # 平台消息类型（数字）。不同平台取值不同，M2 只原样保存，不急着映射。
    msg_type: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # 正文。图片/文件类消息可能为空，内容在附件里。
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 语音转写文本。平台不一定提供，为空时前端显示“语音”。
    voice_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 消息在微信里发生的时间；排序用它，不用入库时间。
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    # ===== 归类相关，M3/M4 使用 =====
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("topics.topic_id", ondelete="SET NULL"),
        nullable=True,
    )
    sort_state: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending_ai'")
    )
    decision: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # 置信度用 NUMERIC(5,4)：0.0000 ~ 1.0000，避免浮点误差。
    ai_confidence: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    suggested_topic_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("topics.topic_id", ondelete="SET NULL"),
        nullable=True,
    )
    suggestion_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ai_run_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ai_threshold_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    review_entered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # 更新时间：M4 移动端增量同步的游标。
    # 为什么不能只用 occurred_at：AI 可能在消息发生很久之后才完成归类，
    # 人工也可能第二天才处理。只按消息时间拉取，设备永远看不到这些“旧消息的新状态”。
    # updated_at 在消息插入、AI 写入结果、人工决定时都会刷新，
    # 客户端按“更新时间 + 消息 ID”翻页即可拿到所有变化。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )


class MessageAttachment(Base):
    """微信消息附件元数据。

    文件本身不放进数据库：数据库存大文件会让备份、迁移、查询都变慢。
    这里只存 storage_key（对象存储路径或本地相对路径）、大小、校验值、类型。

    保留期：
    - expires_at = created_at + 14 天；
    - 到期先 soft_deleted（用户能看到“已过期”但记录还在），再过 7 天物理清理。
    """

    __tablename__ = "message_attachments"
    __table_args__ = (
        Index("idx_att_message", "message_id"),
        # 清理任务按“状态 + 到期时间”扫描。
        Index("idx_att_purge", "purge_state", "expires_at"),
        CheckConstraint(
            "attachment_type IN ('audio','image','video','document','other')",
            name="attachment_type",
        ),
        CheckConstraint(
            "purge_state IN ('active','soft_deleted','purged')",
            name="purge_state",
        ),
    )

    attachment_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    # 消息删除时附件元数据一起删除。
    message_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("wechat_messages.message_id", ondelete="CASCADE"),
        nullable=False,
    )

    # 对象存储中的路径，或本地开发目录下的相对路径。
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    # 字节数；数据库约束必须大于 0，避免空文件占位。
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # SHA-256，用于下载后校验文件没有被截断或篡改。
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    attachment_type: Mapped[str] = mapped_column(String(16), nullable=False)

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    purge_state: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'")
    )
    purged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class WechatPollEvent(Base):
    """轮询事件流水。

    event_type 取值：
    - auth_invalid：平台返回凭据失效；
    - rate_limited：命中 -14 限流；
    - timeout：网络或长轮询超时；
    - dedupe：同一消息重复投递，被唯一索引拦下；
    - test_matched：测试消息匹配成功；
    - recovered：从限流/退避中恢复（预留）。

    这张表只追加。后台按事件类型聚合出“失败原因分布”，
    按 bot 统计“今日去重命中”。数据量大时按月分区或定期归档。
    """

    __tablename__ = "wechat_poll_events"
    __table_args__ = (
        Index("idx_poll_event_time", "created_at"),
        Index("idx_poll_event_bot", "bot_id", "created_at"),
        CheckConstraint(
            "event_type IN ('auth_invalid','rate_limited','timeout','dedupe',"
            "'test_matched','recovered')",
            name="event_type",
        ),
    )

    event_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    binding_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("wechat_bindings.binding_id", ondelete="SET NULL"),
        nullable=True,
    )
    bot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    # 简短说明，例如消息 ID、HTTP 状态、异常摘要；不写正文与敏感信息。
    detail: Mapped[str | None] = mapped_column(String(200), nullable=True)
    message_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
