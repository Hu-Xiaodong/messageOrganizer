"""微信平台适配器接口。

为什么要先定义接口，而不是直接在业务代码里调 ClawBot：
1. 真实 ClawBot 的协议细节还在核验（绑定确认字段、消息类型、错误码），
   如果业务代码直接依赖它，协议一变就要改一大片。
2. 开发和自动化测试不能依赖外部网络与真实微信账号，需要 fake 实现。
3. 面试时能讲清楚“什么是适配器模式”：把“平台差异”关在一个类里，
   上层只认统一的方法签名。以后接第二个平台（例如企业微信）只需新增实现。

接口包含四类能力：
- 绑定会话：创建二维码、查询扫码结果；
- 拉取消息：带不透明游标的长轮询；
- 解绑：通知平台停止推送；
- 下载附件：按 storage_key 返回文件内容（真实实现走对象存储或平台下载接口）。
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


class WechatAdapterError(Exception):
    """适配器基础异常。

    上层轮询器只区分三种情况：
    - 普通失败：网络抖动、5xx，连续 3 次后退避；
    - 凭据失效：用户取消了微信授权，绑定进入 expired；
    - 限流：平台返回 -14，暂停 1 小时。
    所以这里用三个子类表达，而不是让上层解析错误字符串。
    """


class WechatAuthInvalidError(WechatAdapterError):
    """平台判定凭据失效。典型场景：用户在微信里解除了 ClawBot 授权。"""


class WechatRateLimitedError(WechatAdapterError):
    """命中平台限流（-14）。官方要求暂停该账号请求 1 小时。"""


class WechatPollError(WechatAdapterError):
    """普通轮询失败：超时、网络错误、平台 5xx。"""


@dataclass(frozen=True)
class BindSession:
    """一次二维码绑定会话。

    session_id 是我们自己生成并保存的标识，用来和轮询结果对应；
    qr_payload 是二维码里真正要编码的内容，App 只负责画成二维码。
    """

    session_id: str
    qr_payload: str
    expires_at: datetime


@dataclass(frozen=True)
class BindSessionState:
    """扫码会话的当前状态。

    state 只有四种：
    - waiting：还没人扫码或还没在微信里确认；
    - confirmed：微信侧已确认，可以建立绑定；
    - expired：二维码过期或会话被作废；
    - pin_required：平台要求输入 PIN（官方协议待核验，本期不启用）。
    """

    state: str
    # confirmed 时返回微信账号标识，用于校验测试消息来源。
    wechat_account_id: str | None = None
    # pin_required 时的提示信息；其他状态为空。
    message: str | None = None


@dataclass(frozen=True)
class InboundAttachment:
    """平台消息里的一个附件。

    content 只在 fake 适配器里直接携带，方便本地跑通下载流程；
    真实适配器通常先返回元数据与下载地址，再由下载器异步拉取。
    """

    file_name: str
    mime_type: str
    file_size: int
    checksum: str
    attachment_type: str
    content: bytes | None = None


@dataclass(frozen=True)
class InboundMessage:
    """平台返回的一条入站消息。

    occurred_at 是消息在微信里发生的时间，排序必须用它；
    用服务端入库时间排序会让补拉的历史消息位置错乱。
    """

    wechat_msg_id: str
    from_user_id: str
    msg_type: int
    body: str | None
    voice_transcript: str | None
    occurred_at: datetime
    attachments: list[InboundAttachment] = field(default_factory=list)


@dataclass(frozen=True)
class PollResult:
    """一次拉取的结果。

    next_cursor 必须原样保存：它是平台下发的，不透明，不能自己解析或推算。
    longpolling_timeout_ms 是平台建议的长轮询超时，轮询器按它调整节奏。
    """

    messages: list[InboundMessage]
    next_cursor: str | None
    longpolling_timeout_ms: int


class WechatAdapter(Protocol):
    """适配器协议。Python 的 Protocol 只约束方法签名，不要求继承。"""

    async def start_bind_session(self) -> BindSession:
        """创建一个新的扫码绑定会话。"""
        ...

    async def poll_bind_session(self, session_id: str) -> BindSessionState:
        """查询扫码会话状态。客户端每 3 秒查一次服务端，服务端再问平台。"""
        ...

    async def poll_updates(self, bot_id: str, cursor: str | None) -> PollResult:
        """拉取某个 bot 的新消息。cursor 为 None 表示从头开始。"""
        ...

    async def unbind(self, bot_id: str) -> None:
        """通知平台解除绑定，停止后续消息推送。"""
        ...
