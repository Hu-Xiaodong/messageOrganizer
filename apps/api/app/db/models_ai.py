"""M3 AI 归类相关的数据库模型。

七张表的职责：

1. config_threshold：阈值配置。每次修改新增一行，靠 label 表达“草稿/灰度/生产/归档”。
2. config_prompt：Prompt 版本。只增不改，回滚 = 把 production 标签挪回旧行。
3. model_registry：模型注册表。API 密钥只存密文，页面永不回显。
4. model_routing：能力到模型的映射，例如“归类”用哪个主模型、哪个备用模型。
5. ai_runs：每次推理的运行记录。版本三元组（模型 + Prompt + 阈值）是复盘依据。
6. prompt_samples：评测样本。expect_is_set 区分“未填答案”和“答案是不归类”。
7. eval_runs：一次批量评测的结果，保存指标与明细。

设计原则与《数据库设计》一致：
- 配置只增不改；
- 一个配置类型同时只能有一个 production、一个 canary（部分唯一索引保证）；
- 运行记录只追加，不修改历史；
- 人工决定优先于 AI，判断由 wechat_messages.decision 是否为空决定。
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# 配置标签。draft=草稿，canary=灰度，production=生产，archived=归档。
CONFIG_LABELS = ("draft", "canary", "production", "archived")

# 模型状态。circuit_open 表示熔断中，暂时不路由到它。
MODEL_STATUSES = ("disabled", "enabled", "schema_failed", "circuit_open")


class ConfigThreshold(Base):
    """阈值配置版本。"""

    __tablename__ = "config_threshold"
    __table_args__ = (
        CheckConstraint(
            "auto_sort_threshold BETWEEN 0.50 AND 0.95", name="auto_sort_threshold"
        ),
        CheckConstraint(
            "auto_new_topic_threshold BETWEEN 0.60 AND 0.99",
            name="auto_new_topic_threshold",
        ),
        CheckConstraint("max_suggestions BETWEEN 1 AND 3", name="max_suggestions"),
        CheckConstraint(
            "label IN ('draft','canary','production','archived')", name="label"
        ),
        CheckConstraint("rollout_percent BETWEEN 0 AND 100", name="rollout_percent"),
        # 同时只能有一个生产版本、一个灰度版本。
        Index(
            "uq_threshold_prod",
            "label",
            unique=True,
            postgresql_where=text("label = 'production'"),
        ),
        Index(
            "uq_threshold_canary",
            "label",
            unique=True,
            postgresql_where=text("label = 'canary'"),
        ),
    )

    config_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    auto_sort_threshold: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False)
    auto_new_topic_threshold: Mapped[float] = mapped_column(
        Numeric(4, 2), nullable=False
    )
    max_suggestions: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("1")
    )
    label: Mapped[str] = mapped_column(String(12), nullable=False)
    rollout_percent: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("0")
    )
    stop_rule: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'none'")
    )
    operator: Mapped[str] = mapped_column(String(64), nullable=False)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class ConfigPrompt(Base):
    """Prompt 版本。body 是模板，variables 描述变量，output_schema 约束输出。"""

    __tablename__ = "config_prompt"
    __table_args__ = (
        CheckConstraint(
            "label IN ('draft','staging','production','archived')", name="label"
        ),
        Index(
            "uq_prompt_prod",
            "prompt_key",
            "label",
            unique=True,
            postgresql_where=text("label = 'production'"),
        ),
    )

    prompt_version: Mapped[str] = mapped_column(String(16), primary_key=True)
    prompt_key: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default=text("'sort.classify'")
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # 变量定义：[{name,type,required,mode,defaultValue}]
    variables: Mapped[list] = mapped_column(JSONB, nullable=False)
    # 输出结构：要求模型返回 topic_id、topic_name、confidence、reason。
    output_schema: Mapped[dict] = mapped_column(JSONB, nullable=False)
    label: Mapped[str] = mapped_column(String(12), nullable=False)
    commit_msg: Mapped[str] = mapped_column(String(200), nullable=False)
    author: Mapped[str] = mapped_column(String(64), nullable=False)
    eval_score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    parent_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class ModelRegistry(Base):
    """模型注册表。api_key_cipher 存 Fernet 密文。"""

    __tablename__ = "model_registry"
    __table_args__ = (
        CheckConstraint(
            "context_window BETWEEN 1000 AND 2000000", name="context_window"
        ),
        CheckConstraint(
            "status IN ('disabled','enabled','schema_failed','circuit_open')",
            name="status",
        ),
    )

    model_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    # provider 是供应商标识，例如 local、openai、deepseek。
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    base_url: Mapped[str] = mapped_column(String(200), nullable=False)
    api_key_cipher: Mapped[str] = mapped_column(Text, nullable=False)
    context_window: Mapped[int] = mapped_column(Integer, nullable=False)
    price_in: Mapped[float] = mapped_column(
        Numeric(10, 4), nullable=False, server_default=text("0")
    )
    price_out: Mapped[float] = mapped_column(
        Numeric(10, 4), nullable=False, server_default=text("0")
    )
    max_concurrency: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("20")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'disabled'")
    )
    schema_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class ModelRouting(Base):
    """能力路由：一个能力对应主模型与备用模型。"""

    __tablename__ = "model_routing"

    ability: Mapped[str] = mapped_column(String(32), primary_key=True)
    primary_model_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("model_registry.model_id"), nullable=False
    )
    fallback_model_id: Mapped[str | None] = mapped_column(
        String(16), ForeignKey("model_registry.model_id"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )


class AiRun(Base):
    """一次推理的运行记录。只追加，不更新。"""

    __tablename__ = "ai_runs"
    __table_args__ = (
        Index("idx_run_target", "target_type", "target_id"),
        Index("idx_run_time", "created_at"),
        Index(
            "idx_run_fail",
            "status",
            "created_at",
            postgresql_where=text("status <> 'success'"),
        ),
        CheckConstraint("status IN ('success','failed','timeout')", name="status"),
    )

    run_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), nullable=True
    )

    # 版本三元组：复现一次判断必须同时知道这三个版本。
    model_id: Mapped[str] = mapped_column(String(16), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(16), nullable=False)
    threshold_version: Mapped[str] = mapped_column(String(32), nullable=False)

    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_yuan: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)

    result_topic_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("topics.topic_id", ondelete="SET NULL"),
        nullable=True,
    )
    confidence: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    schema_ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    degraded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    fail_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class PromptSample(Base):
    """评测样本。values 里放 message_text 等变量。"""

    __tablename__ = "prompt_samples"
    __table_args__ = (
        Index("uq_sample_name", "prompt_key", "name", unique=True),
    )

    sample_id: Mapped[str] = mapped_column(String(12), primary_key=True)
    prompt_key: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default=text("'sort.classify'")
    )
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    values: Mapped[dict] = mapped_column(JSONB, nullable=False)
    expect_topic_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), nullable=True
    )
    expect_topic_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 区分“答案是不归类”（true，且 expect_topic 为空）与“未填答案”（false）。
    expect_is_set: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'manual'")
    )
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class EvalRun(Base):
    """一次批量评测的结果。"""

    __tablename__ = "eval_runs"

    eval_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    target_a: Mapped[str] = mapped_column(String(32), nullable=False)
    target_b: Mapped[str] = mapped_column(String(32), nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    answered_count: Mapped[int] = mapped_column(Integer, nullable=False)
    acc_a: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    acc_b: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    schema_rate_a: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    schema_rate_b: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    fixed_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    broke_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    result_detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    operator: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
