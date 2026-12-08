"""后台微信收件监控接口。

接口清单（前缀 /api/admin/v1/wechat）：
- GET /monitor   监控页全部数据

权限：所有后台角色都可以查看（产品、算法、客服、数据、管理员）。
这是只读页面，不涉及修改配置，没必要限制得过细；
后续 M6 的“改开关/改阈值”才需要按角色区分。
"""

from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import utc_now
from app.db.models_wechat import WechatBinding, WechatPollEvent
from app.db.redis import redis_client
from app.db.session import get_db
from app.modules.admin_auth.dependencies import require_roles
from app.modules.wechat import service
from app.modules.wechat.admin_schemas import (
    WechatFailureBucket,
    WechatHourlyHealth,
    WechatMonitorKpis,
    WechatMonitorResponse,
    WechatWorkerRow,
)

settings = get_settings()

admin_wechat_router = APIRouter(
    prefix=f"{settings.admin_api_prefix}/wechat",
    tags=["admin-wechat"],
)

# 后台角色全集。M1 定义在 admin_auth.service.ADMIN_ROLES，这里直接复用其取值。
ALL_ADMIN_ROLES = ("product", "algorithm", "support", "data", "admin")

# 状态对应的中文标签。限流不是独立状态，展示时覆盖为“限流中”。
STATUS_LABELS = {
    "qr_wait": "等待确认",
    "pin_wait": "待输入 PIN",
    "qr_expired": "二维码过期",
    "pending_verify": "待验证",
    "active": "收件正常",
    "expired": "需重新授权",
    "unbound": "未绑定",
}

# 失败原因的中文标签。
FAILURE_LABELS = {
    "auth_invalid": "授权失效",
    "rate_limited": "-14 限流",
    "timeout": "长轮询超时",
    "dedupe": "去重冲突",
}


@admin_wechat_router.get("/monitor", response_model=WechatMonitorResponse)
async def get_wechat_monitor(
    db: AsyncSession = Depends(get_db),
    _ctx=Depends(require_roles(*ALL_ADMIN_ROLES)),
) -> WechatMonitorResponse:
    """一次返回监控页需要的全部数据。

    为什么不在前端拼多个接口：
    监控页是“看一眼现状”的页面，多次请求会出现数据不同步
    （例如 KPI 显示限流 3 个，列表却只有 2 个），一次返回更好解释。
    """
    now = utc_now()

    # ===== 1. 各状态数量 =====
    status_rows = await db.execute(
        select(WechatBinding.status, func.count())
        .where(WechatBinding.status != "unbound")
        .group_by(WechatBinding.status)
    )
    counts = {status: count for status, count in status_rows.all()}

    rate_limited = await db.scalar(
        select(func.count()).where(
            WechatBinding.status.in_(("active", "pending_verify")),
            WechatBinding.rate_limited_until.is_not(None),
            WechatBinding.rate_limited_until > now,
        )
    )

    kpis = WechatMonitorKpis(
        bound_total=sum(counts.values()),
        active=counts.get("active", 0),
        pending_verify=counts.get("pending_verify", 0),
        expired=counts.get("expired", 0),
        rate_limited=rate_limited or 0,
        qr_wait=counts.get("qr_wait", 0),
        qr_expired=counts.get("qr_expired", 0),
    )

    # ===== 2. 近 12 小时轮询健康度 =====
    hourly_health: list[WechatHourlyHealth] = []
    total_success = 0
    total_failure = 0

    # 用 pipeline 一次取 12 个小时的计数，避免 12 次网络往返。
    #
    # Redis 不可用时不能让整个监控页 500：轮询统计只是“健康度图表”，
    # 绑定列表与失败分布来自数据库，照样有参考价值。
    # 所以这里单独兜底，Redis 挂了就把 12 个小时的计数留空，
    # 页面显示“暂无轮询数据”，并把原因写进响应里。
    hours = []
    for offset in range(11, -1, -1):
        hour_dt = (now - timedelta(hours=offset)).replace(
            minute=0, second=0, microsecond=0
        )
        hours.append(hour_dt)

    stats_list: list[dict] = []
    stats_unavailable = False
    try:
        pipe = redis_client.pipeline()
        for hour_dt in hours:
            pipe.hgetall(f"mo:wechat:poll_stats:{hour_dt:%Y%m%d%H}")
        stats_list = list(await pipe.execute())
    except Exception:  # noqa: BLE001  Redis 连接失败的具体异常类型随驱动版本变化
        stats_unavailable = True
        stats_list = [{} for _ in hours]

    for hour_dt, stats in zip(hours, stats_list, strict=True):
        success = int(stats.get("success", 0))
        failure = int(stats.get("failure", 0))
        attempts = success + failure
        total_success += success
        total_failure += failure
        hourly_health.append(
            WechatHourlyHealth(
                hour=hour_dt.strftime("%m-%d %H:00"),
                success=success,
                failure=failure,
                success_rate=round(success / attempts, 4) if attempts else None,
            )
        )

    overall_attempts = total_success + total_failure
    overall_success_rate = (
        round(total_success / overall_attempts, 4) if overall_attempts else None
    )

    # ===== 3. 近 7 天失败原因分布 =====
    week_ago = now - timedelta(days=7)
    failure_rows = await db.execute(
        select(WechatPollEvent.event_type, func.count())
        .where(
            WechatPollEvent.created_at >= week_ago,
            WechatPollEvent.event_type.in_(tuple(FAILURE_LABELS.keys())),
        )
        .group_by(WechatPollEvent.event_type)
    )
    failure_counts = [
        (event_type, count) for event_type, count in failure_rows.all()
    ]
    # 按数量从大到小，页面第一行就是最主要的原因。
    failure_counts.sort(key=lambda item: item[1], reverse=True)
    failure_total = sum(count for _, count in failure_counts)

    failure_distribution = [
        WechatFailureBucket(
            reason=event_type,
            label=FAILURE_LABELS.get(event_type, event_type),
            count=count,
            ratio=round(count / failure_total, 4) if failure_total else 0.0,
        )
        for event_type, count in failure_counts
    ]

    # ===== 4. Worker 与游标 =====
    binding_rows = await db.execute(
        select(WechatBinding)
        .where(WechatBinding.status != "unbound")
        .order_by(WechatBinding.last_poll_at.desc().nullslast())
        .limit(20)
    )
    bindings = list(binding_rows.scalars().all())

    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    dedupe_rows = await db.execute(
        select(WechatPollEvent.binding_id, func.count())
        .where(
            WechatPollEvent.created_at >= today_start,
            WechatPollEvent.event_type == "dedupe",
        )
        .group_by(WechatPollEvent.binding_id)
    )
    dedupe_counts = {
        binding_id: count for binding_id, count in dedupe_rows.all()
    }

    workers: list[WechatWorkerRow] = []
    for binding in bindings:
        is_rate_limited = (
            binding.rate_limited_until is not None
            and binding.rate_limited_until > now
        )
        lock_valid = (
            binding.poll_lock_until is not None and binding.poll_lock_until > now
        )
        # 游标提交延迟：最后一次轮询时间与最后一次提交游标时间的差。
        # 正常情况下两者同一个事务写入，差值接近 0。
        cursor_delay = None
        if binding.last_poll_at and binding.poll_cursor_at:
            delta = (binding.last_poll_at - binding.poll_cursor_at).total_seconds()
            cursor_delay = round(max(delta, 0.0), 1)

        workers.append(
            WechatWorkerRow(
                binding_id=str(binding.binding_id),
                bot_id=service.mask_bot_id(binding.bot_id) or "",
                status=binding.status,
                status_label="限流中" if is_rate_limited else STATUS_LABELS.get(
                    binding.status, binding.status
                ),
                lock_owner=binding.poll_worker_id if lock_valid else None,
                last_poll_at=binding.last_poll_at,
                cursor_delay_seconds=cursor_delay,
                dedupe_hits_today=dedupe_counts.get(binding.binding_id, 0),
            )
        )

    return WechatMonitorResponse(
        generated_at=now,
        kpis=kpis,
        overall_success_rate=overall_success_rate,
        hourly_health=hourly_health,
        failure_distribution=failure_distribution,
        workers=workers,
        stats_available=not stats_unavailable,
    )
