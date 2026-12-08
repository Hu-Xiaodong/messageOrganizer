"""系统管理相关的请求结构。"""

from pydantic import BaseModel, EmailStr, Field


class FlagUpdateRequest(BaseModel):
    """修改功能开关。

    三个字段都可选：前端可以只改状态、只改灰度，或一起改。
    confirm 用于高风险开关的二次确认。
    """

    enabled: bool | None = None
    rollout_percent: int | None = Field(default=None, ge=0, le=100)
    confirm: bool = False


class ApiKeyCreateRequest(BaseModel):
    """创建后台接口密钥。"""

    name: str = Field(min_length=2, max_length=64)
    scopes: list[str] = Field(min_length=1)
    expires_days: int | None = Field(default=None, ge=1, le=365)
    ip_whitelist: list[str] = Field(default_factory=list, max_length=20)


class AdminCreateRequest(BaseModel):
    """创建后台账号。

    后台不开放自助注册，只能由管理员在这里创建。
    """

    email: EmailStr
    display_name: str | None = Field(default=None, max_length=64)
    role: str = Field(pattern=r"^(product|algorithm|support|data|admin)$")
    password: str = Field(min_length=12, max_length=128)


class AdminUpdateRequest(BaseModel):
    """修改后台账号资料、角色或状态。"""

    display_name: str | None = Field(default=None, max_length=64)
    role: str | None = Field(
        default=None, pattern=r"^(product|algorithm|support|data|admin)$"
    )
    status: str | None = Field(default=None, pattern=r"^(active|disabled)$")


class JobToggleRequest(BaseModel):
    """启用或暂停定时任务。"""

    enabled: bool


class FeedbackStatusRequest(BaseModel):
    """更新用户反馈处理状态。"""

    status: str = Field(pattern=r"^(processing|resolved)$")
