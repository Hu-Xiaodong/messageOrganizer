"""敏感配置加密工具。

用途：模型注册表里的 API 密钥不能明文存数据库。
数据库泄露时，明文密钥可以直接被盗用；密文至少需要服务端的 pepper 才能解开。

选型：
- 使用 cryptography 库的 Fernet（AES-128-CBC + HMAC-SHA256 的组合封装）。
- 密钥不单独保存，而是从 SECURITY_PEPPER 派生：
  SHA-256(pepper) → Base64 → Fernet 密钥。
  这样部署时只需要管理一个环境变量，不需要再存一份加密密钥。

限制：
- 更换 pepper 会导致旧密文无法解密，必须同时轮换所有密钥；
- 解密只发生在服务端调用模型前，接口永远不返回明文。
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _fernet() -> Fernet:
    """由安全 pepper 派生出 Fernet 实例。

    Fernet 要求 32 字节的 url-safe Base64 密钥，
    SHA-256 刚好输出 32 字节，再 Base64 编码即可。
    """
    pepper = get_settings().security_pepper.encode("utf-8")
    key = base64.urlsafe_b64encode(hashlib.sha256(pepper).digest())
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    """把明文密钥加密成字符串，存入 api_key_cipher 字段。"""
    if not value:
        return ""
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(cipher: str) -> str:
    """解密 api_key_cipher。密钥被更换或密文损坏时返回空字符串并记录。"""
    if not cipher:
        return ""
    try:
        return _fernet().decrypt(cipher.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def mask_secret(value: str) -> str:
    """给页面展示的脱敏形式：只保留前 4 位和后 4 位。"""
    if not value:
        return "未配置"
    if len(value) <= 8:
        return "••••"
    return f"{value[:4]}••••{value[-4:]}"
