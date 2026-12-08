"""M4 消息同步的结构与参数校验测试。

这些测试不需要数据库：
- 确认同步、决定、恢复三个接口都注册到了应用；
- 确认同步游标字段与设备同步位点表进入 SQLAlchemy 元数据；
- 确认人工决定的字段组合在进入业务代码前就被拦住。
"""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.db import models  # noqa: F401  导入后所有表注册到 Base.metadata
from app.db.base import Base
from app.main import app
from app.modules.messages.schemas import DecisionRequest
from app.modules.messages.service import _ensure_aware


def test_m4_routes_registered() -> None:
    """消息同步、四动作、恢复接口必须存在。"""
    paths = set(app.openapi()["paths"].keys())
    expected = {
        "/api/v1/messages/sync",
        "/api/v1/messages/{message_id}/decision",
        "/api/v1/messages/{message_id}/restore",
    }
    assert expected.issubset(paths)


def test_sync_columns_registered() -> None:
    """同步游标依赖 updated_at；设备同步台账必须是独立表。"""
    columns = set(Base.metadata.tables["wechat_messages"].columns.keys())
    assert "updated_at" in columns
    assert "device_sync_state" in Base.metadata.tables

    state_columns = set(Base.metadata.tables["device_sync_state"].columns.keys())
    assert {
        "synced_until_at",
        "synced_until_id",
        "last_sync_at",
        "archived_count",
    } <= state_columns


def test_ensure_aware_treats_naive_as_utc() -> None:
    """客户端不带时区的时间必须按 UTC 解释，不能按服务器本地时区。"""
    naive = datetime(2026, 12, 3, 10, 0, 0)
    aware = _ensure_aware(naive)
    assert aware.tzinfo == UTC
    assert aware.hour == 10


def test_decision_requires_topic_for_reselect() -> None:
    """改选分类没有 topic_id 属于非法请求。"""
    with pytest.raises(ValidationError):
        DecisionRequest(action="reselect")


def test_decision_requires_name_for_new_topic() -> None:
    """新建分类必须有名称，并自动去掉首尾空格。"""
    with pytest.raises(ValidationError):
        DecisionRequest(action="new_topic", topic_name="   ")

    payload = DecisionRequest(action="new_topic", topic_name="  工作  ")
    assert payload.topic_name == "工作"


def test_decision_accept_needs_no_topic_fields() -> None:
    """确认 AI 建议时，分类以服务端建议为准，客户端不用传。"""
    payload = DecisionRequest(action="accept")
    assert payload.topic_id is None
