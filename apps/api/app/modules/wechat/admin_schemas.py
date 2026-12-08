"""后台“微信收件监控”接口的响应结构。

页面原型包含四块：
1. 顶部 KPI：已绑定 bot、收件正常、待验证、需重新授权、限流中；
2. 长轮询健康度：按小时的成功率柱状图；
3. 失败原因分布：授权失效 / -14 限流 / 长轮询超时 / 去重冲突；
4. Worker 与游标表格：每个 bot 的状态、锁持有者、最后心跳、游标提交延迟、今日去重命中。
"""

from datetime import datetime

from pydantic import BaseModel


class WechatMonitorKpis(BaseModel):
    """页面顶部的五个数字。"""

    bound_total: int
    active: int
    pending_verify: int
    expired: int
    rate_limited: int
    qr_wait: int
    qr_expired: int


class WechatHourlyHealth(BaseModel):
    """一个小时的轮询健康度。

    success_rate 为空表示该小时没有任何轮询记录（例如服务刚启动）。
    前端把空值画成灰色空柱，而不是 0%，避免误导。
    """

    hour: str
    success: int
    failure: int
    success_rate: float | None


class WechatFailureBucket(BaseModel):
    """失败原因分布的一行。"""

    reason: str
    label: str
    count: int
    ratio: float


class WechatWorkerRow(BaseModel):
    """Worker 与游标表格的一行。"""

    binding_id: str
    bot_id: str
    status: str
    status_label: str
    lock_owner: str | None
    last_poll_at: datetime | None
    cursor_delay_seconds: float | None
    dedupe_hits_today: int


class WechatMonitorResponse(BaseModel):
    """整个监控页的数据。一次请求返回，避免前端拼多个接口。"""

    generated_at: datetime
    kpis: WechatMonitorKpis
    overall_success_rate: float | None
    hourly_health: list[WechatHourlyHealth]
    failure_distribution: list[WechatFailureBucket]
    workers: list[WechatWorkerRow]
    # 统计来源是否可用。Redis 不可用时为 False，此时 hourly_health 全为 0，
    # 前端据此显示“轮询统计暂不可用”，而不是把 0 当成“真的没有轮询”。
    stats_available: bool = True
