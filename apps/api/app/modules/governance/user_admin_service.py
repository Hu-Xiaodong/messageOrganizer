"""用户管理的查询与删除逻辑（A-20）。

三条产品红线（必须体现在代码里）：
1. 后台看不到本机数据。所有统计只查微信来源的云端表，
   本机新增消息根本不在数据库里，也不可能有对应字段。
2. 删除必须二次确认。调用删除接口时必须提交完整邮箱，
   防止运营在列表里点错一行就不可逆地清掉别人的账号。
3. 删除是异步的。接口先把状态改为 deleting 并立即返回“已受理”，
   真正的文件删除与数据清理交给后台任务；完成后状态才是 deleted。

对象存储里的附件文件无法用一条 SQL 删除，所以删除流程要同时处理：
- 数据库行（消息、附件元数据、分类、绑定、设备、会话）；
- 磁盘上的附件文件；
- 用户行本身（保留壳、匿名化，供审计与统计）。
"""

import asyncio
import logging
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.db.models import User
from app.db.models_auth import Device, LoginRecord, UserSession
from app.db.models_content import Topic
from app.db.models_wechat import MessageAttachment, WechatBinding, WechatMessage
from app.db.session import AsyncSessionFactory
from app.modules.admin_auth.audit import write_audit
from app.modules.admin_utils import mask_email, percent
from app.modules.attachments.service import resolve_storage_path

logger = logging.getLogger(__name__)


def _subquery_count(model, user_column):
    """生成“某用户的子表行数”相关子查询。

    用相关子查询而不是 GROUP BY 多表 JOIN：
    用户列表还要同时统计消息、分类、附件三张表，
    如果全部 JOIN 再 GROUP BY，行数会相乘（笛卡尔积），统计算不准。
    """
    return (
        select(func.count())
        .select_from(model)
        .where(user_column == User.user_id)
        .scalar_subquery()
    )


def _wechat_status_subquery():
    """取用户最近一条微信绑定的状态。

    一个用户可能有多条历史绑定（解绑后重新绑定），
    列表只展示最近一条的状态，因此按 updated_at 倒序取第一条。
    """
    return (
        select(WechatBinding.status)
        .where(WechatBinding.user_id == User.user_id)
        .order_by(WechatBinding.updated_at.desc())
        .limit(1)
        .scalar_subquery()
    )


async def overview(db: AsyncSession) -> dict:
    """用户管理页顶部指标。"""
    now = utc_now()
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    total = int(
        await db.scalar(
            select(func.count()).select_from(User).where(User.status != "deleted")
        )
        or 0
    )
    active_7d = int(
        await db.scalar(
            select(func.count(func.distinct(LoginRecord.user_id))).where(
                LoginRecord.logged_in_at >= week_ago
            )
        )
        or 0
    )
    active_30d = int(
        await db.scalar(
            select(func.count(func.distinct(LoginRecord.user_id))).where(
                LoginRecord.logged_in_at >= month_ago
            )
        )
        or 0
    )
    wechat_bound = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatBinding)
            .where(WechatBinding.status == "active")
        )
        or 0
    )
    pending_delete = int(
        await db.scalar(
            select(func.count()).select_from(User).where(User.status == "deleting")
        )
        or 0
    )
    return {
        "total": total,
        "active_7d": active_7d,
        "active_30d": active_30d,
        "wechat_bound": wechat_bound,
        "pending_delete": pending_delete,
        "wechat_bind_ratio": percent(wechat_bound, total),
    }


def _list_conditions(
    *,
    status: str | None,
    wechat_status: str | None,
    created_from,
    created_to,
    last_login_from,
    last_login_to,
    login_min: int | None,
    login_max: int | None,
    q: str | None,
) -> list:
    """构造用户列表的筛选条件，列表与总数共用。"""
    conditions = []
    if status in {"active", "disabled", "deleting", "deleted"}:
        conditions.append(User.status == status)
    else:
        # 默认不展示已删除账号，避免列表被历史行淹没；需要时用状态筛选查看。
        conditions.append(User.status != "deleted")
    if created_from:
        conditions.append(User.created_at >= created_from)
    if created_to:
        conditions.append(User.created_at <= created_to)
    if last_login_from:
        conditions.append(User.last_login_at >= last_login_from)
    if last_login_to:
        conditions.append(User.last_login_at <= last_login_to)
    if login_min is not None:
        conditions.append(User.login_count >= login_min)
    if login_max is not None:
        conditions.append(User.login_count <= login_max)
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(User.email.ilike(pattern) | User.display_name.ilike(pattern))
    if wechat_status:
        status_sq = _wechat_status_subquery()
        if wechat_status == "none":
            conditions.append(status_sq.is_(None))
        else:
            conditions.append(status_sq == wechat_status)
    return conditions


async def list_users(
    db: AsyncSession,
    *,
    status: str | None,
    wechat_status: str | None,
    created_from,
    created_to,
    last_login_from,
    last_login_to,
    login_min: int | None,
    login_max: int | None,
    q: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict], int]:
    """分页查询用户。"""
    conditions = _list_conditions(
        status=status,
        wechat_status=wechat_status,
        created_from=created_from,
        created_to=created_to,
        last_login_from=last_login_from,
        last_login_to=last_login_to,
        login_min=login_min,
        login_max=login_max,
        q=q,
    )

    total = int(
        await db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0
    )

    message_count = _subquery_count(WechatMessage, WechatMessage.user_id).label(
        "message_count"
    )
    topic_count = _subquery_count(Topic, Topic.user_id).label("topic_count")
    review_count = (
        select(func.count())
        .select_from(WechatMessage)
        .where(WechatMessage.user_id == User.user_id, WechatMessage.sort_state == "review")
        .scalar_subquery()
        .label("review_count")
    )
    binding_status = _wechat_status_subquery().label("wechat_status")

    stmt = (
        select(User, message_count, topic_count, review_count, binding_status)
        .where(*conditions)
        .order_by(User.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()

    items = []
    for user, msg_count, topic_total, review_total, bind_status in rows:
        interval_seconds = None
        if user.last_login_at and user.previous_login_at:
            interval_seconds = int(
                (user.last_login_at - user.previous_login_at).total_seconds()
            )
        items.append(
            {
                "user_id": str(user.user_id),
                "email_masked": mask_email(user.email),
                "display_name": user.display_name,
                "status": user.status,
                "created_at": user.created_at,
                "last_login_at": user.last_login_at,
                "previous_login_at": user.previous_login_at,
                "login_interval_seconds": interval_seconds,
                "login_count": user.login_count,
                "message_count": int(msg_count or 0),
                "topic_count": int(topic_total or 0),
                "review_count": int(review_total or 0),
                "wechat_status": bind_status,
            }
        )
    return items, total


async def user_detail(db: AsyncSession, user_id: uuid.UUID) -> dict:
    """用户详情：账号、活跃、数据量、连接、设备。"""
    user = await db.get(User, user_id)
    if user is None:
        # 已删除用户仍然可以被管理员查看（邮箱已清空、状态为 deleted）。
        # 只有完全不存在的 ID 才返回 404。
        from app.core.errors import AppError

        raise AppError("USER_NOT_FOUND", "用户不存在", 404)

    message_count = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.user_id == user_id)
        )
        or 0
    )
    attachment_count = int(
        await db.scalar(
            select(func.count())
            .select_from(MessageAttachment)
            .join(WechatMessage, WechatMessage.message_id == MessageAttachment.message_id)
            .where(WechatMessage.user_id == user_id)
        )
        or 0
    )
    attachment_bytes = await db.scalar(
        select(func.coalesce(func.sum(MessageAttachment.file_size), 0))
        .select_from(MessageAttachment)
        .join(WechatMessage, WechatMessage.message_id == MessageAttachment.message_id)
        .where(WechatMessage.user_id == user_id)
    )
    topic_count = int(
        await db.scalar(
            select(func.count()).select_from(Topic).where(Topic.user_id == user_id)
        )
        or 0
    )
    review_count = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.user_id == user_id, WechatMessage.sort_state == "review")
        )
        or 0
    )
    active_days_30 = int(
        await db.scalar(
            select(func.count(func.distinct(func.date(LoginRecord.logged_in_at)))).where(
                LoginRecord.user_id == user_id,
                LoginRecord.logged_in_at >= utc_now() - timedelta(days=30),
            )
        )
        or 0
    )

    devices = (
        await db.scalars(
            select(Device)
            .where(Device.user_id == user_id)
            .order_by(Device.last_seen_at.desc())
            .limit(10)
        )
    ).all()
    login_rows = (
        await db.scalars(
            select(LoginRecord)
            .where(LoginRecord.user_id == user_id)
            .order_by(LoginRecord.logged_in_at.desc())
            .limit(10)
        )
    ).all()
    binding = await db.scalar(
        select(WechatBinding)
        .where(WechatBinding.user_id == user_id)
        .order_by(WechatBinding.updated_at.desc())
        .limit(1)
    )

    interval_seconds = None
    if user.last_login_at and user.previous_login_at:
        interval_seconds = int(
            (user.last_login_at - user.previous_login_at).total_seconds()
        )

    return {
        "user_id": str(user.user_id),
        "email_masked": mask_email(user.email),
        "display_name": user.display_name,
        "status": user.status,
        "created_at": user.created_at,
        "last_login_at": user.last_login_at,
        "previous_login_at": user.previous_login_at,
        "login_interval_seconds": interval_seconds,
        "login_count": user.login_count,
        "deletion_requested_at": user.deletion_requested_at,
        "deleted_at": user.deleted_at,
        "active_days_30": active_days_30,
        "stats": {
            "message_count": message_count,
            "attachment_count": attachment_count,
            "attachment_bytes": int(attachment_bytes or 0),
            "topic_count": topic_count,
            "review_count": review_count,
            "note": "仅统计云端微信消息；本机新增内容不上云，后台看不到。",
        },
        "wechat": (
            {
                "status": binding.status,
                "bot_id": binding.bot_id,
                "bound_at": binding.bound_at,
                "last_poll_at": binding.last_poll_at,
            }
            if binding
            else None
        ),
        "devices": [
            {
                "device_id": str(device.device_id),
                "platform": device.platform,
                "app_version": device.app_version,
                "first_seen_at": device.first_seen_at,
                "last_seen_at": device.last_seen_at,
            }
            for device in devices
        ],
        "login_history": [
            {"logged_in_at": row.logged_in_at, "ip_hash": row.ip_hash}
            for row in login_rows
        ],
    }


async def reveal_email(db: AsyncSession, user_id: uuid.UUID) -> str:
    """返回完整邮箱。调用方必须在返回前写审计。"""
    user = await db.get(User, user_id)
    if user is None or not user.email:
        from app.core.errors import AppError

        raise AppError("USER_EMAIL_UNAVAILABLE", "该用户没有可展示的邮箱", 404)
    return user.email


async def set_user_status(
    db: AsyncSession, user_id: uuid.UUID, action: str
) -> dict:
    """启用或禁用用户。

    禁用时立即撤销全部移动端会话：
    如果只改状态不撤会话，用户手里已经登录的令牌还能继续用，
    “禁用”就形同虚设。
    """
    from app.core.errors import AppError

    user = await db.get(User, user_id, with_for_update=True)
    if user is None:
        raise AppError("USER_NOT_FOUND", "用户不存在", 404)
    if user.status in {"deleting", "deleted"}:
        raise AppError("USER_LOCKED", "删除中或已删除的账号不能启用/禁用", 409)

    before = user.status
    if action == "disable":
        if user.status == "disabled":
            raise AppError("USER_ALREADY_DISABLED", "用户已经是禁用状态", 409)
        user.status = "disabled"
        await db.execute(
            update(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=utc_now())
        )
    else:
        if user.status == "active":
            raise AppError("USER_ALREADY_ACTIVE", "用户已经是正常状态", 409)
        user.status = "active"

    # 不在这里提交：路由层写完审计后统一提交，
    # 保证“状态变化”和“谁改的”要么一起成功，要么一起回滚。
    await db.flush()
    return {"user_id": str(user_id), "before": before, "after": user.status}


async def request_delete(
    db: AsyncSession, user_id: uuid.UUID, confirm_email: str, requested_by: str
) -> dict:
    """受理删除请求：校验邮箱、标记 deleting、返回待清理的数据量。

    这个函数不删除任何数据，只把状态推进到 deleting。
    真正的清理由 purge_user_data 在后台执行。
    """
    from app.core.errors import AppError

    user = await db.get(User, user_id, with_for_update=True)
    if user is None:
        raise AppError("USER_NOT_FOUND", "用户不存在", 404)
    if user.status == "deleted":
        raise AppError("USER_ALREADY_DELETED", "用户已删除，不能重复删除", 409)
    if user.status == "deleting":
        raise AppError("USER_DELETING", "用户已在删除队列中", 409)
    if not user.email or user.email.strip().lower() != confirm_email.strip().lower():
        raise AppError(
            "USER_EMAIL_MISMATCH",
            "输入的邮箱与目标用户不一致，删除操作已取消",
            400,
        )

    message_count = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.user_id == user_id)
        )
        or 0
    )
    attachment_count = int(
        await db.scalar(
            select(func.count())
            .select_from(MessageAttachment)
            .join(WechatMessage, WechatMessage.message_id == MessageAttachment.message_id)
            .where(WechatMessage.user_id == user_id)
        )
        or 0
    )
    topic_count = int(
        await db.scalar(
            select(func.count()).select_from(Topic).where(Topic.user_id == user_id)
        )
        or 0
    )

    user.status = "deleting"
    user.deletion_requested_at = utc_now()
    user.deletion_requested_by = requested_by
    # 同样交给路由层与审计一起提交；后台任务必须等提交后才能看到 deleting 状态。
    await db.flush()

    return {
        "user_id": str(user_id),
        "status": "deleting",
        "impact": {
            "message_count": message_count,
            "attachment_count": attachment_count,
            "topic_count": topic_count,
        },
        "accepted": True,
    }


async def _delete_attachment_files(db: AsyncSession, user_id: uuid.UUID) -> tuple[int, int]:
    """删除该用户所有附件的磁盘文件。

    返回 (成功删除文件数, 失败文件数)。
    数据库里的附件元数据随后会随消息级联删除；
    即使某个文件删除失败，也继续清理其余文件，
    失败数量写进审计，后续可以按 storage_key 人工排查。
    """
    rows = (
        await db.execute(
            select(MessageAttachment.storage_key)
            .join(WechatMessage, WechatMessage.message_id == MessageAttachment.message_id)
            .where(WechatMessage.user_id == user_id)
        )
    ).all()
    deleted = 0
    failed = 0
    for (storage_key,) in rows:
        try:
            path = resolve_storage_path(storage_key)
            await asyncio.to_thread(path.unlink, missing_ok=True)
            deleted += 1
        except Exception:
            failed += 1
            logger.warning(
                "user_delete_attachment_failed",
                extra={"user_id": str(user_id), "storage_key": storage_key},
            )
    return deleted, failed


async def purge_user_data(user_id: uuid.UUID) -> None:
    """物理清理一个 status=deleting 的用户。

    这个函数由 FastAPI 后台任务或定时任务调用，使用独立的数据库会话。
    为什么不让它复用请求会话：
    请求已经返回“已受理”，后台任务可能在请求会话关闭之后才执行；
    独立会话可以自己提交、自己回滚，不影响用户看到的响应。
    """
    async with AsyncSessionFactory() as db:
        try:
            user = await db.get(User, user_id, with_for_update=True)
            if user is None or user.status != "deleting":
                return

            message_count = int(
                await db.scalar(
                    select(func.count())
                    .select_from(WechatMessage)
                    .where(WechatMessage.user_id == user_id)
                )
                or 0
            )
            attachment_count = int(
                await db.scalar(
                    select(func.count())
                    .select_from(MessageAttachment)
                    .join(
                        WechatMessage,
                        WechatMessage.message_id == MessageAttachment.message_id,
                    )
                    .where(WechatMessage.user_id == user_id)
                )
                or 0
            )
            topic_count = int(
                await db.scalar(
                    select(func.count()).select_from(Topic).where(Topic.user_id == user_id)
                )
                or 0
            )

            files_deleted, files_failed = await _delete_attachment_files(db, user_id)

            # 先解除微信绑定，满足“先解绑、再删数据”的产品约束；
            # 否则平台侧仍可能向已删除用户投递消息。
            await db.execute(
                delete(WechatBinding).where(WechatBinding.user_id == user_id)
            )
            # 删消息时附件元数据由外键 ON DELETE CASCADE 自动删除。
            await db.execute(
                delete(WechatMessage).where(WechatMessage.user_id == user_id)
            )
            await db.execute(delete(Topic).where(Topic.user_id == user_id))
            await db.execute(delete(UserSession).where(UserSession.user_id == user_id))
            await db.execute(delete(LoginRecord).where(LoginRecord.user_id == user_id))
            await db.execute(delete(Device).where(Device.user_id == user_id))

            # 用户行不做物理删除：审计、统计和“已删除”状态都需要它。
            # 但邮箱、昵称必须清空，避免删除后仍能识别个人身份。
            requested_by = user.deletion_requested_by
            user.email = None
            user.display_name = None
            user.status = "deleted"
            user.deleted_at = utc_now()

            admin_uuid = None
            if requested_by:
                try:
                    admin_uuid = uuid.UUID(requested_by)
                except ValueError:
                    admin_uuid = None

            write_audit(
                db,
                action="user.delete.completed",
                admin_id=admin_uuid,
                target_type="user",
                target_id=str(user_id),
                after_value={
                    "message_count": message_count,
                    "attachment_count": attachment_count,
                    "topic_count": topic_count,
                    "files_deleted": files_deleted,
                    "files_failed": files_failed,
                },
                result="success" if files_failed == 0 else "failure",
            )
            await db.commit()
            logger.info(
                "user_purge_completed",
                extra={
                    "user_id": str(user_id),
                    "messages": message_count,
                    "attachments": attachment_count,
                    "files_failed": files_failed,
                },
            )
        except Exception:
            await db.rollback()
            logger.exception("user_purge_failed", extra={"user_id": str(user_id)})
            # 清理失败时保持 deleting，下一次定时任务会重试；
            # 这里另开一个会话写失败审计，避免回滚把审计一起丢掉。
            async with AsyncSessionFactory() as audit_db:
                write_audit(
                    audit_db,
                    action="user.delete.failed",
                    target_type="user",
                    target_id=str(user_id),
                    result="failure",
                )
                await audit_db.commit()


async def pending_deletions(db: AsyncSession) -> list[uuid.UUID]:
    """查询所有等待清理的用户 ID。"""
    rows = await db.execute(
        select(User.user_id).where(User.status == "deleting").limit(100)
    )
    return [row[0] for row in rows.all()]


async def export_rows(db: AsyncSession) -> list[list]:
    """导出用户数据（最多 10000 行）。

    导出文件里的邮箱仍然脱敏：
    运营导报表通常只需要看规模与活跃度，不需要把全量邮箱带离系统。
    需要完整邮箱时走“详情页二次确认 + 审计”的单个查询。
    """
    items, _total = await list_users(
        db,
        status=None,
        wechat_status=None,
        created_from=None,
        created_to=None,
        last_login_from=None,
        last_login_to=None,
        login_min=None,
        login_max=None,
        q=None,
        limit=10000,
        offset=0,
    )
    return [
        [
            item["email_masked"],
            item["display_name"],
            item["status"],
            item["created_at"],
            item["last_login_at"],
            item["login_interval_seconds"],
            item["login_count"],
            item["message_count"],
            item["topic_count"],
            item["wechat_status"],
        ]
        for item in items
    ]
