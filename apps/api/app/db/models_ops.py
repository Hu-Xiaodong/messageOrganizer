"""M6 后台运营与系统管理相关的数据库模型。

这个文件里的表，都是为了回答“后台怎么管系统”，而不是“用户怎么用 App”。
按职责分成六组：

1. feature_flags：功能开关与灰度。
   每一行是一个开关，例如 ai.auto_sort（是否自动归类）。
   灰度比例和开关状态分开存，因为“关闭”和“灰度 0%”语义不同：
   关闭表示能力不存在，灰度 0% 表示能力存在但暂时没人命中。

2. admin_api_keys：后台接口密钥。
   给算法、数据同学用脚本跑评测或导报表。
   密钥明文只在创建时返回一次，数据库只存哈希，和登录令牌同一套安全思路。

3. scheduled_jobs / scheduled_job_runs：定时任务定义与执行历史。
   定义表只保存“这个任务是什么、什么时候跑、是否启用”；
   历史表每次执行追加一行，用来回答“昨晚的清理任务成功了吗、跑了多久”。

4. alert_events：告警事件。
   规则本身写在代码里（见 system_admin/alerts_service.py），
   只有“真的触发了”才写一行事件，避免每分钟都往数据库塞重复告警。

5. oncall_contacts：值班表。
   告警发生时应该找谁、按什么顺序升级。

6. user_feedback：App 用户反馈归集。
   M6 先把后台展示与处理流程建好，移动端提交入口在后续里程碑接入。

设计原则：
- 只追加的历史表（任务执行、告警事件）不提供修改接口；
- 配置类表（开关）保留 updated_by 与 updated_at，方便审计；
- 所有时间字段都用带时区的 TIMESTAMPTZ，避免服务器时区变化导致排序错乱。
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

# 开关灰度的固定档位。PRD 明确只允许这七档，
# 不允许任意数字，是为了让每一次放量都可解释、可复盘。
FLAG_ROLLOUT_LEVELS = (0, 1, 5, 10, 25, 50, 100)

# 告警级别。info 只提示，warning 需要当天处理，critical 需要立即处理。
ALERT_LEVELS = ("info", "warning", "critical")

# 告警状态。open 表示还没人处理；acknowledged 表示已认领；
# resolved 表示已恢复或人工确认无需继续处理。
ALERT_STATUSES = ("open", "acknowledged", "resolved")

# 任务执行状态。running 只在任务执行期间出现；
# 如果进程崩溃，历史表里会留下 running，排查时能看出“任务没有正常结束”。
JOB_RUN_STATUSES = ("running", "success", "failed")


class FeatureFlag(Base):
    """功能开关。

    一行代表一个能力，例如“AI 自动归类”。
    字段含义：
    - flag_key：程序里用的稳定标识，上线后不能改，否则分桶会重新洗牌；
    - enabled：总开关，关闭时任何灰度比例都不生效；
    - rollout_percent：放量比例，只能取 FLAG_ROLLOUT_LEVELS 里的值；
    - high_risk：关闭前是否需要二次确认，例如自动归类和微信轮询。
    """

    __tablename__ = "feature_flags"
    __table_args__ = (
        CheckConstraint("rollout_percent BETWEEN 0 AND 100", name="rollout_percent"),
        Index("idx_feature_flags_enabled", "enabled"),
    )

    flag_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    rollout_percent: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("0")
    )
    high_risk: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    # 最近一次修改人。审计表里也有完整前后值，这里保留一份是为了列表直接展示。
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )


class AdminApiKey(Base):
    """后台接口密钥。

    为什么需要它：
    算法同学要用脚本每天拉评测结果，数据同学要定时导报表。
    让他们共用一个人的后台登录密码和验证器，既不方便也无法追责。
    API Key 可以单独发、单独过期、单独撤销，调用记录还能分开统计。

    安全设计：
    - key_hash 只存哈希，数据库泄露也拿不到可用密钥；
    - key_prefix 只存前几位，列表里显示成 mo_ab12••••，方便辨认；
    - expires_at 到期自动失效；
    - ip_whitelist 限制调用来源，降低密钥被复制到别处使用的风险。
    """

    __tablename__ = "admin_api_keys"
    __table_args__ = (
        Index("uq_admin_api_key_hash", "key_hash", unique=True),
        Index("idx_admin_api_key_created", "created_at"),
    )

    key_id: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 权限范围，例如 ["eval:read", "metrics:read"]。
    # 用 JSONB 而不是逗号分隔字符串，是为了以后能直接按范围查询。
    scopes: Mapped[list] = mapped_column(JSONB, nullable=False)
    # IP 白名单。空列表表示不限制来源；生产环境建议至少配置公司出口 IP。
    ip_whitelist: Mapped[list] = mapped_column(JSONB, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 调用次数与失败次数。每次带 Key 的请求都会累加，用于后台“用量监控”。
    call_count: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
    failure_count: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )


class ScheduledJob(Base):
    """定时任务定义。

    cron_expr 只用于展示“这个任务按什么频率跑”。
    M6 的实际调度由应用内的轻量调度循环完成（见 system_admin/scheduler.py），
    不引入额外的调度中间件，符合本项目单机内测的规模。
    """

    __tablename__ = "scheduled_jobs"
    __table_args__ = (
        CheckConstraint(
            "last_status IS NULL OR last_status IN ('success','failed','skipped')",
            name="last_status",
        ),
    )

    job_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    cron_expr: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    last_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )


class ScheduledJobRun(Base):
    """一次定时任务的执行记录。

    这张表只追加、不更新业务结果以外的字段。
    detail 用 JSONB 保存每个任务自己的统计，
    例如清理任务保存“软删除 12 条、物理清理 8 条”，
    不同任务字段不一样，用 JSONB 比建很多空列更合适。
    """

    __tablename__ = "scheduled_job_runs"
    __table_args__ = (
        Index("idx_job_run_job_time", "job_key", "started_at"),
        Index("idx_job_run_status", "status", "started_at"),
        CheckConstraint(
            "status IN ('running','success','failed')", name="status"
        ),
    )

    run_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    job_key: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("scheduled_jobs.job_key", ondelete="CASCADE"),
        nullable=False,
    )
    # manual 表示后台点的“立即执行”；scheduled 表示调度循环触发。
    trigger: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'manual'")
    )
    operator: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'running'")
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)


class AlertEvent(Base):
    """一条告警事件。

    为什么规则不落库：
    规则是代码逻辑（例如“待审核超过 5000 条”），版本跟着代码走；
    如果放进数据库，改规则就要写迁移，反而不灵活。
    数据库只记录“某条规则在某时刻真的触发了”，方便认领和复盘。
    """

    __tablename__ = "alert_events"
    __table_args__ = (
        Index("idx_alert_rule_time", "rule_key", "triggered_at"),
        Index("idx_alert_status_time", "status", "triggered_at"),
        CheckConstraint(
            "level IN ('info','warning','critical')", name="level"
        ),
        CheckConstraint(
            "status IN ('open','acknowledged','resolved')", name="status"
        ),
    )

    alert_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    rule_key: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'warning'")
    )
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'open'")
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acknowledged_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class OncallContact(Base):
    """值班联系人。

    escalation_order 表示升级顺序：数字越小越先联系。
    例如 1=产品、2=后端、3=算法，产品联系不上就按顺序找下一位。
    """

    __tablename__ = "oncall_contacts"
    __table_args__ = (Index("idx_oncall_order", "escalation_order"),)

    contact_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(128), nullable=True)
    channel: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'群机器人'")
    )
    escalation_order: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("1")
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )


class UserFeedback(Base):
    """App 用户反馈。

    移动端提交入口后续接入；M6 先提供后台查看与处理状态流转。
    user_id 允许为空：用户未登录也可以提交反馈，此时只留联系方式。
    """

    __tablename__ = "user_feedback"
    __table_args__ = (
        Index("idx_feedback_status_time", "status", "created_at"),
        CheckConstraint(
            "status IN ('new','processing','resolved')", name="status"
        ),
    )

    feedback_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    contact: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'new'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    handled_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    handled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
