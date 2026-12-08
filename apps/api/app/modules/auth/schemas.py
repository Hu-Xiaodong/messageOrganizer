"""移动端账号相关接口的请求与响应结构。

为什么要单独定义这些类：
FastAPI 会根据它们自动校验请求参数、生成接口文档。
如果前端传错类型或缺少字段，框架会直接返回 422，业务代码不用自己判断。
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class CaptchaIssueRequest(BaseModel):
    """申请滑块验证码时可选的邮箱。

    绑定邮箱后，这个滑块凭证只能用于该邮箱发送验证码，防止跨邮箱复用。
    """

    email: EmailStr | None = None


class CaptchaIssueResponse(BaseModel):
    """滑块验证码的展示信息。

    token 用于后续校验；image 是 base64 图片，前端直接显示。
    piece_top 告诉前端拼图块的垂直位置，避免前后端写死同一个数字。
    """

    token: str
    image: str
    width: int
    height: int
    piece_size: int
    piece_top: int
    expires_in_seconds: int


class CaptchaVerifyRequest(BaseModel):
    """提交滑块位置。offset_x 是用户拖动后拼图块左侧的横坐标（像素）。"""

    token: str = Field(min_length=10, max_length=128)
    offset_x: int = Field(ge=0, le=1000)
    email: EmailStr | None = None


class CaptchaVerifyResponse(BaseModel):
    """滑块验证结果。通过后，同一个 token 可以作为发送验证码的凭证。"""

    verified: bool
    expires_in_seconds: int


class SendCodeRequest(BaseModel):
    """发送邮箱验证码的请求。"""

    email: EmailStr
    captcha_token: str = Field(min_length=10, max_length=128)
    # 幂等键：前端每次点击“获取验证码”生成一个，网络重试时服务端不会重复发邮件。
    request_id: str = Field(min_length=8, max_length=64)
    # 必须同意用户协议与隐私政策，否则不发验证码（PRD 2.12.3）。
    agreed_terms: bool


class SendCodeResponse(BaseModel):
    """发送成功后的冷却与有效期信息，前端用它启动倒计时。"""

    cooldown_seconds: int
    expires_in_seconds: int
    masked_email: str


class DeviceInfo(BaseModel):
    """登录时上报的设备信息。"""

    # 设备安装标识：App 首次启动生成，保存在本机，卸载重装会变化。
    anon_id: str = Field(min_length=8, max_length=32)
    platform: Literal["ios", "android"]
    app_version: str | None = Field(default=None, max_length=32)


class LoginRequest(BaseModel):
    """邮箱验证码登录请求。"""

    email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")
    device: DeviceInfo
    # 可选：客户端名称，写入会话记录，方便以后做“登录设备管理”。
    user_agent: str | None = Field(default=None, max_length=255)


class UserOut(BaseModel):
    """返回给客户端的用户信息，不包含任何敏感字段。"""

    user_id: UUID
    email: str | None
    display_name: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class LoginResponse(BaseModel):
    """登录成功后的响应。token 是明文令牌，只在这一次返回，服务端只存哈希。"""

    token: str
    expires_at: datetime
    user: UserOut
    is_new_user: bool


class SessionInfo(BaseModel):
    """当前会话的基本信息。"""

    session_id: UUID
    expires_at: datetime
    created_at: datetime
    device_id: UUID | None


class SessionVerifyResponse(BaseModel):
    """校验会话的响应：前端启动时调用，用来判断是否还处于登录态。"""

    user: UserOut
    session: SessionInfo


class LogoutResponse(BaseModel):
    """退出登录结果。"""

    revoked: bool


class DeviceOut(BaseModel):
    """设备列表的一行。"""

    device_id: UUID
    platform: str
    app_version: str | None
    first_seen_at: datetime
    last_seen_at: datetime
    is_current: bool


class DeviceListResponse(BaseModel):
    """当前用户的所有设备。"""

    items: list[DeviceOut]
