"""分类治理与用户管理的请求结构。"""

from uuid import UUID

from pydantic import BaseModel, Field


class TopicMergeRequest(BaseModel):
    """合并分类：把源分类并入目标分类。"""

    source_topic_id: UUID
    target_topic_id: UUID


class UserStatusRequest(BaseModel):
    """启用或禁用用户。"""

    action: str = Field(pattern=r"^(disable|enable)$")


class UserDeleteRequest(BaseModel):
    """删除用户：必须输入完整邮箱确认。"""

    confirm_email: str = Field(min_length=3, max_length=254)


class FeedbackStatusRequest(BaseModel):
    """更新反馈处理状态。"""

    status: str = Field(pattern=r"^(processing|resolved)$")
