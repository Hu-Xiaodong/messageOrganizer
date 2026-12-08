"""M0 健康检查测试。

这些测试不需要 PostgreSQL 和 Redis：
- /health/live 只检查进程。
- / 只返回服务信息。
- /health/ready 需要真实依赖，放到集成测试里，等 Docker 依赖启动后再测。

运行：
    cd apps/api
    uv run pytest
"""

from fastapi.testclient import TestClient

from app.main import app


def test_root_returns_service_info() -> None:
    """根路径应该返回服务名和文档地址。"""
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        body = response.json()
        assert body["service"] == "message-organizer-api"
        assert body["docs"] == "/docs"


def test_live_health_returns_ok() -> None:
    """存活检查不依赖数据库和 Redis，应该始终返回 200。"""
    with TestClient(app) as client:
        response = client.get("/health/live")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        # 中间件应该给每个响应加上 X-Request-ID。
        assert response.headers.get("X-Request-ID")


def test_system_info() -> None:
    """系统信息接口应该返回当前环境。"""
    with TestClient(app) as client:
        response = client.get("/api/v1/system/info")
        assert response.status_code == 200
        body = response.json()
        assert body["environment"] == "development"
