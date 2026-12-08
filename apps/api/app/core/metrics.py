"""Prometheus 指标。

名词解释：
- Prometheus（普罗米修斯）：开源的监控系统。它不等待应用推数据，而是
  每隔一段时间主动请求应用的 /metrics 接口，把指标“拉”走存起来。
- 指标（metric）：一个带名字的数值，例如 http_requests_total 表示“累计请求数”。
- 计数器（Counter）：只增不减的数，适合统计“次数”。
- 仪表（Gauge）：可增可减的数，适合统计“当前有多少”。
- 直方图（Histogram）：把数值按区间分桶统计，适合统计“耗时分布”，
  能算出 P50 / P95 / P99 这样的分位数。

为什么用这种方式暴露指标：
监控系统只需要一个 HTTP 接口 + 约定好的文本格式，
不需要在应用里引入额外的客户端、推送通道。
这也是业界最常见的做法（另一种是 OpenTelemetry，功能更全但部署更重）。
"""

from prometheus_client import Counter, Gauge, Histogram

# 请求总数。标签（label）用来区分维度：
# method=GET、path=/api/v1/messages、status=200 各算一个独立的计数。
# 为什么用“路由模板”而不是真实路径：
# 真实路径里的 ID（/users/123、/users/456）会让每个用户都产生一个新的时间序列，
# 数量会随着用户增长无限膨胀。用 FastAPI 的 route.path（/users/{user_id}）可以避免。
REQUEST_TOTAL = Counter(
    "http_requests_total",
    "HTTP 请求总数",
    ["method", "path", "status"],
)

# 请求耗时直方图，单位秒。
# buckets 是耗时区间：超过最大的 5 秒都落进 +Inf 桶。
REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP 请求耗时（秒）",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)

# 后台任务执行情况：成功 / 失败。用于判断“定时任务是不是一直失败”。
JOB_RUNS = Counter(
    "background_job_runs_total",
    "后台任务执行次数",
    ["job", "result"],
)

# 队列积压：AI 归类队列里还有多少条待处理。
# 用仪表而不是计数器：积压数量会降下去，只增不减的计数器表达不了。
AI_QUEUE_BACKLOG = Gauge(
    "ai_queue_backlog",
    "等待 AI 归类的消息数量",
)
