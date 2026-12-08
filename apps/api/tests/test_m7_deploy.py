"""M7 部署相关测试。

这些都是“不需要数据库和 Redis”的检查，重点确认：
- 生产配置门禁能拦住不安全配置，并且放行正确的配置；
- 环境名归一化不会因为大小写/别名导致门禁被绕过；
- 生产环境不暴露接口文档，健康检查与 /metrics 正常；
- 生产启动入口（Gunicorn worker）能正确导入。
"""

import asyncio
import sys

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.production import collect_problems, normalize_environment
from app.main import app

# 一份“合规的生产配置”，作为基准数据。
# 为什么要显式写全：Settings 的默认值都是开发用的，
# 直接改 environment 一个字段必然触发大量门禁告警，测试会失去焦点。
PRODUCTION_OK = {
    "environment": "production",
    "debug": False,
    "database_url": (
        "postgresql+psycopg://mo:strong_password@postgres:5432/message_organizer"
    ),
    "redis_url": "redis://redis:6379/0",
    "security_pepper": "a" * 48,
    "cors_origins": "https://admin.example.com",
    "email_from": "no-reply@example.com",
    "email_delivery": "smtp",
    "wechat_adapter": "clawbot",
    "wechat_dev_tools": False,
    "captcha_dev_answer_x": None,
}


def make_settings(**overrides: object) -> Settings:
    """构造一个配置对象，允许覆盖任意字段。"""
    data = {**PRODUCTION_OK, **overrides}
    return Settings(**data)  # type: ignore[arg-type]


def field_names(settings: Settings) -> set[str]:
    """取出所有出问题的配置项名，方便断言行内比较。"""
    return {problem.field for problem in collect_problems(settings)}


# ---------------------------------------------------------------------------
# 环境名归一化
# ---------------------------------------------------------------------------


def test_normalize_environment_handles_case_and_spaces() -> None:
    """大小写和首尾空格必须被归一化，否则门禁会被绕过。"""
    assert normalize_environment("PROD") == "production"
    assert normalize_environment(" production ") == "production"
    assert normalize_environment("Production") == "production"
    assert normalize_environment("dev") == "development"


def test_is_production_uses_normalized_value() -> None:
    """environment 写成 "PROD" 也必须被当成生产环境。"""
    settings = make_settings(environment="PROD")
    assert settings.is_production is True


# ---------------------------------------------------------------------------
# 门禁：合规配置应通过
# ---------------------------------------------------------------------------


def test_valid_production_config_passes() -> None:
    """合规的生产配置不应该报出任何问题。"""
    assert collect_problems(make_settings()) == []


def test_development_config_passes() -> None:
    """开发环境用默认值完全合理，门禁不应干预。"""
    settings = Settings(
        environment="development",
        database_url="postgresql+psycopg://mo:dev@localhost:5432/message_organizer",
        redis_url="redis://localhost:6379/0",
    )
    assert collect_problems(settings) == []


# ---------------------------------------------------------------------------
# 门禁：每一条规则都要能拦住
# ---------------------------------------------------------------------------


def test_rejects_default_pepper() -> None:
    """生产仍使用开发默认 pepper 必须被拦住。"""
    assert "security_pepper" in field_names(
        make_settings(security_pepper="dev-only-pepper-change-me")
    )


def test_rejects_short_pepper() -> None:
    """pepper 太短也要拦住。"""
    assert "security_pepper" in field_names(make_settings(security_pepper="short"))


def test_rejects_debug_in_production() -> None:
    assert "debug" in field_names(make_settings(debug=True))


def test_rejects_local_cors_origin() -> None:
    """跨域地址还是 localhost 时，生产显然配错了。"""
    assert "cors_origins" in field_names(
        make_settings(cors_origins="http://localhost:5173")
    )


def test_rejects_console_email_delivery() -> None:
    """console 模式会把验证码写进日志，生产不允许。"""
    assert "email_delivery" in field_names(make_settings(email_delivery="console"))


def test_rejects_wechat_dev_tools() -> None:
    assert "wechat_dev_tools" in field_names(make_settings(wechat_dev_tools=True))


def test_rejects_fixed_captcha_answer() -> None:
    assert "captcha_dev_answer_x" in field_names(make_settings(captcha_dev_answer_x=50))


def test_rejects_default_database_url() -> None:
    """生产沿用默认数据库地址（localhost + 开发密码）必须被拦住。"""
    default = Settings.model_fields["database_url"].default
    assert "database_url" in field_names(make_settings(database_url=default))


def test_rejects_unknown_environment() -> None:
    """环境名写错（例如 "prodution"）要报出来，而不是静默当成开发环境。"""
    assert "environment" in field_names(make_settings(environment="prodution"))


def test_reports_all_problems_at_once() -> None:
    """多个问题应一次性全部列出，避免“改一个重启一次”。"""
    settings = make_settings(
        debug=True,
        security_pepper="dev-only-pepper-change-me",
        cors_origins="http://localhost:5173",
    )
    fields = field_names(settings)
    assert {"debug", "security_pepper", "cors_origins"} <= fields


# ---------------------------------------------------------------------------
# 运行时行为
# ---------------------------------------------------------------------------


def test_metrics_endpoint_exposed_in_development() -> None:
    """开发环境 /metrics 应该可用，并返回 Prometheus 文本格式。"""
    with TestClient(app) as client:
        # 先打一个业务请求，确保计数器里有数据可看。
        client.get("/api/v1/system/info")
        response = client.get("/metrics")
    assert response.status_code == 200
    assert "http_requests_total" in response.text


def test_metrics_not_counted_as_business_request() -> None:
    """抓取指标本身不应该计入业务指标，否则监控会把抓取也算成流量。"""
    with TestClient(app) as client:
        client.get("/metrics")
        text = client.get("/metrics").text
    assert 'path="/metrics"' not in text


def test_docs_available_in_development() -> None:
    """开发环境保留接口文档，方便联调。"""
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 200


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Gunicorn 只支持 Linux / macOS，Windows 上导入会失败（生产容器是 Linux）",
)
def test_gunicorn_worker_importable() -> None:
    """生产启动类必须能被导入（Gunicorn 按字符串路径加载它）。"""
    from app.gunicorn_worker import AppWorker

    assert AppWorker.CONFIG_KWARGS["proxy_headers"] is True


def test_worker_config_is_platform_independent() -> None:
    """worker 配置与事件循环构造函数不依赖 Gunicorn，任何平台都能检查。

    Gunicorn 只支持 Linux，但“代理头是否开启”“事件循环是 asyncio”
    这些关键设置不能被误改，所以把常量抽到了 app/core/worker_config.py。
    """
    from app.core.worker_config import WORKER_CONFIG, make_event_loop

    assert WORKER_CONFIG["proxy_headers"] is True
    assert WORKER_CONFIG["loop"] == "asyncio"

    # 事件循环能正常创建并关闭，说明 psycopg 异步所需的循环类型可用。
    loop = make_event_loop()
    try:
        assert isinstance(loop, asyncio.AbstractEventLoop)
    finally:
        loop.close()
