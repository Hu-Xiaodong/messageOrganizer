"""邮件发送。

用途：把 6 位邮箱登录验证码发给用户。

两种发送方式（由配置 EMAIL_DELIVERY 控制）：
- console：不真正发邮件，只把验证码写进服务日志。适合还没有邮箱服务商的本地开发。
- smtp：通过 SMTP（简单邮件传输协议）发给邮件服务器。
  本地开发时发到 Mailpit（一个假的邮件服务器，所有邮件都在网页里查看，不会真的发出去）。

为什么用 aiosmtplib 而不是 smtplib：
FastAPI 是异步框架，smtplib 是同步阻塞的，发邮件期间会卡住整个事件循环；
aiosmtplib 提供异步接口，发邮件时服务仍能处理其他请求。

线上通常会换成 Resend 等事务邮件服务（通过 HTTP 接口发送），
到时只需要新增一个实现，业务代码不用改。
"""

import logging
from email.message import EmailMessage

import aiosmtplib

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)

settings = get_settings()

# 邮件正文模板。纯文本版兼容所有邮箱；HTML 版更美观。
_TEXT_TEMPLATE = """你的登录验证码是：{code}

验证码 {minutes} 分钟内有效，只能使用一次。
如果不是你本人操作，请忽略这封邮件。
"""

_HTML_TEMPLATE = """\
<div style="font-family: sans-serif; max-width: 480px; margin: 0 auto;">
  <h2 style="color: #1f2937;">个人文档助手</h2>
  <p>你的登录验证码是：</p>
  <p style="font-size: 32px; letter-spacing: 8px; font-weight: bold; color: #2563eb;">
    {code}
  </p>
  <p style="color: #6b7280;">验证码 {minutes} 分钟内有效，只能使用一次。</p>
  <p style="color: #9ca3af; font-size: 12px;">如果不是你本人操作，请忽略这封邮件。</p>
</div>
"""


async def send_login_code_email(email: str, code: str) -> None:
    """发送登录验证码邮件。

    参数：
    - email：收件邮箱。
    - code：6 位数字验证码。

    发送失败会抛出 AppError（业务错误码 EMAIL_SEND_FAILED），
    由接口层转成统一错误响应，前端提示“验证码发送失败，请重试”。
    """
    minutes = settings.login_code_ttl_minutes

    if settings.email_delivery == "console":
        # 开发模式：把验证码写进日志，开发者直接复制使用。
        # 注意：生产环境绝不能使用 console，否则验证码会出现在日志系统里。
        logger.info(
            "login_code_console_delivery",
            extra={"email": email, "code": code, "ttl_minutes": minutes},
        )
        return

    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = email
    message["Subject"] = "个人文档助手 · 登录验证码"
    message.set_content(_TEXT_TEMPLATE.format(code=code, minutes=minutes))
    message.add_alternative(
        _HTML_TEMPLATE.format(code=code, minutes=minutes),
        subtype="html",
    )

    try:
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            # Mailpit 默认不要求账号密码；线上服务商一般需要。
            username=settings.smtp_username or None,
            password=settings.smtp_password or None,
            # 本地 Mailpit 不支持 TLS 加密；线上 587 端口通常要开启 STARTTLS。
            start_tls=False,
            timeout=10,
        )
    except Exception as exc:
        logger.warning(
            "login_code_email_send_failed",
            extra={"email": email, "error": str(exc)},
            exc_info=True,
        )
        raise AppError(
            code="EMAIL_SEND_FAILED",
            message="验证码发送失败，请稍后重试",
            status_code=502,
        ) from exc
