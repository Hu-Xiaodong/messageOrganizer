"""M3 AI 归类配置、运行记录与评测表

Revision ID: 0004_ai
Revises: 0003_wechat
Create Date: 2026-12-03

新增：
- config_threshold / config_prompt：配置只增不改，靠 label 表达草稿/灰度/生产/归档。
- model_registry / model_routing：模型注册与能力路由；API 密钥只存密文。
- ai_runs：每次推理的版本三元组与结果。
- prompt_samples / eval_runs：评测样本与批量评测结果。

同时写入种子数据：
- 生产阈值 v0：自动归类 0.78，自动建类 0.85；
- 生产 Prompt v1；
- 本地规则模型（provider=local），不需要任何外部密钥，保证项目开箱可用；
- 归类能力路由到该模型。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_ai"
down_revision: str | None = "0003_wechat"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 初始 Prompt。故意写得像真实 Prompt：说明角色、候选分类、输出格式与限制。
INITIAL_PROMPT = """你是消息归类助手。请把用户的一条消息归入最合适的分类。

消息内容：
{{message_text}}

候选分类（JSON 数组，元素包含 topic_id 与 name）：
{{topic_list}}

要求：
1. 只能从候选分类中选择；如果都不合适，可以建议一个新分类名；
2. confidence 是 0 到 1 的小数，表示你有多确定；
3. reason 用一句中文说明理由，不超过 60 字；
4. 只输出 JSON：{"topic_id": "...", "topic_name": "...", "confidence": 0.0, "reason": "..."}。
"""

INITIAL_VARIABLES = [
    {"name": "message_text", "type": "string", "required": True, "mode": "runtime"},
    {"name": "topic_list", "type": "json", "required": True, "mode": "runtime"},
    {"name": "threshold", "type": "number", "required": True, "mode": "inline"},
    {"name": "max_suggestions", "type": "number", "required": True, "mode": "inline"},
]

INITIAL_SCHEMA = {
    "type": "object",
    "required": ["topic_name", "confidence", "reason"],
    "properties": {
        "topic_id": {"type": ["string", "null"]},
        "topic_name": {"type": "string"},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": {"type": "string", "maxLength": 200},
    },
}


def upgrade() -> None:
    # ===== 1. 阈值配置 =====
    op.create_table(
        "config_threshold",
        sa.Column("config_version", sa.String(length=32), nullable=False),
        sa.Column("auto_sort_threshold", sa.Numeric(precision=4, scale=2), nullable=False),
        sa.Column(
            "auto_new_topic_threshold",
            sa.Numeric(precision=4, scale=2),
            nullable=False,
        ),
        sa.Column(
            "max_suggestions", sa.SmallInteger(), server_default=sa.text("1"), nullable=False
        ),
        sa.Column("label", sa.String(length=12), nullable=False),
        sa.Column(
            "rollout_percent",
            sa.SmallInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "stop_rule",
            sa.String(length=20),
            server_default=sa.text("'none'"),
            nullable=False,
        ),
        sa.Column("operator", sa.String(length=64), nullable=False),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "auto_sort_threshold BETWEEN 0.50 AND 0.95", name="auto_sort_threshold"
        ),
        sa.CheckConstraint(
            "auto_new_topic_threshold BETWEEN 0.60 AND 0.99",
            name="auto_new_topic_threshold",
        ),
        sa.CheckConstraint("max_suggestions BETWEEN 1 AND 3", name="max_suggestions"),
        sa.CheckConstraint(
            "label IN ('draft','canary','production','archived')", name="label"
        ),
        sa.CheckConstraint("rollout_percent BETWEEN 0 AND 100", name="rollout_percent"),
        sa.PrimaryKeyConstraint("config_version"),
    )
    op.create_index(
        "uq_threshold_prod",
        "config_threshold",
        ["label"],
        unique=True,
        postgresql_where=sa.text("label = 'production'"),
    )
    op.create_index(
        "uq_threshold_canary",
        "config_threshold",
        ["label"],
        unique=True,
        postgresql_where=sa.text("label = 'canary'"),
    )

    # ===== 2. Prompt 版本 =====
    op.create_table(
        "config_prompt",
        sa.Column("prompt_version", sa.String(length=16), nullable=False),
        sa.Column(
            "prompt_key",
            sa.String(length=64),
            server_default=sa.text("'sort.classify'"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("variables", postgresql.JSONB(), nullable=False),
        sa.Column("output_schema", postgresql.JSONB(), nullable=False),
        sa.Column("label", sa.String(length=12), nullable=False),
        sa.Column("commit_msg", sa.String(length=200), nullable=False),
        sa.Column("author", sa.String(length=64), nullable=False),
        sa.Column("eval_score", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("parent_version", sa.String(length=16), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "label IN ('draft','staging','production','archived')", name="label"
        ),
        sa.PrimaryKeyConstraint("prompt_version"),
    )
    op.create_index(
        "uq_prompt_prod",
        "config_prompt",
        ["prompt_key", "label"],
        unique=True,
        postgresql_where=sa.text("label = 'production'"),
    )

    # ===== 3. 模型注册与路由 =====
    op.create_table(
        "model_registry",
        sa.Column("model_id", sa.String(length=16), nullable=False),
        sa.Column("display_name", sa.String(length=40), nullable=False),
        sa.Column("provider", sa.String(length=16), nullable=False),
        sa.Column("base_url", sa.String(length=200), nullable=False),
        sa.Column("api_key_cipher", sa.Text(), nullable=False),
        sa.Column("context_window", sa.Integer(), nullable=False),
        sa.Column(
            "price_in",
            sa.Numeric(precision=10, scale=4),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "price_out",
            sa.Numeric(precision=10, scale=4),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "max_concurrency",
            sa.SmallInteger(),
            server_default=sa.text("20"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'disabled'"),
            nullable=False,
        ),
        sa.Column(
            "schema_verified",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "context_window BETWEEN 1000 AND 2000000", name="context_window"
        ),
        sa.CheckConstraint(
            "status IN ('disabled','enabled','schema_failed','circuit_open')",
            name="status",
        ),
        sa.PrimaryKeyConstraint("model_id"),
        sa.UniqueConstraint("display_name"),
    )

    op.create_table(
        "model_routing",
        sa.Column("ability", sa.String(length=32), nullable=False),
        sa.Column("primary_model_id", sa.String(length=16), nullable=False),
        sa.Column("fallback_model_id", sa.String(length=16), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["primary_model_id"], ["model_registry.model_id"]),
        sa.ForeignKeyConstraint(["fallback_model_id"], ["model_registry.model_id"]),
        sa.PrimaryKeyConstraint("ability"),
    )

    # ===== 4. 推理运行记录 =====
    op.create_table(
        "ai_runs",
        sa.Column("run_id", sa.String(length=32), nullable=False),
        sa.Column("target_type", sa.String(length=16), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("model_id", sa.String(length=16), nullable=False),
        sa.Column("prompt_version", sa.String(length=16), nullable=False),
        sa.Column("threshold_version", sa.String(length=32), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("cost_yuan", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("result_topic_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("schema_ok", sa.Boolean(), nullable=False),
        sa.Column(
            "degraded", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("fail_code", sa.String(length=32), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('success','failed','timeout')", name="status"),
        sa.ForeignKeyConstraint(
            ["result_topic_id"], ["topics.topic_id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("run_id"),
    )
    op.create_index("idx_run_target", "ai_runs", ["target_type", "target_id"])
    op.create_index("idx_run_time", "ai_runs", ["created_at"])
    op.create_index(
        "idx_run_fail",
        "ai_runs",
        ["status", "created_at"],
        postgresql_where=sa.text("status <> 'success'"),
    )

    # ===== 5. 评测样本与结果 =====
    op.create_table(
        "prompt_samples",
        sa.Column("sample_id", sa.String(length=12), nullable=False),
        sa.Column(
            "prompt_key",
            sa.String(length=64),
            server_default=sa.text("'sort.classify'"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("values", postgresql.JSONB(), nullable=False),
        sa.Column("expect_topic_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("expect_topic_name", sa.String(length=64), nullable=True),
        sa.Column(
            "expect_is_set",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "source", sa.String(length=16), server_default=sa.text("'manual'"), nullable=False
        ),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("sample_id"),
    )
    op.create_index(
        "uq_sample_name", "prompt_samples", ["prompt_key", "name"], unique=True
    )

    op.create_table(
        "eval_runs",
        sa.Column("eval_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("target_type", sa.String(length=16), nullable=False),
        sa.Column("target_a", sa.String(length=32), nullable=False),
        sa.Column("target_b", sa.String(length=32), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("answered_count", sa.Integer(), nullable=False),
        sa.Column("acc_a", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("acc_b", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("schema_rate_a", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("schema_rate_b", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("fixed_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("broke_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("result_detail", postgresql.JSONB(), nullable=True),
        sa.Column("operator", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("eval_id"),
    )

    # ===== 6. 种子数据 =====
    # 初始阈值：与原型一致，自动归类 0.78，自动建类 0.85。
    op.execute(
        sa.text(
            """
            INSERT INTO config_threshold (
                config_version, auto_sort_threshold, auto_new_topic_threshold,
                max_suggestions, label, rollout_percent, stop_rule, operator
            ) VALUES (
                'TH202612030001', 0.78, 0.85, 1, 'production', 0, 'none', 'system'
            )
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO config_prompt (
                prompt_version, prompt_key, body, variables, output_schema,
                label, commit_msg, author
            ) VALUES (
                'v1', 'sort.classify', :body, CAST(:variables AS jsonb),
                CAST(:schema AS jsonb), 'production', '初始版本', 'system'
            )
            """
        ).bindparams(
            body=INITIAL_PROMPT,
            variables=_json_dumps(INITIAL_VARIABLES),
            schema=_json_dumps(INITIAL_SCHEMA),
        )
    )

    op.execute(
        sa.text(
            """
            INSERT INTO model_registry (
                model_id, display_name, provider, base_url, api_key_cipher,
                context_window, price_in, price_out, max_concurrency,
                status, schema_verified
            ) VALUES (
                'MDL0000000000001', '本地规则模型', 'local', 'local://rule-based', '',
                8000, 0, 0, 20, 'enabled', true
            )
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO model_routing (ability, primary_model_id, fallback_model_id)
            VALUES ('sort.classify', 'MDL0000000000001', NULL)
            """
        )
    )


def downgrade() -> None:
    op.drop_table("eval_runs")
    op.drop_index("uq_sample_name", table_name="prompt_samples")
    op.drop_table("prompt_samples")
    op.drop_index("idx_run_fail", table_name="ai_runs")
    op.drop_index("idx_run_time", table_name="ai_runs")
    op.drop_index("idx_run_target", table_name="ai_runs")
    op.drop_table("ai_runs")
    op.drop_table("model_routing")
    op.drop_table("model_registry")
    op.drop_index("uq_prompt_prod", table_name="config_prompt")
    op.drop_table("config_prompt")
    op.drop_index("uq_threshold_canary", table_name="config_threshold")
    op.drop_index("uq_threshold_prod", table_name="config_threshold")
    op.drop_table("config_threshold")


def _json_dumps(value) -> str:
    """把 Python 对象转成 JSON 字符串，供 CAST(... AS jsonb) 使用。"""
    import json

    return json.dumps(value, ensure_ascii=False)
