"""生成微信收件监控的演示数据。

用途：
- 本地打开后台“微信收件监控”时，能看到完整的 KPI、健康度、失败分布与 Worker 表格；
- 截图与面试演示不用先手动绑定多个微信账号。

特点：
- 幂等：每次运行先删除 demo-wechat- 开头的演示用户（级联删除绑定），再重新写入；
- 只写演示数据，不动真实用户；
- 生产环境拒绝执行。

运行：
    cd apps/api
    uv run python -m scripts.seed_wechat_demo
"""

from datetime import timedelta

from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import utc_now
from app.db.models import User
from app.db.models_wechat import WechatBinding, WechatPollEvent

settings = get_settings()

# 演示账号前缀，用于识别与清理。
DEMO_EMAIL_PREFIX = "demo-wechat-"


def main() -> None:
    if settings.is_production:
        raise SystemExit("生产环境禁止写入演示数据")

    engine = create_engine(settings.database_url)
    now = utc_now()

    with Session(engine) as session:
        # 先清理上一轮演示账号。users 删除会级联删除绑定。
        session.execute(delete(User).where(User.email.like(f"{DEMO_EMAIL_PREFIX}%")))
        session.flush()

        demo_rows = [
            # (邮箱, 状态, bot 后缀, 限流中, 最后轮询秒数, worker)
            ("demo-wechat-01@example.com", "active", "7f3a9c2d", False, 12, "worker-02"),
            ("demo-wechat-02@example.com", "active", "91c2ab44", False, 9, "worker-05"),
            ("demo-wechat-03@example.com", "active", "3e88cd10", True, 2520, "worker-01"),
            ("demo-wechat-04@example.com", "pending_verify", "b410ee73", False, 15, "worker-02"),
            ("demo-wechat-05@example.com", "expired", "55aa10c9", False, 86400, None),
        ]

        bindings: list[WechatBinding] = []
        for index, (email, status, suffix, limited, seconds_ago, worker) in enumerate(
            demo_rows
        ):
            user = User(email=email, display_name=f"演示用户 {index + 1}")
            session.add(user)
            session.flush()

            binding = WechatBinding(
                user_id=user.user_id,
                bot_id=f"bot_{suffix}",
                status=status,
                wechat_account_id=f"wx_demo_{suffix}",
                poll_cursor=str(10 + index),
                poll_cursor_at=now - timedelta(seconds=seconds_ago),
                last_poll_at=now - timedelta(seconds=seconds_ago),
                poll_worker_id=worker,
                poll_lock_until=(now + timedelta(seconds=60)) if worker else None,
                rate_limited_until=(now + timedelta(minutes=42)) if limited else None,
                bound_at=now - timedelta(days=3),
                verify_deadline=(now + timedelta(minutes=18))
                if status == "pending_verify"
                else None,
                test_message_text="收件测试 1024"
                if status == "pending_verify"
                else None,
                verify_session_id="VFYdemo1024" if status == "pending_verify" else None,
                created_at=now - timedelta(days=3),
            )
            session.add(binding)
            bindings.append(binding)

        session.flush()

        # 轮询事件：让“失败原因分布”和“今日去重命中”有数据。
        events = [
            ("auth_invalid", 5, "授权失效"),
            ("rate_limited", 3, "-14 限流"),
            ("timeout", 2, "长轮询超时"),
            ("dedupe", 2, "重复消息"),
        ]
        for event_type, count, detail in events:
            for number in range(count):
                session.add(
                    WechatPollEvent(
                        binding_id=bindings[number % len(bindings)].binding_id,
                        bot_id=bindings[number % len(bindings)].bot_id,
                        worker_id="worker-02",
                        event_type=event_type,
                        detail=detail,
                        message_count=1 if event_type == "dedupe" else 0,
                        latency_ms=420 if event_type == "timeout" else None,
                        created_at=now - timedelta(hours=number + 1),
                    )
                )

        session.commit()

        count = session.scalar(
            select(User).where(User.email.like(f"{DEMO_EMAIL_PREFIX}%")).limit(1)
        )
        print(f"演示数据已写入，示例账号：{count.email if count else '无'}")


if __name__ == "__main__":
    main()
