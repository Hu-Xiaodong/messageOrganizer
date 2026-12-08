"""M2 微信收件的结构测试与纯函数测试。

结构测试不需要数据库和 Redis：
- 确认 M2 接口都注册到了应用里；
- 确认 M2 的四张表与 topics 都进了 SQLAlchemy 元数据；
- 确认关键字段存在（游标、锁、去重键）。

纯函数测试覆盖最容易出错的规则：
- 去重键必须包含 bot、发送方、消息 ID 三段；
- 测试消息文本必须符合“收件测试 + 数字”的格式；
- bot 标识必须脱敏，不能把完整值返回给前端。
"""

import re

from app.db import models  # noqa: F401  导入后 M2 表才会注册到 Base.metadata
from app.db.base import Base
from app.main import app
from app.modules.wechat.service import (
    build_dedupe_key,
    generate_test_message_text,
    mask_bot_id,
)


def test_m2_routes_registered() -> None:
    """检查移动端与后台的 M2 接口路径都存在。"""
    paths = set(app.openapi()["paths"].keys())

    expected = {
        "/api/v1/wechat/binding",
        "/api/v1/wechat/binding/start",
        "/api/v1/wechat/binding/cancel",
        "/api/v1/wechat/binding/disconnect",
        "/api/v1/wechat/binding/test-message/regenerate",
        "/api/v1/wechat/dev/confirm",
        "/api/v1/wechat/dev/message",
        "/api/v1/wechat/dev/auth-invalid",
        "/api/v1/wechat/dev/rate-limit",
        "/api/admin/v1/wechat/monitor",
    }
    assert expected.issubset(paths)


def test_m2_tables_registered() -> None:
    """检查 M2 所有表都定义在模型元数据里。"""
    expected = {
        "topics",
        "wechat_bindings",
        "wechat_messages",
        "message_attachments",
        "wechat_poll_events",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_binding_has_polling_columns() -> None:
    """绑定表必须持久化游标、锁和限流字段，worker 崩溃后才能续拉。"""
    columns = set(Base.metadata.tables["wechat_bindings"].columns.keys())
    expected = {
        "poll_cursor",
        "poll_cursor_at",
        "poll_worker_id",
        "poll_lock_until",
        "last_poll_at",
        "rate_limited_until",
        "poll_fail_count",
        "poll_backoff_until",
    }
    assert expected <= columns


def test_wechat_messages_dedupe_unique() -> None:
    """去重键必须有唯一索引，重复投递才能被数据库拦住。"""
    table = Base.metadata.tables["wechat_messages"]
    unique_indexes = [
        index for index in table.indexes if index.unique
    ]
    assert any(
        [column.name for column in index.columns] == ["dedupe_key"]
        for index in unique_indexes
    )


def test_attachment_records_are_metadata_only() -> None:
    """附件表只应存路径与校验值，不能把文件内容塞进数据库。"""
    columns = set(Base.metadata.tables["message_attachments"].columns.keys())
    assert "storage_key" in columns
    assert "checksum" in columns
    assert "content" not in columns
    assert "data" not in columns


def test_dedupe_key_contains_bot_sender_and_message() -> None:
    """去重键必须包含三件套，避免不同 bot 之间消息 ID 碰撞。"""
    key = build_dedupe_key("bot_1", "wx_user", "msg_9")
    assert key == "bot_1:wx_user:msg_9"
    # 字段上限 200，三件套最长 64+64+64 加两个冒号，不会超长。
    assert len(key) <= 200


def test_test_message_text_is_copyable() -> None:
    """测试消息文本必须与原型一致，且便于用户复制。"""
    text = generate_test_message_text()
    assert re.fullmatch(r"收件测试 \d{4}", text)
    assert 8 <= len(text) <= 64


def test_mask_bot_id_hides_middle() -> None:
    """脱敏后不能出现完整的 bot 标识。"""
    masked = mask_bot_id("bot_7f3a9c2d1e")
    assert masked is not None
    assert masked.startswith("bot_7f3a")
    assert "9c2d1e" not in masked
    assert "••" in masked
    assert mask_bot_id(None) is None
