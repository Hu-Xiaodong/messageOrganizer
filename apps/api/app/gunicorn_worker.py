"""生产环境启动入口（Gunicorn + Uvicorn worker）。

为什么生产不用 `uv run python -m scripts.run_dev`：
那个脚本是给开发用的——它绑定 127.0.0.1、默认开热重载、单进程。
生产需要：
1. 多进程，一台机器用满多个 CPU 核心；
2. 进程挂了自动重启；
3. 优雅退出（收到停止信号后先处理完正在处理的请求，再退出）。

Gunicorn（Green Unicorn，一个 Python 进程管理服务器）负责 1、2、3；
每个进程内部再由 Uvicorn 处理异步 HTTP。

为什么是 Gunicorn + Uvicorn，而不是 uvicorn 自带的 --workers：
uvicorn 的 --workers 内部机制类似，但缺少 Gunicorn 的一些成熟保护，
例如“worker 超过超时时间没响应就强制重启”。
业界最常见的组合就是 Gunicorn 管进程、Uvicorn 管协议。

平台限制：
Gunicorn 只支持 Linux / macOS。Windows 上导入 gunicorn 会直接失败，
所以这个模块只能在 Linux 容器里使用；本地开发仍然用 scripts/run_dev.py
（uvicorn 直接启动）。配置常量放在 app/core/worker_config.py，
那样 Windows 上的测试也能检查这些配置值。
"""

import asyncio

from uvicorn.workers import UvicornWorker

from app.core.worker_config import WORKER_CONFIG, make_event_loop


class AppWorker(UvicornWorker):
    """自定义 Gunicorn worker。

    UvicornWorker 是 Uvicorn 提供给 Gunicorn 的适配类：
    Gunicorn 负责 fork 进程和管理信号，UvicornWorker 负责在进程内跑事件循环和 HTTP。
    这里只改两件事：传入配置、在进程初始化时准备事件循环。
    """

    CONFIG_KWARGS = WORKER_CONFIG

    def init_process(self) -> None:
        """进程初始化：先把事件循环准备好，再交给父类。"""
        # 显式指定事件循环策略，保证 psycopg 异步可用。
        asyncio.set_event_loop_policy(asyncio.DefaultEventLoopPolicy())
        # 创建一次，确认当前平台的事件循环可用（失败会在这里直接暴露，
        # 而不是等到第一个数据库请求才报错）。
        make_event_loop().close()
        super().init_process()
