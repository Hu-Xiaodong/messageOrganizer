"""移动端微信收件接口。

接口清单（前缀 /api/v1/wechat，全部要求登录）：
- GET  /binding                      查看当前绑定状态
- POST /binding/start                开始绑定，返回二维码
- POST /binding/cancel               取消尚未完成的扫码
- POST /binding/disconnect           断开微信收件
- POST /binding/test-message/regenerate  重新生成测试消息
- POST /dev/confirm                  模拟微信确认（仅开发环境 + fake 适配器）
- POST /dev/message                  模拟收到一条微信消息（同上）
- POST /dev/auth-invalid             模拟授权失效（同上）
- POST /dev/rate-limit               模拟 -14 限流（同上）

为什么调试接口也要求登录：
即使是模拟，也只能操作“当前登录用户自己的绑定”，
否则任何人都能给别人的 bot 塞消息，开发环境的隔离也会失效。
生产环境通过配置强制关闭这些路由（返回 404）。
"""

import base64
import binascii

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import User
from app.db.models_wechat import WechatBinding
from app.db.session import get_db
from app.modules.auth.dependencies import AuthContext, get_auth_context
from app.modules.wechat import service
from app.modules.wechat.factory import get_wechat_adapter
from app.modules.wechat.schemas import (
    BindingStatusResponse,
    SimulateEventResponse,
    SimulateMessageRequest,
    SimulateMessageResponse,
)

settings = get_settings()

wechat_router = APIRouter(
    prefix=f"{settings.api_v1_prefix}/wechat",
    tags=["wechat"],
)


def _to_response(binding: WechatBinding) -> BindingStatusResponse:
    """把数据库行转换成移动端需要的状态结构。

    注意：游标、worker、微信账号 ID 等内部字段一律不返回。
    """
    return BindingStatusResponse(
        status=service.effective_status(binding),
        bot_id=service.mask_bot_id(binding.bot_id),
        qr_payload=binding.qr_payload,
        qr_expires_at=binding.qr_expires_at,
        test_message_text=binding.test_message_text,
        verify_deadline=binding.verify_deadline,
        bound_at=binding.bound_at,
        rate_limited_until=binding.rate_limited_until,
        verify_timeout_minutes=settings.wechat_verify_timeout_minutes,
        dev_tools_enabled=settings.wechat_dev_tools_enabled,
    )


async def _load_own_binding(
    db: AsyncSession, user: User, *, required: bool = True
) -> WechatBinding | None:
    """读取当前用户的绑定；不存在时按需报错。"""
    binding = await service.get_binding(db, user.user_id)
    if binding is None and required:
        raise AppError("WECHAT_BINDING_NOT_FOUND", "还没有绑定微信收件", 404)
    return binding


def _ensure_dev_tools() -> None:
    """开发调试接口的统一闸门。

    不在开发环境或没有使用 fake 适配器时，直接当作路由不存在（404），
    避免暴露“可以模拟微信事件”的能力。
    """
    if not settings.wechat_dev_tools_enabled:
        raise AppError("NOT_FOUND", "接口不存在", 404)


@wechat_router.get("/binding", response_model=BindingStatusResponse)
async def get_binding_status(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> BindingStatusResponse:
    """查看当前绑定状态。

    每次读取都顺手处理“二维码是否过期”“限流是否到期”，
    这样前端轮询状态时不需要服务端再跑额外的定时任务。
    """
    binding = await service.get_binding(db, ctx.user.user_id)
    if binding is None:
        # 没有绑定记录时，返回一个稳定的 unbound 状态，而不是 404。
        # 页面第一次进入就能正常展示“绑定微信收件”按钮。
        return BindingStatusResponse(
            status="unbound",
            verify_timeout_minutes=settings.wechat_verify_timeout_minutes,
            dev_tools_enabled=settings.wechat_dev_tools_enabled,
        )
    binding = await service.refresh_binding_state(db, binding)
    return _to_response(binding)


@wechat_router.post("/binding/start", response_model=BindingStatusResponse)
async def start_binding(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> BindingStatusResponse:
    """开始绑定，返回二维码内容与过期时间。

    重复点击是幂等的：已有有效二维码时返回同一个，不会刷掉用户正在扫的码。
    """
    binding = await service.start_binding(db, ctx.user)
    binding = await service.refresh_binding_state(db, binding)
    return _to_response(binding)


@wechat_router.post("/binding/cancel", response_model=BindingStatusResponse)
async def cancel_binding(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> BindingStatusResponse:
    """取消扫码，回到未绑定。

    已绑定成功的连接不允许走这里，必须显式断开，避免误触。
    """
    binding = await service.cancel_binding(db, ctx.user.user_id)
    if binding is None:
        return BindingStatusResponse(
            status="unbound",
            verify_timeout_minutes=settings.wechat_verify_timeout_minutes,
            dev_tools_enabled=settings.wechat_dev_tools_enabled,
        )
    return _to_response(binding)


@wechat_router.post("/binding/disconnect", response_model=BindingStatusResponse)
async def disconnect_binding(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> BindingStatusResponse:
    """断开微信收件。断开后停止接收新消息，本机已保存的消息仍可查看。"""
    binding = await service.disconnect_binding(db, ctx.user.user_id)
    if binding is None:
        return BindingStatusResponse(
            status="unbound",
            verify_timeout_minutes=settings.wechat_verify_timeout_minutes,
            dev_tools_enabled=settings.wechat_dev_tools_enabled,
        )
    return _to_response(binding)


@wechat_router.post(
    "/binding/test-message/regenerate", response_model=BindingStatusResponse
)
async def regenerate_test_message(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> BindingStatusResponse:
    """待验证阶段重新生成测试文本（PRD E-14 的排障入口之一）。"""
    binding = await service.regenerate_test_message(db, ctx.user.user_id)
    return _to_response(binding)


# ===== 开发调试接口 =====
# 这些接口只在 WECHAT_ADAPTER=fake 且非生产环境时可用。
# 页面上的“模拟”按钮仅在 dev_tools_enabled=true 时显示。


@wechat_router.post("/dev/confirm", response_model=SimulateEventResponse)
async def simulate_wechat_confirm(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> SimulateEventResponse:
    """模拟用户在微信里扫码并确认授权。

    真实环境中这个动作发生在微信客户端，服务端只能通过轮询感知；
    本地没有真实 bot，必须由调试接口触发，否则流程走不下去。
    """
    _ensure_dev_tools()
    binding = await _load_own_binding(db, ctx.user)
    assert binding is not None
    if binding.status != "qr_wait" or not binding.bind_session_id:
        raise AppError("WECHAT_NOT_QR_WAIT", "当前不在等待扫码状态", 409)

    adapter = get_wechat_adapter()
    confirm = getattr(adapter, "confirm_bind_session", None)
    if confirm is None:
        raise AppError("WECHAT_ADAPTER_UNSUPPORTED", "当前适配器不支持模拟确认", 400)

    accepted = bool(await confirm(binding.bind_session_id))
    if not accepted:
        raise AppError("WECHAT_QR_EXPIRED", "二维码已过期，请重新获取", 409)
    return SimulateEventResponse(accepted=True)


@wechat_router.post("/dev/message", response_model=SimulateMessageResponse)
async def simulate_incoming_message(
    payload: SimulateMessageRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> SimulateMessageResponse:
    """模拟从微信发来一条消息。

    用于本地演示“收消息 → 去重入库 → 测试消息匹配”。
    同一个 wechat_msg_id 重复投递时，数据库唯一索引会拦住，
    可以通过这个接口验证“重复投递只入库 1 条”。
    """
    _ensure_dev_tools()
    if not payload.body and not payload.attachments:
        raise AppError("WECHAT_EMPTY_MESSAGE", "消息内容不能为空", 400)

    binding = await _load_own_binding(db, ctx.user)
    assert binding is not None
    if binding.status not in {"active", "pending_verify"}:
        raise AppError("WECHAT_NOT_CONNECTED", "微信收件尚未连接", 409)

    attachments = []
    for item in payload.attachments:
        try:
            content = base64.b64decode(item.content_base64, validate=True)
        except (binascii.Error, ValueError) as error:
            raise AppError(
                "WECHAT_ATTACHMENT_INVALID",
                f"附件 {item.file_name} 的内容不是合法的 Base64",
                400,
            ) from error
        attachments.append(
            {
                "file_name": item.file_name,
                "mime_type": item.mime_type,
                "attachment_type": item.attachment_type,
                "content_hex": content.hex(),
            }
        )

    adapter = get_wechat_adapter()
    enqueue = getattr(adapter, "enqueue_message", None)
    if enqueue is None:
        raise AppError("WECHAT_ADAPTER_UNSUPPORTED", "当前适配器不支持模拟消息", 400)

    message_id = await enqueue(
        binding.bot_id,
        body=payload.body,
        msg_type=payload.msg_type,
        wechat_msg_id=payload.wechat_msg_id,
        attachments=attachments,
    )
    return SimulateMessageResponse(queued=True, wechat_msg_id=message_id)


@wechat_router.post("/dev/auth-invalid", response_model=SimulateEventResponse)
async def simulate_auth_invalid(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> SimulateEventResponse:
    """模拟平台返回凭据失效。

    轮询器连续 3 次收到该错误后会把绑定置为 expired；
    页面上会看到“微信授权已失效，请重新授权”。
    """
    _ensure_dev_tools()
    binding = await _load_own_binding(db, ctx.user)
    assert binding is not None
    adapter = get_wechat_adapter()
    simulate = getattr(adapter, "simulate_auth_invalid", None)
    if simulate is None:
        raise AppError("WECHAT_ADAPTER_UNSUPPORTED", "当前适配器不支持模拟失效", 400)
    await simulate(binding.bot_id)
    return SimulateEventResponse(accepted=True)


@wechat_router.post("/dev/rate-limit", response_model=SimulateEventResponse)
async def simulate_rate_limit(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> SimulateEventResponse:
    """模拟平台 -14 限流。

    下一次轮询会命中限流，绑定暂停 1 小时；
    移动端显示“收件暂停，预计 HH:mm 恢复”，后台限流计数 +1。
    """
    _ensure_dev_tools()
    binding = await _load_own_binding(db, ctx.user)
    assert binding is not None
    adapter = get_wechat_adapter()
    simulate = getattr(adapter, "simulate_rate_limit", None)
    if simulate is None:
        raise AppError("WECHAT_ADAPTER_UNSUPPORTED", "当前适配器不支持模拟限流", 400)
    await simulate(binding.bot_id)
    return SimulateEventResponse(accepted=True)
