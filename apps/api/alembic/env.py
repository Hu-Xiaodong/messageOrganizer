"""Alembic 迁移环境。

Alembic 执行迁移时，会运行这个文件。它负责：
1. 读取应用配置里的数据库地址。
2. 把 SQLAlchemy 的模型元数据交给 Alembic。
3. 根据命令选择“离线生成 SQL”或“在线连接数据库执行”。

为什么数据库地址不写在 alembic.ini：
密码会进版本库。统一从 app.core.config 读取，只维护一份配置。
"""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import get_settings
from app.db import models  # noqa: F401  # 导入模型，让 Base.metadata 知道有哪些表
from app.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()

# Alembic 使用同步连接，psycopg 驱动同时支持同步和异步。
config.set_main_option("sqlalchemy.url", settings.database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """离线模式：不连接数据库，只生成 SQL 脚本。

    用法：alembic upgrade head --sql
    适合交给数据库管理员在生产环境手工执行。
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """在线模式：连接数据库并执行迁移。"""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
