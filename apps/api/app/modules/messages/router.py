"""移动端消息同步接口。

接口清单（前缀 /api/v1/messages，全部要求登录）：
- GET  /sync                          增量拉取微信消息与分类
- POST /{message_id}/decision         未归类四动作：确认、改选、新建、不归类
- POST /{message_id}/restore          撤销“不归类”

为什么消息接口要求登录：
微信消息是云端中转的数据，必须严格按 user_id 隔离；
本机新增内容不上云，所以这里没有“创建本机消息”的接口。
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.modules.auth.dependencies import AuthContext, get_auth_context
from app.modules.messages import service
from app.modules.messages.schemas import (
    DecisionRequest,
    DecisionResponse,
    MessageSyncResponse,
)

settings = get_settings()

messages_router = APIRouter(
    prefix=f"{settings.api_v1_prefix}/messages",
    tags=["messages"],
)


@messages_router.get("/sync", response_model=MessageSyncResponse)
async def sync_messages(
    since: datetime | None = Query(
        default=None,
        description="上次同步返回的 next_since，原样带回；首次同步不传",
    ),
    after_id: UUID | None = Query(
        default=None,
        description="上次同步返回的 next_after_id，原样带回；首次同步不传",
    ),
    limit: int = Query(default=200, ge=1, le=service.MAX_SYNC_LIMIT),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> MessageSyncResponse:
    """增量拉取消息。

    客户端应先上报离线队列，再调用此接口；否则服务端旧状态可能覆盖本地人工决定。
    返回 has_more=true 时，用 next_since / next_after_id 继续请求，
    直到 has_more=false 才算同步完成。
    """
    page = await service.sync_messages(
        db,
        user_id=ctx.user.user_id,
        since=since,
        after_id=after_id,
        limit=limit,
    )
    # 设备台账只用于后台观测与附件清理判断，不影响返回给客户端的数据。
    await service.touch_device_sync_state(
        db,
        device_id=ctx.session.device_id,
        complete=not page.has_more,
    )
    return page


@messages_router.post(
    "/{message_id}/decision",
    response_model=DecisionResponse,
)
async def decide_message(
    message_id: UUID,
    payload: DecisionRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> DecisionResponse:
    """对未归类消息执行人工决定。

    四动作的字段要求由 DecisionRequest 校验：
    - accept：使用服务端保存的 suggested_topic_id；
    - reselect：必须传 topic_id；
    - new_topic：必须传 topic_name，可传 client_topic_id 保证离线建类幂等；
    - ignore：不需要分类字段。
    """
    return await service.apply_decision(
        db,
        user_id=ctx.user.user_id,
        message_id=message_id,
        payload=payload,
    )


@messages_router.post(
    "/{message_id}/restore",
    response_model=DecisionResponse,
)
async def restore_message(
    message_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> DecisionResponse:
    """撤销“不归类”。

    只有 decision=ignore 的消息可以恢复；
    恢复后如果存在 AI 建议，回到待审核，否则回到待归类让 Worker 重试。
    """
    return await service.restore_message(
        db,
        user_id=ctx.user.user_id,
        message_id=message_id,
    )
