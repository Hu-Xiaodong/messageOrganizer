"""移动端账号接口。

接口清单（全部以 /api/v1 开头，具体前缀来自配置）：
- POST /auth/captcha          获取滑块验证码图片
- POST /auth/captcha/verify   提交滑块位置
- POST /auth/code             发送邮箱验证码
- POST /auth/login            邮箱验证码登录
- POST /auth/session/verify   校验登录态
- POST /auth/session/logout   退出登录
- GET  /devices               查看已登录设备

为什么登录相关接口都放在 /auth 下：
路径本身就是文档。前端看到 /auth/captcha 就知道是登录流程的一部分，
不需要再猜“这个接口是干嘛的”。
"""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.request import get_client_ip
from app.core.security import hash_ip
from app.db.session import get_db
from app.modules.auth import codes
from app.modules.auth.dependencies import AuthContext, get_auth_context
from app.modules.auth.rate_limit import check_send_allowed
from app.modules.auth.schemas import (
    CaptchaIssueRequest,
    CaptchaIssueResponse,
    CaptchaVerifyRequest,
    CaptchaVerifyResponse,
    DeviceListResponse,
    DeviceOut,
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    SendCodeRequest,
    SendCodeResponse,
    SessionInfo,
    SessionVerifyResponse,
    UserOut,
)
from app.modules.auth.service import (
    create_user_session,
    get_or_create_user,
    is_current_device,
    list_user_devices,
    mask_email,
    record_login,
    revoke_session,
    upsert_device,
)

settings = get_settings()

auth_router = APIRouter(prefix=f"{settings.api_v1_prefix}/auth", tags=["auth"])
devices_router = APIRouter(prefix=f"{settings.api_v1_prefix}/devices", tags=["devices"])


@auth_router.post("/captcha", response_model=CaptchaIssueResponse)
async def issue_captcha(
    request: Request,
    payload: CaptchaIssueRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> CaptchaIssueResponse:
    """生成滑块验证码。

    返回值里的 image 是 base64 图片，答案不在返回值里。
    邮箱是可选的：传了邮箱后，这个凭证只能给该邮箱用。
    """
    email = str(payload.email) if payload and payload.email else None
    token, image, expires_in = await codes.issue_captcha(
        db, email, hash_ip(get_client_ip(request))
    )
    return CaptchaIssueResponse(
        token=token,
        image=image,
        width=320,
        height=160,
        piece_size=44,
        piece_top=58,
        expires_in_seconds=expires_in,
    )


@auth_router.post("/captcha/verify", response_model=CaptchaVerifyResponse)
async def verify_captcha(
    payload: CaptchaVerifyRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> CaptchaVerifyResponse:
    """校验滑块位置。通过后，同一个 token 才能用于发送验证码。"""
    email = str(payload.email) if payload.email else None
    expires_in = await codes.verify_captcha(
        db,
        payload.token,
        payload.offset_x,
        email,
        hash_ip(get_client_ip(request)),
    )
    return CaptchaVerifyResponse(verified=True, expires_in_seconds=expires_in)


@auth_router.post("/code", response_model=SendCodeResponse)
async def send_code(
    payload: SendCodeRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> SendCodeResponse:
    """发送邮箱验证码。

    顺序很重要：
    1. 先检查是否勾选协议（没勾选直接拒绝，不消耗滑块凭证）。
    2. 限流检查（冷却中不消耗滑块凭证，用户 60 秒后还能用同一张图重试）。
    3. 消费滑块凭证（一次性）。
    4. 生成验证码并发送。
    """
    if not payload.agreed_terms:
        raise AppError(
            code="TERMS_NOT_AGREED",
            message="请先阅读并同意用户协议",
            status_code=400,
        )

    ip_hash = hash_ip(get_client_ip(request))
    email = str(payload.email)

    # 幂等优先：重复提交同一个 request_id（例如连点、网络重试）直接按成功返回，
    # 不重新消耗滑块凭证，也不重复发邮件。
    existing = await codes.find_code_request(db, payload.request_id)
    if existing is not None:
        if existing.email.lower() != email.strip().lower():
            raise AppError(
                code="REQUEST_ID_CONFLICT",
                message="请求编号已被使用，请重试",
                status_code=409,
            )
        return SendCodeResponse(
            cooldown_seconds=settings.login_code_cooldown_seconds,
            expires_in_seconds=settings.login_code_ttl_minutes * 60,
            masked_email=mask_email(email),
        )

    # 限流放在消费滑块之前，避免“冷却中被拒 + 滑块凭证也被作废”的双重损失。
    await check_send_allowed(db, email, ip_hash)
    await codes.consume_captcha(db, payload.captcha_token, email, ip_hash)
    expires_in = await codes.send_login_code(
        db,
        email,
        payload.request_id,
        ip_hash,
        check_limits=False,
    )

    return SendCodeResponse(
        cooldown_seconds=settings.login_code_cooldown_seconds,
        expires_in_seconds=expires_in,
        masked_email=mask_email(email),
    )


@auth_router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """邮箱验证码登录。

    首次登录自动创建用户；同邮箱再次登录复用同一条用户记录。
    """
    ip_hash = hash_ip(get_client_ip(request))
    email = str(payload.email)

    # 1. 校验并消费验证码（失败次数会单独提交，见 codes.consume_login_code）。
    await codes.consume_login_code(db, email, payload.code)

    # 2. 查找或创建用户。
    user, is_new_user = await get_or_create_user(db, email)

    # 3. 登记设备。
    device = await upsert_device(
        db,
        user,
        payload.device.anon_id,
        payload.device.platform,
        payload.device.app_version,
    )

    # 4. 创建会话，最多保留 5 个有效会话。
    token, session = await create_user_session(
        db,
        user,
        device,
        ip_hash,
        payload.user_agent,
    )

    # 5. 写登录历史。
    await record_login(db, user, device, ip_hash)

    await db.commit()

    return LoginResponse(
        token=token,
        expires_at=session.expires_at,
        user=UserOut.model_validate(user),
        is_new_user=is_new_user,
    )


@auth_router.post("/session/verify", response_model=SessionVerifyResponse)
async def verify_session(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> SessionVerifyResponse:
    """校验登录态。

    移动端启动时调用一次：有效就进入主界面，无效就跳登录页。
    同时会刷新会话的 last_seen_at。
    """
    await db.commit()
    return SessionVerifyResponse(
        user=UserOut.model_validate(ctx.user),
        session=SessionInfo(
            session_id=ctx.session.session_id,
            expires_at=ctx.session.expires_at,
            created_at=ctx.session.created_at,
            device_id=ctx.session.device_id,
        ),
    )


@auth_router.post("/session/logout", response_model=LogoutResponse)
async def logout(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> LogoutResponse:
    """退出当前会话。只撤销这一个令牌，其他设备不受影响。"""
    await revoke_session(db, ctx.session)
    await db.commit()
    return LogoutResponse(revoked=True)


@devices_router.get("", response_model=DeviceListResponse)
async def list_devices(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> DeviceListResponse:
    """列出当前用户登录过的设备，最近活跃的排在前面。"""
    devices = await list_user_devices(db, ctx.user, ctx.session.device_id)
    await db.commit()

    return DeviceListResponse(
        items=[
            DeviceOut(
                device_id=device.device_id,
                platform=device.platform,
                app_version=device.app_version,
                first_seen_at=device.first_seen_at,
                last_seen_at=device.last_seen_at,
                is_current=is_current_device(device, ctx.session.device_id),
            )
            for device in devices
        ]
    )
