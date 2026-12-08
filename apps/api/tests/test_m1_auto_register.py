"""M1 账号服务里“首次登录自动注册”规则的单元测试。

这些测试不连数据库，只验证判断逻辑本身；
真正的“建号 + 发会话”流程由登录接口集成测试覆盖。
"""

import pytest

from app.modules.auth.service import build_new_user, is_reusable_account


def test_build_new_user_normalizes_email() -> None:
    """注册时邮箱统一去掉空格并转小写，避免同一邮箱存成两条记录。"""
    user = build_new_user("  Lin@Example.COM ")
    assert user.email == "lin@example.com"
    assert user.status == "active"
    assert user.login_count == 1
    assert user.last_login_at is not None


def test_new_user_is_reusable() -> None:
    """刚建好的账号可以直接用于登录。"""
    assert is_reusable_account(build_new_user("a@example.com")) is True


def test_missing_user_is_not_reusable() -> None:
    """查不到用户时不能被当成可登录账号。"""
    assert is_reusable_account(None) is False


@pytest.mark.parametrize("status", ["deleting", "deleted", "disabled"])
def test_inactive_user_is_not_reusable(status: str) -> None:
    """删除中/已删除/被停用的账号必须拒绝登录。

    关键点：这些情况不能被当成“新用户”重新注册，
    否则封禁就失去意义——换个验证码又能拿到全新账号。
    """
    user = build_new_user("b@example.com")
    user.status = status
    assert is_reusable_account(user) is False
