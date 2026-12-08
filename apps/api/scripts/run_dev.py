"""开发服务器启动入口（Windows 事件循环兼容）。

为什么需要这个文件，而不是直接执行 `uvicorn app.main:app`：
- 本项目用 psycopg 的异步模式连接 PostgreSQL。
- psycopg 异步在 Windows 上不能运行在默认的 Proactor 事件循环里，必须用 Selector 事件循环。
- uvicorn 0.36 之后通过 `loop` 配置项决定事件循环工厂，命令行默认值在 Windows 上
  仍然是 Proactor；因此在启动时显式指定
  `loop="app.core.loop:selector_loop_factory"`（见 app/core/loop.py）。
- 真实联调时如果不指定，第一次查数据库就会报
  “Psycopg cannot use the 'ProactorEventLoop'”。

用法（在 apps/api 目录）：
    uv run python -m scripts.run_dev            # 8000 端口，开启热重载
    uv run python -m scripts.run_dev --port 8001 --no-reload
"""

import argparse

import uvicorn


def main() -> None:
    """解析参数并启动 uvicorn。

    --port：监听端口。默认 8000；冒烟脚本用 8001，避免和日常开发进程冲突。
    --no-reload：关闭热重载。冒烟脚本使用，避免文件变化导致进程重启。
    """
    parser = argparse.ArgumentParser(description="启动个人文档助手 API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-reload", action="store_true")
    args = parser.parse_args()

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=not args.no_reload,
        # Windows 上强制 Selector 事件循环；Linux 上同样可用。
        loop="app.core.loop:selector_loop_factory",
    )


if __name__ == "__main__":
    main()
