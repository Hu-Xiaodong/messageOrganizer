"""微信收件接口的请求/响应结构。

为什么单独定义响应模型：
1. FastAPI 会自动生成 OpenAPI 文档，前端照着文档写代码即可；
2. 响应字段经过白名单过滤，数据库里的内部字段（游标、锁、账号标识）不会泄露给客户端；
3. 字段类型固定，前端不需要猜 null 的可能性。
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# 移动端能看到的绑定状态。guest 是未登录时的展示态，由前端本地决定。
BindingStatus = Literal[
    "unbound",
    "qr_wait",
    "pin_wait",
    "qr_expired",
    "pending_verify",
    "active",
    "expired",
]


class BindingStatusResponse(BaseModel):
    """微信收件页需要的全部状态。

    页面按 status 切换展示分支；其余字段只在对应状态下有值：
    - qr_wait：qr_payload、qr_expires_at
    - pending_verify：test_message_text、verify_deadline
    - active：bound_at，若 rate_limited_until 有值则显示“收件暂停”
    """

    status: BindingStatus
    # 脱敏后的 bot 标识，只用于展示，不能用来调平台接口。
    bot_id: str | None = None
    qr_payload: str | None = None
    qr_expires_at: datetime | None = None
    test_message_text: str | None = None
    verify_deadline: datetime | None = None
    bound_at: datetime | None = None
    rate_limited_until: datetime | None = None
    # 测试消息等待上限，前端用它显示“还剩多少分钟”。
    verify_timeout_minutes: int
    # 是否显示开发调试入口（模拟微信确认、模拟收消息）。生产环境恒为 false。
    dev_tools_enabled: bool


class SimulateMessageAttachment(BaseModel):
    """调试接口里的附件。内容用 Base64 传输，避免 JSON 无法表达二进制。"""

    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=128)
    attachment_type: Literal["audio", "image", "video", "document", "other"] = "other"
    content_base64: str


class SimulateMessageRequest(BaseModel):
    """模拟一条从微信发来的消息。

    body 与 attachments 不能同时为空，否则这条消息没有任何内容。
    """

    body: str | None = Field(default=None, max_length=4000)
    msg_type: int = Field(default=1, ge=1, le=100)
    # 可选：复用同一个消息 ID 可以演示“重复投递只入库一条”。
    wechat_msg_id: str | None = Field(default=None, max_length=64)
    attachments: list[SimulateMessageAttachment] = Field(default_factory=list)


class SimulateMessageResponse(BaseModel):
    """模拟投递结果，返回消息 ID 方便核对。"""

    queued: bool
    wechat_msg_id: str


class SimulateEventResponse(BaseModel):
    """模拟事件（确认、授权失效、限流）的结果。"""

    accepted: bool
