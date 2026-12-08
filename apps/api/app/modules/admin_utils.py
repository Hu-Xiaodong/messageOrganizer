"""后台接口共用的小工具。

这些函数会被多个 M6 模块引用，所以放在独立文件里：
- operator_name：把“当前管理员”转成审计里要记录的名字；
- mask_email：邮箱脱敏，列表默认不展示完整地址；
- parse_date：把前端传来的日期字符串转成带时区时间；
- percent：统一百分比四舍五入，避免各页面算法不一致。
"""

from datetime import datetime
from urllib.parse import quote

from app.core.security import utc_now
from app.modules.admin_auth.dependencies import AdminContext


def operator_name(ctx: AdminContext) -> str:
    """返回审计记录里的操作人名称。

    优先用显示名；没有显示名就用邮箱。
    不记录管理员 UUID，是因为人读审计时名字更直观；
    UUID 仍然保存在 audit_logs.admin_id 里，需要精确定位时可用。
    """
    return ctx.admin.display_name or ctx.admin.email


def mask_email(email: str | None) -> str | None:
    """把邮箱脱敏成 li••••@example.com 的形式。

    规则：
    - 本地部分（@ 前面）保留前两位，其余用 • 代替；
    - 本地部分只有一两位时全部保留，避免出现“••••”看不出是谁；
    - 域名不脱敏，运营需要看域名判断是不是企业邮箱。
    """
    if not email:
        return None
    if "@" not in email:
        return email[:2] + "••••"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        return f"{local}••••@{domain}"
    return f"{local[:2]}••••@{domain}"


def parse_date(value: str | None, *, end_of_day: bool = False) -> datetime | None:
    """解析前端传来的 ISO 日期。

    前端日期选择器通常传 2026-12-01 或 2026-12-01T10:00:00。
    解析失败时返回 None，让调用方把它当成“不筛选”，
    而不是让整个列表接口因为一个格式错误直接 500。
    """
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        # 没有时区的时间按 UTC 处理，与数据库统一。
        parsed = parsed.replace(tzinfo=utc_now().tzinfo)
    if end_of_day and parsed.hour == 0 and parsed.minute == 0:
        # 只传了日期时，筛选“截止日期”应当包含当天，而不是当天 00:00。
        parsed = parsed.replace(hour=23, minute=59, second=59)
    return parsed


def percent(numerator: float, denominator: float, digits: int = 2) -> float | None:
    """计算百分比；分母为 0 时返回 None。

    返回 None 而不是 0，是为了让前端区分“真的是 0%”和“没有数据”。
    """
    if not denominator:
        return None
    return round(numerator / denominator * 100, digits)


def csv_safe(value: object) -> str:
    """把任意值转成 CSV 安全文本。

    只做最简单的处理：
    - None 变成空字符串；
    - 时间转成 ISO 字符串；
    - 其他值转字符串。
    引号、逗号由 csv 模块负责转义，这里不重复处理。
    """
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def disposition_header(filename: str) -> str:
    """生成同时兼容中文文件名的下载响应头。

    英文文件名给老浏览器看；filename*=UTF-8 给现代浏览器看。
    两者都提供，可以避免中文文件名在部分环境变成乱码。
    """
    return f"attachment; filename=\"export.csv\"; filename*=UTF-8''{quote(filename)}"
