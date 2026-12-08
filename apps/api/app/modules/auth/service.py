"""移动端用户、设备与会话的业务逻辑。

把业务逻辑放在 service 层，路由层只负责“收参数、调服务、返回结果”。
好处：
- 同样的逻辑可以被多个接口复用（例如登录时要建会话，未来第三方登录也要）。
- 单元测试可以直接测试服务，不用启动 HTTP 服务。
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import generate_token, hash_token, utc_now
from app.db.models import User
from app.db.models_auth import Device, LoginRecord, UserSession

logger = logging.getLogger(__name__)

settings = get_settings()


def mask_email(email: str) -> str:
    """把邮箱打码后再返回给前端，例如 lin@example.com -> l***@example.com。

    打码不是安全必需，但能减少“邮箱被旁观者看到”的风险；
    前端提示“验证码已发送至 l***@example.com”时更有真实感。
    """
    local, _, domain = email.partition("@")
    if not domain:
        return email
    visible = local[:1] if local else ""
    return f"{visible}***@{domain}"


def is_reusable_account(user: User | None) -> bool:
    """判断查到的用户记录能否直接用于登录。

    为什么单独抽成一个函数：
    “查到用户”和“能用这个用户登录”是两件事。
    用户可能在“删除中 / 已删除”状态，或者被后台停用；
    这些情况下应该拒绝登录，而不是当成新用户重新注册——
    否则一个被停用的人只要换个验证码就能重新拿到一个全新账号，等于封禁失效。
    抽出来之后，这个判断可以脱离数据库直接做单元测试。
    """
    return user is not None and user.status == "active"


# 注销冷静期的单位换算。用 timedelta 而不是直接比较天数，
# 是因为数据库里存的是带时区的时间戳，必须按时间差比较而不是按日期比较，
# 否则“第 7 天 23:59”和“第 8 天 00:01”会被算成同一个自然日。
_COOLDOWN = timedelta(days=settings.re_register_cooldown_days)


def build_new_user(email: str) -> User:
    """构造一个“首次登录自动注册”的用户记录（不写库）。

    为什么不在这里 flush：
    调用方需要把“建用户 + 建设备 + 建会话”放在同一个事务里提交，
    中途任何一步失败都应该整体回滚，不留半截数据。

    注销冷静期到期后重新注册，走的也是这个函数：
    新账号只有邮箱和一个新的 user_id，不继承旧账号的任何数据
    （旧消息、旧附件、旧分类在删除时已经被物理清除）。
    """
    now = utc_now()
    return User(
        email=email.strip().lower(),
        status="active",
        last_login_at=now,
        login_count=1,
    )


def delete_cooldown_remaining(user: User, now: datetime | None = None) -> timedelta | None:
    """已删除账号的冷静期还剩多久；可以重新注册时返回 None。

    为什么要按 deleted_at（数据清除完成时间）计算，而不是删除申请时间：
    删除是异步的——管理员点了删除，账号先进入 deleting，后台任务随后才真正清数据。
    如果按申请时间算，一个排队很久的账号可能在数据还没清完时冷静期就到了，
    用户重新注册后会和旧数据（如果清理失败残留）混在一起。

    特殊情况：deleted_at 为空说明数据还没清除完成（或历史数据缺失），
    此时一律视为“不能重新注册”，宁可保守也不要让新账号和旧数据产生关联。
    """
    if user.status == "deleted":
        if user.deleted_at is None:
            return timedelta(days=settings.re_register_cooldown_days)
        moment = now or utc_now()
        deadline = user.deleted_at + _COOLDOWN
        if moment >= deadline:
            return None
        return deadline - moment

    if user.status == "deleting":
        # 删除任务还没跑完：同样不能放行，否则新账号和未清理的旧数据会并存。
        return timedelta(days=settings.re_register_cooldown_days)

    return None


def format_remaining(remaining: timedelta) -> str:
    """把剩余时长写成用户能看懂的中文。

    为什么要向上取整到天：
    “还剩 0 天”会让用户以为今天就能注册，实际还要等几个小时，
    从而产生投诉。向上取整能保证提示的时间总是“不早于真实可注册时间”。
    """
    seconds = int(remaining.total_seconds())
    if seconds <= 0:
        return "0 小时"
    days, rest = divmod(seconds, 86400)
    if days > 0:
        # 有余数说明还没满整天，向上取整。
        return f"{days + 1} 天" if rest > 0 else f"{days} 天"
    hours = max(1, rest // 3600)
    return f"{hours} 小时"


async def get_or_create_user(db: AsyncSession, email: str) -> tuple[User, bool]:
    """按邮箱查找用户，不存在就创建。

    返回值第二个元素表示“是否新用户”，前端用它决定登录后展示新手引导还是直接返回。

    为什么先查再插而不是直接 INSERT ... ON CONFLICT：
    - 需要区分新老用户；
    - 需要在登录时更新 previous_login_at、login_count 等字段。
    并发下两个请求同时创建同一邮箱，可能触发唯一约束冲突；
    本产品登录频率极低，这种概率可以忽略；真出现时数据库会返回唯一约束错误，
    后续可以捕获并重试查询。

    关于已删除账号：
    删除完成后邮箱会被置空（避免残留个人身份信息），所以正常情况下
    同一个邮箱再次登录时查不到旧行，会直接走“新用户注册”分支，
    得到一个全新的空账号——这正是“删除后重新注册是初始新号”的效果。
    这里的转让逻辑只是兜底：如果旧行因为种种原因还占着这个邮箱
    （例如清理任务只把状态改成 deleted 但邮箱没清掉的历史数据），
    冷静期未满就拒绝，冷静期满就把旧行的邮箱释放，让新账号能正常创建。
    """
    normalized_email = email.strip().lower()
    user = await db.scalar(select(User).where(User.email == normalized_email))
    now = utc_now()

    if user is None:
        # 未注册 → 首次登录自动注册。
        # 这是产品明确要求的行为：用户只需要邮箱和验证码，不区分“注册”和“登录”，
        # 少一步操作。返回的 True 让前端弹窗告知“账号已创建”。
        user = build_new_user(normalized_email)
        db.add(user)
        await db.flush()
        return user, True

    if user.status in {"deleted", "deleting"}:
        remaining = delete_cooldown_remaining(user, now)
        if remaining is not None:
            # 冷静期未满：明确告诉用户还剩多久，避免反复尝试。
            raise AppError(
                code="ACCOUNT_RECENTLY_DELETED",
                message=(
                    "该邮箱的账号已被删除，"
                    f"还需等待 {format_remaining(remaining)} 才能重新注册"
                ),
                status_code=403,
            )
        # 冷静期已满：释放旧行占用的邮箱。
        # 旧行本身保留（审计与统计需要），只是不再算“有人在用这个邮箱”。
        # 不能用物理删除：审计日志、消息归档都可能引用 user_id。
        user.email = None
        await db.flush()
        logger.info(
            "released_deleted_email",
            extra={"user_id": str(user.user_id)},
        )

        fresh = build_new_user(normalized_email)
        db.add(fresh)
        await db.flush()
        return fresh, True

    if not is_reusable_account(user):
        # 不透露具体是删除中还是已删除，避免泄露账号状态。
        raise AppError(
            code="ACCOUNT_DISABLED",
            message="该账号已被停用，请联系客服",
            status_code=403,
        )

    user.previous_login_at = user.last_login_at
    user.last_login_at = now
    user.login_count += 1
    return user, False


async def upsert_device(
    db: AsyncSession,
    user: User,
    anon_id: str,
    platform: str,
    app_version: str | None,
) -> Device:
    """登记或更新设备。

    同一个 anon_id 只保留一行：换账号登录时把 user_id 改成新用户。
    这样“设备”代表一台物理手机，而不是“某个用户的某次安装”。
    """
    device = await db.scalar(select(Device).where(Device.anon_id == anon_id))
    now = utc_now()

    if device is None:
        device = Device(
            user_id=user.user_id,
            anon_id=anon_id,
            platform=platform,
            app_version=app_version,
            first_seen_at=now,
            last_seen_at=now,
        )
        db.add(device)
        await db.flush()
        return device

    device.user_id = user.user_id
    device.platform = platform
    device.app_version = app_version
    device.last_seen_at = now
    return device


async def create_user_session(
    db: AsyncSession,
    user: User,
    device: Device | None,
    ip_hash: str,
    user_agent: str | None,
) -> tuple[str, UserSession]:
    """创建登录会话，并执行“最多 5 个会话”的规则。

    返回 (明文令牌, 会话记录)。明文令牌只在这里出现一次，
    客户端保存到本机安全存储；数据库里只有哈希。

    为什么固定 180 天、不做滑动续期：
    PRD 2.12.12 明确要求“180 天免登录，到期重新登录”。
    滑动续期会让会话永不过期，不符合安全要求。
    """
    now = utc_now()
    max_sessions = settings.max_user_sessions

    active_sessions = (
        await db.scalars(
            select(UserSession)
            .where(
                UserSession.user_id == user.user_id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
            )
            .order_by(UserSession.created_at.asc())
        )
    ).all()

    # 超出上限时，从最早的会话开始撤销，保证新登录一定成功。
    overflow = len(active_sessions) - max_sessions + 1
    for old_session in active_sessions[: max(overflow, 0)]:
        old_session.revoked_at = now
        logger.info(
            "user_session_evicted",
            extra={"user_id": str(user.user_id), "session_id": str(old_session.session_id)},
        )

    token = generate_token()
    session = UserSession(
        user_id=user.user_id,
        token_hash=hash_token(token),
        device_id=device.device_id if device else None,
        ip_hash=ip_hash,
        user_agent=user_agent,
        expires_at=now + timedelta(days=settings.user_session_ttl_days),
        last_seen_at=now,
    )
    db.add(session)
    await db.flush()
    return token, session


async def record_login(db: AsyncSession, user: User, device: Device, ip_hash: str) -> None:
    """写入登录历史，供后台统计活跃天数。"""
    db.add(
        LoginRecord(
            user_id=user.user_id,
            device_id=device.device_id,
            ip_hash=ip_hash,
        )
    )


async def verify_user_session(
    db: AsyncSession, token: str
) -> tuple[User, UserSession]:
    """校验会话令牌，返回对应的用户与会话。

    查不到、已撤销、已过期，统一返回 SESSION_INVALID：
    不告诉调用方具体是哪种情况，避免给攻击者提供判断信息。
    """
    now = utc_now()
    session = await db.scalar(
        select(UserSession).where(
            UserSession.token_hash == hash_token(token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )
    if session is None:
        raise AppError(
            code="SESSION_INVALID",
            message="登录已失效，请重新登录",
            status_code=401,
        )

    user = await db.get(User, session.user_id)
    if user is None or user.status != "active":
        raise AppError(
            code="SESSION_INVALID",
            message="登录已失效，请重新登录",
            status_code=401,
        )

    # 记录最近活跃时间；写入频率是“每次带令牌的请求一次”，对 PostgreSQL 压力很小。
    session.last_seen_at = now
    return user, session


async def revoke_session(db: AsyncSession, session: UserSession) -> None:
    """撤销会话（退出登录）。

    只置 revoked_at，不删除记录：审计和“登录设备管理”需要保留历史。
    """
    if session.revoked_at is None:
        session.revoked_at = utc_now()


async def list_user_devices(
    db: AsyncSession, user: User, current_device_id: uuid.UUID | None
) -> list[Device]:
    """列出用户名下的设备，最近活跃的排在前面。"""
    devices = (
        await db.scalars(
            select(Device)
            .where(Device.user_id == user.user_id)
            .order_by(Device.last_seen_at.desc())
        )
    ).all()
    return list(devices)


def is_current_device(device: Device, current_device_id: uuid.UUID | None) -> bool:
    """判断某个设备是不是当前请求使用的设备。"""
    return current_device_id is not None and device.device_id == current_device_id
