"""M6 后台运营与系统管理

Revision ID: 0006_m6_admin_ops
Revises: 0005_mobile_sync
Create Date: 2026-12-06

本迁移做四件事：

1. 扩展 users：
   - 账号状态增加 disabled（运营禁用，可恢复）；
   - 增加 deletion_requested_by、deleted_at，支撑“先标记删除、后台异步清理”的流程；
   - 增加注册时间、上次登录、待删除扫描索引，避免用户列表全表扫描。

2. 扩展 topics：
   - 增加 archived_at。分类治理里的“归档孤儿分类/合并后归档”
     不是删除数据，历史消息仍然保留，只是默认不再展示该分类。

3. 新建 M6 运营表：
   feature_flags、admin_api_keys、scheduled_jobs、scheduled_job_runs、
   alert_events、oncall_contacts、user_feedback。

4. 写入默认开关、定时任务与值班联系人：
   用 ON CONFLICT DO NOTHING，保证重复执行迁移或手工补数据不会报主键冲突。

为什么用户状态要加 disabled：
“禁用”和“删除”是两种完全不同的语义。禁用只阻止登录，数据保留，可恢复；
删除是物理清理，不可逆。如果只有一个 active/deleted 两态，
运营就没有“先观察再决定”的中间档。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_m6_admin_ops"
down_revision: str | None = "0005_mobile_sync"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ===== 1. 用户表扩展 =====
    # 旧约束只允许 active/deleting/deleted，先删掉再建新的四态约束。
    # 这里用原生 SQL 而不是 op.drop_constraint：
    # 项目启用了约束命名约定（ck_%(table_name)s_%(constraint_name)s），
    # 再传一个已经带 ck_users_ 前缀的名字会被二次拼接。
    op.execute(sa.text("ALTER TABLE users DROP CONSTRAINT ck_users_status"))
    op.execute(
        sa.text(
            "ALTER TABLE users ADD CONSTRAINT ck_users_status "
            "CHECK (status IN ('active','disabled','deleting','deleted'))"
        )
    )
    op.add_column(
        "users", sa.Column("deletion_requested_by", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "users",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("idx_users_created", "users", ["created_at"])
    op.create_index("idx_users_last_login", "users", ["last_login_at"])
    op.create_index(
        "idx_users_pending_delete",
        "users",
        ["deletion_requested_at"],
        postgresql_where=sa.text("status = 'deleting'"),
    )

    # ===== 2. 分类归档 =====
    op.add_column(
        "topics",
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )

    # ===== 3. 功能开关 =====
    op.create_table(
        "feature_flags",
        sa.Column("flag_key", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column(
            "enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "rollout_percent",
            sa.SmallInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "high_risk", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("updated_by", sa.String(length=64), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "rollout_percent BETWEEN 0 AND 100", name="rollout_percent"
        ),
        sa.PrimaryKeyConstraint("flag_key"),
    )
    op.create_index("idx_feature_flags_enabled", "feature_flags", ["enabled"])

    # ===== 4. 后台接口密钥 =====
    op.create_table(
        "admin_api_keys",
        sa.Column("key_id", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("key_prefix", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("scopes", postgresql.JSONB(), nullable=False),
        sa.Column("ip_whitelist", postgresql.JSONB(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "call_count", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "failure_count",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key_id"),
    )
    op.create_index("uq_admin_api_key_hash", "admin_api_keys", ["key_hash"], unique=True)
    op.create_index("idx_admin_api_key_created", "admin_api_keys", ["created_at"])

    # ===== 5. 定时任务定义 =====
    op.create_table(
        "scheduled_jobs",
        sa.Column("job_key", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("cron_expr", sa.String(length=64), nullable=False),
        sa.Column(
            "enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_status", sa.String(length=16), nullable=True),
        sa.Column("last_duration_ms", sa.Integer(), nullable=True),
        sa.Column("last_detail", postgresql.JSONB(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "last_status IS NULL OR last_status IN ('success','failed','skipped')",
            name="last_status",
        ),
        sa.PrimaryKeyConstraint("job_key"),
    )

    # ===== 6. 定时任务执行历史 =====
    op.create_table(
        "scheduled_job_runs",
        sa.Column("run_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("job_key", sa.String(length=64), nullable=False),
        sa.Column(
            "trigger", sa.String(length=16), server_default=sa.text("'manual'"), nullable=False
        ),
        sa.Column("operator", sa.String(length=64), nullable=True),
        sa.Column(
            "status", sa.String(length=16), server_default=sa.text("'running'"), nullable=False
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("detail", postgresql.JSONB(), nullable=True),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.CheckConstraint(
            "status IN ('running','success','failed')",
            name="status",
        ),
        sa.ForeignKeyConstraint(
            ["job_key"], ["scheduled_jobs.job_key"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("run_id"),
    )
    op.create_index(
        "idx_job_run_job_time", "scheduled_job_runs", ["job_key", "started_at"]
    )
    op.create_index(
        "idx_job_run_status", "scheduled_job_runs", ["status", "started_at"]
    )

    # ===== 7. 告警事件 =====
    op.create_table(
        "alert_events",
        sa.Column("alert_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("rule_key", sa.String(length=64), nullable=False),
        sa.Column(
            "level", sa.String(length=16), server_default=sa.text("'warning'"), nullable=False
        ),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=16), server_default=sa.text("'open'"), nullable=False
        ),
        sa.Column(
            "triggered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by", sa.String(length=64), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "level IN ('info','warning','critical')", name="level"
        ),
        sa.CheckConstraint(
            "status IN ('open','acknowledged','resolved')",
            name="status",
        ),
        sa.PrimaryKeyConstraint("alert_id"),
    )
    op.create_index("idx_alert_rule_time", "alert_events", ["rule_key", "triggered_at"])
    op.create_index("idx_alert_status_time", "alert_events", ["status", "triggered_at"])

    # ===== 8. 值班联系人 =====
    op.create_table(
        "oncall_contacts",
        sa.Column("contact_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=128), nullable=True),
        sa.Column(
            "channel", sa.String(length=32), server_default=sa.text("'群机器人'"), nullable=False
        ),
        sa.Column(
            "escalation_order",
            sa.SmallInteger(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column(
            "active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("contact_id"),
    )
    op.create_index("idx_oncall_order", "oncall_contacts", ["escalation_order"])

    # ===== 9. 用户反馈 =====
    op.create_table(
        "user_feedback",
        sa.Column("feedback_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=True), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("contact", sa.String(length=128), nullable=True),
        sa.Column(
            "status", sa.String(length=16), server_default=sa.text("'new'"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("handled_by", sa.String(length=64), nullable=True),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('new','processing','resolved')",
            name="status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("feedback_id"),
    )
    op.create_index(
        "idx_feedback_status_time", "user_feedback", ["status", "created_at"]
    )

    # ===== 10. 默认开关 =====
    # 默认值与后台 PRD 第 22 章一致：
    # 自动归类开、自动建类关、语音入口关、微信轮询开、迁移开、端侧判定开、质量台开。
    op.execute(
        sa.text(
            """
            INSERT INTO feature_flags
                (flag_key, name, description, enabled, rollout_percent, high_risk, updated_by)
            VALUES
                ('ai.auto_sort', 'AI 自动归类',
                 '关闭后新消息不再自动归类，退回待归类由用户手动处理；已归类记录不受影响。',
                 true, 100, true, 'migration'),
                ('ai.auto_new_topic', 'AI 自动建类',
                 '允许 AI 在无匹配分类时自动新建分类。风险高，默认关闭，先观察分类增长。',
                 false, 0, true, 'migration'),
                ('voice.entry', '语音入口',
                 '控制 App 内语音入口是否可见。本期默认关闭。',
                 false, 0, false, 'migration'),
                ('wechat.polling', '微信服务端轮询',
                 '关闭后微信收件整体停止且不保留未读，属于高风险操作。',
                 true, 100, true, 'migration'),
                ('library.migrate', '资料库迁移',
                 '控制 App 资料库目录迁移入口。',
                 true, 100, false, 'migration'),
                ('local.sort_on_device', '本机消息端侧判定',
                 '关闭后本机新增消息全部进入待归类，不在设备上做规则归类。',
                 true, 100, false, 'migration'),
                ('admin.quality_dashboard', '判定质量台',
                 '控制后台判定质量台是否可用。',
                 true, 100, false, 'migration')
            ON CONFLICT (flag_key) DO NOTHING
            """
        )
    )

    # ===== 11. 默认定时任务 =====
    op.execute(
        sa.text(
            """
            INSERT INTO scheduled_jobs (job_key, name, description, cron_expr, enabled)
            VALUES
                ('eval.regression', '评测回归',
                 '对当前生产 Prompt 跑一遍评测集，结果写入趋势。', '0 3 * * *', true),
                ('message.rerun', '存量重跑',
                 '只对没有人工决定的消息重新排队归类，绝不覆盖人工结果。', 'manual', false),
                ('wechat.cursor_check', '游标补拉检查',
                 '检查超过 5 分钟没有心跳的微信绑定。', '*/5 * * * *', true),
                ('dedupe.cleanup', '去重缓存清理',
                 '清理超过 24 小时的轮询去重事件，避免事件表无限增长。', '0 4 * * *', true),
                ('classification.growth_check', '分类膨胀检查',
                 '统计本周新增分类，超过阈值时写告警事件。', '0 8 * * *', true),
                ('audit.archive', '审计归档检查',
                 '统计超过 180 天的审计记录，提示归档。', '0 2 1 * *', true),
                ('attachment.purge', '云端附件过期清理',
                 '14 天软删除、21 天物理清理，只删附件不动正文。', '0 5 * * *', true),
                ('user.purge', '用户异步删除清理',
                 '处理 status=deleting 的账号，物理清除云端数据。', '*/15 * * * *', true),
                ('alerts.evaluate', '告警规则检查',
                 '按 PRD 第 23 章规则检查并生成告警事件。', '*/10 * * * *', true)
            ON CONFLICT (job_key) DO NOTHING
            """
        )
    )

    # ===== 12. 默认值班联系人 =====
    op.execute(
        sa.text(
            """
            INSERT INTO oncall_contacts
                (name, role, phone, email, channel, escalation_order, active)
            VALUES
                ('值班产品', '产品', NULL, 'product-oncall@example.com', '群机器人', 1, true),
                ('值班后端', '后端', NULL, 'backend-oncall@example.com',
                 '群机器人 + 短信', 2, true),
                ('值班算法', '算法', NULL, 'algorithm-oncall@example.com', '短信', 3, true)
            """
        )
    )


def downgrade() -> None:
    # 回滚时先把 disabled 用户恢复成 active，否则旧约束会拒绝这些行。
    op.execute(sa.text("UPDATE users SET status = 'active' WHERE status = 'disabled'"))
    op.drop_table("user_feedback")
    op.drop_table("oncall_contacts")
    op.drop_table("alert_events")
    op.drop_table("scheduled_job_runs")
    op.drop_table("scheduled_jobs")
    op.drop_table("admin_api_keys")
    op.drop_table("feature_flags")
    op.drop_column("topics", "archived_at")
    op.drop_index("idx_users_pending_delete", table_name="users")
    op.drop_index("idx_users_last_login", table_name="users")
    op.drop_index("idx_users_created", table_name="users")
    op.drop_column("users", "deleted_at")
    op.drop_column("users", "deletion_requested_by")
    op.execute(sa.text("ALTER TABLE users DROP CONSTRAINT ck_users_status"))
    op.execute(
        sa.text(
            "ALTER TABLE users ADD CONSTRAINT ck_users_status "
            "CHECK (status IN ('active','deleting','deleted'))"
        )
    )
