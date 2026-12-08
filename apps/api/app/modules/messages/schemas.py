"""移动端消息同步与人工决定的请求/响应结构。

为什么要单独定义响应模型：
1. 移动端只应该看到“自己需要的数据”。云端表里的 dedupe_key、binding_id、
   storage_key 等内部字段一律不返回。
2. FastAPI 会根据这些类生成 OpenAPI 文档，移动端照着字段写解析代码。
3. Pydantic 会做类型校验，前端拿到的时间、UUID 格式稳定。

字段命名使用下划线，和项目其他接口保持一致；移动端在 fromJson 中转换。
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

# 与数据库 CHECK 约束、AI Worker、后台展示共用同一套状态值。
SortState = Literal["pending_ai", "auto_sorted", "manual_sorted", "review", "ignored"]
Decision = Literal["accept", "reselect", "new_topic", "ignore"]


class TopicOut(BaseModel):
    """分类的公开信息。origin 用来区分 AI 自动创建还是用户手动创建。"""

    topic_id: UUID
    name: str
    origin: Literal["ai", "manual"]
    created_at: datetime


class AttachmentOut(BaseModel):
    """微信附件的元数据。

    这里只返回文件名、大小、类型、过期时间与校验值，不返回存储路径：
    - 存储路径属于服务端内部实现，泄露后可能被用来猜测其他文件；
    - checksum（SHA-256）必须返回给手机：下载完成后重新计算并比对，
      才能确认文件没有被截断或篡改。
    """

    attachment_id: UUID
    file_name: str
    mime_type: str
    file_size: int
    checksum: str
    attachment_type: Literal["audio", "image", "video", "document", "other"]
    expires_at: datetime
    purge_state: Literal["active", "soft_deleted", "purged"]


class MessageSyncItem(BaseModel):
    """同步返回的一条微信消息。

    除了消息本身，还带上了“AI 建议”和“分类名称”。
    为什么不在客户端拿 topic_id 再查一次分类：
    移动端可能同时拉多页，多次查分类既慢又容易在分页之间出现空档；
    服务端一次把名称带回来，移动端直接落库展示。
    """

    message_id: UUID
    wechat_msg_id: str
    msg_type: int
    body: str | None
    voice_transcript: str | None
    occurred_at: datetime
    created_at: datetime
    updated_at: datetime

    sort_state: SortState
    decision: Decision | None
    topic_id: UUID | None
    topic_name: str | None
    ai_confidence: float | None
    suggested_topic_id: UUID | None
    suggested_topic_name: str | None
    suggestion_reason: str | None
    review_entered_at: datetime | None
    review_resolved_at: datetime | None

    attachments: list[AttachmentOut] = Field(default_factory=list)


class MessageSyncResponse(BaseModel):
    """一页增量消息。

    next_since + next_after_id 是下一页（也是下次同步）的游标。
    客户端必须原样保存，不要自己计算。
    has_more 为 true 时应继续请求，直到 false，避免只同步到一半。
    """

    messages: list[MessageSyncItem]
    topics: list[TopicOut]
    next_since: datetime | None
    next_after_id: UUID | None
    has_more: bool
    server_time: datetime


class DecisionRequest(BaseModel):
    """未归类消息的人工决定。

    四种动作对应数据库 decision 字段：
    - accept：确认 AI 建议的分类；
    - reselect：改选一个已有分类；
    - new_topic：新建一个分类并归入；
    - ignore：不归类。

    校验放在模型层，非法组合在进入业务代码前就返回 422，
    避免每个分支都重复判断“这个动作到底要不要 topic_id”。
    """

    action: Literal["accept", "reselect", "new_topic", "ignore"]
    topic_id: UUID | None = None
    topic_name: str | None = Field(default=None, max_length=28)
    # 客户端生成的新分类 ID。允许客户端指定是为了支持离线操作：
    # 设备先本地建类，联网后用同一个 ID 上报，不会产生两个同名分类。
    client_topic_id: UUID | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "DecisionRequest":
        """按动作检查必填字段。"""
        if self.action == "reselect" and self.topic_id is None:
            raise ValueError("改选分类时必须提供 topic_id")
        if self.action == "new_topic":
            name = (self.topic_name or "").strip()
            if not name:
                raise ValueError("新建分类时必须提供分类名称")
            # 把清理后的名称写回，业务层不用再处理首尾空格。
            self.topic_name = name
        return self


class DecisionResponse(BaseModel):
    """人工决定后的权威结果。

    服务端返回最新消息行与新分类（如果本次新建了分类）。
    移动端以这个结果覆盖本地临时状态，避免“本地显示已归类、服务端其实失败”。
    """

    message: MessageSyncItem
    topic: TopicOut | None = None
