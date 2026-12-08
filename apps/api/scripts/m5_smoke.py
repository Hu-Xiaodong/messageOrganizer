"""M5 附件下载与保留期清理的端到端冒烟检查。

不启动手机，直接调用真实 HTTP 接口，验证：

1. 同步接口返回附件校验值（SHA-256）；
2. 归属用户能下载附件，文件内容与校验值一致；
3. 已物理清理（purged）的附件返回 410；
4. 别人家的附件返回 404，不能越权下载；
5. 清理脚本能把到期 14 天的附件改成 soft_deleted（仍可下载），
   把到期 21 天的附件改成 purged 并删除文件。

运行：
    cd apps/api
    uv run python -m scripts.m5_smoke
"""

import os
import shutil
import subprocess
import sys
import time
import uuid
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import generate_token, hash_token, utc_now
from app.db.models import User
from app.db.models_auth import Device, UserSession
from app.db.models_wechat import MessageAttachment, WechatBinding, WechatMessage
from app.modules.attachments.service import storage_root

API_ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8005"
LOG_PATH = API_ROOT / "var" / "m5_smoke_api.log"

EMAIL = "m5-smoke-user@example.com"
OTHER_EMAIL = "m5-smoke-other@example.com"
ANON_ID = "m5smoke000000000000000000000001"
SMOKE_DIR = "m5_smoke"

# 附件 ID 在种子里生成，主流程要用它们请求接口，所以放到模块变量里。
ATTACHMENT_IDS: dict[str, uuid.UUID] = {}


def log(message: str) -> None:
    print(f"[M5-SMOKE] {message}", flush=True)


def _write_storage_file(name: str, content: bytes) -> tuple[str, str]:
    """写一个真实附件文件，返回（storage_key，SHA-256）。"""
    storage_key = f"{SMOKE_DIR}/{name}"
    target = storage_root() / storage_key
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return storage_key, sha256(content).hexdigest()


def _create_attachment(
    session: Session,
    *,
    message_id: uuid.UUID,
    key: str,
    file_name: str,
    content: bytes,
    checksum: str,
    expires_at,
    purge_state: str = "active",
) -> uuid.UUID:
    """插入一条附件记录，返回附件 ID。"""
    attachment = MessageAttachment(
        message_id=message_id,
        storage_key=key,
        file_name=file_name,
        mime_type="text/plain",
        file_size=len(content),
        checksum=checksum,
        attachment_type="document",
        expires_at=expires_at,
        purge_state=purge_state,
        purged_at=utc_now() if purge_state == "purged" else None,
    )
    session.add(attachment)
    session.flush()
    return attachment.attachment_id


def seed() -> str:
    """创建两个用户、四条附件，返回主用户的明文会话令牌。"""
    settings = get_settings()
    engine = create_engine(settings.database_url)
    token = generate_token()
    now = utc_now()

    with Session(engine) as session:
        for email in (EMAIL, OTHER_EMAIL):
            existing = session.scalar(select(User).where(User.email == email))
            if existing is not None:
                session.delete(existing)
                session.commit()

        user = User(email=EMAIL, display_name="M5 冒烟用户", status="active")
        other = User(email=OTHER_EMAIL, display_name="M5 冒烟他人", status="active")
        session.add_all([user, other])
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
            bot_id=f"bot_m5_{uuid.uuid4().hex[:8]}",
            status="active",
            bound_at=now - timedelta(days=1),
            wechat_account_id="wx_m5_smoke",
        )
        other_binding = WechatBinding(
            user_id=other.user_id,
            bot_id=f"bot_m5_other_{uuid.uuid4().hex[:8]}",
            status="active",
            bound_at=now - timedelta(days=1),
            wechat_account_id="wx_m5_other",
        )
        session.add_all([binding, other_binding])
        session.flush()

        message = WechatMessage(
            user_id=user.user_id,
            binding_id=binding.binding_id,
            wechat_msg_id="m5-smoke-main-1",
            from_user_id="wx_m5_smoke",
            dedupe_key="m5-smoke-main-1",
            msg_type=49,
            body="四份附件分别验证正常、软删除、已清理和越权",
            occurred_at=now - timedelta(minutes=5),
            sort_state="auto_sorted",
        )
        other_message = WechatMessage(
            user_id=other.user_id,
            binding_id=other_binding.binding_id,
            wechat_msg_id="m5-smoke-other-1",
            from_user_id="wx_m5_other",
            dedupe_key="m5-smoke-other-1",
            msg_type=49,
            body="别人的附件",
            occurred_at=now - timedelta(minutes=5),
            sort_state="auto_sorted",
        )
        session.add_all([message, other_message])
        session.flush()

        ok_content = "M5 正常附件".encode()
        key, checksum = _write_storage_file("ok.txt", ok_content)
        ATTACHMENT_IDS["ok"] = _create_attachment(
            session,
            message_id=message.message_id,
            key=key,
            file_name="m5正常附件.txt",
            content=ok_content,
            checksum=checksum,
            expires_at=now + timedelta(days=14),
        )

        expired_content = b"14 days passed but still downloadable"
        key, checksum = _write_storage_file("expired_active.txt", expired_content)
        ATTACHMENT_IDS["expired_active"] = _create_attachment(
            session,
            message_id=message.message_id,
            key=key,
            file_name="m5到期一天.txt",
            content=expired_content,
            checksum=checksum,
            expires_at=now - timedelta(days=1),
        )

        gone_content = b"21 days passed, purge me"
        key, checksum = _write_storage_file("expired_soft.txt", gone_content)
        ATTACHMENT_IDS["expired_soft"] = _create_attachment(
            session,
            message_id=message.message_id,
            key=key,
            file_name="m5到期八天.txt",
            content=gone_content,
            checksum=checksum,
            expires_at=now - timedelta(days=8),
            purge_state="soft_deleted",
        )

        ATTACHMENT_IDS["purged"] = _create_attachment(
            session,
            message_id=message.message_id,
            key=f"{SMOKE_DIR}/already_purged.txt",
            file_name="m5已清理.txt",
            content=b"metadata only",
            checksum="b" * 64,
            expires_at=now - timedelta(days=30),
            purge_state="purged",
        )

        other_content = b"not yours"
        key, checksum = _write_storage_file("other.txt", other_content)
        ATTACHMENT_IDS["other"] = _create_attachment(
            session,
            message_id=other_message.message_id,
            key=key,
            file_name="m5别人的附件.txt",
            content=other_content,
            checksum=checksum,
            expires_at=now + timedelta(days=14),
        )

        session.commit()

    return token


def cleanup() -> None:
    """删除冒烟用户与附件文件。数据库级联会带走绑定、消息和附件记录。"""
    settings = get_settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        for email in (EMAIL, OTHER_EMAIL):
            user = session.scalar(select(User).where(User.email == email))
            if user is not None:
                session.delete(user)
                session.commit()
    shutil.rmtree(storage_root() / SMOKE_DIR, ignore_errors=True)


def assert_states_and_files() -> None:
    """清理脚本执行后，检查数据库状态与磁盘文件。"""
    settings = get_settings()
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        expired_active = session.get(
            MessageAttachment, ATTACHMENT_IDS["expired_active"]
        )
        expired_soft = session.get(MessageAttachment, ATTACHMENT_IDS["expired_soft"])
        assert expired_active is not None
        assert expired_active.purge_state == "soft_deleted"
        assert (storage_root() / expired_active.storage_key).is_file(), (
            "软删除阶段文件必须保留，用户仍可下载"
        )
        assert expired_soft is not None
        assert expired_soft.purge_state == "purged"
        assert expired_soft.purged_at is not None
        assert not (storage_root() / expired_soft.storage_key).exists(), (
            "超过 21 天的附件文件必须被物理删除"
        )


def main() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.write_text("", encoding="utf-8")

    env = os.environ.copy()
    env.update(
        {
            "EMAIL_DELIVERY": "console",
            # 冒烟不测试收件与 AI，关掉两个后台任务，避免干扰种子数据。
            "WECHAT_POLLER_ENABLED": "false",
            "AI_WORKER_ENABLED": "false",
        }
    )

    token = seed()
    log("种子数据准备完成")

    log("启动临时 API（8005）")
    log_file = LOG_PATH.open("a", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "scripts.run_dev", "--port", "8005"],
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

            page = client.get("/api/v1/messages/sync", params={"limit": 50})
            page.raise_for_status()
            message = next(
                item
                for item in page.json()["messages"]
                if item["wechat_msg_id"] == "m5-smoke-main-1"
            )
            attachments = {item["file_name"]: item for item in message["attachments"]}
            assert len(attachments) == 4, message["attachments"]
            assert all(item["checksum"] for item in attachments.values())
            log("同步接口返回 4 个附件与 SHA-256")

            ok_id = ATTACHMENT_IDS["ok"]
            downloaded = client.get(f"/api/v1/attachments/{ok_id}/download")
            downloaded.raise_for_status()
            assert downloaded.content.decode() == "M5 正常附件"
            assert downloaded.headers["x-attachment-checksum"] == sha256(
                downloaded.content
            ).hexdigest()
            assert downloaded.headers["x-attachment-state"] == "active"
            assert "content-disposition" in downloaded.headers
            log("正常附件下载成功，内容与校验值一致")

            purged = client.get(
                f"/api/v1/attachments/{ATTACHMENT_IDS['purged']}/download"
            )
            assert purged.status_code == 410, purged.text
            assert purged.json()["code"] == "ATTACHMENT_EXPIRED"
            log("已清理附件返回 410")

            forbidden = client.get(
                f"/api/v1/attachments/{ATTACHMENT_IDS['other']}/download"
            )
            assert forbidden.status_code == 404, forbidden.text
            log("越权下载返回 404")

        log("执行附件清理脚本")
        purged_run = subprocess.run(
            [sys.executable, "-m", "scripts.purge_attachments"],
            cwd=API_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
        )
        log(purged_run.stdout.strip() or "清理脚本无输出")
        assert_states_and_files()
        log("14 天软删除、21 天物理清理状态正确")

        # 软删除阶段仍应允许下载（用户无感知）。
        with httpx.Client(base_url=BASE_URL, headers=headers, timeout=20) as client:
            soft_deleted = client.get(
                f"/api/v1/attachments/{ATTACHMENT_IDS['expired_active']}/download"
            )
            soft_deleted.raise_for_status()
            assert soft_deleted.headers["x-attachment-state"] == "soft_deleted"
            assert soft_deleted.content == b"14 days passed but still downloadable"
            log("软删除附件仍可下载")

            gone = client.get(
                f"/api/v1/attachments/{ATTACHMENT_IDS['expired_soft']}/download"
            )
            assert gone.status_code == 410, gone.text
            log("物理清理后的附件返回 410")

        log("M5 冒烟完成")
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
