"""生产 worker 的配置常量。

为什么单独一个文件：
这些配置值本身跟平台无关，但真正加载 Gunicorn worker 类需要安装 gunicorn，
而 gunicorn 只支持 Linux / macOS。
把配置抽出来后，Windows 上的测试也能断言这些值，
不必为了“检查配置”而在本地安装一个用不了的包。
"""

import asyncio
import sys

# Uvicorn worker 的关键配置。
WORKER_CONFIG = {
    # 事件循环实现：使用 Python 标准库 asyncio。
    "loop": "asyncio",
    # HTTP 协议实现：auto 表示自动选择当前环境最快的实现。
    "http": "auto",
    # 信任反向代理（Nginx）转发的 X-Forwarded-* 头。
    # 不开启的话，审计日志与限流拿到的全是 Nginx 容器地址，无法区分用户。
    "proxy_headers": True,
    "forwarded_allow_ips": "*",
}


def make_event_loop() -> asyncio.AbstractEventLoop:
    """按平台创建事件循环。

    Windows：必须用 Selector，Proactor 不支持 psycopg 异步模式。
    Linux / macOS：默认实现就是 Selector，直接使用
    （也避免有人安装 uvloop 后与 psycopg 异步不兼容）。
    """
    if sys.platform == "win32":
        return asyncio.SelectorEventLoop()
    return asyncio.get_event_loop_policy().new_event_loop()
