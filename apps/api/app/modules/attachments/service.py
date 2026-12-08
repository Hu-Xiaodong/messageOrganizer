"""附件下载与保留期清理的业务逻辑。

两个关键规则（PRD 2.12.7）：

1. 保留期采用“两段式”：
   - 第 0 到 14 天：purge_state = active；
   - 第 14 到 21 天：purge_state = soft_deleted，文件仍保留，用户下载不受影响；
   - 第 21 天之后：purge_state = purged，物理删除文件，界面显示“已过期”。

2. 删除文件之前必须确认路径在附件根目录内。
   storage_key 来自数据库，正常情况一定是服务端生成的安全路径；
   但数据库也可能被人工改错，或者未来支持用户上传文件名。
   先做路径归一化再判断“是否仍在根目录内”，可以挡住 ../../ 这类目录穿越，
   避免下载接口把服务器上任意文件交出去。
"""

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models_wechat import MessageAttachment, WechatMessage

logger = logging.getLogger(__name__)

# 云端保留 14 天，与数据库设计 D-10、微信收件轮询器保持一致。
ATTACHMENT_RETENTION_DAYS = 14
# 软删除后再保留 7 天（即第 21 天）才物理清理。
SOFT_DELETE_GRACE_DAYS = 7

# 一次清理最多处理多少行。
# 分批是为了避免某天积压几十万条附件时，一条 SQL 锁住大量行、占用过多内存。
PURGE_BATCH_SIZE = 200


def storage_root() -> Path:
    """返回附件文件在本机的根目录。

    配置值可以是绝对路径，也可以是相对路径；
    相对路径统一以 apps/api 为基准，和启动目录无关。
    """
    base = Path(get_settings().wechat_storage_dir)
    if not base.is_absolute():
        # service.py -> attachments -> modules -> app -> apps/api
        base = Path(__file__).resolve().parents[3] / base
    return base


def resolve_storage_path(storage_key: str) -> Path:
    """把数据库里的 storage_key 转成安全的绝对路径。

    为什么要 resolve：
    它会消掉 “..” 和符号链接，得到真实路径；
    然后再判断真实路径是否仍然位于附件根目录内。
    只要不在根目录内，就直接拒绝，绝不去读或删这个文件。
    """
    root = storage_root().resolve()
    candidate = (root / storage_key).resolve()
    if not candidate.is_relative_to(root):
        raise AppError("ATTACHMENT_PATH_INVALID", "附件路径不合法", 400)
    return candidate


async def get_owned_attachment(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    attachment_id: uuid.UUID,
) -> MessageAttachment:
    """取属于当前用户的附件，找不到就返回 404。

    为什么要连表查微信消息：
    附件表本身没有 user_id，归属关系只能通过 message_id → wechat_messages.user_id 确认。
    如果只按 attachment_id 查，任何人猜到 UUID 就能下载别人的附件。
    返回 404 而不是 403，是为了不暴露“这个附件存在但不属于你”。
    """
    result = await db.execute(
        select(MessageAttachment)
        .join(WechatMessage, WechatMessage.message_id == MessageAttachment.message_id)
        .where(
            MessageAttachment.attachment_id == attachment_id,
            WechatMessage.user_id == user_id,
        )
    )
    attachment = result.scalar_one_or_none()
    if attachment is None:
        raise AppError("ATTACHMENT_NOT_FOUND", "附件不存在", 404)
    return attachment


@dataclass
class PurgeResult:
    """一轮清理的结果，供脚本打印与面试演示使用。"""

    # 本轮从 active 改成 soft_deleted 的数量。
    soft_deleted: int = 0
    # 本轮从 soft_deleted 改成 purged 并删除文件的数量。
    purged: int = 0


async def purge_expired_attachments(
    db: AsyncSession,
    *,
    now: datetime | None = None,
    batch_size: int = PURGE_BATCH_SIZE,
) -> PurgeResult:
    """执行一轮附件清理。

    调用方（scripts/purge_attachments.py 或定时任务）应循环调用，
    直到 soft_deleted 与 purged 都返回 0，表示没有积压。

    为什么先把 active 改成 soft_deleted，而不是直接删除：
    产品要求 14–21 天仍能下载，给用户一个“悔错窗口”；
    只有超过 21 天才物理删除，界面才会显示“已过期”。
    """
    current = now or utc_now()
    result = PurgeResult()

    # 第一段：到期 14 天的附件，标记为软删除，文件继续保留。
    expired_active = list(
        (
            await db.scalars(
                select(MessageAttachment)
                .where(
                    MessageAttachment.purge_state == "active",
                    MessageAttachment.expires_at <= current,
                )
                .order_by(MessageAttachment.expires_at.asc())
                .limit(batch_size)
            )
        ).all()
    )
    for attachment in expired_active:
        attachment.purge_state = "soft_deleted"
        result.soft_deleted += 1

    # 第二段：软删除已满 7 天（即到期满 21 天），物理删除文件并标记 purged。
    purge_cutoff = current - timedelta(days=SOFT_DELETE_GRACE_DAYS)
    expired_soft = list(
        (
            await db.scalars(
                select(MessageAttachment)
                .where(
                    MessageAttachment.purge_state == "soft_deleted",
                    MessageAttachment.expires_at <= purge_cutoff,
                )
                .order_by(MessageAttachment.expires_at.asc())
                .limit(batch_size)
            )
        ).all()
    )
    for attachment in expired_soft:
        try:
            path = resolve_storage_path(attachment.storage_key)
            # 删除文件是阻塞操作，放到线程里，避免卡住处理其他请求的事件循环。
            await asyncio.to_thread(path.unlink, missing_ok=True)
        except Exception:
            # 删除失败时保留 soft_deleted，下一轮会再次尝试；
            # 绝不能把状态改成 purged，否则文件永远不会被真正清理。
            logger.warning(
                "attachment_purge_file_failed",
                extra={"attachment_id": str(attachment.attachment_id)},
            )
            continue

        attachment.purge_state = "purged"
        attachment.purged_at = current
        result.purged += 1

    if result.soft_deleted or result.purged:
        await db.commit()
        logger.info(
            "attachment_purge_round",
            extra={"soft_deleted": result.soft_deleted, "purged": result.purged},
        )

    return result
