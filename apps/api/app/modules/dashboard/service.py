"""总览、指标看板与判定热力图的查询逻辑。

这个文件只做三件事：
1. 把分散在各张表里的数字汇总成后台首页需要的结构；
2. 按 PRD 的 M1–M9 / A-M1–A-M6 口径计算指标，并明确标注“能算 / 暂时算不了”；
3. 生成“置信度 × 分类”的热力图数据。

为什么不在前端拼接多个接口：
首页要同时展示用户、消息、AI、附件、告警五类数据。
如果前端分别请求五个接口，任何一块慢都会拖慢整页，而且很难保证同一时刻的数据一致。
这里用一次请求、一个数据库会话完成所有查询，页面首屏只需要等待一次往返。
"""

from datetime import timedelta

from sqlalchemy import String, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.db.models import User
from app.db.models_ai import AiRun, ConfigPrompt, ConfigThreshold, ModelRegistry, ModelRouting
from app.db.models_auth import AuditLog, LoginRecord
from app.db.models_content import Topic
from app.db.models_ops import AlertEvent
from app.db.models_wechat import MessageAttachment, WechatBinding, WechatMessage
from app.modules.admin_utils import percent

# 热力图固定的置信度区间。区间边界与判定质量台保持一致，
# 运营在两张图之间来回看时不需要重新理解刻度。
CONFIDENCE_BUCKETS = ("0.0-0.5", "0.5-0.7", "0.7-0.8", "0.8-0.9", "0.9-1.0")


async def _scalar_count(db: AsyncSession, stmt) -> int:
    """执行 COUNT 查询并把 None 归零。

    SQL 的 COUNT 在空表上返回 0 而不是 None，但某些聚合写法可能返回 None；
    统一包装后，调用方不用到处写 `or 0`。
    """
    value = await db.scalar(stmt)
    return int(value or 0)


async def overview(db: AsyncSession) -> dict:
    """后台首页数据。

    包含六块：
    - 用户：总数、7 日活跃、30 日活跃、微信已绑定；
    - 消息：云端微信消息总数、待审核存量、自动归类率；
    - AI：今日推理次数、近 7 天成功率；
    - 附件：当前占用空间、未来 7 天预计清理量；
    - 运维：待清理账号数、未处理告警数、最近告警；
    - 趋势：近 14 天每天的消息量与待审核量。
    """
    now = utc_now()
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    trend_start = now - timedelta(days=13)

    # ===== 用户 =====
    users_total = await _scalar_count(
        db, select(func.count()).select_from(User).where(User.status != "deleted")
    )
    active_7d = await _scalar_count(
        db,
        select(func.count(func.distinct(LoginRecord.user_id))).where(
            LoginRecord.logged_in_at >= week_ago
        ),
    )
    active_30d = await _scalar_count(
        db,
        select(func.count(func.distinct(LoginRecord.user_id))).where(
            LoginRecord.logged_in_at >= month_ago
        ),
    )
    wechat_bound = await _scalar_count(
        db,
        select(func.count())
        .select_from(WechatBinding)
        .where(WechatBinding.status == "active"),
    )

    # ===== 消息与分流 =====
    messages_total = await _scalar_count(db, select(func.count()).select_from(WechatMessage))
    state_rows = await db.execute(
        select(WechatMessage.sort_state, func.count()).group_by(WechatMessage.sort_state)
    )
    states = {state: int(count) for state, count in state_rows.all()}
    classified_total = sum(
        states.get(key, 0)
        for key in ("auto_sorted", "review", "manual_sorted", "ignored")
    )
    auto_rate = (
        round(states.get("auto_sorted", 0) / classified_total, 4)
        if classified_total
        else None
    )

    # ===== AI 运行 =====
    runs_today = await _scalar_count(
        db,
        select(func.count())
        .select_from(AiRun)
        .where(AiRun.created_at >= today_start),
    )
    runs_7d = await _scalar_count(
        db,
        select(func.count())
        .select_from(AiRun)
        .where(AiRun.created_at >= week_ago),
    )
    runs_7d_success = await _scalar_count(
        db,
        select(func.count())
        .select_from(AiRun)
        .where(AiRun.created_at >= week_ago, AiRun.status == "success"),
    )
    success_rate = round(runs_7d_success / runs_7d, 4) if runs_7d else None

    # ===== 附件 =====
    # 只统计还没物理清理的附件；purged 的文件已经不在磁盘上，计入会虚高。
    attachment_bytes = await db.scalar(
        select(func.coalesce(func.sum(MessageAttachment.file_size), 0)).where(
            MessageAttachment.purge_state != "purged"
        )
    )
    attachment_expiring_bytes = await db.scalar(
        select(func.coalesce(func.sum(MessageAttachment.file_size), 0)).where(
            MessageAttachment.purge_state == "active",
            MessageAttachment.expires_at >= now,
            MessageAttachment.expires_at <= now + timedelta(days=7),
        )
    )
    attachment_expiring_count = await _scalar_count(
        db,
        select(func.count())
        .select_from(MessageAttachment)
        .where(
            MessageAttachment.purge_state == "active",
            MessageAttachment.expires_at >= now,
            MessageAttachment.expires_at <= now + timedelta(days=7),
        ),
    )

    # ===== 运维 =====
    pending_deletions = await _scalar_count(
        db, select(func.count()).select_from(User).where(User.status == "deleting")
    )
    open_alerts = await _scalar_count(
        db,
        select(func.count()).select_from(AlertEvent).where(AlertEvent.status == "open"),
    )
    recent_alert_rows = (
        await db.scalars(
            select(AlertEvent).order_by(AlertEvent.triggered_at.desc()).limit(5)
        )
    ).all()

    # ===== 14 天趋势 =====
    # 在数据库里按日期分组，避免把 14 天的全部消息读到 Python 再统计。
    trend_rows = await db.execute(
        select(
            func.date(WechatMessage.occurred_at).label("day"),
            func.count().label("messages"),
            func.count(case((WechatMessage.sort_state == "review", 1))).label("review"),
            func.count(case((WechatMessage.sort_state == "auto_sorted", 1))).label("auto"),
        )
        .where(WechatMessage.occurred_at >= trend_start)
        .group_by(func.date(WechatMessage.occurred_at))
        .order_by(func.date(WechatMessage.occurred_at))
    )
    trend_map = {
        str(day): {
            "messages": int(messages),
            "review": int(review),
            "auto": int(auto),
        }
        for day, messages, review, auto in trend_rows.all()
    }
    trend = []
    for offset in range(14):
        day = (trend_start + timedelta(days=offset)).date().isoformat()
        item = trend_map.get(day, {"messages": 0, "review": 0, "auto": 0})
        trend.append({"date": day, **item})

    # ===== 当前生产配置 =====
    threshold = await db.scalar(
        select(ConfigThreshold).where(ConfigThreshold.label == "production")
    )
    prompt = await db.scalar(
        select(ConfigPrompt).where(ConfigPrompt.label == "production")
    )
    routing = await db.scalar(
        select(ModelRouting).where(ModelRouting.ability == "sort.classify")
    )
    primary_model = (
        await db.get(ModelRegistry, routing.primary_model_id) if routing else None
    )

    return {
        "generated_at": now,
        "users": {
            "total": users_total,
            "active_7d": active_7d,
            "active_30d": active_30d,
            "wechat_bound": wechat_bound,
            "pending_deletions": pending_deletions,
        },
        "messages": {
            "total": messages_total,
            "states": states,
            "review_backlog": states.get("review", 0),
            "classified_total": classified_total,
            "auto_rate": auto_rate,
        },
        "ai": {
            "runs_today": runs_today,
            "runs_7d": runs_7d,
            "success_rate_7d": success_rate,
        },
        "attachments": {
            "bytes": int(attachment_bytes or 0),
            "expiring_7d_bytes": int(attachment_expiring_bytes or 0),
            "expiring_7d_count": attachment_expiring_count,
        },
        "ops": {
            "open_alerts": open_alerts,
            "recent_alerts": [
                {
                    "alert_id": row.alert_id,
                    "rule_key": row.rule_key,
                    "level": row.level,
                    "title": row.title,
                    "status": row.status,
                    "triggered_at": row.triggered_at,
                }
                for row in recent_alert_rows
            ],
        },
        "trend": trend,
        "config": {
            "threshold": (
                {
                    "version": threshold.config_version,
                    "auto_sort_threshold": float(threshold.auto_sort_threshold),
                    "auto_new_topic_threshold": float(threshold.auto_new_topic_threshold),
                }
                if threshold
                else None
            ),
            "prompt": (
                {
                    "version": prompt.prompt_version,
                    "eval_score": float(prompt.eval_score)
                    if prompt.eval_score is not None
                    else None,
                }
                if prompt
                else None
            ),
            "model": (
                {
                    "model_id": primary_model.model_id,
                    "display_name": primary_model.display_name,
                    "status": primary_model.status,
                }
                if primary_model
                else None
            ),
        },
    }


async def _review_latency_hours(db: AsyncSession) -> float | None:
    """计算“进入待审核 → 人工处理”的中位时长（小时）。

    用 PostgreSQL 的 percentile_cont（连续百分位）而不是 AVG：
    平均时长会被极少数放置很久的消息拉高，中位数更能代表典型体验。
    """
    seconds = await db.scalar(
        select(
            func.percentile_cont(0.5).within_group(
                func.extract(
                    "epoch",
                    WechatMessage.review_resolved_at - WechatMessage.review_entered_at,
                )
            )
        ).where(
            WechatMessage.review_entered_at.is_not(None),
            WechatMessage.review_resolved_at.is_not(None),
        )
    )
    return round(float(seconds) / 3600, 2) if seconds is not None else None


async def _decision_counts(db: AsyncSession) -> dict[str, int]:
    """按人工决定类型统计次数。"""
    rows = await db.execute(
        select(WechatMessage.decision, func.count())
        .where(WechatMessage.decision.is_not(None))
        .group_by(WechatMessage.decision)
    )
    return {str(decision): int(count) for decision, count in rows.all() if decision is not None}


async def _audit_count(db: AsyncSession, pattern: str, since) -> int:
    """统计某个动作前缀的审计条数。

    用于“变更回滚率”这类后台自身指标。
    例如 pattern='ai.threshold.publish%' 表示阈值发布次数。
    """
    return await _scalar_count(
        db,
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.action.like(pattern), AuditLog.created_at >= since),
    )


async def metrics(db: AsyncSession) -> dict:
    """指标看板数据。

    每个指标都带 collected 字段：
    - true：当前系统真的能算出来；
    - false：口径依赖移动端埋点或外部系统，M6 还没接入，页面显示“待采集”。

    为什么要如实标注：
    面试和真实工作里，把“没有数据”伪装成 0 比缺数据更危险。
    0 会被当成“表现很差”，而“待采集”才说明下一步该补什么。
    """
    now = utc_now()
    week_ago = now - timedelta(days=7)

    states = {
        state: int(count)
        for state, count in (
            await db.execute(
                select(WechatMessage.sort_state, func.count()).group_by(
                    WechatMessage.sort_state
                )
            )
        ).all()
    }
    review_backlog = states.get("review", 0)
    latency_hours = await _review_latency_hours(db)
    decisions = await _decision_counts(db)
    accept = decisions.get("accept", 0)
    reselect = decisions.get("reselect", 0)
    new_topic = decisions.get("new_topic", 0)
    ignore = decisions.get("ignore", 0)
    adoption = percent(accept, accept + reselect + new_topic)
    ignore_ratio = percent(ignore, accept + reselect + new_topic + ignore)

    # 微信收件测试通过率：用“曾经走到 active 的绑定数 / 全部绑定数”近似。
    # 精确口径需要绑定漏斗埋点，M6 先用数据库现状给出可解释的近似值。
    bindings_total = await _scalar_count(db, select(func.count()).select_from(WechatBinding))
    bindings_active = await _scalar_count(
        db,
        select(func.count()).select_from(WechatBinding).where(
            WechatBinding.status == "active"
        ),
    )
    bind_pass_rate = percent(bindings_active, bindings_total)

    threshold_publish = await _audit_count(db, "ai.threshold.publish%", week_ago)
    threshold_rollback = await _audit_count(db, "ai.threshold.rollback%", week_ago)
    rollback_rate = percent(threshold_rollback, threshold_publish + threshold_rollback)

    def metric(
        key: str,
        name: str,
        value,
        unit: str,
        definition: str,
        *,
        target=None,
        collected: bool = True,
        note: str | None = None,
    ) -> dict:
        status = "unknown"
        if collected and value is not None and target is not None:
            status = "ok" if float(value) <= float(target) else "warn"
        elif collected and value is not None:
            status = "ok"
        return {
            "key": key,
            "name": name,
            "value": value,
            "unit": unit,
            "target": target,
            "status": status,
            "definition": definition,
            "collected": collected,
            "note": note,
        }

    business = [
        metric(
            "M1",
            "归类详情连续阅读完成率",
            None,
            "%",
            "打开归类详情并滚动到末条消息的会话数 ÷ 打开归类详情的会话数。",
            collected=False,
            note="依赖移动端阅读埋点，M6 未接入，显示为待采集。",
        ),
        metric(
            "M2",
            "未归类待审核存量",
            review_backlog,
            "条",
            "统计周期末，状态为待审核的消息条数。",
            note="当前值；PRD 要求的“日终中位数”需要按天快照，后续由定时任务积累。",
        ),
        metric(
            "M3",
            "人工处理时延",
            latency_hours,
            "小时",
            "消息进入待审核到用户提交人工决定的中位时长。",
            note="已用数据库中真实时间戳计算中位数。",
        ),
        metric(
            "M4",
            "AI 建议采纳率",
            adoption,
            "%",
            "确认采纳 AI 建议次数 ÷（采纳 + 改选 + 新建），不归类不计入分母。",
        ),
        metric(
            "M5",
            "本机新增保存成功率",
            None,
            "%",
            "本机新增保存成功次数 ÷ 点击保存次数。",
            collected=False,
            note="本机内容不上云，服务端没有这份数据。",
        ),
        metric(
            "M6",
            "微信收件测试通过率",
            bind_pass_rate,
            "%",
            "完成扫码授权并确认收件正常的次数 ÷ 进入扫码授权的次数。",
            note="当前用“已生效绑定 ÷ 全部绑定记录”近似，精确值需要绑定漏斗埋点。",
        ),
        metric(
            "M7",
            "不归类占比",
            ignore_ratio,
            "%",
            "选择不归类次数 ÷ 全部人工决定次数。",
        ),
        metric(
            "M8",
            "目录迁移成功率",
            None,
            "%",
            "迁移全部校验通过并完成切换的次数 ÷ 迁移发起次数。",
            collected=False,
            note="迁移发生在本机，服务端未上报，需移动端埋点。",
        ),
        metric(
            "M9",
            "资料库数据完整率",
            None,
            "%",
            "抽查迁移后可读消息与附件数 ÷ 迁移前快照数。",
            collected=False,
            note="需要移动端抽样上报，M6 未接入。",
        ),
    ]

    admin_metrics = [
        metric(
            "A-M1",
            "阈值变更有效率",
            None,
            "%",
            "发布后 7 天内主指标改善的变更次数 ÷ 总变更次数。",
            collected=False,
            note="需要变更前后指标对比，阈值发布审计已就绪，效果归因后续补充。",
        ),
        metric(
            "A-M2",
            "变更回滚率",
            rollback_rate,
            "%",
            "发布后 7 天内被回滚的变更次数 ÷ 总变更次数。",
            note="按审计日志中阈值发布/回滚动作统计。",
        ),
        metric(
            "A-M3",
            "配置生效时延",
            None,
            "秒",
            "从点击应用到首个用户命中新配置的时长（P95）。",
            collected=False,
            note="需要配置命中打点，当前使用缓存失效机制，未记录首个命中时间。",
        ),
        metric(
            "A-M4",
            "评测门禁拦截率",
            None,
            "%",
            "被门禁拦下的发布尝试 ÷ 总发布尝试。",
            collected=False,
            note="需要在门禁拦截时写审计事件，后续补。",
        ),
        metric(
            "A-M5",
            "误判标记覆盖率",
            None,
            "%",
            "已进入评测集的误判样本数 ÷ 全部误判样本数。",
            collected=False,
            note="依赖误判标记回流功能，M6 未开放该入口。",
        ),
        metric(
            "A-M6",
            "后台可用性",
            None,
            "%",
            "后台接口成功率 ≥ 99.9%；单页首屏 P95 ≤ 2 秒。",
            collected=False,
            note="请求指标由网关/日志系统统计，应用内未建请求流水表。",
        ),
    ]

    return {
        "generated_at": now,
        "business": business,
        "admin": admin_metrics,
    }


def _bucket_case():
    """生成置信度分桶的 SQL CASE 表达式。"""
    return case(
        (AiRun.confidence < 0.5, "0.0-0.5"),
        (AiRun.confidence < 0.7, "0.5-0.7"),
        (AiRun.confidence < 0.8, "0.7-0.8"),
        (AiRun.confidence < 0.9, "0.8-0.9"),
        else_="0.9-1.0",
    ).label("bucket")


async def heatmap(db: AsyncSession, days: int = 7, top_topics: int = 8) -> dict:
    """置信度 × 分类的条数与改判率。

    为什么用“分类”做列：
    只看置信度分布只能知道“模型拿不准的多不多”，
    看不出“哪一类总是拿不准”。按分类拆开后，运营能直接定位到具体主题。

    改判的定义：
    用户已经做出人工决定，且决定不是“采纳 AI 建议”。
    没有人工决定的记录不算改判，否则会把“还没处理”误当成“判错”。
    """
    since = utc_now() - timedelta(days=days)
    bucket = _bucket_case()
    corrected = case(
        (
            WechatMessage.decision.is_not(None) & (WechatMessage.decision != "accept"),
            1,
        ),
        else_=0,
    )

    rows = (
        await db.execute(
            select(
                bucket,
                func.coalesce(WechatMessage.topic_id, AiRun.result_topic_id),
                func.count().label("total"),
                func.sum(corrected).label("corrected"),
            )
            .select_from(AiRun)
            .join(
                WechatMessage,
                WechatMessage.message_id.cast(String) == AiRun.target_id,
            )
            .where(
                AiRun.status == "success",
                AiRun.confidence.is_not(None),
                AiRun.created_at >= since,
            )
            .group_by(
                bucket,
                func.coalesce(WechatMessage.topic_id, AiRun.result_topic_id),
            )
        )
    ).all()

    # 分类 ID 到名称的映射单独查一次，避免在热力图 SQL 里再套一层 JOIN 导致分组复杂。
    topic_ids = {row[1] for row in rows if row[1] is not None}
    topic_names: dict = {}
    if topic_ids:
        topic_rows = await db.execute(
            select(Topic.topic_id, Topic.name).where(Topic.topic_id.in_(topic_ids))
        )
        topic_names = {topic_id: name for topic_id, name in topic_rows.all()}

    # 先按总条数找出前 N 个分类，其余合并为“其他”，避免热力图列过多无法阅读。
    counts_by_topic: dict = {}
    for _, topic_id, total, _corrected_count in rows:
        label = topic_names.get(topic_id, "未归类") if topic_id else "未归类"
        counts_by_topic[label] = counts_by_topic.get(label, 0) + int(total)
    top_labels = [
        label
        for label, _count in sorted(
            counts_by_topic.items(), key=lambda item: item[1], reverse=True
        )[:top_topics]
    ]

    cells: dict[tuple[str, str], dict] = {}
    for bucket_label, topic_id, total, corrected_count in rows:
        label = topic_names.get(topic_id, "未归类") if topic_id else "未归类"
        if label not in top_labels:
            label = "其他"
        key = (bucket_label, label)
        cell = cells.setdefault(
            key, {"bucket": bucket_label, "topic": label, "count": 0, "corrected": 0}
        )
        cell["count"] += int(total)
        cell["corrected"] += int(corrected_count or 0)

    for cell in cells.values():
        cell["correction_rate"] = (
            round(cell["corrected"] / cell["count"], 4) if cell["count"] else None
        )

    has_other = any(cell["topic"] == "其他" for cell in cells.values())
    columns = top_labels + (["其他"] if has_other else [])
    bucket_totals = []
    for bucket_label in CONFIDENCE_BUCKETS:
        total = sum(cell["count"] for cell in cells.values() if cell["bucket"] == bucket_label)
        corrected_total = sum(
            cell["corrected"] for cell in cells.values() if cell["bucket"] == bucket_label
        )
        bucket_totals.append(
            {
                "bucket": bucket_label,
                "count": total,
                "corrected": corrected_total,
                "correction_rate": round(corrected_total / total, 4) if total else None,
            }
        )

    total_count = sum(item["count"] for item in bucket_totals)
    return {
        "days": days,
        "buckets": list(CONFIDENCE_BUCKETS),
        "topics": columns,
        "cells": list(cells.values()),
        "bucket_totals": bucket_totals,
        "total": total_count,
    }
