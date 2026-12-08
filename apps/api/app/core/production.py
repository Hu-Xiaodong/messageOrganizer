"""生产环境安全门禁。

这个文件解决的问题：
配置类（app/core/config.py）只负责“把环境变量读进内存并转成正确的类型”，
它不知道“这个值在生产环境是否安全”。比如 SECURITY_PEPPER 还停留在默认值，
本地开发完全没问题，但生产环境一旦用上默认值，
数据库泄露后攻击者可以直接离线穷举会话令牌。

所以把“生产环境的额外硬性检查”单独放一个文件，在应用启动时执行一次：
- 检查不通过 → 直接抛异常，进程起不来。
  这是刻意的设计：宁可服务起不来，也不要带着不安全的配置对外提供服务。
  （业界叫 fail-fast，快速失败。与之相对的是“先跑起来再说”，
   那样问题会拖到出事那一刻才暴露。）

为什么不用“启动后打一条告警日志”：
日志很容易被忽略，而被忽略的安全告警等于没有。
"""

import sys
from dataclasses import dataclass

from app.core.config import Settings

# 允许的部署环境取值。写错成 "Production "（带空格）之类的问题，
# 会让 is_production 判断失效、门禁被绕过，所以在校验里统一收敛。
ENVIRONMENT_ALIASES = {
    "prod": "production",
    "production": "production",
    "dev": "development",
    "development": "development",
    "test": "test",
}

# 本地开发用的默认密钥。生产环境出现这些值一律拒绝启动。
DEV_DEFAULT_SECRETS = {
    "dev-only-pepper-change-me",
    "change-me",
    "changeme",
    "secret",
    "password",
}

# 生产环境必须显式指定的字段。这些项一旦沿用默认值，
# 要么连不上容器里的数据库，要么把调试入口暴露给公网。
PRODUCTION_REQUIRED_OVERRIDES = (
    "database_url",
    "redis_url",
    "security_pepper",
    "cors_origins",
    "email_from",
)


@dataclass(frozen=True)
class ConfigProblem:
    """一条配置问题。

    field：出问题的配置项名（和 Settings 字段名一致，方便定位）。
    reason：给人看的中文原因，说明“为什么这样不行”。
    """

    field: str
    reason: str


def normalize_environment(value: str) -> str:
    """把环境名统一成标准写法。

    为什么需要：
    代码里大量判断 `settings.is_production`，判断依据是字符串比较。
    如果有人把 ENVIRONMENT 写成 "PROD" 或 " production "，
    判断就会失效，门禁被绕过。这里统一收敛后，判断才可靠。
    """
    key = value.strip().lower()
    return ENVIRONMENT_ALIASES.get(key, key)


def collect_problems(settings: Settings) -> list[ConfigProblem]:
    """收集所有配置问题；没问题时返回空列表。

    拆成“收集”而不是“发现就抛”，是为了把一次配置里的多个问题
    一次性全部告诉运维，而不是改一个、重启、再发现下一个。
    """
    problems: list[ConfigProblem] = []

    environment = normalize_environment(settings.environment)
    if environment not in ENVIRONMENT_ALIASES.values():
        problems.append(
            ConfigProblem(
                field="environment",
                reason=f"ENVIRONMENT 的取值 {settings.environment!r} 不认识，"
                "只能是 development / test / production",
            )
        )

    is_production = environment == "production"

    if is_production:
        # 1. 生产必须显式指定关键连接地址，不能靠默认值。
        default_values = Settings.model_fields
        for field_name in PRODUCTION_REQUIRED_OVERRIDES:
            value = getattr(settings, field_name)
            default = default_values[field_name].default
            if value == default:
                problems.append(
                    ConfigProblem(
                        field=field_name,
                        reason="生产环境不能沿用默认值，必须通过环境变量显式配置",
                    )
                )

        # 2. 密钥强度：太短容易被穷举，默认值必须换掉。
        pepper = settings.security_pepper
        if pepper.lower() in DEV_DEFAULT_SECRETS:
            problems.append(
                ConfigProblem(
                    field="security_pepper",
                    reason="仍是开发默认值，生产环境必须换成随机长字符串",
                )
            )
        elif len(pepper) < 32:
            problems.append(
                ConfigProblem(
                    field="security_pepper",
                    reason=f"长度只有 {len(pepper)} 位，建议至少 32 位随机字符",
                )
            )

        # 3. 调试相关的配置在生产必须关闭或清空。
        if settings.debug:
            problems.append(
                ConfigProblem(field="debug", reason="生产环境必须关闭 DEBUG")
            )
        if settings.captcha_dev_answer_x is not None:
            problems.append(
                ConfigProblem(
                    field="captcha_dev_answer_x",
                    reason="这个配置会把滑块答案固定下来，生产环境必须留空",
                )
            )
        if settings.wechat_dev_tools:
            problems.append(
                ConfigProblem(
                    field="wechat_dev_tools",
                    reason="模拟微信事件的调试接口在生产环境必须关闭",
                )
            )
        if settings.email_delivery != "smtp":
            problems.append(
                ConfigProblem(
                    field="email_delivery",
                    reason="生产环境必须用 smtp 真正发信；console 模式会把验证码打进日志",
                )
            )

        # 4. 跨域地址不能还是本地开发地址。
        local_hosts = ("localhost", "127.0.0.1")
        if any(host in settings.cors_origins for host in local_hosts):
            problems.append(
                ConfigProblem(
                    field="cors_origins",
                    reason="仍是本地开发地址，生产环境应填写真实后台域名",
                )
            )

    # 所有环境都需要检查：连接地址的格式是错的，启动也应该直接失败。
    if "psycopg" not in settings.database_url:
        problems.append(
            ConfigProblem(
                field="database_url",
                reason="缺少 psycopg 驱动标记，异步连接需要 postgresql+psycopg:// 开头",
            )
        )
    if not settings.redis_url.startswith(("redis://", "rediss://")):
        problems.append(
            ConfigProblem(field="redis_url", reason="必须是以 redis:// 开头的地址")
        )

    return problems


def enforce(settings: Settings) -> None:
    """执行门禁：有问题就打印全部问题并退出进程。

    为什么用 SystemExit 而不是普通 Exception：
    普通异常会被 FastAPI 的异常处理当成“某个请求出错”，
    而这里的问题是“整个进程不该启动”，必须让进程直接退出，返回非 0 退出码。
    Docker / systemd 看到非 0 退出码会认为启动失败，不会把流量导进来。
    """
    problems = collect_problems(settings)
    if not problems:
        return

    lines = ["配置检查未通过，服务拒绝启动："]
    for index, problem in enumerate(problems, start=1):
        lines.append(f"  {index}. [{problem.field}] {problem.reason}")
    lines.append("请修改环境变量后重新启动。")

    print("\n".join(lines), file=sys.stderr)
    raise SystemExit(1)
