"""告警规则与值班（A-14）。

设计思路：
规则写在代码里，不写进数据库。
原因是规则本身需要版本控制、代码评审和测试，
放进数据库反而会出现“线上规则和代码不一致”的问题。
数据库只记录“规则真的触发过”的事件，供认领、升级和复盘。

八条规则对应 PRD 第 23 章：
1. 归类质量下降：自动归入率单日下降超过 10 个百分点；
2. 阈值自动回滚：最近 24 小时出现回滚审计；
3. 待审核积压：存量超过 5000 条，或 P90 等待超过 24 小时；
4. 微信轮询异常：近 10 分钟失败率超过 5%；
5. 限流集中出现：1 小时内超过 10 个 bot 命中限流；
6. 模型熔断：任一模型处于 circuit_open；
7. 分类膨胀：本周新增分类超过 10 个；
8. 后台登录异常：1 小时内登录失败达到 5 次。
"""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models_ai import ModelRegistry
from app.db.models_auth import AuditLog
from app.db.models_content import Topic
from app.db.models_ops import AlertEvent, OncallContact
from app.db.models_wechat import WechatMessage, WechatPollEvent

# 默认值班配置。迁移里已经写入一份，这里用于测试环境或老环境补齐。
DEFAULT_ONCALL = [
    {
        "name": "值班产品",
        "role": "产品",
        "phone": None,
        "email": "product-oncall@example.com",
        "channel": "群机器人",
        "escalation_order": 1,
    },
    {
        "name": "值班后端",
        "role": "后端",
        "phone": None,
        "email": "backend-oncall@example.com",
        "channel": "群机器人 + 短信",
        "escalation_order": 2,
    },
    {
        "name": "值班算法",
        "role": "算法",
        "phone": None,
        "email": "algorithm-oncall@example.com",
        "channel": "短信",
        "escalation_order": 3,
    },
]


async def ensure_oncall(db: AsyncSession) -> None:
    """没有值班联系人时写入默认值。"""
    count = int(await db.scalar(select(func.count()).select_from(OncallContact)) or 0)
    if count:
        return
    for item in DEFAULT_ONCALL:
        db.add(OncallContact(**item))
    await db.commit()


async def _classified_rate(db: AsyncSession, start, end) -> tuple[float | None, int]:
    """统计一段时间内消息的自动归入率。

    分母只算已经完成分类的消息：自动归入、待审核、人工处理、已忽略。
    还在排队（pending_ai）的消息不参与，否则会把“尚未处理”误当成“分类质量差”。
    """
    rows = await db.execute(
        select(WechatMessage.sort_state, func.count())
        .where(
            WechatMessage.created_at >= start,
            WechatMessage.created_at < end,
            WechatMessage.sort_state.in_(
                ("auto_sorted", "review", "manual_sorted", "ignored")
            ),
        )
        .group_by(WechatMessage.sort_state)
    )
    counts = {state: int(count) for state, count in rows.all()}
    total = sum(counts.values())
    if not total:
        return None, 0
    return counts.get("auto_sorted", 0) / total, total


async def _quality_drop(db: AsyncSession, now) -> dict:
    """规则 1：自动归入率下降。"""
    current_rate, current_total = await _classified_rate(
        db, now - timedelta(days=7), now
    )
    previous_rate, previous_total = await _classified_rate(
        db, now - timedelta(days=14), now - timedelta(days=7)
    )
    if current_rate is None or previous_rate is None:
        return {
            "value": None,
            "threshold": "下降超过 10 个百分点",
            "triggered": False,
            "detail": "近两周样本不足，暂不判断",
        }
    drop = previous_rate - current_rate
    return {
        "value": round(current_rate * 100, 2),
        "threshold": "下降超过 10 个百分点",
        "triggered": drop > 0.10,
        "detail": (
            f"本周自动归入率 {current_rate * 100:.1f}%（{current_total} 条），"
            f"上周 {previous_rate * 100:.1f}%（{previous_total} 条），"
            f"变化 {drop * 100:+.1f} 个百分点"
        ),
    }


async def _rules(db: AsyncSession) -> list[dict]:
    """计算八条规则的当前状态。"""
    now = utc_now()
    result: list[dict] = []

    quality = await _quality_drop(db, now)
    result.append(
        {
            "rule_key": "quality_drop",
            "title": "归类质量下降",
            "level": "warning",
            "channels": ["群机器人"],
            "owners": ["产品", "算法"],
            **quality,
        }
    )

    rollback_count = int(
        await db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action.like("ai.threshold.rollback%"),
                AuditLog.created_at >= now - timedelta(hours=24),
            )
        )
        or 0
    )
    result.append(
        {
            "rule_key": "threshold_rollback",
            "title": "阈值自动回滚",
            "level": "critical",
            "channels": ["群机器人", "短信"],
            "owners": ["产品", "算法"],
            "value": rollback_count,
            "threshold": "24 小时内出现任意回滚",
            "triggered": rollback_count > 0,
            "detail": f"最近 24 小时回滚 {rollback_count} 次",
        }
    )

    review_count = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.sort_state == "review")
        )
        or 0
    )
    p90_seconds = await db.scalar(
        select(
            func.percentile_cont(0.9).within_group(
                func.extract("epoch", now - WechatMessage.review_entered_at)
            )
        ).where(
            WechatMessage.sort_state == "review",
            WechatMessage.review_entered_at.is_not(None),
        )
    )
    p90_hours = round(float(p90_seconds) / 3600, 2) if p90_seconds is not None else 0
    result.append(
        {
            "rule_key": "review_backlog",
            "title": "待审核积压",
            "level": "warning",
            "channels": ["群机器人"],
            "owners": ["产品"],
            "value": review_count,
            "threshold": "存量 > 5000 或 P90 等待 > 24 小时",
            "triggered": review_count > 5000 or p90_hours > 24,
            "detail": f"当前待审核 {review_count} 条，P90 等待 {p90_hours} 小时",
        }
    )

    poll_rows = await db.execute(
        select(WechatPollEvent.event_type, func.count())
        .where(WechatPollEvent.created_at >= now - timedelta(minutes=10))
        .group_by(WechatPollEvent.event_type)
    )
    poll_counts = {event_type: int(count) for event_type, count in poll_rows.all()}
    poll_total = sum(poll_counts.values())
    poll_failures = sum(
        poll_counts.get(key, 0) for key in ("timeout", "auth_invalid", "rate_limited")
    )
    poll_success_rate = (
        round((poll_total - poll_failures) / poll_total * 100, 2) if poll_total else None
    )
    result.append(
        {
            "rule_key": "wechat_poll_failure",
            "title": "微信轮询异常",
            "level": "critical",
            "channels": ["群机器人"],
            "owners": ["后端"],
            "value": poll_success_rate,
            "threshold": "成功率 < 95% 且样本 ≥ 5",
            "triggered": poll_total >= 5 and (1 - poll_failures / poll_total) < 0.95,
            "detail": (
                f"近 10 分钟事件 {poll_total} 条，失败 {poll_failures} 条"
                if poll_total
                else "近 10 分钟没有轮询事件"
            ),
        }
    )

    rate_limited_bots = int(
        await db.scalar(
            select(func.count(func.distinct(WechatPollEvent.bot_id))).where(
                WechatPollEvent.event_type == "rate_limited",
                WechatPollEvent.bot_id.is_not(None),
                WechatPollEvent.created_at >= now - timedelta(hours=1),
            )
        )
        or 0
    )
    result.append(
        {
            "rule_key": "rate_limited_burst",
            "title": "限流集中出现",
            "level": "warning",
            "channels": ["群机器人", "短信"],
            "owners": ["后端", "产品"],
            "value": rate_limited_bots,
            "threshold": "1 小时内 > 10 个 bot",
            "triggered": rate_limited_bots > 10,
            "detail": f"最近 1 小时 {rate_limited_bots} 个 bot 命中限流",
        }
    )

    circuit_models = int(
        await db.scalar(
            select(func.count())
            .select_from(ModelRegistry)
            .where(ModelRegistry.status == "circuit_open")
        )
        or 0
    )
    result.append(
        {
            "rule_key": "model_circuit_open",
            "title": "模型熔断",
            "level": "critical",
            "channels": ["短信"],
            "owners": ["算法", "后端"],
            "value": circuit_models,
            "threshold": "任一模型熔断",
            "triggered": circuit_models > 0,
            "detail": f"当前 {circuit_models} 个模型处于熔断状态",
        }
    )

    new_topics = int(
        await db.scalar(
            select(func.count())
            .select_from(Topic)
            .where(
                Topic.archived_at.is_(None),
                Topic.created_at >= now - timedelta(days=7),
            )
        )
        or 0
    )
    result.append(
        {
            "rule_key": "classification_growth",
            "title": "分类膨胀",
            "level": "warning",
            "channels": ["群机器人"],
            "owners": ["产品"],
            "value": new_topics,
            "threshold": "本周新增 > 10 个",
            "triggered": new_topics > 10,
            "detail": f"本周新增分类 {new_topics} 个",
        }
    )

    login_failures = int(
        await db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action == "admin.login",
                AuditLog.result == "failure",
                AuditLog.created_at >= now - timedelta(hours=1),
            )
        )
        or 0
    )
    result.append(
        {
            "rule_key": "admin_login_failure",
            "title": "后台登录异常",
            "level": "warning",
            "channels": ["短信"],
            "owners": ["管理员"],
            "value": login_failures,
            "threshold": "1 小时内失败 ≥ 5 次",
            "triggered": login_failures >= 5,
            "detail": f"最近 1 小时后台上登录失败 {login_failures} 次",
        }
    )

    return result


async def list_alerts(db: AsyncSession) -> dict:
    """规则状态 + 最近事件 + 值班表。"""
    await ensure_oncall(db)
    checks = await _rules(db)
    events = (
        await db.scalars(
            select(AlertEvent).order_by(AlertEvent.triggered_at.desc()).limit(50)
        )
    ).all()
    contacts = (
        await db.scalars(
            select(OncallContact)
            .where(OncallContact.active.is_(True))
            .order_by(OncallContact.escalation_order)
        )
    ).all()
    return {
        "checks": checks,
        "events": [
            {
                "alert_id": event.alert_id,
                "rule_key": event.rule_key,
                "level": event.level,
                "title": event.title,
                "detail": event.detail,
                "status": event.status,
                "triggered_at": event.triggered_at,
                "acknowledged_at": event.acknowledged_at,
                "acknowledged_by": event.acknowledged_by,
                "resolved_at": event.resolved_at,
            }
            for event in events
        ],
        "oncall": [
            {
                "contact_id": item.contact_id,
                "name": item.name,
                "role": item.role,
                "phone": item.phone,
                "email": item.email,
                "channel": item.channel,
                "escalation_order": item.escalation_order,
            }
            for item in contacts
        ],
    }


async def evaluate_and_record(db: AsyncSession) -> dict:
    """执行规则检查，并为新触发的规则写事件。

    去重逻辑：
    同一规则 1 小时内已经有未处理事件，就不再重复写。
    否则每 10 分钟跑一次，值班表会瞬间被同一条告警刷屏。
    """
    checks = await _rules(db)
    created = 0
    for check in checks:
        if not check["triggered"]:
            continue
        existing = await db.scalar(
            select(func.count())
            .select_from(AlertEvent)
            .where(
                AlertEvent.rule_key == check["rule_key"],
                AlertEvent.status != "resolved",
                AlertEvent.triggered_at >= utc_now() - timedelta(hours=1),
            )
        )
        if existing:
            continue
        db.add(
            AlertEvent(
                rule_key=check["rule_key"],
                level=check["level"],
                title=check["title"],
                detail=check["detail"],
            )
        )
        created += 1
    await db.commit()
    return {"created": created, "checks": checks}


async def acknowledge(db: AsyncSession, alert_id: int, operator: str) -> AlertEvent:
    """认领告警。"""
    event = await db.get(AlertEvent, alert_id)
    if event is None:
        raise AppError("ALERT_NOT_FOUND", "告警不存在", 404)
    if event.status == "resolved":
        raise AppError("ALERT_RESOLVED", "告警已解决", 409)
    event.status = "acknowledged"
    event.acknowledged_at = utc_now()
    event.acknowledged_by = operator
    await db.flush()
    return event


async def resolve(db: AsyncSession, alert_id: int) -> AlertEvent:
    """标记告警已解决。"""
    event = await db.get(AlertEvent, alert_id)
    if event is None:
        raise AppError("ALERT_NOT_FOUND", "告警不存在", 404)
    if event.status == "resolved":
        raise AppError("ALERT_RESOLVED", "告警已解决", 409)
    event.status = "resolved"
    event.resolved_at = utc_now()
    await db.flush()
    return event
