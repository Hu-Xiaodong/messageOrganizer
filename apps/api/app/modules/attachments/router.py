"""附件下载接口。

为什么下载和消息同步分成两个接口：
消息同步每页只传元数据（文件名、大小、校验值），几 KB；
附件可能几十 MB，如果混在同步响应里，会让“打开 App 拉消息”变得非常慢。
按需下载可以让用户先看到消息列表，再在后台慢慢保存附件。

为什么这里直接返回文件流，而不是文档里写的预签名地址：
预签名地址需要对象存储（例如阿里云 OSS、AWS S3）。
本地开发和当前部署环境使用服务器本地目录，没有对象存储可签；
等接入对象存储后，可以新增 /download-url 接口，手机拿到地址后直接从对象存储下载，
服务器不再中转大文件。当前接口的路径与鉴权规则可以保持不变。
"""

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.modules.attachments import service
from app.modules.auth.dependencies import AuthContext, get_auth_context

settings = get_settings()

attachments_router = APIRouter(
    prefix=f"{settings.api_v1_prefix}/attachments",
    tags=["attachments"],
)


@attachments_router.get("/{attachment_id}/download")
async def download_attachment(
    attachment_id: uuid.UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """下载一个微信来源附件。

    状态规则：
    - active / soft_deleted：允许下载。软删除只是内部待清理标记，用户无感知；
    - purged：返回 410 Gone，表示文件已过期并被物理删除。

    返回的响应头：
    - X-Attachment-Checksum：SHA-256。手机下载完必须重新计算并比对，
      不一致说明文件被截断或传输出错，应当删除临时文件并提示重试；
    - X-Attachment-Expires-At：云端到期时间，手机据此显示过期提醒；
    - X-Attachment-State：当前保留状态。

    为什么状态用 410 而不是 404：
    404 表示“从来没有这个附件”，410 表示“曾经存在但已经永久删除”。
    手机看到 410 可以明确显示“已过期”，不用再重试。
    """
    attachment = await service.get_owned_attachment(
        db,
        user_id=ctx.user.user_id,
        attachment_id=attachment_id,
    )

    if attachment.purge_state == "purged":
        raise AppError("ATTACHMENT_EXPIRED", "附件已过期", 410)

    path = service.resolve_storage_path(attachment.storage_key)
    if not path.is_file():
        # 元数据还在、文件却不见了：可能是磁盘被手动清理，或迁移时漏拷。
        # 这不是“过期”，所以用 404 让手机提示“附件文件缺失”，而不是“已过期”。
        raise AppError("ATTACHMENT_FILE_MISSING", "附件文件不存在", 404)

    return FileResponse(
        path,
        media_type=attachment.mime_type,
        filename=attachment.file_name,
        headers={
            "X-Attachment-Checksum": attachment.checksum,
            "X-Attachment-Expires-At": attachment.expires_at.isoformat(),
            "X-Attachment-State": attachment.purge_state,
            # 附件内容属于用户私有数据，不允许中间代理缓存。
            "Cache-Control": "private, no-store",
        },
    )
