"""M1 安全工具的单元测试。

这些测试不连接数据库，也不需要启动服务，直接验证“算得对不对”：
- 密码哈希后可以校验，错误密码校验失败。
- 会话令牌随机、哈希固定长度、不同令牌哈希不同。
- 验证码哈希与邮箱绑定。
- TOTP 能识别当前动态码。
- 滑块图片能生成，答案在合法范围内，误差判断正确。
"""

import pyotp

from app.core.security import (
    codes_equal,
    generate_numeric_code,
    generate_recovery_code,
    generate_token,
    generate_totp_secret,
    hash_ip,
    hash_login_code,
    hash_password,
    hash_token,
    totp_provisioning_uri,
    verify_password,
    verify_totp,
)
from app.modules.auth.captcha import (
    CAPTCHA_HEIGHT,
    CAPTCHA_PIECE_SIZE,
    CAPTCHA_WIDTH,
    is_offset_within_tolerance,
    render_captcha_data_url,
    render_captcha_image,
)


def test_password_hash_and_verify() -> None:
    """正确密码通过，错误密码不通过，同一密码两次哈希不同。"""
    password = "S3cure-Password!"
    first = hash_password(password)
    second = hash_password(password)

    assert first != second  # 随机盐保证结果不同
    assert verify_password(first, password) is True
    assert verify_password(first, "wrong-password") is False
    assert verify_password("not-a-valid-hash", password) is False


def test_token_generation_and_hash() -> None:
    """令牌应互不相同，哈希固定 64 位十六进制。"""
    token1 = generate_token()
    token2 = generate_token()

    assert token1 != token2
    assert len(hash_token(token1)) == 64
    assert hash_token(token1) == hash_token(token1)
    assert hash_token(token1) != hash_token(token2)


def test_ip_hash_does_not_contain_plain_ip() -> None:
    """IP 哈希不能包含明文 IP，且同样输入结果稳定。"""
    ip_hash = hash_ip("192.168.1.10")
    assert len(ip_hash) == 64
    assert "192.168" not in ip_hash
    assert ip_hash == hash_ip("192.168.1.10")


def test_login_code_hash_binds_email() -> None:
    """同一个验证码，不同邮箱的哈希必须不同。"""
    code = "123456"
    assert hash_login_code(code, "a@example.com") != hash_login_code(code, "b@example.com")
    # 邮箱大小写不影响结果，与数据库 CITEXT 的行为一致。
    assert hash_login_code(code, "A@Example.com") == hash_login_code(code, "a@example.com")


def test_numeric_code_format() -> None:
    """验证码必须是 6 位纯数字。"""
    code = generate_numeric_code(6)
    assert len(code) == 6
    assert code.isdigit()


def test_codes_equal() -> None:
    """恒定时间比较函数行为与普通比较一致。"""
    assert codes_equal("abc", "abc") is True
    assert codes_equal("abc", "abd") is False


def test_totp_generate_and_verify() -> None:
    """用密钥生成当前动态码，应能通过校验。"""
    secret = generate_totp_secret()
    code = pyotp.TOTP(secret).now()

    assert verify_totp(secret, code) is True
    assert verify_totp(secret, "") is False
    assert verify_totp("", code) is False


def test_totp_provisioning_uri() -> None:
    """otpauth 链接需要包含密钥与发行方名称。"""
    secret = generate_totp_secret()
    uri = totp_provisioning_uri(secret, "admin@example.com")
    assert uri.startswith("otpauth://totp/")
    assert secret in uri


def test_recovery_code_format() -> None:
    """恢复码格式为 XXXX-XXXX-XXXX。"""
    code = generate_recovery_code()
    parts = code.split("-")
    assert len(parts) == 3
    assert all(len(part) == 4 for part in parts)


def test_captcha_image_and_answer_range() -> None:
    """生成的图片是 PNG，答案横坐标在合理范围内。"""
    png_bytes, answer_x = render_captcha_image()

    assert png_bytes.startswith(b"\x89PNG")
    assert 80 <= answer_x <= CAPTCHA_WIDTH - CAPTCHA_PIECE_SIZE - 30
    assert CAPTCHA_HEIGHT == 160


def test_captcha_data_url() -> None:
    """data URL 前缀必须正确，前端才能直接显示。"""
    data_url, _ = render_captcha_data_url()
    assert data_url.startswith("data:image/png;base64,")
    assert len(data_url) > 1000


def test_captcha_offset_tolerance() -> None:
    """误差 ≤ 5 像素通过，超过 5 像素不通过（PRD 2.12.4）。"""
    assert is_offset_within_tolerance(100, 100) is True
    assert is_offset_within_tolerance(95, 100) is True
    assert is_offset_within_tolerance(105, 100) is True
    assert is_offset_within_tolerance(94, 100) is False
    assert is_offset_within_tolerance(106, 100) is False
