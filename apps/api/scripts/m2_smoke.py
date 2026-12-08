"""M2 微信收件端到端冒烟检查。

它会临时启动一个 8002 端口的 API 进程（不影响正在使用的 8000），
然后用真实接口走完整流程：

1. 邮箱验证码登录，拿到移动端令牌；
2. 查看绑定状态（unbound）；
3. 开始绑定，拿到二维码（qr_wait）；
4. 模拟微信确认，轮询器把状态推进到 pending_verify；
5. 模拟发送测试消息，状态变为 active；
6. 重复投递同一条消息，数据库只保留一条；
7. 模拟 -14 限流，移动端看到暂停时间，后台监控计数增加；
8. 后台登录并读取微信收件监控接口。

前提：
- PostgreSQL、Redis 已启动；
- 已执行 `uv run alembic upgrade head`；
- 8002 端口没有被占用。

运行：
    cd apps/api
    uv run python -m scripts.m2_smoke
"""

import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import pyotp
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import generate_totp_secret, hash_password
from app.db.models import AdminUser

API_ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8002"
LOG_PATH = API_ROOT / "var" / "m2_smoke_api.log"

ADMIN_EMAIL = "wechat-smoke@example.com"
ADMIN_PASSWORD = "WechatSmoke!2026"

# 开发环境把滑块缺口固定在横坐标 50，脚本无法识别图片，只能按约定值提交。
CAPTCHA_ANSWER_X = 50


def log(message: str) -> None:
    print(f"[M2-SMOKE] {message}", flush=True)


def ensure_smoke_admin() -> str:
    """创建（或重置）一个专用后台账号，返回 TOTP 密钥。

    为什么不复用 admin@example.com：
    那是演示账号，可能已经由你手动绑定了验证器。
    冒烟改它的 TOTP 会打断你的演示，所以单独建一个，结束后删除。
    """
    settings = get_settings()
    engine = create_engine(settings.database_url)
    secret = generate_totp_secret()

    with Session(engine) as session:
        admin = session.scalar(
            select(AdminUser).where(AdminUser.email == ADMIN_EMAIL)
        )
        if admin is None:
            admin = AdminUser(email=ADMIN_EMAIL, display_name="微信冒烟")
            session.add(admin)
        admin.password_hash = hash_password(ADMIN_PASSWORD)
        admin.role = "admin"
        admin.status = "active"
        admin.totp_secret = secret
        admin.totp_bound = True
        admin.failed_count = 0
        admin.locked_until = None
        session.commit()

    return secret


def remove_smoke_admin() -> None:
    """删除冒烟专用账号，保持数据库干净。"""
    settings = get_settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        session.execute(delete(AdminUser).where(AdminUser.email == ADMIN_EMAIL))
        session.commit()


def wait_until_ready(client: httpx.Client) -> None:
    """等待临时 API 完成启动并且依赖就绪。"""
    last_error = ""
    for _ in range(120):
        try:
            response = client.get("/health/ready")
            if response.status_code == 200:
                return
            last_error = response.text
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(0.5)
    raise RuntimeError(f"API 未就绪：{last_error}")


def fetch_login_code(email: str) -> str:
    """从临时 API 日志里读取邮箱验证码。

    冒烟使用 EMAIL_DELIVERY=console：不真的发邮件，验证码写进日志。
    """
    for _ in range(40):
        if LOG_PATH.exists():
            content = LOG_PATH.read_text(encoding="utf-8", errors="ignore")
            for line in reversed(content.splitlines()):
                if "login_code_console_delivery" not in line:
                    continue
                if email.lower() not in line.lower():
                    continue
                match = re.search(r'"code":\s*"(\d{6})"', line)
                if match:
                    return match.group(1)
        time.sleep(0.5)
    raise RuntimeError("日志中没有找到验证码")


def login_user(client: httpx.Client, email: str) -> str:
    """走完整的滑块 + 验证码 + 登录流程，返回用户令牌。"""
    captcha = client.post("/api/v1/auth/captcha", json={"email": email}).json()
    token = captcha["token"]

    verify = client.post(
        "/api/v1/auth/captcha/verify",
        json={"token": token, "offset_x": CAPTCHA_ANSWER_X, "email": email},
    )
    verify.raise_for_status()

    send = client.post(
        "/api/v1/auth/code",
        json={
            "email": email,
            "captcha_token": token,
            "request_id": f"m2-{uuid.uuid4().hex}",
            "agreed_terms": True,
        },
    )
    send.raise_for_status()

    code = fetch_login_code(email)
    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "code": code,
            "device": {
                "anon_id": f"m2{uuid.uuid4().hex[:20]}",
                "platform": "android",
                "app_version": "0.1.0",
            },
            "user_agent": "M2 smoke",
        },
    )
    login.raise_for_status()
    return login.json()["token"]


def wait_status(
    client: httpx.Client,
    headers: dict,
    expected: str,
    timeout_seconds: int = 20,
) -> dict:
    """轮询绑定状态，直到进入预期状态。"""
    deadline = time.time() + timeout_seconds
    last = {}
    while time.time() < deadline:
        response = client.get("/api/v1/wechat/binding", headers=headers)
        response.raise_for_status()
        last = response.json()
        if last["status"] == expected:
            return last
        time.sleep(1)
    raise RuntimeError(f"等待状态 {expected} 超时，最后状态：{last}")


def count_messages_by_wechat_id(wechat_msg_id: str) -> int:
    """直接查数据库，确认重复投递只入库一条。"""
    settings = get_settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        return int(
            session.execute(
                text(
                    "SELECT count(*) FROM wechat_messages "
                    "WHERE wechat_msg_id = :msg_id"
                ),
                {"msg_id": wechat_msg_id},
            ).scalar_one()
        )


def main() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.write_text("", encoding="utf-8")

    env = os.environ.copy()
    env.update(
        {
            "EMAIL_DELIVERY": "console",
            "CAPTCHA_DEV_ANSWER_X": str(CAPTCHA_ANSWER_X),
            "WECHAT_POLL_INTERVAL_SECONDS": "1",
            "WECHAT_ADAPTER": "fake",
            "WECHAT_DEV_TOOLS": "true",
        }
    )

    log("启动临时 API（8002）")
    log_file = LOG_PATH.open("a", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "scripts.run_dev", "--port", "8002"],
        cwd=API_ROOT,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    try:
        with httpx.Client(base_url=BASE_URL, timeout=15) as client:
            wait_until_ready(client)
            log("API 就绪")

            email = f"m2-{uuid.uuid4().hex[:8]}@example.com"
            user_token = login_user(client, email)
            headers = {"Authorization": f"Bearer {user_token}"}
            log(f"登录成功：{email}")

            status = client.get("/api/v1/wechat/binding", headers=headers).json()
            assert status["status"] == "unbound", status
            log("初始状态 unbound")

            start = client.post("/api/v1/wechat/binding/start", headers=headers)
            start.raise_for_status()
            status = start.json()
            assert status["status"] == "qr_wait", status
            assert status["qr_payload"], status
            log(f"二维码已生成，过期时间 {status['qr_expires_at']}")

            confirm = client.post("/api/v1/wechat/dev/confirm", headers=headers)
            confirm.raise_for_status()
            status = wait_status(client, headers, "pending_verify")
            test_text = status["test_message_text"]
            assert test_text, status
            log(f"微信已确认，待验证，测试消息：{test_text}")

            send = client.post(
                "/api/v1/wechat/dev/message",
                headers=headers,
                json={"body": test_text, "wechat_msg_id": "smoke-test-message"},
            )
            send.raise_for_status()
            status = wait_status(client, headers, "active")
            assert status["bound_at"], status
            log("测试消息匹配成功，状态 active")

            # 重复投递：同一个消息 ID 发两次，数据库应只有一条。
            for _ in range(2):
                client.post(
                    "/api/v1/wechat/dev/message",
                    headers=headers,
                    json={"body": test_text, "wechat_msg_id": "smoke-dup-1"},
                ).raise_for_status()
            time.sleep(4)
            count = count_messages_by_wechat_id("smoke-dup-1")
            assert count == 1, f"重复消息入库数量应为 1，实际 {count}"
            log("重复投递去重通过（入库 1 条）")

            # 限流：下一轮轮询命中 -14，移动端应看到暂停时间。
            client.post("/api/v1/wechat/dev/rate-limit", headers=headers).raise_for_status()
            rate_limited_until = None
            for _ in range(20):
                status = client.get("/api/v1/wechat/binding", headers=headers).json()
                if status.get("rate_limited_until"):
                    rate_limited_until = status["rate_limited_until"]
                    break
                time.sleep(1)
            assert status["status"] == "active" and rate_limited_until, status
            log(f"限流已生效，暂停至 {rate_limited_until}")

            # 后台登录并读取监控页数据。
            secret = ensure_smoke_admin()
            code = pyotp.TOTP(secret).now()
            admin_login = client.post(
                "/api/admin/v1/auth/login",
                json={
                    "email": ADMIN_EMAIL,
                    "password": ADMIN_PASSWORD,
                    "totp_code": code,
                },
            )
            admin_login.raise_for_status()
            admin_headers = {
                "Authorization": f"Bearer {admin_login.json()['token']}"
            }

            monitor = client.get(
                "/api/admin/v1/wechat/monitor", headers=admin_headers
            )
            monitor.raise_for_status()
            data = monitor.json()
            assert data["kpis"]["bound_total"] >= 1, data
            assert data["kpis"]["rate_limited"] >= 1, data
            assert data["workers"], data
            assert data["hourly_health"], data
            log(
                "后台监控通过："
                f"已绑定 {data['kpis']['bound_total']}，"
                f"限流中 {data['kpis']['rate_limited']}，"
                f"worker 行 {len(data['workers'])}"
            )

            # 清理：断开微信收件，避免残留轮询任务继续请求。
            client.post("/api/v1/wechat/binding/disconnect", headers=headers)
            log("冒烟完成")
    finally:
        log_file.close()
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        remove_smoke_admin()


if __name__ == "__main__":
    main()
