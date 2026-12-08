"""fake 微信适配器：用 Redis 模拟 ClawBot 的行为。

为什么需要它：
- 真实的 ClawBot 需要用户用微信扫码，自动化测试和 CI 不可能扫码；
- 开发阶段没有稳定可用的真实 bot，接口联调会被卡住；
- 故障场景（授权失效、-14 限流、重复投递）在真实平台很难主动构造。

它模拟了这些行为：
- 创建二维码会话，等待“微信确认”；
- 拉取消息时按游标返回增量，游标就是一个自增数字；
- 可以注入授权失效、-14 限流、重复消息；
- 附件内容直接放在消息里，省去对象存储依赖。

数据全部放在 Redis，不落 PostgreSQL：
fake 只是开发工具，进程重启后模拟状态丢失可以接受；
业务数据（绑定关系、消息）仍然写数据库，和真实适配器完全一致。
"""

import hashlib
import json
import secrets
from datetime import datetime, timedelta

from redis.asyncio import Redis

from app.core.security import utc_now
from app.modules.wechat.adapter import (
    BindSession,
    BindSessionState,
    InboundAttachment,
    InboundMessage,
    PollResult,
    WechatAuthInvalidError,
    WechatRateLimitedError,
)

# Redis 键前缀统一加 mo:（message organizer），避免和其他项目的键混在一起。
_BIND_KEY = "mo:wechat:fake:bind:{session_id}"
_INBOX_KEY = "mo:wechat:fake:inbox:{bot_id}"
_AUTH_INVALID_KEY = "mo:wechat:fake:auth_invalid:{bot_id}"
_RATE_LIMIT_KEY = "mo:wechat:fake:rate_limit:{bot_id}"


class FakeClawbotAdapter:
    """用 Redis 实现的 ClawBot 模拟器。"""

    def __init__(self, redis: Redis, qr_ttl_seconds: int) -> None:
        self._redis = redis
        self._qr_ttl_seconds = qr_ttl_seconds

    async def start_bind_session(self) -> BindSession:
        """创建一个“等待扫码”的会话。

        二维码内容用一个自定义协议链接表示。真实的 ClawBot 会返回平台链接，
        但 App 的职责只是把这段字符串画成二维码，所以 fake 用什么都行。
        """
        session_id = f"BND{secrets.token_hex(12)}"
        now = utc_now()
        expires_at = now + timedelta(seconds=self._qr_ttl_seconds)
        key = _BIND_KEY.format(session_id=session_id)
        await self._redis.hset(
            key,
            mapping={
                "state": "waiting",
                "expires_at": expires_at.isoformat(),
                "account_id": "",
            },
        )
        # 给键设置过期时间，过期的会话自动消失，不用额外清理任务。
        await self._redis.expire(key, self._qr_ttl_seconds + 60)
        return BindSession(
            session_id=session_id,
            qr_payload=f"message-organizer://wechat/bind/{session_id}",
            expires_at=expires_at,
        )

    async def poll_bind_session(self, session_id: str) -> BindSessionState:
        """查询二维码会话是否已被“微信确认”。"""
        key = _BIND_KEY.format(session_id=session_id)
        data = await self._redis.hgetall(key)
        if not data:
            return BindSessionState(state="expired")

        state = _decode(data.get("state", "waiting")) or "waiting"
        expires_at = _parse_time(data.get("expires_at"))
        if expires_at is None or utc_now() >= expires_at:
            # 过期后立刻把状态写成 expired，后续查询得到一致结果。
            await self._redis.hset(key, "state", "expired")
            return BindSessionState(state="expired")

        if state == "confirmed":
            account_id = _decode(data.get("account_id"))
            return BindSessionState(
                state="confirmed",
                wechat_account_id=account_id or None,
            )
        return BindSessionState(state=state)

    async def poll_updates(self, bot_id: str, cursor: str | None) -> PollResult:
        """按游标从 Redis 列表里取新消息。

        游标就是列表下标：0 表示一条都没拉过，5 表示前 5 条已消费。
        真实平台返回的是不透明字符串，这里故意用最简单的形式，
        提醒上层“不要解析游标，只保存和回传”。
        """
        if await self._redis.exists(_AUTH_INVALID_KEY.format(bot_id=bot_id)):
            raise WechatAuthInvalidError("模拟：微信授权已失效")

        if await self._redis.exists(_RATE_LIMIT_KEY.format(bot_id=bot_id)):
            raise WechatRateLimitedError("模拟：命中平台 -14 限流")

        offset = _parse_cursor(cursor)
        key = _INBOX_KEY.format(bot_id=bot_id)
        raw_items = await self._redis.lrange(key, offset, offset + 49)

        messages: list[InboundMessage] = []
        for raw in raw_items:
            payload = json.loads(raw)
            attachments = [
                InboundAttachment(
                    file_name=item["file_name"],
                    mime_type=item["mime_type"],
                    file_size=item["file_size"],
                    checksum=item["checksum"],
                    attachment_type=item["attachment_type"],
                    content=bytes.fromhex(item["content_hex"]),
                )
                for item in payload.get("attachments", [])
            ]
            messages.append(
                InboundMessage(
                    wechat_msg_id=payload["wechat_msg_id"],
                    from_user_id=payload["from_user_id"],
                    msg_type=payload["msg_type"],
                    body=payload.get("body"),
                    voice_transcript=payload.get("voice_transcript"),
                    occurred_at=_parse_time(payload["occurred_at"]) or utc_now(),
                    attachments=attachments,
                )
            )

        next_cursor = str(offset + len(messages)) if messages else cursor
        return PollResult(
            messages=messages,
            next_cursor=next_cursor,
            # fake 不真的阻塞 35 秒，返回一个较短的建议值即可。
            longpolling_timeout_ms=1000,
        )

    async def unbind(self, bot_id: str) -> None:
        """模拟平台解绑：清掉待拉取的消息与故障标记。"""
        await self._redis.delete(
            _INBOX_KEY.format(bot_id=bot_id),
            _AUTH_INVALID_KEY.format(bot_id=bot_id),
            _RATE_LIMIT_KEY.format(bot_id=bot_id),
        )

    # ===== 以下方法只给开发调试接口使用，不在 WechatAdapter 协议里 =====

    async def confirm_bind_session(self, session_id: str) -> bool:
        """模拟“用户用微信扫码并在微信里确认”。

        真实环境中这个动作发生在微信客户端，服务端只能通过轮询知道结果；
        这里提供一个调试入口，让本地流程可以完整走通。
        """
        key = _BIND_KEY.format(session_id=session_id)
        data = await self._redis.hgetall(key)
        if not data:
            return False
        expires_at = _parse_time(data.get("expires_at"))
        if expires_at is None or utc_now() >= expires_at:
            await self._redis.hset(key, "state", "expired")
            return False
        account_id = _decode(data.get("account_id")) or f"wx_fake_{secrets.token_hex(4)}"
        await self._redis.hset(key, mapping={"state": "confirmed", "account_id": account_id})
        return True

    async def enqueue_message(
        self,
        bot_id: str,
        *,
        body: str | None,
        msg_type: int = 1,
        wechat_msg_id: str | None = None,
        from_user_id: str = "wx_fake_sender",
        voice_transcript: str | None = None,
        occurred_at: datetime | None = None,
        attachments: list[dict] | None = None,
    ) -> str:
        """向某个 bot 的模拟收件箱投递一条消息，返回消息 ID。

        attachments 里每一项包含 file_name、mime_type、attachment_type、content_hex，
        大小和 SHA-256 在这里算，避免调用方重复实现。
        """
        message_id = wechat_msg_id or f"wxm_{secrets.token_hex(8)}"
        prepared_attachments = []
        for item in attachments or []:
            content = bytes.fromhex(item["content_hex"])
            prepared_attachments.append(
                {
                    "file_name": item["file_name"],
                    "mime_type": item["mime_type"],
                    "attachment_type": item["attachment_type"],
                    "file_size": len(content),
                    "checksum": hashlib.sha256(content).hexdigest(),
                    "content_hex": item["content_hex"],
                }
            )

        payload = {
            "wechat_msg_id": message_id,
            "from_user_id": from_user_id,
            "msg_type": msg_type,
            "body": body,
            "voice_transcript": voice_transcript,
            "occurred_at": (occurred_at or utc_now()).isoformat(),
            "attachments": prepared_attachments,
        }
        await self._redis.rpush(
            _INBOX_KEY.format(bot_id=bot_id),
            json.dumps(payload, ensure_ascii=False),
        )
        return message_id

    async def simulate_auth_invalid(self, bot_id: str) -> None:
        """让下一次轮询返回“授权失效”。"""
        await self._redis.set(_AUTH_INVALID_KEY.format(bot_id=bot_id), "1")

    async def simulate_rate_limit(self, bot_id: str) -> None:
        """让下一次轮询返回 -14 限流。"""
        await self._redis.set(_RATE_LIMIT_KEY.format(bot_id=bot_id), "1")

    async def clear_simulated_failures(self, bot_id: str) -> None:
        """清除故障标记，便于演示“恢复后继续收件”。"""
        await self._redis.delete(
            _AUTH_INVALID_KEY.format(bot_id=bot_id),
            _RATE_LIMIT_KEY.format(bot_id=bot_id),
        )


def _parse_time(value: str | bytes | None) -> datetime | None:
    """把 ISO 8601 字符串解析成带时区的时间。

    为什么用 datetime.fromisoformat 而不是自己写正则：
    Python 3.11 起它能直接解析带 Z 和毫秒的标准格式，出错会抛 ValueError。
    为什么参数允许 bytes：Redis 返回的哈希键值可能是 bytes（取决于 decode_responses 配置），
    这里统一解码成字符串再解析，避免调用方各写一遍。
    """
    if not value:
        return None
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="ignore")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _decode(value: str | bytes | None) -> str | None:
    """把 Redis 读出的值统一成字符串；bytes 按 UTF-8 解码，None 原样返回。"""
    if value is None:
        return None
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="ignore")
    return value


def _parse_cursor(cursor: str | None) -> int:
    """把 fake 游标转成列表下标；非法值当作 0，从头开始。

    真实适配器不需要这个函数，因为游标对它是不透明字符串。
    """
    if not cursor:
        return 0
    try:
        return max(int(cursor), 0)
    except ValueError:
        return 0
