"""SQLAlchemy 模型基类。

所有数据库模型都继承 Base。SQLAlchemy 通过 Base 收集所有表结构，
Alembic 再用 Base.metadata 自动对比“代码里的表”和“数据库里的表”。

naming_convention 的作用：
给索引、唯一约束、外键、检查约束定义统一的命名规则。
如果不定义，数据库会自动生成难以阅读的名字；定义后，迁移脚本和报错信息更清晰。
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "idx_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
