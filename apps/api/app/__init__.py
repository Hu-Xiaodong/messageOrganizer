"""个人文档助手服务端应用包。

Windows 事件循环兼容说明：
本项目用 psycopg 异步模式连接 PostgreSQL，而 Windows 默认事件循环是 Proactor，
psycopg 不支持它。解决办法不是全局修改事件循环策略（Python 3.14 起已弃用），
而是在启动入口显式传入 Selector 事件循环工厂：

- 服务端：`scripts/run_dev.py` 启动 uvicorn 时指定
  `loop="app.core.loop:selector_loop_factory"`。
- 独立脚本：使用 `app.core.loop.run_async()` 代替 `asyncio.run()`。

详见 `app/core/loop.py`。Linux / macOS 默认就是 Selector，同样适用。
"""

__version__ = "0.1.0"
