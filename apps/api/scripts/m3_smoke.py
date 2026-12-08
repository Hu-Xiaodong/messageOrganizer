"""M3 AI 归类端到端冒烟检查。

临时启动 8003 端口的 API，验证：
1. 阈值版本：创建 → 灰度 → 全量 → 回滚；
2. Prompt：新建 → 无评测发布被拒 → 紧急理由发布 → 回滚；
3. 评测：跑默认样本，准确率与 Schema 合法率入库；
4. 模型：本地规则模型测试通过，路由可读；
5. AI Worker：自动归类一条消息；人工决定的消息不被覆盖（R4 红线）；
6. 质量台与阈值回放接口可用。

运行：
    cd apps/api
    uv run python -m scripts.m3_smoke
"""

import os
import subprocess
import sys
import time
import uuid
from datetime import timedelta
from pathlib import Path

import httpx
import pyotp
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import generate_totp_secret, hash_password, utc_now
from app.db.models import AdminUser, User
from app.db.models_content import Topic
from app.db.models_wechat import WechatBinding, WechatMessage

API_ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8003"
LOG_PATH = API_ROOT / "var" / "m3_smoke_api.log"

ADMIN_EMAIL = "ai-smoke@example.com"
ADMIN_PASSWORD = "AiSmoke!2026"


def log(message: str) -> None:
    print(f"[M3-SMOKE] {message}", flush=True)


def ensure_admin() -> str:
    """创建冒烟专用管理员，返回 TOTP 密钥。"""
    settings = get_settings()
    engine = create_engine(settings.database_url)
    secret = generate_totp_secret()
    with Session(engine) as session:
        admin = session.scalar(select(AdminUser).where(AdminUser.email == ADMIN_EMAIL))
        if admin is None:
            admin = AdminUser(email=ADMIN_EMAIL, display_name="AI 冒烟")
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


def remove_admin() -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        session.execute(delete(AdminUser).where(AdminUser.email == ADMIN_EMAIL))
        session.commit()


def seed_smoke_user() -> tuple[uuid.UUID, uuid.UUID]:
    """创建（或重置）一个冒烟用户与一条 active 绑定，返回用户与绑定 ID。"""
    settings = get_settings()
    engine = create_engine(settings.database_url)
    email = "ai-smoke-user@example.com"
    with Session(engine) as session:
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, display_name="AI 冒烟用户")
            session.add(user)
            session.flush()
        binding = session.scalar(
            select(WechatBinding).where(WechatBinding.user_id == user.user_id)
        )
        if binding is None:
            binding = WechatBinding(
                user_id=user.user_id,
                bot_id=f"bot_ai_{uuid.uuid4().hex[:8]}",
                status="active",
                bound_at=utc_now() - timedelta(days=1),
                wechat_account_id="wx_ai_smoke",
            )
            session.add(binding)
            session.flush()
        # 清理上一轮消息（按消息 ID 前缀）。
        session.query(WechatMessage).filter(
            WechatMessage.wechat_msg_id.like("m3-smoke-%")
        ).delete(synchronize_session=False)
        session.commit()
        return user.user_id, binding.binding_id


def insert_message(
    user_id: uuid.UUID,
    binding_id: uuid.UUID,
    *,
    msg_id: str,
    body: str,
    manual: bool,
) -> None:
    """直接写一条待归类消息；manual=True 时模拟用户已人工处理。"""
    settings = get_settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        topic = session.scalar(select(Topic).where(Topic.user_id == user_id))
        if manual and topic is None:
            topic = Topic(user_id=user_id, name="人工分类", origin="manual")
            session.add(topic)
            session.flush()

        session.add(
            WechatMessage(
                user_id=user_id,
                binding_id=binding_id,
                wechat_msg_id=msg_id,
                from_user_id="wx_ai_smoke",
                dedupe_key=f"smoke:{msg_id}",
                msg_type=1,
                body=body,
                occurred_at=utc_now(),
                sort_state="manual_sorted" if manual else "pending_ai",
                decision="accept" if manual else None,
                topic_id=topic.topic_id if manual and topic else None,
                ai_confidence=0.99 if manual else None,
                ai_run_id="manual-run" if manual else None,
            )
        )
        session.commit()


def read_message(msg_id: str) -> tuple[str, str | None]:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        row = session.scalar(
            select(WechatMessage).where(WechatMessage.wechat_msg_id == msg_id)
        )
        if row is None:
            raise RuntimeError(f"消息 {msg_id} 不存在")
        return row.sort_state, row.decision


def wait_for_state(msg_id: str, expected: set[str], timeout: int = 20) -> str:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        last, _ = read_message(msg_id)
        if last in expected:
            return last
        time.sleep(1)
    raise RuntimeError(f"等待 {msg_id} 状态超时，最后状态 {last}")


def main() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.write_text("", encoding="utf-8")

    env = os.environ.copy()
    env.update(
        {
            "EMAIL_DELIVERY": "console",
            "WECHAT_POLL_INTERVAL_SECONDS": "2",
            "AI_WORKER_ENABLED": "true",
        }
    )

    log("启动临时 API（8003）")
    log_file = LOG_PATH.open("a", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "scripts.run_dev", "--port", "8003"],
        cwd=API_ROOT,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    try:
        with httpx.Client(base_url=BASE_URL, timeout=20) as client:
            for _ in range(120):
                try:
                    if client.get("/health/ready").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("API 未就绪")

            secret = ensure_admin()
            login = client.post(
                "/api/admin/v1/auth/login",
                json={
                    "email": ADMIN_EMAIL,
                    "password": ADMIN_PASSWORD,
                    "totp_code": pyotp.TOTP(secret).now(),
                },
            )
            login.raise_for_status()
            headers = {"Authorization": f"Bearer {login.json()['token']}"}
            log("后台登录成功")

            # ===== 阈值 =====
            before = client.get("/api/admin/v1/ai/thresholds", headers=headers)
            before.raise_for_status()
            production = before.json()["production"]
            assert production["auto_sort_threshold"] == 0.78, production
            log(f"初始生产阈值 {production['auto_sort_threshold']}")

            created = client.post(
                "/api/admin/v1/ai/thresholds",
                headers=headers,
                json={
                    "auto_sort_threshold": 0.82,
                    "auto_new_topic_threshold": 0.88,
                    "max_suggestions": 2,
                    "rollout_percent": 20,
                    "publish": True,
                },
            )
            created.raise_for_status()
            canary = created.json()
            assert canary["label"] == "canary", canary
            log(f"灰度版本 {canary['config_version']} 20%")

            full = client.post(
                "/api/admin/v1/ai/thresholds",
                headers=headers,
                json={
                    "auto_sort_threshold": 0.80,
                    "auto_new_topic_threshold": 0.86,
                    "max_suggestions": 1,
                    "rollout_percent": 100,
                    "publish": True,
                },
            )
            full.raise_for_status()
            assert full.json()["label"] == "production"
            log("新版本已全量")

            rolled = client.post(
                "/api/admin/v1/ai/thresholds/rollback", headers=headers
            )
            rolled.raise_for_status()
            assert rolled.json()["auto_sort_threshold"] == 0.78, rolled.json()
            log("阈值回滚成功")

            replay = client.get(
                "/api/admin/v1/ai/thresholds/replay",
                headers=headers,
                params={"auto_sort": 0.8, "auto_new": 0.85, "days": 7},
            )
            replay.raise_for_status()
            log(f"阈值回放：{replay.json()}")

            # ===== Prompt =====
            prompts = client.get("/api/admin/v1/ai/prompts", headers=headers).json()
            production_prompt = prompts["production"]
            assert production_prompt["prompt_version"] == "v1"
            body = production_prompt["body"] + "\n补充要求：理由不超过 40 字。"

            new_prompt = client.post(
                "/api/admin/v1/ai/prompts",
                headers=headers,
                json={"body": body, "commit_msg": "冒烟：新增理由长度要求"},
            )
            new_prompt.raise_for_status()
            version = new_prompt.json()["prompt_version"]
            log(f"新建 Prompt {version}")

            rejected = client.post(
                f"/api/admin/v1/ai/prompts/{version}/publish",
                headers=headers,
                json={"target_label": "production"},
            )
            assert rejected.status_code == 409, rejected.text
            log("无评测发布被门禁拦截")

            forced = client.post(
                f"/api/admin/v1/ai/prompts/{version}/publish",
                headers=headers,
                json={
                    "target_label": "production",
                    "force_reason": "冒烟验证紧急发布通道，确认理由长度足够二十字。",
                },
            )
            forced.raise_for_status()
            assert forced.json()["label"] == "production"
            log("紧急发布成功")

            rollback_prompt = client.post(
                "/api/admin/v1/ai/prompts/rollback", headers=headers
            )
            rollback_prompt.raise_for_status()
            assert rollback_prompt.json()["prompt_version"] == "v1"
            log("Prompt 回滚成功")

            render = client.post(
                "/api/admin/v1/ai/prompts/v1/render",
                headers=headers,
                json={"message_text": "明天十点开项目周会"},
            )
            render.raise_for_status()
            assert "明天十点开项目周会" in render.json()["text"]
            log("Prompt 渲染预览成功")

            # ===== 模型与评测 =====
            models = client.get("/api/admin/v1/ai/models", headers=headers).json()
            local_model = models["items"][0]
            test = client.post(
                f"/api/admin/v1/ai/models/{local_model['model_id']}/test",
                headers=headers,
            )
            test.raise_for_status()
            assert test.json()["schema_ok"] is True
            log("本地规则模型 Schema 测试通过")

            samples = client.get("/api/admin/v1/ai/samples", headers=headers)
            samples.raise_for_status()
            assert len(samples.json()["items"]) >= 10
            log(f"评测样本 {len(samples.json()['items'])} 条")

            evaluation = client.post("/api/admin/v1/ai/evals/run", headers=headers)
            evaluation.raise_for_status()
            result = evaluation.json()
            assert result["accuracy"] >= 90, result
            log(f"评测准确率 {result['accuracy']}%，Schema {result['schema_rate']}%")

            quality = client.get("/api/admin/v1/ai/quality", headers=headers)
            quality.raise_for_status()
            log(f"质量台运行总数 {quality.json()['runs']['total']}")

            # ===== AI Worker 与 R4 红线 =====
            user_id, binding_id = seed_smoke_user()
            insert_message(
                user_id,
                binding_id,
                msg_id="m3-smoke-auto-1",
                body="项目周会：同步排期，准备上线发布",
                manual=False,
            )
            state = wait_for_state("m3-smoke-auto-1", {"auto_sorted", "review"})
            log(f"AI 自动归类完成，状态 {state}")

            insert_message(
                user_id,
                binding_id,
                msg_id="m3-smoke-manual-1",
                body="项目周会：同步排期，准备上线发布",
                manual=True,
            )
            time.sleep(6)
            manual_state, decision = read_message("m3-smoke-manual-1")
            assert manual_state == "manual_sorted" and decision == "accept", (
                manual_state,
                decision,
            )
            log("人工决定未被 AI 覆盖（R4 红线通过）")

            log("M3 冒烟完成")
    finally:
        log_file.close()
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        remove_admin()


if __name__ == "__main__":
    main()
