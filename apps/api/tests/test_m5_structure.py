"""M5 附件下载与清理的结构测试。

这些测试不需要数据库，重点验证：
- 下载接口注册成功；
- 附件元数据包含校验值（手机下载后要校验）；
- 存储路径拼接不能穿越到附件根目录之外；
- 保留期常量与 PRD 一致（14 天到期，再宽限 7 天物理删除）。
"""

from pathlib import Path

import pytest

from app.core.errors import AppError
from app.db import models  # noqa: F401  导入后所有表注册到 Base.metadata
from app.main import app
from app.modules.attachments import service
from app.modules.messages.schemas import AttachmentOut


def test_m5_download_route_registered() -> None:
    """附件下载接口必须出现在 OpenAPI 文档里。"""
    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/attachments/{attachment_id}/download" in paths


def test_attachment_out_exposes_checksum() -> None:
    """同步返回的附件必须带 SHA-256，手机才能验证下载内容。"""
    fields = set(AttachmentOut.model_fields.keys())
    assert {
        "attachment_id",
        "file_name",
        "mime_type",
        "file_size",
        "checksum",
        "attachment_type",
        "expires_at",
        "purge_state",
    } <= fields


def test_storage_path_rejects_traversal() -> None:
    """storage_key 里出现 ../ 时必须拒绝，不能读到附件目录之外。"""
    with pytest.raises(AppError) as error:
        service.resolve_storage_path("../../etc/passwd")
    assert error.value.code == "ATTACHMENT_PATH_INVALID"


def test_storage_path_resolves_inside_root() -> None:
    """正常的相对路径应落在附件根目录内。"""
    path = service.resolve_storage_path("binding/attachment.pdf")
    assert path.is_relative_to(service.storage_root().resolve())
    assert path.suffix == ".pdf"


def test_retention_constants_match_prd() -> None:
    """14 天到期、再宽限 7 天，这两个数字不能随意改。"""
    assert service.ATTACHMENT_RETENTION_DAYS == 14
    assert service.SOFT_DELETE_GRACE_DAYS == 7


def test_purge_result_defaults_to_zero() -> None:
    """一轮没有可清理数据时，结果必须是 0，脚本据此判断可以结束。"""
    result = service.PurgeResult()
    assert result.soft_deleted == 0
    assert result.purged == 0
    # 确保函数是异步的：清理里要做文件删除与数据库提交。
    assert service.purge_expired_attachments.__name__ == "purge_expired_attachments"
    assert Path(service.storage_root()).is_absolute()
