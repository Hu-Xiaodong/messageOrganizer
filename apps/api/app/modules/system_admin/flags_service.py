"""功能开关与灰度（A-13）。

三个必须遵守的语义：
1. 关闭 ≠ 灰度 0%。
   关闭表示能力不存在，任何比例都不生效；
   灰度 0% 表示能力存在，但暂时没有人命中。
   所以关闭时强制把 rollout 归零，重新开启时也从 0% 开始，必须手动放量。

2. 分桶必须稳定。
   同一个用户在同一开关上，无论刷新、换网络还是隔天访问，都必须命中同一组。
   实现方式：对“用户标识 + 开关标识”做哈希，再对 100 取余。
   不使用随机数，也不使用 Python 内置 hash（它每次进程启动会加盐，不稳定）。

3. 高风险开关要二次确认。
   ai.auto_sort、wechat.polling 关闭会影响线上链路，
   接口要求前端明确传 confirm=true，避免误点。
"""

import hashlib

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import User
from app.db.models_ops import FLAG_ROLLOUT_LEVELS, FeatureFlag

# 默认开关。迁移里已经写入一份，这里再保留一份用于：
# - 测试环境用 create_all 建表时没有迁移数据；
# - 以后新增开关时，老环境升级后也能自动补齐。
DEFAULT_FLAGS = [
    {
        "flag_key": "ai.auto_sort",
        "name": "AI 自动归类",
        "description": "关闭后新消息不再自动归类，退回待归类由用户手动处理；已归类记录不受影响。",
        "enabled": True,
        "rollout_percent": 100,
        "high_risk": True,
    },
    {
        "flag_key": "ai.auto_new_topic",
        "name": "AI 自动建类",
        "description": "允许 AI 在无匹配分类时自动新建分类。风险高，默认关闭。",
        "enabled": False,
        "rollout_percent": 0,
        "high_risk": True,
    },
    {
        "flag_key": "voice.entry",
        "name": "语音入口",
        "description": "控制 App 内语音入口是否可见。本期默认关闭。",
        "enabled": False,
        "rollout_percent": 0,
        "high_risk": False,
    },
    {
        "flag_key": "wechat.polling",
        "name": "微信服务端轮询",
        "description": "关闭后微信收件整体停止且不保留未读，属于高风险操作。",
        "enabled": True,
        "rollout_percent": 100,
        "high_risk": True,
    },
    {
        "flag_key": "library.migrate",
        "name": "资料库迁移",
        "description": "控制 App 资料库目录迁移入口。",
        "enabled": True,
        "rollout_percent": 100,
        "high_risk": False,
    },
    {
        "flag_key": "local.sort_on_device",
        "name": "本机消息端侧判定",
        "description": "关闭后本机新增消息全部进入待归类，不在设备上做规则归类。",
        "enabled": True,
        "rollout_percent": 100,
        "high_risk": False,
    },
    {
        "flag_key": "admin.quality_dashboard",
        "name": "判定质量台",
        "description": "控制后台判定质量台是否可用。",
        "enabled": True,
        "rollout_percent": 100,
        "high_risk": False,
    },
]


async def ensure_flags(db: AsyncSession) -> None:
    """补齐缺失的默认开关。"""
    existing = set(
        (await db.scalars(select(FeatureFlag.flag_key))).all()
    )
    added = False
    for item in DEFAULT_FLAGS:
        if item["flag_key"] in existing:
            continue
        db.add(FeatureFlag(**item, updated_by="system"))
        added = True
    if added:
        await db.commit()


def flag_bucket(flag_key: str, subject_id: str) -> int:
    """计算分桶值（0–99）。

    为什么用 SHA-256 而不是 Python 的 hash()：
    Python 的 hash() 对字符串默认带随机盐，同一个用户重启服务后可能换组；
    灰度分桶要求跨进程、跨天稳定，必须用确定性哈希。

    为什么把 flag_key 放进去：
    不同开关之间相互独立。用户 A 可能在 ai.auto_sort 命中 25%，
    但在 voice.entry 不命中；如果只用用户 ID，所有开关会一起开、一起关。
    """
    digest = hashlib.sha256(f"{subject_id}:{flag_key}".encode()).hexdigest()
    return int(digest[:8], 16) % 100


def flag_to_public(row: FeatureFlag, total_users: int) -> dict:
    """把开关行转成前端结构，并换算影响人数。

    只显示 25% 不够直观，运营需要知道“大约多少人”。
    影响人数 = 总用户数 × 比例，向上取整，避免 0.4 人被显示成 0。
    """
    estimated = 0
    if row.enabled and row.rollout_percent > 0:
        estimated = int(total_users * row.rollout_percent / 100 + 0.999)
    return {
        "flag_key": row.flag_key,
        "name": row.name,
        "description": row.description,
        "enabled": row.enabled,
        "rollout_percent": row.rollout_percent,
        "high_risk": row.high_risk,
        "updated_by": row.updated_by,
        "updated_at": row.updated_at,
        "estimated_users": estimated,
        "total_users": total_users,
    }


async def list_flags(db: AsyncSession) -> dict:
    """列出全部开关。"""
    await ensure_flags(db)
    total_users = int(
        await db.scalar(
            select(func.count()).select_from(User).where(User.status != "deleted")
        )
        or 0
    )
    rows = (
        await db.scalars(select(FeatureFlag).order_by(FeatureFlag.flag_key))
    ).all()
    return {
        "items": [flag_to_public(row, total_users) for row in rows],
        "rollout_levels": list(FLAG_ROLLOUT_LEVELS),
        "total_users": total_users,
    }


async def update_flag(
    db: AsyncSession,
    *,
    flag_key: str,
    enabled: bool | None,
    rollout_percent: int | None,
    confirm: bool,
    operator: str,
) -> dict:
    """修改开关状态或灰度比例。"""
    row = await db.get(FeatureFlag, flag_key)
    if row is None:
        raise AppError("FLAG_NOT_FOUND", "开关不存在", 404)

    before = {
        "enabled": row.enabled,
        "rollout_percent": row.rollout_percent,
    }

    status_changed = enabled is not None and enabled != row.enabled
    if row.high_risk and status_changed and not confirm:
        raise AppError(
            "FLAG_CONFIRM_REQUIRED",
            "该开关属于高风险操作，请二次确认后再提交",
            409,
            details={"flag_key": flag_key, "high_risk": True},
        )

    if enabled is not None:
        row.enabled = enabled
        if not enabled:
            # 关闭时灰度不生效，强制归零，避免界面显示“关着但记着 50%”。
            row.rollout_percent = 0
        elif status_changed:
            # 从关到开：从 0% 开始，必须手动放量，避免“一开就全量”。
            row.rollout_percent = 0

    if rollout_percent is not None:
        if rollout_percent not in FLAG_ROLLOUT_LEVELS:
            raise AppError(
                "FLAG_ROLLOUT_INVALID",
                "灰度只能是 0 / 1 / 5 / 10 / 25 / 50 / 100 七档",
                400,
            )
        if not row.enabled and rollout_percent > 0:
            raise AppError(
                "FLAG_DISABLED_ROLLOUT",
                "开关关闭时灰度必须为 0",
                400,
            )
        row.rollout_percent = rollout_percent

    row.updated_by = operator
    await db.flush()
    # updated_at 由数据库的 onupdate=now() 生成，flush 之后这个属性会被标记为过期。
    # 如果直接读取，SQLAlchemy 会在同步代码里发起一次查询，异步环境会抛
    # MissingGreenlet 错误。这里显式 refresh，把新时间读回来再返回给前端。
    await db.refresh(row)

    total_users = int(
        await db.scalar(
            select(func.count()).select_from(User).where(User.status != "deleted")
        )
        or 0
    )
    return {
        "before": before,
        "after": {"enabled": row.enabled, "rollout_percent": row.rollout_percent},
        "flag": flag_to_public(row, total_users),
    }


async def evaluate_flag(db: AsyncSession, flag_key: str, subject_id: str) -> dict:
    """判断某个用户是否命中开关。

    这个接口主要给两处使用：
    - 移动端拉配置时，服务端按用户 ID 判断该能力是否可见；
    - 自动化测试验证分桶稳定性（AC-C-27）。
    """
    row = await db.get(FeatureFlag, flag_key)
    if row is None:
        raise AppError("FLAG_NOT_FOUND", "开关不存在", 404)
    bucket = flag_bucket(flag_key, subject_id)
    hit = row.enabled and bucket < row.rollout_percent
    return {
        "flag_key": flag_key,
        "subject_id": subject_id,
        "enabled": row.enabled,
        "rollout_percent": row.rollout_percent,
        "bucket": bucket,
        "hit": hit,
    }
