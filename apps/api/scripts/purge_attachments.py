"""附件保留期清理脚本。

运行：
    cd apps/api
    uv run python -m scripts.purge_attachments

生产环境应由定时任务触发（例如每 10 分钟一次，或每天凌晨一次）：
- 第 14 天：active → soft_deleted（仍可下载）；
- 第 21 天：soft_deleted → purged（删除文件）。

为什么循环多轮：
单轮最多处理 200 行，避免一次锁太多记录；
脚本持续调用，直到某一轮没有新增处理，才认为积压已清空。
"""

from app.core.loop import run_async
from app.db.session import AsyncSessionFactory
from app.modules.attachments.service import purge_expired_attachments


async def main() -> None:
    """反复执行清理，直到没有可处理的附件。"""
    total_soft = 0
    total_purged = 0

    async with AsyncSessionFactory() as db:
        while True:
            result = await purge_expired_attachments(db)
            total_soft += result.soft_deleted
            total_purged += result.purged
            if result.soft_deleted == 0 and result.purged == 0:
                break

    print(
        f"附件清理完成：软删除 {total_soft} 条，物理清理 {total_purged} 条",
        flush=True,
    )


if __name__ == "__main__":
    # 不能用 asyncio.run：Windows 默认的 Proactor 循环不支持 psycopg 异步模式，
    # run_async 会在 Windows 上改用 Selector 循环。
    run_async(main())
