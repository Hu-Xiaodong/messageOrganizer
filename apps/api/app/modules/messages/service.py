"""移动端消息同步与人工决定的业务逻辑。

三个关键设计：

1. 增量同步按 `updated_at`，不是 `occurred_at`。
   AI 归类是异步的：一条消息可能昨天收到、今天才出结果。
   如果按消息发生时间同步，手机永远拉不到“旧消息的新状态”。

2. 用“更新时间 + 消息 ID”做键集分页。
   同一微秒可能有多条记录，单靠时间翻页会重复或漏读；
   用 (updated_at, message_id) 排序并把最后一行的两个值作为游标，
   下一页只取严格大于这个组合的记录。

3. 人工决定优先。
   更新消息时写 decision / sort_state，AI Worker 只处理 decision IS NULL 的消息，
   从数据层保证人工选择不会被后台重跑覆盖（R4 信任红线）。
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models_auth import Device, DeviceSyncState
from app.db.models_content import Topic
from app.db.models_wechat import MessageAttachment, WechatMessage
from app.modules.messages.schemas import (
    AttachmentOut,
    DecisionRequest,
    DecisionResponse,
    MessageSyncItem,
    MessageSyncResponse,
    TopicOut,
)

# 单页上限。移动端首次同步时按 200 条一页拉取，网络差也不会一次传太大。
MAX_SYNC_LIMIT = 500


def _ensure_aware(value: datetime) -> datetime:
    """把没有时区的时间当作 UTC。

    客户端如果传 "2026-12-03T10:00:00"（没有 Z 或 +08:00），
    Python 会得到 naive datetime。数据库列是 TIMESTAMPTZ，
    直接比较可能报错或按服务器时区解释。统一补上 UTC 最安全。
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _topic_out(topic: Topic) -> TopicOut:
    """把分类数据库行转换成接口结构。"""
    return TopicOut(
        topic_id=topic.topic_id,
        name=topic.name,
        origin=topic.origin,  # type: ignore[arg-type]
        created_at=topic.created_at,
    )


async def load_topics(db: AsyncSession, user_id: uuid.UUID) -> list[Topic]:
    """取用户的全部分类，按创建时间正序。

    为什么不用 AI 模块里的 load_topics（倒序 + 最多 50 个）：
    同步接口要给移动端完整分类列表用于“改选分类”，
    不能因为分类超过 50 个就让一部分分类在手机上消失。
    """
    result = await db.execute(
        select(Topic)
        .where(Topic.user_id == user_id)
        .order_by(Topic.created_at.asc(), Topic.topic_id.asc())
    )
    return list(result.scalars().all())


async def _load_attachments(
    db: AsyncSession, message_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[MessageAttachment]]:
    """批量取附件，避免每条消息查一次数据库（典型的 N+1 查询问题）。

    N+1 查询：先查 200 条消息，再为每条消息单独查附件，总共 201 次查询。
    批量查询只需要 2 次，消息越多差距越明显。

    这里故意连 purged（已过期）的附件一起返回：
    手机需要这条元数据来显示“已过期”占位，而不是让附件凭空消失。
    下载接口会拒绝 purged，客户端根据 purge_state 禁用下载按钮。
    """
    if not message_ids:
        return {}

    result = await db.execute(
        select(MessageAttachment)
        .where(MessageAttachment.message_id.in_(message_ids))
        .order_by(MessageAttachment.created_at.asc())
    )
    grouped: dict[uuid.UUID, list[MessageAttachment]] = {}
    for attachment in result.scalars().all():
        grouped.setdefault(attachment.message_id, []).append(attachment)
    return grouped


def _attachment_out(attachment: MessageAttachment) -> AttachmentOut:
    """附件行转接口结构。"""
    return AttachmentOut(
        attachment_id=attachment.attachment_id,
        file_name=attachment.file_name,
        mime_type=attachment.mime_type,
        file_size=attachment.file_size,
        checksum=attachment.checksum,
        attachment_type=attachment.attachment_type,  # type: ignore[arg-type]
        expires_at=attachment.expires_at,
        purge_state=attachment.purge_state,  # type: ignore[arg-type]
    )


def _message_item(
    message: WechatMessage,
    topics_by_id: dict[uuid.UUID, Topic],
    attachments: list[MessageAttachment],
) -> MessageSyncItem:
    """把一条消息、分类名称、AI 建议和附件组合成移动端需要的结构。"""
    topic = topics_by_id.get(message.topic_id) if message.topic_id else None
    suggested = (
        topics_by_id.get(message.suggested_topic_id)
        if message.suggested_topic_id
        else None
    )
    return MessageSyncItem(
        message_id=message.message_id,
        wechat_msg_id=message.wechat_msg_id,
        msg_type=message.msg_type,
        body=message.body,
        voice_transcript=message.voice_transcript,
        occurred_at=message.occurred_at,
        created_at=message.created_at,
        updated_at=message.updated_at,
        sort_state=message.sort_state,  # type: ignore[arg-type]
        decision=message.decision,  # type: ignore[arg-type]
        topic_id=message.topic_id,
        topic_name=topic.name if topic else None,
        # Numeric 在 Python 里是 Decimal，转 float 后 JSON 才能直接序列化。
        ai_confidence=float(message.ai_confidence)
        if message.ai_confidence is not None
        else None,
        suggested_topic_id=message.suggested_topic_id,
        suggested_topic_name=suggested.name if suggested else None,
        suggestion_reason=message.suggestion_reason,
        review_entered_at=message.review_entered_at,
        review_resolved_at=message.review_resolved_at,
        attachments=[_attachment_out(item) for item in attachments],
    )


async def serialize_messages(
    db: AsyncSession, messages: list[WechatMessage]
) -> list[MessageSyncItem]:
    """批量序列化消息。给同步接口和人工决定接口共用。"""
    if not messages:
        return []
    topics = await load_topics(db, messages[0].user_id)
    topics_by_id = {topic.topic_id: topic for topic in topics}
    attachment_map = await _load_attachments(db, [item.message_id for item in messages])
    return [
        _message_item(
            message,
            topics_by_id,
            attachment_map.get(message.message_id, []),
        )
        for message in messages
    ]


async def sync_messages(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    since: datetime | None,
    after_id: uuid.UUID | None,
    limit: int,
) -> MessageSyncResponse:
    """拉取一页增量消息。

    参数组合：
    - since 与 after_id 都为空：首次全量同步；
    - since 有值、after_id 为空：从该时间（含）开始；
    - 两者都有：严格取 (updated_at, message_id) 大于游标的记录。

    为什么首次用 `>=` 而不是 `>`：
    客户端可能刚好在某个时间点完成同步，下一次使用同一时间作为游标；
    用 `>=` 会把边界那条再发一次，客户端按 message_id 覆盖即可（幂等），
    总比漏掉一条好。
    """
    if after_id is not None and since is None:
        raise AppError(
            "SYNC_CURSOR_INVALID",
            "after_id 必须与 since 一起使用",
            400,
        )

    conditions = [WechatMessage.user_id == user_id]
    if since is not None:
        cursor_time = _ensure_aware(since)
        if after_id is None:
            conditions.append(WechatMessage.updated_at >= cursor_time)
        else:
            # 元组比较：(updated_at, message_id) > (游标时间, 游标 ID)。
            # PostgreSQL 支持行值比较，并可以使用 (user_id, updated_at, message_id) 复合索引。
            conditions.append(
                or_(
                    WechatMessage.updated_at > cursor_time,
                    and_(
                        WechatMessage.updated_at == cursor_time,
                        WechatMessage.message_id > after_id,
                    ),
                )
            )

    # 多取一条用来判断“还有没有下一页”，避免再发一次 COUNT 查询。
    result = await db.execute(
        select(WechatMessage)
        .where(*conditions)
        .order_by(WechatMessage.updated_at.asc(), WechatMessage.message_id.asc())
        .limit(limit + 1)
    )
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    page = rows[:limit]

    topics = await load_topics(db, user_id)
    topics_by_id = {topic.topic_id: topic for topic in topics}
    attachment_map = await _load_attachments(db, [item.message_id for item in page])

    items = [
        _message_item(
            message,
            topics_by_id,
            attachment_map.get(message.message_id, []),
        )
        for message in page
    ]

    last = page[-1] if page else None
    return MessageSyncResponse(
        messages=items,
        topics=[_topic_out(topic) for topic in topics],
        next_since=last.updated_at if last else since,
        next_after_id=last.message_id if last else after_id,
        has_more=has_more,
        server_time=utc_now(),
    )


async def get_own_message_for_update(
    db: AsyncSession, user_id: uuid.UUID, message_id: uuid.UUID
) -> WechatMessage:
    """取当前用户的消息并加行锁。

    加锁（SELECT ... FOR UPDATE）的作用：
    如果用户在两台手机上同时操作同一条消息，两个请求会排队执行，
    后一个能看到前一个的结果，不会互相覆盖成“半新半旧”的状态。
    """
    result = await db.execute(
        select(WechatMessage)
        .where(
            WechatMessage.message_id == message_id,
            WechatMessage.user_id == user_id,
        )
        .with_for_update()
    )
    message = result.scalar_one_or_none()
    if message is None:
        raise AppError("MESSAGE_NOT_FOUND", "消息不存在", 404)
    return message


async def _find_topic(
    db: AsyncSession, user_id: uuid.UUID, topic_id: uuid.UUID
) -> Topic:
    """按 ID 取当前用户的分类，找不到就报错。"""
    topic = await db.get(Topic, topic_id)
    if topic is None or topic.user_id != user_id:
        raise AppError("TOPIC_NOT_FOUND", "分类不存在", 404)
    return topic


async def _resolve_new_topic(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    name: str,
    client_topic_id: uuid.UUID | None,
) -> Topic:
    """新建（或复用）分类。

    幂等规则：
    - 客户端带了 client_topic_id，且该分类已存在并且属于当前用户：直接复用。
      这是为了网络重试：第一次请求其实成功了，但响应丢了，客户端重发不会建两个分类。
    - 同名分类已存在：复用旧的。分类名在用户范围内唯一（数据库表达式唯一索引兜底）。
    - 都不存在：用客户端 ID（如果有）创建，保证离线创建的分类联网后 ID 不变。
    """
    clean_name = name.strip()
    if not clean_name:
        raise AppError("TOPIC_NAME_REQUIRED", "分类名称不能为空", 400)
    if len(clean_name) > 28:
        raise AppError("TOPIC_NAME_TOO_LONG", "分类名称最多 28 个字符", 400)

    if client_topic_id is not None:
        existing_by_id = await db.get(Topic, client_topic_id)
        if existing_by_id is not None:
            if existing_by_id.user_id != user_id:
                raise AppError("TOPIC_ID_CONFLICT", "分类标识已被占用", 409)
            return existing_by_id

    existing_by_name = await db.scalar(
        select(Topic).where(
            Topic.user_id == user_id,
            func.lower(Topic.name) == clean_name.lower(),
        )
    )
    if existing_by_name is not None:
        return existing_by_name

    topic = Topic(
        user_id=user_id,
        name=clean_name,
        origin="manual",
    )
    if client_topic_id is not None:
        topic.topic_id = client_topic_id
    db.add(topic)
    await db.flush()
    return topic


async def apply_decision(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    message_id: uuid.UUID,
    payload: DecisionRequest,
) -> DecisionResponse:
    """执行未归类消息的四种人工动作。

    数据库字段变化：
    | 动作       | topic_id             | sort_state      | decision   |
    |------------|----------------------|-----------------|------------|
    | accept     | AI 建议的分类         | manual_sorted   | accept     |
    | reselect   | 用户选择的分类         | manual_sorted   | reselect   |
    | new_topic  | 新建或复用的分类       | manual_sorted   | new_topic  |
    | ignore     | NULL                 | ignored         | ignore     |
    """
    message = await get_own_message_for_update(db, user_id, message_id)
    now = utc_now()
    new_topic: Topic | None = None

    if payload.action == "accept":
        if message.suggested_topic_id is None:
            raise AppError(
                "MESSAGE_NO_SUGGESTION",
                "这条消息没有 AI 建议，请改选分类",
                409,
            )
        topic = await _find_topic(db, user_id, message.suggested_topic_id)
        message.topic_id = topic.topic_id
        message.sort_state = "manual_sorted"
        message.decision = "accept"
        message.review_resolved_at = now

    elif payload.action == "reselect":
        assert payload.topic_id is not None  # Pydantic 已校验
        topic = await _find_topic(db, user_id, payload.topic_id)
        message.topic_id = topic.topic_id
        message.sort_state = "manual_sorted"
        message.decision = "reselect"
        message.review_resolved_at = now

    elif payload.action == "new_topic":
        assert payload.topic_name is not None
        new_topic = await _resolve_new_topic(
            db,
            user_id=user_id,
            name=payload.topic_name,
            client_topic_id=payload.client_topic_id,
        )
        message.topic_id = new_topic.topic_id
        message.sort_state = "manual_sorted"
        message.decision = "new_topic"
        message.review_resolved_at = now

    else:  # ignore
        message.topic_id = None
        message.sort_state = "ignored"
        message.decision = "ignore"
        message.review_resolved_at = now

    # 增量同步依赖 updated_at；显式赋值，避免依赖 ORM 的 onupdate 是否生效。
    message.updated_at = now
    await db.commit()
    await db.refresh(message)

    items = await serialize_messages(db, [message])
    return DecisionResponse(
        message=items[0],
        topic=_topic_out(new_topic) if new_topic is not None else None,
    )


async def restore_message(
    db: AsyncSession, *, user_id: uuid.UUID, message_id: uuid.UUID
) -> DecisionResponse:
    """撤销“不归类”，让消息回到待处理队列。

    允许撤销的状态只有 ignored。
    为什么不直接把 sort_state 设回 review：
    如果这条消息从来没有 AI 建议（比如 AI 失败），设成 review 会进入
    “待审核但没有建议”的尴尬状态；此时设回 pending_ai，让 Worker 重新尝试更合理。

    注意：这是用户主动恢复，不是 AI 重跑，因此可以清空 decision。
    decision 清空后，AI Worker 才会重新处理 pending_ai 的消息。
    """
    message = await get_own_message_for_update(db, user_id, message_id)
    if message.decision != "ignore":
        raise AppError(
            "MESSAGE_NOT_IGNORED",
            "只有“不归类”的消息可以恢复",
            409,
        )

    message.decision = None
    message.review_resolved_at = None
    message.updated_at = utc_now()
    if message.suggested_topic_id is not None or message.ai_run_id is not None:
        message.sort_state = "review"
    else:
        message.sort_state = "pending_ai"

    await db.commit()
    await db.refresh(message)
    items = await serialize_messages(db, [message])
    return DecisionResponse(message=items[0], topic=None)


async def touch_device_sync_state(
    db: AsyncSession,
    *,
    device_id: uuid.UUID | None,
    complete: bool,
) -> None:
    """更新设备的同步位点。

    每页都会刷新 last_sync_at；只有最后一页（complete=True）才推进水位。
    为什么分页中间不推进：设备还没拉完，提前认为“已同步到这里”会让清理任务误判。
    """
    if device_id is None:
        return

    # 会话里的 device_id 理论上一定存在（登录时创建）；
    # 但历史数据或设备被删除时可能为空，这时直接跳过，不能因此让同步失败。
    device = await db.get(Device, device_id)
    if device is None:
        return

    state = await db.get(DeviceSyncState, device_id)
    if state is None:
        state = DeviceSyncState(device_id=device_id)
        db.add(state)

    now = utc_now()
    state.last_sync_at = now
    state.updated_at = now
    if complete:
        latest = await db.scalar(
            select(WechatMessage)
            .where(WechatMessage.user_id == device.user_id)
            .order_by(WechatMessage.occurred_at.desc(), WechatMessage.message_id.desc())
            .limit(1)
        )
        state.synced_until_at = latest.occurred_at if latest else None
        state.synced_until_id = latest.message_id if latest else None
        count = await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.user_id == device.user_id)
        )
        state.archived_count = int(count or 0)

    await db.commit()
