"""应用配置。

这个文件的作用：
1. 把所有配置项集中到一个类里，避免代码各处散落 os.getenv。
2. 从环境变量和 .env 文件读取值，并做类型转换。
3. 提供 get_settings() 缓存函数，整个进程只读一次配置。

为什么用 pydantic-settings：
- 它会在启动时校验类型。比如 DATABASE_URL 写错、端口写成文字，启动就会报错，
  而不是等到真正连接数据库时才失败。
- 它支持 .env 文件，本地开发不用每次手动 export 环境变量。
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# apps/api/app/core/config.py -> parents[2] 是 apps/api 目录。
# 这样无论从哪个目录启动，都能找到 apps/api/.env。
API_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """服务端全部配置项。

    字段名会自动映射到环境变量：
    - app_name        <-> APP_NAME
    - database_url    <-> DATABASE_URL
    Pydantic 默认不区分大小写，所以大写环境变量可以正常读取。
    """

    model_config = SettingsConfigDict(
        env_file=API_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # 基础信息
    app_name: str = "message-organizer-api"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = True

    # 接口前缀
    api_v1_prefix: str = "/api/v1"
    admin_api_prefix: str = "/api/admin/v1"

    # 基础设施连接地址
    database_url: str = (
        "postgresql+psycopg://message_organizer:message_organizer_dev"
        "@localhost:5432/message_organizer"
    )
    redis_url: str = "redis://localhost:6379/0"

    # 允许跨域访问的前端地址。
    # 用字符串而不是列表，是为了在 .env 里写起来简单；读取时再拆成列表。
    cors_origins: str = "http://localhost:5173"

    # 日志级别
    log_level: str = "INFO"

    # ===== 安全相关（M1 账号与会话）=====
    # 服务器专用密钥，用于给“会话令牌、验证码”等敏感值加一道保险。
    # 数据库里只存哈希，哈希时混入这个密钥：即使数据库泄露，攻击者也无法离线穷举。
    # 真实环境必须通过环境变量覆盖，不能使用默认值。
    security_pepper: str = "dev-only-pepper-change-me"

    # 移动端登录会话有效期（天）。PRD 2.12.12：180 天免登录，到期后必须重新登录。
    user_session_ttl_days: int = 180
    # 同一用户最多保留多少个有效会话；超过时撤销最早的一个。
    max_user_sessions: int = 5

    # 邮箱验证码：有效期、最多尝试次数、同一邮箱发送冷却秒数。
    login_code_ttl_minutes: int = 10
    login_code_max_attempts: int = 5
    login_code_cooldown_seconds: int = 60
    # 同一邮箱 24 小时最多发 10 次；同一 IP 24 小时最多发 50 次（PRD 2.12.4）。
    login_code_email_daily_limit: int = 10
    login_code_ip_daily_limit: int = 50

    # 滑块验证：凭证有效期与允许的像素误差（PRD：误差 ≤ 5px 视为通过）。
    captcha_ttl_minutes: int = 5
    captcha_tolerance_px: int = 5
    # 开发环境可以把滑块答案固定成某个横坐标，方便自动化测试；生产必须为空。
    captcha_dev_answer_x: int | None = None

    # 邮件发送方式：console 只把验证码打印到服务日志（开发用）；smtp 真正发邮件。
    # 本地开发推荐 smtp + Mailpit，邮件界面在 http://localhost:8025。
    email_delivery: str = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    # 发件人显示地址，必须符合邮箱格式。
    email_from: str = "no-reply@message-organizer.local"

    # 后台管理员：会话有效期、连续失败锁定策略。
    admin_session_ttl_hours: int = 12
    admin_login_max_failures: int = 5
    admin_lock_minutes: int = 15
    # 验证器应用里显示的名称。
    totp_issuer: str = "个人文档助手后台"

    # ===== 微信收件（M2）=====
    # 微信平台适配器的实现方式：
    # - fake：本地模拟。没有真实的 ClawBot 账号时，用 Redis 模拟扫码确认与消息投递，
    #   开发和自动化测试都靠它，不产生任何外部网络请求。
    # - clawbot：腾讯 ClawBot 的真实适配器。当前协议细节仍在核验，代码保留骨架。
    wechat_adapter: str = "fake"
    # 二维码有效期（秒）。官方有效期待核验，原型按 5 分钟处理。
    wechat_qr_ttl_seconds: int = 300
    # 测试消息等待上限（分钟）。超过后状态仍是待验证，只给用户排障提示，不自动解绑。
    wechat_verify_timeout_minutes: int = 30
    # 服务端轮询间隔（秒）。真实 ClawBot 由响应里的 longpolling_timeout_ms 决定，
    # 这里只控制“多久检查一次哪些绑定需要被轮询”。
    wechat_poll_interval_seconds: float = 2.0
    # 一次轮询最多处理多少条消息，防止单批过大占满内存。
    wechat_poll_batch_size: int = 50
    # 每个 bot 的分布式锁有效期（秒）。worker 崩溃后锁自动过期，其他 worker 可以接手。
    wechat_poll_lock_ttl_seconds: int = 60
    # 连续失败达到 3 次后的退避时间（秒），与官方协议一致。
    wechat_poll_backoff_seconds: int = 30
    # 命中 -14 限流后的暂停时间（分钟）。官方协议为 1 小时。
    wechat_rate_limit_minutes: int = 60
    # worker 标识。为空时启动时自动生成（主机名 + 进程号 + 随机串），
    # 后台“Worker 与游标”表格里显示这个值。
    wechat_worker_id: str = ""
    # 是否启动后台轮询任务。自动化测试或只想调前端时可以关掉。
    wechat_poller_enabled: bool = True
    # 附件在本机的保存目录。相对路径以 apps/api 为基准。
    wechat_storage_dir: str = "var/wechat_attachments"
    # 开发调试开关：允许调用“模拟微信确认 / 模拟收消息 / 模拟授权失效”接口。
    # 生产环境即使写成 true，也会被 is_production 强制关闭，避免调试入口泄露。
    wechat_dev_tools: bool = True

    # ===== 账号注销冷静期 =====
    # 管理员删除账号、云端数据物理清除完成之后，同一个邮箱要等多少天才能重新注册。
    # 规则：满这个天数后重新注册，是一个全新的空账号，不继承任何旧数据。
    # 为什么要有冷静期而不是删完立刻能注册：
    # 1. 防止误删后立刻被他人用同一邮箱抢注，给原主人留出申诉追回的时间；
    # 2. 删除通常由管理员操作，留一段缓冲能让用户在被删除时仍然找到客服。
    # 为什么做成配置而不是写死 7：
    # 测试里需要把天数调成 0，否则测试要傻等一周；
    # 不同租户/环境也可能有不同的合规要求。
    re_register_cooldown_days: int = 7

    # ===== 生产部署（M7）=====
    # 是否在启动时执行生产环境安全门禁。
    # 默认开启；只有在单元测试里需要构造“故意不合规”的配置对象时才临时关闭。
    enforce_production_checks: bool = True
    # 反向代理（Nginx）转发的真实客户端 IP 头。
    # 服务本身不信任这个头，只有部署在 Nginx 后面且 Nginx 会覆盖它时才有效。
    # 作用：记录日志、限流时能拿到真实 IP，而不是 Nginx 的容器地址。
    trust_proxy_headers: bool = True
    # 是否暴露 /metrics 监控指标接口（Prometheus 抓取）。
    # 有它才能画请求量、耗时曲线、做报警；但如果直接暴露在公网，
    # 会把接口名和业务量泄露出去。生产建议在 Nginx 层限制只允许内网访问。
    metrics_enabled: bool = True

    # ===== AI 归类（M3）=====
    # 是否启动后台归类 Worker。关闭后消息会停留在 pending_ai，
    # 适合只想调前端、不想产生 AI 运行记录的场合。
    ai_worker_enabled: bool = True

    @property
    def wechat_dev_tools_enabled(self) -> bool:
        """调试接口是否真正可用。

        三个条件同时满足才开放：
        1. 配置里打开了 wechat_dev_tools；
        2. 当前不是生产环境；
        3. 使用的是 fake 适配器（真实适配器不需要模拟事件）。
        """
        return (
            self.wechat_dev_tools
            and not self.is_production
            and self.wechat_adapter == "fake"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        """把逗号分隔的跨域地址拆成列表，并去掉空白项。"""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        """判断是否生产环境，后续用于关闭调试文档、加强安全策略。

        用 normalize_environment 统一大小写与别名：
        如果 ENVIRONMENT 写成 "PROD"，直接比较字符串会判断成“不是生产”，
        调试文档、调试接口就会在生产被放开。
        """
        from app.core.production import normalize_environment

        return normalize_environment(self.environment) == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回全局唯一的配置对象。

    lru_cache 的作用是缓存函数结果：第一次调用读取 .env 并校验，
    之后直接返回同一个对象，避免每次请求都读文件。
    测试时如果需要换配置，可以调用 get_settings.cache_clear()。
    """
    return Settings()
