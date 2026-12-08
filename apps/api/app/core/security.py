"""安全基础工具：密码哈希、令牌、验证码、TOTP。

这个文件不接触数据库，只做“算一算”的纯函数，方便单元测试。
所有函数都尽量短小、单一职责，出现安全问题时只需要看这一个文件。

几个关键名词：
- 哈希（Hash）：把任意长度内容变成固定长度字符串的算法。它是单向的，
  不能从结果反推原文。数据库只存哈希，不存密码/令牌原文。
- 加盐（Salt）：哈希前混入一段随机值，让相同密码得到不同哈希，
  防止攻击者用“彩虹表”（预先算好的常见密码哈希表）批量破解。
- HMAC：带密钥的哈希。这里用服务器密钥（pepper）做 HMAC，
  数据库泄露但没有服务器密钥时，攻击者无法离线穷举验证码或令牌。
- TOTP（Time-based One-Time Password，基于时间的一次性密码）：
  验证器 App 和服务器用同一个密钥与当前时间算出 6 位数字，30 秒变化一次。
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings

settings = get_settings()

# Argon2id 是密码哈希算法竞赛的获胜方案，也是 OWASP（开放 Web 应用安全项目）推荐的首选。
# 它的特点：故意消耗 CPU 和内存，让“批量猜测密码”变得非常昂贵。
# 为什么不用 MD5 / SHA-256：它们太快，现代显卡每秒能算几十亿次，密码很容易被穷举。
# 为什么不用 bcrypt：bcrypt 有 72 字节长度限制，且内存消耗固定；Argon2id 更现代。
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """把明文密码变成可安全入库的哈希字符串。

    返回的字符串里已经包含算法参数和随机盐，所以不需要额外存盐。
    同一密码每次调用结果都不同，这是正常的。
    """
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """校验密码是否与哈希匹配。

    argon2 库会在哈希格式损坏时抛 InvalidHashError，
    这里统一返回 False，调用方不需要关心底层异常类型。
    """
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """判断旧哈希是否需要按新参数重新计算。

    以后调高 Argon2 的内存或时间成本时，用户下次登录成功可以顺手升级哈希，
    不需要强制所有人改密码。M1 暂未使用，先保留这个能力。
    """
    return _hasher.check_needs_rehash(password_hash)


def generate_token(nbytes: int = 32) -> str:
    """生成随机的不透明令牌（opaque token）。

    secrets 是 Python 专门用于安全随机数的模块，不能用 random 模块代替：
    random 是可预测的伪随机，攻击者能推算出下一个令牌。
    32 字节随机数转成 URL 安全字符串后约 43 个字符，足够抵抗暴力猜测。
    """
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """计算令牌的哈希，数据库只存这个值。

    使用 HMAC-SHA256 并混入服务器密钥：
    - 普通 SHA-256 的问题是，令牌本身随机性很高，但一旦数据库泄露，
      攻击者可以直接对比哈希来确认某个令牌是否正确。
    - 混入只有服务器知道的 pepper 后，没有密钥就无法离线计算哈希。
    """
    return hmac.new(
        settings.security_pepper.encode("utf-8"),
        token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def hash_ip(ip: str) -> str:
    """把 IP 地址变成哈希后再入库，降低隐私风险。

    审计与限流仍然能按 IP 分组统计，但数据库里看不到具体地址。
    """
    return hash_token(f"ip:{ip}")


def generate_numeric_code(length: int = 6) -> str:
    """生成指定长度的纯数字验证码。

    secrets.randbelow 保证每一位均匀分布；
    不用 random.randint，因为它可被预测。
    """
    return "".join(str(secrets.randbelow(10)) for _ in range(length))


def hash_login_code(code: str, email: str) -> str:
    """计算邮箱验证码的哈希。

    把邮箱一起混进去：同一个验证码发给不同邮箱，哈希也不同，
    攻击者不能拿 A 邮箱的哈希去试 B 邮箱。
    邮箱统一转小写，因为数据库里的 CITEXT 类型本身大小写不敏感。
    """
    return hash_token(f"login-code:{email.strip().lower()}:{code}")


def codes_equal(left: str, right: str) -> bool:
    """以恒定时间比较两个字符串。

    Python 的 == 会在发现第一个不同字符时立刻返回，
    攻击者可以通过响应时间差逐位猜出正确值（时序攻击）。
    compare_digest 无论内容如何都比较同样长的时间。
    """
    return hmac.compare_digest(left, right)


def generate_totp_secret() -> str:
    """生成 TOTP 密钥（Base32 编码字符串）。

    这个密钥要用户手动输入验证器 App，或者通过二维码导入。
    它等价于“第二把钥匙”，必须只展示一次并妥善保存。
    """
    return pyotp.random_base32()


def totp_provisioning_uri(secret: str, email: str) -> str:
    """生成 otpauth:// 链接，前端可以把它画成二维码。

    验证器 App 扫码后就能开始生成 6 位动态码。
    """
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=settings.totp_issuer)


def verify_totp(secret: str, code: str) -> bool:
    """校验 TOTP 动态码。

    valid_window=1 表示同时接受“上一个 30 秒”和“下一个 30 秒”的码，
    容忍手机与服务器之间的轻微时间误差。窗口不能太大，否则等于削弱安全性。
    """
    if not secret or not code:
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def generate_recovery_code() -> str:
    """生成一个后台恢复码，格式类似 XXXX-XXXX-XXXX。"""
    raw = secrets.token_hex(6).upper()
    return f"{raw[0:4]}-{raw[4:8]}-{raw[8:12]}"


def utc_now() -> datetime:
    """返回带时区的当前时间。

    数据库字段都是“带时区的时间”（TIMESTAMPTZ）；
    如果代码里用不带时区的 datetime.utcnow()，比较时容易出错。
    """
    return datetime.now(UTC)
