"""从请求里提取公共信息的小工具。

单独放一个文件，避免移动端路由和后台路由各写一份重复逻辑。
"""

from fastapi import Request


def get_client_ip(request: Request) -> str:
    """获取请求来源 IP。

    本地开发时 request.client.host 是 127.0.0.1。
    部署到 Nginx 后面时，真实 IP 在 X-Forwarded-For 头里，
    格式是“客户端 IP, 代理1, 代理2”。

    注意：不能无条件信任这个头，攻击者可以自己伪造。
    生产环境需要只信任自己反向代理传来的值；M1 先按“取第一段”处理，
    后续部署章节会加可信代理白名单。
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    if request.client:
        return request.client.host
    return "0.0.0.0"


def get_request_id(request: Request) -> str:
    """取请求编号；中间件一定已经写入，取不到时用 unknown 兜底。"""
    return getattr(request.state, "request_id", "unknown")
