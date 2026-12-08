"""已删除账号的重新注册冷静期测试。

产品规则：
- 管理员删除账号 → 云端数据物理清除（status=deleted，deleted_at 记下时间）；
- 从清除完成起满 7 天，同一邮箱可以重新注册；
- 重新注册得到的是一个全新的空账号（新 user_id、登录次数从 1 开始）；
- 未满 7 天时拒绝，并告诉用户还要等多久。

这些测试不连数据库：冷静期判断是纯函数，构造 User 对象即可验证。
真正“释放邮箱 + 建新账号”的数据库行为由接口集成测试覆盖。
"""

from datetime import timedelta

import pytest

from app.core.security import utc_now
from app.db.models import User
from app.modules.auth.service import (
    build_new_user,
    delete_cooldown_remaining,
    format_remaining,
)

COOLDOWN_DAYS = 7


def deleted_user(deleted_days_ago: float | None) -> User:
    """构造一个已删除用户。

    deleted_days_ago 为 None 表示 deleted_at 缺失（历史数据/清理未完成）。
    """
    user = build_new_user("gone@example.com")
    user.status = "deleted"
    user.email = None
    user.deleted_at = (
        None if deleted_days_ago is None else utc_now() - timedelta(days=deleted_days_ago)
    )
    return user


def test_deleted_one_day_ago_is_blocked() -> None:
    """删除 1 天后仍在冷静期。"""
    remaining = delete_cooldown_remaining(deleted_user(1))
    assert remaining is not None
    # 还剩 6 天，向上取整后仍应是 6 天。
    assert remaining <= timedelta(days=6)
    assert remaining > timedelta(days=5)


def test_deleted_exactly_seven_days_ago_is_allowed() -> None:
    """满 7 天整应当放行。"""
    assert delete_cooldown_remaining(deleted_user(COOLDOWN_DAYS)) is None


def test_deleted_long_ago_is_allowed() -> None:
    """删除很久的账号当然可以重新注册。"""
    assert delete_cooldown_remaining(deleted_user(30)) is None


def test_deleted_without_timestamp_is_blocked() -> None:
    """deleted_at 缺失时保守拒绝，避免新账号和未清理的旧数据混在一起。"""
    assert delete_cooldown_remaining(deleted_user(None)) is not None


def test_deleting_status_is_blocked() -> None:
    """还在删除队列里（deleting）同样不能注册。"""
    user = build_new_user("pending@example.com")
    user.status = "deleting"
    assert delete_cooldown_remaining(user) is not None


def test_active_user_has_no_cooldown() -> None:
    """正常账号不涉及冷静期，返回 None。"""
    assert delete_cooldown_remaining(build_new_user("ok@example.com")) is None


def test_custom_cooldown_uses_configured_days() -> None:
    """冷静期天数来自配置，改配置后判断跟着变。"""
    from app.modules.auth import service

    original = service._COOLDOWN
    try:
        service._COOLDOWN = timedelta(days=0)
        service.settings.re_register_cooldown_days = 0
        # 刚删除（0 秒前）也应当立刻允许。
        assert service.delete_cooldown_remaining(deleted_user(0)) is None
    finally:
        service._COOLDOWN = original
        service.settings.re_register_cooldown_days = COOLDOWN_DAYS


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0 小时"),
        (3600, "1 小时"),
        (86400, "1 天"),
        (86400 + 60, "2 天"),  # 有零头要向上取整，避免提示“0 天后可注册”
        (6 * 86400 + 43200, "7 天"),
    ],
)
def test_format_remaining(seconds: int, expected: str) -> None:
    """剩余时长文案必须向上取整，不能让用户以为今天就能注册。"""
    assert format_remaining(timedelta(seconds=seconds)) == expected


def test_new_user_after_cooldown_starts_empty() -> None:
    """冷静期后重新注册得到的应是全新账号。"""
    fresh = build_new_user("Gone@Example.com")
    assert fresh.email == "gone@example.com"
    assert fresh.status == "active"
    assert fresh.login_count == 1
    # 新对象还没有 user_id（由数据库生成），说明与旧账号不是同一行。
    assert fresh.user_id is None
