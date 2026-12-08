"""后台账号接口的请求与响应结构。"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class AdminLoginRequest(BaseModel):
    """后台登录：邮箱 + 密码 + 验证器动态码。"""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    # 6 位数字动态码，由验证器 App 每 30 秒生成一次。
    totp_code: str = Field(pattern=r"^\d{6}$")


class AdminOut(BaseModel):
    """返回给后台前端的账号信息，不包含密码哈希与 TOTP 密钥。"""

    admin_id: UUID
    email: str
    display_name: str | None
    role: str
    totp_bound: bool
    last_login_at: datetime | None

    model_config = {"from_attributes": True}


class AdminLoginResponse(BaseModel):
    """登录成功：返回会话令牌与账号信息。"""

    token: str
    expires_at: datetime
    admin: AdminOut


class AdminLogoutResponse(BaseModel):
    """退出登录结果。"""

    revoked: bool


class TotpSetupRequest(BaseModel):
    """首次绑定验证器：需要邮箱与密码确认身份。"""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TotpSetupResponse(BaseModel):
    """返回 TOTP 密钥与 otpauth 链接。

    secret 只展示一次；otpauth_uri 可以画成二维码给验证器 App 扫。
    """

    secret: str
    otpauth_uri: str


class TotpBindRequest(BaseModel):
    """绑定确认：提交验证器当前显示的 6 位码。"""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    code: str = Field(pattern=r"^\d{6}$")


class TotpBindResponse(BaseModel):
    """绑定成功：返回 10 个一次性恢复码，只展示这一次。"""

    recovery_codes: list[str]


class AuditLogOut(BaseModel):
    """一条审计日志。"""

    audit_id: int
    admin_id: UUID | None
    admin_email: str | None = None
    action: str
    target_type: str | None
    target_id: str | None
    before_value: dict | None = None
    after_value: dict | None = None
    ip_hash: str | None = None
    result: str
    request_id: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditLogListResponse(BaseModel):
    """审计日志分页结果。"""

    items: list[AuditLogOut]
    total: int
