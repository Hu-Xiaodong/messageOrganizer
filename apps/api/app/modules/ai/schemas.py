"""后台 AI 配置接口的请求模型。

响应统一用普通字典返回，由 FastAPI 自动序列化；
请求使用 Pydantic 模型，保证类型与范围在进入业务层前就被校验。
"""

from typing import Literal

from pydantic import BaseModel, Field


class ThresholdCreateRequest(BaseModel):
    """新建阈值版本。publish=true 时按 rollout_percent 发布为灰度或生产。"""

    auto_sort_threshold: float = Field(ge=0.50, le=0.95)
    auto_new_topic_threshold: float = Field(ge=0.60, le=0.99)
    max_suggestions: int = Field(default=1, ge=1, le=3)
    rollout_percent: int = Field(default=20, ge=0, le=100)
    publish: bool = True


class ThresholdPublishRequest(BaseModel):
    """把草稿发布为灰度或生产。"""

    rollout_percent: int = Field(ge=0, le=100)


class PromptCreateRequest(BaseModel):
    """新建 Prompt 草稿。变量与输出 Schema 可选，默认使用内置定义。"""

    body: str = Field(min_length=1, max_length=20000)
    commit_msg: str = Field(default="更新 Prompt", max_length=200)
    variables: list | None = None
    output_schema: dict | None = None


class PromptPublishRequest(BaseModel):
    """发布 Prompt。生产发布需要先有评测分数，或用理由走紧急出口。"""

    target_label: Literal["staging", "production"]
    force_reason: str | None = Field(default=None, max_length=200)


class PromptRenderRequest(BaseModel):
    """渲染 Prompt 预览。"""

    message_text: str = Field(default="明天十点开项目周会")


class ModelCreateRequest(BaseModel):
    """注册模型。"""

    display_name: str = Field(min_length=1, max_length=40)
    provider: str = Field(default="local", max_length=16)
    base_url: str = Field(default="local://rule-based", max_length=200)
    api_key: str = Field(default="", max_length=500)
    context_window: int = Field(default=8000, ge=1000, le=2_000_000)
    price_in: float = Field(default=0, ge=0)
    price_out: float = Field(default=0, ge=0)
    max_concurrency: int = Field(default=20, ge=1, le=1000)


class RoutingUpdateRequest(BaseModel):
    """修改能力路由。"""

    primary_model_id: str
    fallback_model_id: str | None = None
