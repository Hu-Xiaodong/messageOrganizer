"""M4 移动端消息同步与人工决定冒烟检查。

不启动手机，直接调用真实 HTTP 接口，验证：

1. 增量同步返回消息、AI 建议、分类与附件元数据；
2. 确认建议、改选分类、新建分类、不归类四个动作都能落库；
3. 不归类可以恢复；
4. 同步游标（next_since + next_after_id）能拉到刚被修改的消息；
5. device_sync_state 会记录设备最近同步位置。

运行：
    cd apps/api
    uv run python -m scripts.m4_smoke
"""

import os
import subprocess
import sys
import time
import uuid
from datetime import timedelta
from pathlib import Path

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import generate_token, hash_token, utc_now
from app.db.models import User
from app.db.models_auth import Device, DeviceSyncState, UserSession
from app.db.models_content import Topic
from app.db.models_wechat import MessageAttachment, WechatBinding, WechatMessage

API_ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8004"
LOG_PATH = API_ROOT / "var" / "m4_smoke_api.log"

EMAIL = "m4-smoke-user@example.com"
ANON_ID = "m4smoke000000000000000000000001"


def log(message: str) -> None:
    print(f"[M4-SMOKE] {message}", flush=True)


def seed() -> str:
    """创建用户、设备、会话、分类和消息，返回明文会话令牌。

    直接写会话而不是走邮箱验证码：
    冒烟脚本只验证 M4 的同步与决定，不重复测试 M1 登录；
    直接造一条会话能少一次外部邮件依赖，执行更快。
    """
    settings = get_settings()
    engine = create_engine(settings.database_url)
    token = generate_token()
    now = utc_now()

    with Session(engine) as session:
        existing = session.scalar(select(User).where(User.email == EMAIL))
        if existing is not None:
            session.delete(existing)
            session.commit()

        user = User(email=EMAIL, display_name="M4 冒烟用户", status="active")
        session.add(user)
        session.flush()

        device = Device(
            user_id=user.user_id,
            anon_id=ANON_ID,
            platform="android",
            app_version="0.1.0",
            last_seen_at=now,
        )
        session.add(device)
        session.flush()

        session.add(
            UserSession(
                user_id=user.user_id,
                token_hash=hash_token(token),
                device_id=device.device_id,
                expires_at=now + timedelta(days=1),
                last_seen_at=now,
            )
        )

        binding = WechatBinding(
            user_id=user.user_id,
            bot_id=f"bot_m4_{uuid.uuid4().hex[:8]}",
            status="active",
            bound_at=now - timedelta(days=1),
            wechat_account_id="wx_m4_smoke",
        )
        session.add(binding)
        session.flush()

        work = Topic(user_id=user.user_id, name="显示器选购", origin="manual")
        life = Topic(user_id=user.user_id, name="书房布置", origin="manual")
        session.add_all([work, life])
        session.flush()

        review_message = WechatMessage(
            user_id=user.user_id,
            binding_id=binding.binding_id,
            wechat_msg_id="m4-smoke-review-1",
            from_user_id="wx_m4_smoke",
            dedupe_key="m4-smoke-review-1",
            msg_type=1,
            body="27 英寸那款降了 200 元，但没写型号",
            occurred_at=now - timedelta(minutes=5),
            sort_state="review",
            ai_confidence=0.62,
            suggested_topic_id=work.topic_id,
            suggestion_reason="尺寸符合选购条件，但消息没有型号",
            ai_run_id="RUN-M4-SMOKE",
            review_entered_at=now - timedelta(minutes=4),
        )
        auto_message = WechatMessage(
            user_id=user.user_id,
            binding_id=binding.binding_id,
            wechat_msg_id="m4-smoke-auto-1",
            from_user_id="wx_m4_smoke",
            dedupe_key="m4-smoke-auto-1",
            msg_type=1,
            body="显示器预算 1500 元，优先 27 英寸",
            occurred_at=now - timedelta(minutes=10),
            sort_state="auto_sorted",
            topic_id=work.topic_id,
            ai_confidence=0.93,
            ai_run_id="RUN-M4-SMOKE-2",
        )
        session.add_all([review_message, auto_message])
        session.flush()

        session.add(
            MessageAttachment(
                message_id=review_message.message_id,
                storage_key="smoke/params.pdf",
                file_name="显示器候选参数.pdf",
                mime_type="application/pdf",
                file_size=2048,
                checksum="a" * 64,
                attachment_type="document",
                expires_at=now + timedelta(days=14),
            )
        )
        session.commit()

    return token


def cleanup() -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        user = session.scalar(select(User).where(User.email == EMAIL))
        if user is not None:
            session.delete(user)
            session.commit()


def main() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.write_text("", encoding="utf-8")

    env = os.environ.copy()
    env.update(
        {
            "EMAIL_DELIVERY": "console",
            "WECHAT_POLL_INTERVAL_SECONDS": "2",
            # 冒烟只验证同步与决定，关掉 AI Worker 避免它抢走 pending_ai 消息。
            "AI_WORKER_ENABLED": "false",
        }
    )

    token = seed()
    log("种子数据准备完成")

    log("启动临时 API（8004）")
    log_file = LOG_PATH.open("a", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "scripts.run_dev", "--port", "8004"],
        cwd=API_ROOT,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    headers = {"Authorization": f"Bearer {token}"}
    try:
        with httpx.Client(base_url=BASE_URL, headers=headers, timeout=20) as client:
            for _ in range(120):
                try:
                    if client.get("/health/ready").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("API 未就绪")

            first = client.get("/api/v1/messages/sync", params={"limit": 50})
            first.raise_for_status()
            page = first.json()
            assert len(page["messages"]) == 2, page
            assert len(page["topics"]) == 2, page
            review = next(
                item for item in page["messages"] if item["wechat_msg_id"] == "m4-smoke-review-1"
            )
            assert review["sort_state"] == "review"
            assert review["suggested_topic_name"] == "显示器选购"
            assert review["attachments"][0]["file_name"] == "显示器候选参数.pdf"
            log("首次同步返回消息、建议、分类与附件元数据")

            # 确认 AI 建议。
            accepted = client.post(
                f"/api/v1/messages/{review['message_id']}/decision",
                json={"action": "accept"},
            )
            accepted.raise_for_status()
            accepted_message = accepted.json()["message"]
            assert accepted_message["sort_state"] == "manual_sorted"
            assert accepted_message["decision"] == "accept"
            assert accepted_message["topic_name"] == "显示器选购"
            log("确认 AI 建议成功")

            # 改选已有分类。
            topics = {item["name"]: item["topic_id"] for item in page["topics"]}
            reselected = client.post(
                f"/api/v1/messages/{review['message_id']}/decision",
                json={"action": "reselect", "topic_id": topics["书房布置"]},
            )
            reselected.raise_for_status()
            assert reselected.json()["message"]["topic_name"] == "书房布置"
            log("改选已有分类成功")

            # 新建分类：客户端生成 ID，服务端必须沿用同一个 ID（离线建类幂等）。
            client_topic_id = str(uuid.uuid4())
            created = client.post(
                f"/api/v1/messages/{review['message_id']}/decision",
                json={
                    "action": "new_topic",
                    "topic_name": "桌面配件",
                    "client_topic_id": client_topic_id,
                },
            )
            created.raise_for_status()
            created_body = created.json()
            assert created_body["topic"]["topic_id"] == client_topic_id
            assert created_body["message"]["topic_name"] == "桌面配件"
            log("新建分类并沿用客户端分类 ID 成功")

            # 不归类 → 恢复。
            ignored = client.post(
                f"/api/v1/messages/{review['message_id']}/decision",
                json={"action": "ignore"},
            )
            ignored.raise_for_status()
            assert ignored.json()["message"]["sort_state"] == "ignored"
            assert ignored.json()["message"]["topic_id"] is None

            restored = client.post(
                f"/api/v1/messages/{review['message_id']}/restore"
            )
            restored.raise_for_status()
            assert restored.json()["message"]["sort_state"] == "review"
            assert restored.json()["message"]["decision"] is None
            log("不归类与恢复成功")

            # 游标增量：最后一次修改必须出现在下一页/下次同步中。
            incremental = client.get(
                "/api/v1/messages/sync",
                params={
                    "since": page["next_since"],
                    "after_id": page["next_after_id"],
                    "limit": 50,
                },
            )
            incremental.raise_for_status()
            changed = [
                item
                for item in incremental.json()["messages"]
                if item["message_id"] == review["message_id"]
            ]
            assert changed, incremental.json()
            assert changed[0]["sort_state"] == "review"
            log("同步游标能拉到被人工修改过的旧消息")

        # 设备台账。
        settings = get_settings()
        engine = create_engine(settings.database_url)
        with Session(engine) as session:
            device = session.scalar(select(Device).where(Device.anon_id == ANON_ID))
            assert device is not None
            state = session.scalar(
                select(DeviceSyncState).where(
                    DeviceSyncState.device_id == device.device_id
                )
            )
            assert state is not None
            assert state.last_sync_at is not None
            assert state.archived_count == 2, state.archived_count
        log(f"设备同步台账 archived_count={state.archived_count}")

        log("M4 冒烟完成")
    finally:
        log_file.close()
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        cleanup()


if __name__ == "__main__":
    main()
