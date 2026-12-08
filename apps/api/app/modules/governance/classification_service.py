"""分类治理的查询与操作逻辑。

分类治理回答业务方三个问题：
1. 现在到底有哪些分类？（列表 + 总览）
2. 哪些分类在膨胀、命名混乱、没人用？（预警 + 建议）
3. 能不能合并、归档？（写操作 + 审计）

数据边界：
分类名、分类来源、消息条数属于云端数据，后台可以看；
本机新增消息不上云，因此“消息条数”只统计微信来源。
"""

import uuid
from datetime import timedelta

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models import User
from app.db.models_ai import AiRun
from app.db.models_content import Topic
from app.db.models_wechat import WechatMessage
from app.modules.admin_utils import mask_email, percent

# 一周新增超过这个数量，触发“分类膨胀”预警（PRD 第 20 章）。
WEEKLY_NEW_TOPIC_THRESHOLD = 10
# 单个分类的消息占比超过这个比例，说明分类粒度过粗。
TOPIC_SHARE_THRESHOLD = 0.20


def _decision_total_expr():
    """人工决定总数：decision 不为空即算一次决定。"""
    return case((WechatMessage.decision.is_not(None), 1), else_=0)


def _corrected_expr():
    """改判数：人工决定不是“采纳 AI 建议”。

    改选已有分类、新建分类、不归类，都说明 AI 原来的建议没有被直接接受。
    """
    return case(
        (
            WechatMessage.decision.in_(("reselect", "new_topic", "ignore")),
            1,
        ),
        else_=0,
    )


def _topic_query(*, q: str | None, origin: str | None, status: str | None):
    """构造分类聚合查询。

    一条分类要展示：
    - 消息条数（微信来源）；
    - 近 7 天新增消息；
    - 人工决定数与改判率；
    - 平均置信度。

    用 LEFT JOIN 而不是 INNER JOIN：
    没有任何消息的新分类也要出现在列表里，否则“空分类”永远看不到。
    """
    week_ago = utc_now() - timedelta(days=7)
    stmt = (
        select(
            Topic.topic_id,
            Topic.name,
            Topic.origin,
            Topic.created_at,
            Topic.archived_at,
            User.email,
            func.count(WechatMessage.message_id).label("message_count"),
            func.count(
                case((WechatMessage.occurred_at >= week_ago, 1))
            ).label("new_7d"),
            func.avg(WechatMessage.ai_confidence).label("avg_confidence"),
            func.coalesce(func.sum(_decision_total_expr()), 0).label("decision_total"),
            func.coalesce(func.sum(_corrected_expr()), 0).label("corrected_total"),
        )
        .select_from(Topic)
        .outerjoin(WechatMessage, WechatMessage.topic_id == Topic.topic_id)
        .outerjoin(User, User.user_id == Topic.user_id)
        .group_by(
            Topic.topic_id,
            Topic.name,
            Topic.origin,
            Topic.created_at,
            Topic.archived_at,
            User.email,
        )
    )
    if q:
        stmt = stmt.where(Topic.name.ilike(f"%{q.strip()}%"))
    if origin in {"ai", "manual"}:
        stmt = stmt.where(Topic.origin == origin)
    if status == "archived":
        stmt = stmt.where(Topic.archived_at.is_not(None))
    elif status != "all":
        stmt = stmt.where(Topic.archived_at.is_(None))
    return stmt


def _topic_row(row) -> dict:
    """把数据库行转成前端结构。"""
    message_count = int(row.message_count or 0)
    decision_total = int(row.decision_total or 0)
    corrected_total = int(row.corrected_total or 0)
    return {
        "topic_id": str(row.topic_id),
        "name": row.name,
        "origin": row.origin,
        "owner_email": mask_email(row.email),
        "message_count": message_count,
        "new_7d": int(row.new_7d or 0),
        "avg_confidence": (
            round(float(row.avg_confidence), 4)
            if row.avg_confidence is not None
            else None
        ),
        "decision_total": decision_total,
        "corrected_total": corrected_total,
        "correction_rate": (
            round(corrected_total / decision_total, 4) if decision_total else None
        ),
        "created_at": row.created_at,
        "archived_at": row.archived_at,
    }


async def list_topics(
    db: AsyncSession,
    *,
    q: str | None,
    origin: str | None,
    status: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict], int]:
    """分页查询分类列表。"""
    base = _topic_query(q=q, origin=origin, status=status)
    # 总数不能直接 count(*) 子查询里的聚合结果，所以用同一套筛选条件单独数分类行。
    count_stmt = select(func.count()).select_from(Topic)
    if q:
        count_stmt = count_stmt.where(Topic.name.ilike(f"%{q.strip()}%"))
    if origin in {"ai", "manual"}:
        count_stmt = count_stmt.where(Topic.origin == origin)
    if status == "archived":
        count_stmt = count_stmt.where(Topic.archived_at.is_not(None))
    elif status != "all":
        count_stmt = count_stmt.where(Topic.archived_at.is_(None))
    total = int(await db.scalar(count_stmt) or 0)

    stmt = (
        base.order_by(func.count(WechatMessage.message_id).desc(), Topic.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    return [_topic_row(row) for row in rows], total


async def overview(db: AsyncSession) -> dict:
    """分类总览：总数、本周新增、AI 建类占比、空分类数。"""
    week_ago = utc_now() - timedelta(days=7)
    active_filter = Topic.archived_at.is_(None)

    total = int(
        await db.scalar(select(func.count()).select_from(Topic).where(active_filter)) or 0
    )
    new_this_week = int(
        await db.scalar(
            select(func.count())
            .select_from(Topic)
            .where(active_filter, Topic.created_at >= week_ago)
        )
        or 0
    )
    ai_count = int(
        await db.scalar(
            select(func.count())
            .select_from(Topic)
            .where(active_filter, Topic.origin == "ai")
        )
        or 0
    )
    topics_with_messages = select(WechatMessage.topic_id).where(
        WechatMessage.topic_id.is_not(None)
    )
    empty_count = int(
        await db.scalar(
            select(func.count())
            .select_from(Topic)
            .where(active_filter, Topic.topic_id.not_in(topics_with_messages))
        )
        or 0
    )
    total_messages = int(
        await db.scalar(select(func.count()).select_from(WechatMessage)) or 0
    )

    return {
        "total": total,
        "new_this_week": new_this_week,
        "ai_count": ai_count,
        "ai_ratio": percent(ai_count, total),
        "empty_count": empty_count,
        "total_messages": total_messages,
        "weekly_new_threshold": WEEKLY_NEW_TOPIC_THRESHOLD,
        "topic_share_threshold": TOPIC_SHARE_THRESHOLD,
    }


async def growth(db: AsyncSession, days: int = 30) -> dict:
    """近 N 天分类数增长曲线。

    返回每天的“新增数”和“累计数”。
    累计数从统计窗口之前已有的分类开始算，否则曲线会从 0 开始，误导读者。
    """
    now = utc_now()
    start = (now - timedelta(days=days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    before_count = int(
        await db.scalar(
            select(func.count())
            .select_from(Topic)
            .where(Topic.archived_at.is_(None), Topic.created_at < start)
        )
        or 0
    )
    rows = (
        await db.execute(
            select(func.date(Topic.created_at).label("day"), func.count())
            .where(Topic.archived_at.is_(None), Topic.created_at >= start)
            .group_by(func.date(Topic.created_at))
            .order_by(func.date(Topic.created_at))
        )
    ).all()
    daily = {str(day): int(count) for day, count in rows}

    cumulative = before_count
    series = []
    for offset in range(days):
        day = (start + timedelta(days=offset)).date().isoformat()
        created = daily.get(day, 0)
        cumulative += created
        series.append({"date": day, "created": created, "total": cumulative})

    return {"days": days, "series": series}


def _levenshtein(left: str, right: str) -> int:
    """计算两个字符串的编辑距离。

    编辑距离 = 最少需要增、删、改多少个字符才能把 A 变成 B。
    这里只用于分类名相似度判断，数据量很小（每页最多几千个分类），
    所以用最直观的动态规划实现，不引入额外依赖。
    """
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, start=1):
        current = [i]
        for j, right_char in enumerate(right, start=1):
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            replace = previous[j - 1] + (left_char != right_char)
            current.append(min(insert, delete, replace))
        previous = current
    return previous[-1]


async def suggestions(db: AsyncSession) -> dict:
    """命名问题、合并建议、孤儿分类。

    计算范围限制在最近 2000 个未归档分类：
    两两比较是 O(n²)，分类数上万时会明显变慢；
    2000 个足够覆盖内测规模，也避免打开页面就卡住。
    """
    rows = (
        await db.execute(
            select(
                Topic.topic_id,
                Topic.user_id,
                Topic.name,
                Topic.origin,
                Topic.created_at,
                User.email,
            )
            .join(User, User.user_id == Topic.user_id)
            .where(Topic.archived_at.is_(None))
            .order_by(Topic.created_at.desc())
            .limit(1000)
        )
    ).all()

    # 每个分类的消息数：单独聚合一次，避免和上面的明细查询混在一起。
    message_counts = {
        topic_id: int(count)
        for topic_id, count in (
            await db.execute(
                select(WechatMessage.topic_id, func.count())
                .where(WechatMessage.topic_id.is_not(None))
                .group_by(WechatMessage.topic_id)
            )
        ).all()
    }

    by_user: dict[uuid.UUID, list] = {}
    for row in rows:
        by_user.setdefault(row.user_id, []).append(row)

    naming_issues = []
    merge_suggestions: list[dict] = []
    for topics in by_user.values():
        # 单个用户最多比较 200 个分类，避免一个重度用户拖慢整页。
        topics = topics[:200]
        for topic in topics:
            if len(topic.name) > 20:
                naming_issues.append(
                    {
                        "topic_id": str(topic.topic_id),
                        "name": topic.name,
                        "owner_email": mask_email(topic.email),
                        "reason": "名称超过 20 个字符，阅读和展示都会困难",
                    }
                )
            elif any(char in topic.name for char in "[]【】()（）/\\|、，,.#"):
                naming_issues.append(
                    {
                        "topic_id": str(topic.topic_id),
                        "name": topic.name,
                        "owner_email": mask_email(topic.email),
                        "reason": "名称包含特殊字符，可能是自动建类时截断产生的",
                    }
                )
        for index, left in enumerate(topics):
            if len(merge_suggestions) >= 50:
                break
            for right in topics[index + 1 :]:
                if len(merge_suggestions) >= 50:
                    break
                # 编辑距离 ≤ 2 的两个字符串，长度最多差 2。
                # 先做长度过滤，可以省掉大量不必要的动态规划计算。
                if abs(len(left.name) - len(right.name)) > 2:
                    continue
                if left.name == right.name:
                    continue
                if _levenshtein(left.name, right.name) <= 2:
                    merge_suggestions.append(
                        {
                            "source_topic_id": str(left.topic_id),
                            "source_name": left.name,
                            "target_topic_id": str(right.topic_id),
                            "target_name": right.name,
                            "owner_email": mask_email(left.email),
                            "reason": "名称编辑距离不超过 2，疑似同义分类",
                        }
                    )

    orphans = [
        {
            "topic_id": str(row.topic_id),
            "name": row.name,
            "owner_email": mask_email(row.email),
            "created_at": row.created_at,
        }
        for row in rows
        if message_counts.get(row.topic_id, 0) == 0
    ]

    # 合并建议最多返回 50 条，避免页面一次性渲染过多内容。
    return {
        "naming_issues": naming_issues[:50],
        "merge_suggestions": merge_suggestions[:50],
        "orphans": orphans[:100],
        "scanned_topics": len(rows),
    }


async def warnings(db: AsyncSession) -> list[dict]:
    """生成分类治理页顶部的预警。

    预警只在打开页面时实时计算，不落库；
    需要留痕的告警由定时任务写入 alert_events。
    """
    now = utc_now()
    week_ago = now - timedelta(days=7)
    result: list[dict] = []

    new_this_week = int(
        await db.scalar(
            select(func.count())
            .select_from(Topic)
            .where(Topic.archived_at.is_(None), Topic.created_at >= week_ago)
        )
        or 0
    )
    if new_this_week > WEEKLY_NEW_TOPIC_THRESHOLD:
        result.append(
            {
                "type": "classification_growth",
                "level": "warning",
                "title": f"本周新增 {new_this_week} 个分类，超过阈值 {WEEKLY_NEW_TOPIC_THRESHOLD}",
                "detail": "建议检查 AI 自动建类开关，或调高自动建类阈值。",
                "quick_action": "disable_auto_new_topic",
            }
        )

    total_messages = int(
        await db.scalar(select(func.count()).select_from(WechatMessage)) or 0
    )
    if total_messages:
        top_rows = (
            await db.execute(
                select(Topic.topic_id, Topic.name, func.count(WechatMessage.message_id))
                .join(WechatMessage, WechatMessage.topic_id == Topic.topic_id)
                .where(Topic.archived_at.is_(None))
                .group_by(Topic.topic_id, Topic.name)
                .order_by(func.count(WechatMessage.message_id).desc())
                .limit(3)
            )
        ).all()
        for topic_id, name, count in top_rows:
            share = count / total_messages
            if share > TOPIC_SHARE_THRESHOLD:
                result.append(
                    {
                        "type": "topic_share",
                        "level": "info",
                        "title": f"分类「{name}」占全部消息的 {share * 100:.1f}%",
                        "detail": "单个分类占比过高，可能粒度过粗，建议拆分或调整归类 Prompt。",
                        "topic_id": str(topic_id),
                    }
                )
    return result


async def merge_topics(
    db: AsyncSession,
    *,
    source_topic_id: uuid.UUID,
    target_topic_id: uuid.UUID,
) -> dict:
    """把源分类合并到目标分类。

    合并步骤：
    1. 校验两个分类存在、属于同一用户、不是同一个；
    2. 把消息、AI 建议、运行记录里的源分类改成目标分类；
    3. 归档源分类，保留行以便追溯；
    4. 由路由层写审计。

    为什么要求同一用户：
    分类是用户私有数据，把 A 用户的分类合并到 B 用户会泄露和串数据。
    """
    if source_topic_id == target_topic_id:
        raise AppError("TOPIC_MERGE_SELF", "不能把分类合并到自己", 400)
    source = await db.get(Topic, source_topic_id)
    target = await db.get(Topic, target_topic_id)
    if source is None or target is None:
        raise AppError("TOPIC_NOT_FOUND", "分类不存在", 404)
    if source.archived_at is not None or target.archived_at is not None:
        raise AppError("TOPIC_ARCHIVED", "已归档分类不能合并", 409)
    if source.user_id != target.user_id:
        raise AppError("TOPIC_MERGE_CROSS_USER", "不能跨用户合并分类", 403)

    from sqlalchemy import update

    messages_moved = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.topic_id == source_topic_id)
        )
        or 0
    )
    await db.execute(
        update(WechatMessage)
        .where(WechatMessage.topic_id == source_topic_id)
        .values(topic_id=target_topic_id)
    )
    await db.execute(
        update(WechatMessage)
        .where(WechatMessage.suggested_topic_id == source_topic_id)
        .values(suggested_topic_id=target_topic_id)
    )
    await db.execute(
        update(AiRun)
        .where(AiRun.result_topic_id == source_topic_id)
        .values(result_topic_id=target_topic_id)
    )
    source.archived_at = utc_now()
    await db.commit()
    return {
        "source_topic_id": str(source_topic_id),
        "source_name": source.name,
        "target_topic_id": str(target_topic_id),
        "target_name": target.name,
        "messages_moved": messages_moved,
    }


async def archive_topic(db: AsyncSession, topic_id: uuid.UUID) -> dict:
    """归档一个分类。

    只允许归档没有消息的分类（孤儿分类）。
    有消息的分类应该走“合并”，否则消息会失去归属。
    """
    topic = await db.get(Topic, topic_id)
    if topic is None:
        raise AppError("TOPIC_NOT_FOUND", "分类不存在", 404)
    if topic.archived_at is not None:
        raise AppError("TOPIC_ARCHIVED", "分类已归档", 409)
    count = int(
        await db.scalar(
            select(func.count())
            .select_from(WechatMessage)
            .where(WechatMessage.topic_id == topic_id)
        )
        or 0
    )
    if count > 0:
        raise AppError(
            "TOPIC_NOT_EMPTY",
            "该分类下仍有消息，请先合并到其他分类",
            409,
        )
    topic.archived_at = utc_now()
    await db.commit()
    return {"topic_id": str(topic_id), "name": topic.name}


async def archive_orphans(db: AsyncSession) -> dict:
    """批量归档所有孤儿分类。"""
    from sqlalchemy import update

    topics_with_messages = select(WechatMessage.topic_id).where(
        WechatMessage.topic_id.is_not(None)
    )
    result = await db.execute(
        update(Topic)
        .where(
            Topic.archived_at.is_(None),
            Topic.topic_id.not_in(topics_with_messages),
        )
        .values(archived_at=utc_now())
        .returning(Topic.topic_id, Topic.name)
    )
    rows = result.all()
    await db.commit()
    return {
        "archived_count": len(rows),
        "items": [{"topic_id": str(topic_id), "name": name} for topic_id, name in rows],
    }


async def export_rows(db: AsyncSession) -> list[list]:
    """导出分类治理数据（最多 10000 行）。"""
    items, _total = await list_topics(
        db, q=None, origin=None, status="all", limit=10000, offset=0
    )
    rows = []
    for item in items:
        rows.append(
            [
                item["name"],
                "AI" if item["origin"] == "ai" else "人工",
                item["message_count"],
                item["new_7d"],
                item["avg_confidence"],
                item["correction_rate"],
                "已归档" if item["archived_at"] else "正常",
                item["owner_email"],
                item["created_at"],
            ]
        )
    return rows
