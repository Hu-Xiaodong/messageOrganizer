"""事件循环工厂（Windows 兼容）。

背景名词：
- 事件循环（Event Loop）：异步程序的调度中心，负责等待网络/数据库操作完成再唤醒代码。
- Proactor / Selector：Windows 上两种事件通知机制。psycopg（本项目使用的 PostgreSQL 驱动）
  的异步模式只支持 Selector，不支持 Proactor。

为什么单独一个文件：
uvicorn 0.36 之后不再通过“全局事件循环策略”创建循环，而是调用配置里的 loop 工厂。
所以在启动时传 `loop="app.core.loop:selector_loop_factory"`，强制使用 Selector。

这个模块还提供 `run_async()` 给独立脚本使用（例如创建管理员），
保证脚本里的异步数据库操作在 Windows 上同样可用。
"""

import asyncio
import sys
from collections.abc import Coroutine
from typing import Any


def selector_loop_factory(use_subprocess: bool = False) -> asyncio.AbstractEventLoop:
    """创建一个 Selector 事件循环并返回。

    为什么返回“事件循环实例”而不是“工厂类”：
    uvicorn 对内置 loop 选项（asyncio/uvloop）会先调用一次工厂拿“循环工厂”；
    但对自定义 loop 字符串（本项目这种写法）会直接把导入的函数当作循环工厂，
    由 asyncio.Runner 调用它创建循环。所以这里必须直接返回实例。

    参数 use_subprocess 只是为了兼容 uvicorn 内置工厂的调用签名，这里不需要区分。

    为什么只在 Windows 上强制 Selector：
    Linux 上 asyncio 默认就是 Selector；而 uvloop（高频第三方事件循环实现，
    性能更好）在部分版本里和 psycopg 异步不兼容。
    直接返回默认循环，避免“本机能跑、线上装了 uvloop 就报错”的情况。
    """
    if sys.platform == "win32":
        return asyncio.SelectorEventLoop()
    return asyncio.get_event_loop_policy().new_event_loop()


def run_async[T](coro: Coroutine[Any, Any, T]) -> T:
    """运行一个异步函数，Windows 上强制使用 Selector 事件循环。

    用法：
        run_async(some_async_function())

    为什么不直接用 asyncio.run：
    Windows 上 asyncio.run 默认创建 Proactor 事件循环，psycopg 异步模式会直接报错。
    """
    if sys.platform == "win32":
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            return runner.run(coro)
    return asyncio.run(coro)
