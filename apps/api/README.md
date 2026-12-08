# message-organizer-api

个人文档助手服务端，基于 FastAPI。

## 本地启动

```powershell
cd apps/api
Copy-Item .env.example .env
uv sync
uv run alembic upgrade head
uv run python -m scripts.run_dev --port 8000
```

> Windows 上必须用这个入口启动，不要直接执行 `uvicorn app.main:app`：psycopg 异步要求 Selector 事件循环，入口脚本已经指定。原因见 `app/core/loop.py`。

接口文档：<http://localhost:8000/docs>

健康检查：

- 存活：<http://localhost:8000/health/live>
- 就绪：<http://localhost:8000/health/ready>

## 目录

```text
app/
├── core/       配置、日志、错误
├── db/         数据库连接、Redis 连接、模型
├── modules/    业务模块
└── main.py     应用入口
alembic/        数据库迁移
tests/          测试
```

## 常用命令

```powershell
uv run ruff check .
uv run mypy app
uv run pytest
```
