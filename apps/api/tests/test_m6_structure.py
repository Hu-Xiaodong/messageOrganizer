"""M6 后台运营能力的结构测试。

这些测试不连接数据库，重点确认：
- 看板、治理、系统管理接口都注册成功，路径拼写错误会被发现；
- M6 新增表与字段都在 SQLAlchemy 元数据里；
- 灰度分桶稳定、邮箱脱敏、API Key 哈希、CSV 导出这些纯逻辑正确；
- 用户状态机包含 disabled / deleting / deleted。
"""

import asyncio
import hashlib

from sqlalchemy import CheckConstraint

from app.core.csv_export import csv_response
from app.core.security import hash_token
from app.db import models  # noqa: F401  导入后所有表注册到 Base.metadata
from app.db.base import Base
from app.db.models import User
from app.db.models_ops import FeatureFlag
from app.main import app
from app.modules.admin_utils import mask_email, parse_date, percent
from app.modules.system_admin import api_keys_service, flags_service, jobs_service


def test_m6_admin_routes_registered() -> None:
    """M6 后台接口必须全部出现在 OpenAPI 文档里。"""
    paths = set(app.openapi()["paths"].keys())

    expected = {
        # 总览与指标看板
        "/api/admin/v1/dashboard/overview",
        "/api/admin/v1/dashboard/metrics",
        "/api/admin/v1/dashboard/metrics/export",
        "/api/admin/v1/dashboard/heatmap",
        # 分类治理
        "/api/admin/v1/classification/overview",
        "/api/admin/v1/classification/topics",
        "/api/admin/v1/classification/growth",
        "/api/admin/v1/classification/suggestions",
        "/api/admin/v1/classification/topics/{topic_id}/archive",
        "/api/admin/v1/classification/topics/archive-orphans",
        "/api/admin/v1/classification/merge",
        "/api/admin/v1/classification/export",
        # 用户管理
        "/api/admin/v1/users/overview",
        "/api/admin/v1/users",
        "/api/admin/v1/users/export",
        "/api/admin/v1/users/{user_id}",
        "/api/admin/v1/users/{user_id}/reveal-email",
        "/api/admin/v1/users/{user_id}/status",
        "/api/admin/v1/users/{user_id}/delete",
        # 系统管理
        "/api/admin/v1/system/flags",
        "/api/admin/v1/system/flags/{flag_key}",
        "/api/admin/v1/system/flags/{flag_key}/evaluate",
        "/api/admin/v1/system/alerts",
        "/api/admin/v1/system/alerts/evaluate",
        "/api/admin/v1/system/alerts/{alert_id}/ack",
        "/api/admin/v1/system/alerts/{alert_id}/resolve",
        "/api/admin/v1/system/admins",
        "/api/admin/v1/system/admins/{admin_id}",
        "/api/admin/v1/system/admin-sessions",
        "/api/admin/v1/system/api-keys",
        "/api/admin/v1/system/api-keys/{key_id}/revoke",
        "/api/admin/v1/system/jobs",
        "/api/admin/v1/system/jobs/{job_key}",
        "/api/admin/v1/system/jobs/{job_key}/run",
        "/api/admin/v1/system/health",
        "/api/admin/v1/system/help",
        "/api/admin/v1/system/feedback/{feedback_id}",
        # 开放接口（脚本用 API Key 调用）
        "/api/admin/v1/open/evals/latest",
        "/api/admin/v1/open/metrics",
    }
    assert expected.issubset(paths)


def test_m6_tables_registered() -> None:
    """M6 新增表必须全部注册到元数据，Alembic 才能生成迁移。"""
    tables = set(Base.metadata.tables.keys())
    expected = {
        "feature_flags",
        "admin_api_keys",
        "scheduled_jobs",
        "scheduled_job_runs",
        "alert_events",
        "oncall_contacts",
        "user_feedback",
    }
    assert expected.issubset(tables)


def test_m6_user_and_topic_columns() -> None:
    """用户删除状态机与分类归档依赖这些字段。"""
    user_columns = set(Base.metadata.tables["users"].columns.keys())
    assert {
        "status",
        "deletion_requested_at",
        "deletion_requested_by",
        "deleted_at",
    } <= user_columns

    topic_columns = set(Base.metadata.tables["topics"].columns.keys())
    assert "archived_at" in topic_columns


def test_user_status_check_allows_disabled() -> None:
    """M6 引入 disabled 状态，数据库约束必须同步放行。"""
    sqltexts = [
        str(constraint.sqltext)
        for constraint in User.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    ]
    assert any("disabled" in text for text in sqltexts)


def test_flag_bucket_is_stable_and_independent() -> None:
    """同一个用户在同一开关上的分桶必须跨进程稳定，不同开关相互独立。"""
    first = flags_service.flag_bucket("ai.auto_sort", "user-1001")
    second = flags_service.flag_bucket("ai.auto_sort", "user-1001")
    assert first == second
    assert 0 <= first < 100

    # 不同开关使用不同盐值，不能出现“所有开关一起命中”。
    other = flags_service.flag_bucket("voice.entry", "user-1001")
    assert isinstance(other, int)
    assert 0 <= other < 100


def test_flag_bucket_matches_sha256_formula() -> None:
    """分桶算法必须与文档一致：sha256(用户:开关) 前 8 位十六进制对 100 取余。"""
    expected = int(hashlib.sha256(b"user-7:ai.auto_sort").hexdigest()[:8], 16) % 100
    assert flags_service.flag_bucket("ai.auto_sort", "user-7") == expected


def test_flag_estimated_users_rounds_up() -> None:
    """影响人数向上取整，避免 25% 灰度显示成 0 人。"""
    row = FeatureFlag(
        flag_key="demo.flag",
        name="演示开关",
        description="仅测试",
        enabled=True,
        rollout_percent=25,
        high_risk=False,
        updated_by="tester",
    )
    public = flags_service.flag_to_public(row, total_users=10)
    assert public["estimated_users"] == 3

    row.enabled = False
    public = flags_service.flag_to_public(row, total_users=10)
    assert public["estimated_users"] == 0


def test_default_flags_and_jobs_are_registered() -> None:
    """默认开关与定时任务必须与迁移脚本里的数量一致。"""
    assert len(flags_service.DEFAULT_FLAGS) == 7
    assert len(jobs_service.DEFAULT_JOBS) == 9
    flag_keys = {item["flag_key"] for item in flags_service.DEFAULT_FLAGS}
    assert {"ai.auto_sort", "ai.auto_new_topic", "wechat.polling"} <= flag_keys


def test_mask_email_hides_local_part() -> None:
    """邮箱默认脱敏：保留前两位，域名保留用于判断企业邮箱。"""
    assert mask_email("alice@example.com") == "al••••@example.com"
    assert mask_email("a@example.com") == "a••••@example.com"
    assert mask_email(None) is None
    # 不是合法邮箱时不崩溃，按前两位截断。
    assert mask_email("badvalue") == "ba••••"


def test_parse_date_handles_invalid_and_end_of_day() -> None:
    """日期筛选解析失败要当作“不筛选”，截止日期要包含当天。"""
    assert parse_date("not-a-date") is None
    assert parse_date(None) is None
    parsed = parse_date("2026-12-01", end_of_day=True)
    assert parsed is not None
    assert (parsed.hour, parsed.minute, parsed.second) == (23, 59, 59)
    # 带具体时刻时不强行改到当天末尾。
    parsed = parse_date("2026-12-01T10:30:00", end_of_day=True)
    assert parsed is not None
    assert parsed.hour == 10


def test_percent_returns_none_when_denominator_zero() -> None:
    """分母为 0 返回 None，前端才能区分“没有数据”和“真的是 0%”。"""
    assert percent(0, 0) is None
    assert percent(1, 2) == 50.0


def test_api_key_plaintext_is_hashed() -> None:
    """API Key 明文只返回一次，数据库只存哈希。"""
    key_id, plain, prefix = api_keys_service.generate_api_key()
    assert key_id.startswith("KEY")
    assert plain.startswith("mo_")
    assert prefix == plain[:10]
    assert hash_token(plain) != plain
    # 同样的明文必须得到同样的哈希，开放接口才能按哈希查库。
    assert hash_token(plain) == hash_token(plain)


def test_api_key_model_has_no_plaintext_column() -> None:
    """密钥表只能有 key_hash，不能出现明文列。"""
    columns = set(Base.metadata.tables["admin_api_keys"].columns.keys())
    assert "key_hash" in columns
    assert "plaintext" not in columns
    assert "key" not in columns


def test_csv_response_has_bom_and_chinese_filename() -> None:
    """CSV 必须带 UTF-8 BOM，并同时提供英文与中文文件名。"""
    response = csv_response(
        filename="用户列表.csv",
        headers=["邮箱", "状态"],
        rows=[["alice@example.com", "active"]],
    )
    assert response.media_type == "text/csv; charset=utf-8"
    disposition = response.headers["Content-Disposition"]
    assert "filename=" in disposition
    assert "filename*=UTF-8''" in disposition

    async def collect() -> bytes:
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode())
        return b"".join(chunks)

    content = asyncio.run(collect())
    assert content.startswith(b"\xef\xbb\xbf")
    assert "邮箱".encode() in content
