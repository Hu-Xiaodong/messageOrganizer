"""M1 端到端冒烟检查。

它做两件事：
1. 用 8001 端口临时启动一个 API 进程（不影响你正在用的 8000）。
2. 按真实用户路径调用接口，验证数据库、邮件、会话、TOTP 是否全部工作。

前提：
- PostgreSQL、Redis 已启动。
- 已执行 `uv run alembic upgrade head`。
- 管理员已存在且处于“未绑定验证器”状态；运行前先执行：
      uv run python -m scripts.create_admin --email admin@example.com \
          --password "AdminPassw0rd!2026" --reset

运行：
    uv run python scripts/m1_smoke.py

为什么把验证码答案固定成 50：
脚本无法像人一样识别图片缺口。开发环境通过 CAPTCHA_DEV_ANSWER_X=50
让服务端把缺口固定画在横坐标 50，脚本就能模拟“拖到正确位置”。
生产环境绝不能设置这个变量。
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

API_ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8001"
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "AdminPassw0rd!2026"


def log(message: str) -> None:
    """打印带前缀的进度，方便在长日志里定位。"""
    print(f"[M1-SMOKE] {message}", flush=True)


def wait_until_ready(client: httpx.Client) -> None:
    """等待临时 API 完成启动并且数据库/Redis 就绪。"""
    last_error = ""
    for _ in range(60):
        try:
            response = client.get("/health/ready")
            if response.status_code == 200:
                return
            last_error = response.text
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(0.5)
    raise RuntimeError(f"API 未就绪：{last_error}")


def fetch_login_code_from_log(log_path: Path, email: str) -> str:
    """从临时 API 的日志里读取验证码。

    冒烟使用 console 邮件模式：服务端不真的发信，而是把验证码写进日志。
    这样不依赖 Mailpit，也能验证“生成验证码 -> 登录”的完整业务链路。
    真实 SMTP 发送在 M1 的 Mailpit 手动联调中验证。
    """
    for _ in range(30):
        if log_path.exists():
            content = log_path.read_text(encoding="utf-8", errors="ignore")
            for line in reversed(content.splitlines()):
                if "login_code_console_delivery" not in line:
                    continue
                if email.lower() not in line.lower():
                    continue
                match = re.search(r'"code":\s*"(\d{6})"', line)
                if match:
                    return match.group(1)
        time.sleep(0.5)

    raise RuntimeError("临时 API 日志中没有找到验证码")


def assert_status(response: httpx.Response, expected: int, step: str) -> None:
    """检查状态码；失败时把响应正文一起打印，方便排查。"""
    if response.status_code != expected:
        raise AssertionError(
            f"{step} 期望 {expected}，实际 {response.status_code}：{response.text}"
        )
    log(f"{step} -> {expected}")


def user_flow(client: httpx.Client, log_path: Path) -> None:
    """移动端完整流程。"""
    email = f"smoke+{uuid.uuid4().hex[:8]}@example.com"

    # 1. 获取滑块图片。
    response = client.post("/api/v1/auth/captcha", json={"email": email})
    assert_status(response, 200, "获取滑块")
    captcha = response.json()
    assert captcha["image"].startswith("data:image/png;base64,")
    assert captcha["width"] == 320 and captcha["height"] == 160

    # 2. 固定答案 50（开发环境），提交正确位置。
    response = client.post(
        "/api/v1/auth/captcha/verify",
        json={"token": captcha["token"], "offset_x": 50, "email": email},
    )
    assert_status(response, 200, "滑块校验")

    # 3. 发送验证码。request_id 是幂等键。
    request_id = f"smoke_{uuid.uuid4().hex}"
    response = client.post(
        "/api/v1/auth/code",
        json={
            "email": email,
            "captcha_token": captcha["token"],
            "request_id": request_id,
            "agreed_terms": True,
        },
    )
    assert_status(response, 200, "发送验证码")
    log(f"邮件接收地址：{response.json()['masked_email']}")

    # 4. 从临时 API 日志取验证码（console 邮件模式）。
    code = fetch_login_code_from_log(log_path, email)
    log(f"从日志取到验证码：{code}")

    # 5. 登录。
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "code": code,
            "device": {
                "anon_id": uuid.uuid4().hex,
                "platform": "android",
                "app_version": "0.1.0",
            },
            "user_agent": "m1-smoke",
        },
    )
    assert_status(response, 200, "验证码登录")
    login = response.json()
    token = login["token"]
    assert login["is_new_user"] is True

    headers = {"Authorization": f"Bearer {token}"}

    # 6. 校验会话。
    response = client.post("/api/v1/auth/session/verify", headers=headers)
    assert_status(response, 200, "会话校验")
    assert response.json()["user"]["email"].lower() == email.lower()

    # 7. 设备列表。
    response = client.get("/api/v1/devices", headers=headers)
    assert_status(response, 200, "设备列表")
    assert len(response.json()["items"]) >= 1

    # 8. 退出登录，再校验应失败（退出即失效）。
    response = client.post("/api/v1/auth/session/logout", headers=headers)
    assert_status(response, 200, "退出登录")

    response = client.post("/api/v1/auth/session/verify", headers=headers)
    assert_status(response, 401, "退出后会话失效")


def admin_flow(client: httpx.Client) -> None:
    """后台完整流程：绑定验证器 -> 登录 -> 当前账号 -> 审计日志。"""
    # 1. 获取验证器密钥（如果已绑定会返回 409，脚本前先 --reset 管理员）。
    response = client.post(
        "/api/admin/v1/auth/totp/setup",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert_status(response, 200, "后台获取验证器密钥")
    setup = response.json()
    secret = setup["secret"]
    assert setup["otpauth_uri"].startswith("otpauth://totp/")

    # 2. 用密钥生成当前动态码并绑定。
    code = pyotp.TOTP(secret).now()
    response = client.post(
        "/api/admin/v1/auth/totp/bind",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD, "code": code},
    )
    assert_status(response, 200, "后台绑定验证器")
    recovery_codes = response.json()["recovery_codes"]
    assert len(recovery_codes) == 10

    # 3. 密码 + 动态码登录。
    response = client.post(
        "/api/admin/v1/auth/login",
        json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "totp_code": pyotp.TOTP(secret).now(),
        },
    )
    assert_status(response, 200, "后台登录")
    admin_token = response.json()["token"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    response = client.get("/api/admin/v1/auth/me", headers=headers)
    assert_status(response, 200, "后台当前账号")
    assert response.json()["totp_bound"] is True

    response = client.get("/api/admin/v1/audit-logs", headers=headers)
    assert_status(response, 200, "审计日志（admin 角色）")
    assert response.json()["total"] >= 1

    response = client.post("/api/admin/v1/auth/logout", headers=headers)
    assert_status(response, 200, "后台退出登录")


def main() -> int:
    env = os.environ.copy()
    env["CAPTCHA_DEV_ANSWER_X"] = "50"
    # 冒烟用 console 模式：验证码写入日志，不依赖 Mailpit 服务。
    env["EMAIL_DELIVERY"] = "console"

    log_path = API_ROOT / "build" / "m1_smoke_api.log"
    log_path.parent.mkdir(exist_ok=True)
    log_file = log_path.open("w", encoding="utf-8")

    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "scripts.run_dev",
            "--port",
            "8001",
            "--no-reload",
        ],
        cwd=API_ROOT,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    try:
        with httpx.Client(base_url=BASE_URL, timeout=15) as client:
            wait_until_ready(client)
            log("临时 API 已就绪")
            user_flow(client, log_path)
            admin_flow(client)
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        log_file.close()

    log("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
