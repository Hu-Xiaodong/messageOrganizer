"""帮助与支持（A-19）。

帮助页不是一堆静态文字，它要能回答三类问题：
1. 这个页面怎么用？（操作手册）
2. 现在线上到底是什么配置？（生产阈值、Prompt、模型）
3. 出问题找谁？（值班表）

反馈归集表已经建好，移动端提交入口后续接入；
后台先提供查看与状态流转，运营可以提前熟悉处理流程。
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import utc_now
from app.db.models import User
from app.db.models_ai import ConfigPrompt, ConfigThreshold, ModelRegistry, ModelRouting
from app.db.models_ops import OncallContact, UserFeedback
from app.modules.admin_utils import mask_email
from app.modules.system_admin import alerts_service

# 操作手册。按“后台页面”组织，而不是按技术模块，
# 因为运营遇到问题时先想到的是“我在哪个页面”，不是“这是哪个服务”。
MANUAL_SECTIONS = [
    {
        "key": "dashboard",
        "title": "总览与指标看板",
        "steps": [
            "总览页看五个数字：用户、消息、待审核、自动归入率、未处理告警。",
            "趋势图看近 14 天消息量与待审核量，判断积压是在增加还是下降。",
            "指标看板里标“待采集”的指标表示数据源还没接入，不代表数值为 0。",
            "指标页右上角可以导出 CSV，导出动作会记录审计。",
        ],
    },
    {
        "key": "quality",
        "title": "判定质量台",
        "steps": [
            "先看热力图：横轴是分类，纵轴是置信度区间，格子颜色越深表示条数越多。",
            "格子里的改判率 = 用户没有直接采纳 AI 建议的比例。",
            "改判率高但条数少的格子，先观察；条数多且改判率高，优先排查 Prompt。",
            "本机来源只有判定标记，没有正文，任何下钻都不会出现本机内容。",
        ],
    },
    {
        "key": "threshold",
        "title": "阈值调试",
        "steps": [
            "在调试台拖动阈值，先看分流条与人工成本变化。",
            "保存时生成新版本，旧版本不会被修改，随时可以回滚。",
            "高风险变更需要二次确认，变更前后值会写入审计。",
            "发布后 7 天内如果主指标变差，按回滚流程处理并记录原因。",
        ],
    },
    {
        "key": "classification",
        "title": "分类治理",
        "steps": [
            "先看顶部预警：分类增长过快、单分类占比过高会在这里提示。",
            "分类列表支持按名称、来源、状态筛选；改判率高的分类优先看。",
            "合并建议只在同一用户内生成，不能跨用户合并。",
            "孤儿分类（没有消息）可以批量归档；有消息的分类请先合并。",
        ],
    },
    {
        "key": "users",
        "title": "用户管理",
        "steps": [
            "列表默认脱敏邮箱，完整邮箱需要点“查看完整邮箱”并记录审计。",
            "禁用会立即撤销该用户全部移动端会话，数据保留，可恢复。",
            "删除必须输入完整邮箱确认，提交后先进入 deleting，后台异步清理。",
            "本机新增内容不上云，后台统计不到，详情页会明确提示。",
        ],
    },
    {
        "key": "flags",
        "title": "开关与灰度",
        "steps": [
            "关闭开关会强制把灰度归零；重新开启后从 0% 开始，需要手动放量。",
            "灰度档位固定为 0/1/5/10/25/50/100，避免出现无法解释的比例。",
            "同一用户在同一开关上的分组是稳定的，刷新页面不会换组。",
            "高风险开关关闭需要二次确认，避免误点影响线上。",
        ],
    },
    {
        "key": "jobs",
        "title": "定时任务",
        "steps": [
            "任务列表展示最近一次执行状态、耗时和统计结果。",
            "点“立即执行”会同步跑一次，并写一条 manual 历史。",
            "存量重跑只处理没有人工决定的消息，人工结果永远不会被覆盖。",
            "失败任务先看错误信息，再决定重试还是停用。",
        ],
    },
]


async def _config_snapshot(db: AsyncSession) -> dict:
    """当前生产配置，帮助页与健康页共用同一套查询思路。"""
    threshold = await db.scalar(
        select(ConfigThreshold).where(ConfigThreshold.label == "production")
    )
    prompt = await db.scalar(
        select(ConfigPrompt).where(ConfigPrompt.label == "production")
    )
    routing = await db.scalar(
        select(ModelRouting).where(ModelRouting.ability == "sort.classify")
    )
    model = await db.get(ModelRegistry, routing.primary_model_id) if routing else None
    return {
        "threshold": (
            {
                "version": threshold.config_version,
                "auto_sort_threshold": float(threshold.auto_sort_threshold),
                "auto_new_topic_threshold": float(threshold.auto_new_topic_threshold),
            }
            if threshold
            else None
        ),
        "prompt": (
            {
                "version": prompt.prompt_version,
                "eval_score": (
                    float(prompt.eval_score) if prompt.eval_score is not None else None
                ),
            }
            if prompt
            else None
        ),
        "model": (
            {
                "model_id": model.model_id,
                "display_name": model.display_name,
                "status": model.status,
            }
            if model
            else None
        ),
    }


async def help_content(db: AsyncSession) -> dict:
    """帮助页数据。"""
    await alerts_service.ensure_oncall(db)
    contacts = (
        await db.scalars(
            select(OncallContact)
            .where(OncallContact.active.is_(True))
            .order_by(OncallContact.escalation_order)
        )
    ).all()
    feedback_rows = (
        await db.execute(
            select(UserFeedback, User.email)
            .outerjoin(User, User.user_id == UserFeedback.user_id)
            .order_by(UserFeedback.created_at.desc())
            .limit(20)
        )
    ).all()
    feedback_total = int(
        await db.scalar(select(func.count()).select_from(UserFeedback)) or 0
    )
    return {
        "manual": MANUAL_SECTIONS,
        "config": await _config_snapshot(db),
        "oncall": [
            {
                "name": item.name,
                "role": item.role,
                "phone": item.phone,
                "email": item.email,
                "channel": item.channel,
                "escalation_order": item.escalation_order,
            }
            for item in contacts
        ],
        "feedback": {
            "total": feedback_total,
            "items": [
                {
                    "feedback_id": row.feedback_id,
                    "user_email": mask_email(email),
                    "content": row.content,
                    "contact": row.contact,
                    "status": row.status,
                    "created_at": row.created_at,
                    "handled_by": row.handled_by,
                    "handled_at": row.handled_at,
                }
                for row, email in feedback_rows
            ],
            "note": "移动端反馈提交入口将在后续里程碑接入；当前表结构与后台处理流程已就绪。",
        },
    }


async def update_feedback(
    db: AsyncSession, feedback_id: int, status: str, operator: str
) -> UserFeedback:
    """更新反馈处理状态。"""
    row = await db.get(UserFeedback, feedback_id)
    if row is None:
        raise AppError("FEEDBACK_NOT_FOUND", "反馈不存在", 404)
    row.status = status
    row.handled_by = operator
    row.handled_at = utc_now()
    await db.flush()
    return row
