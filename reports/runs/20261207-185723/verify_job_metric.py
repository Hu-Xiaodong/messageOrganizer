"""发布前验收临时脚本（不是产品代码，验收结束后可删除）。

目的：验证“定时任务执行时会写 Prometheus 指标 JOB_RUNS”。
背景：ruff 的 F821 静态检查发现 jobs_service.py 里 JOB_RUNS 未导入，
如果不修，任何定时任务执行到这里都会抛 NameError，导致任务被记为失败。
修复后本脚本直接调用 jobs_service.run_job() 跑一个“只统计、不改业务数据”的检查任务，
再从 Prometheus 注册表读取计数，确认指标真的写进去了。

用法（在 apps/api 目录）：
    uv run python ../../reports/runs/20261207-185723/verify_job_metric.py
"""

import asyncio
import sys

from prometheus_client import REGISTRY

from app.db.session import AsyncSessionFactory
from app.modules.system_admin import jobs_service

JOB_KEY = "classification.growth_check"


async def main() -> int:
    async with AsyncSessionFactory() as db:
        result = await jobs_service.run_job(
            db, job_key=JOB_KEY, trigger="manual", operator="release-smoke"
        )
    print("run_status =", result.status)
    print("run_detail =", result.detail)

    sample = REGISTRY.get_sample_value(
        "background_job_runs_total", {"job": JOB_KEY, "result": "success"}
    )
    print("metric_background_job_runs_total =", sample)
    return 0 if sample and sample >= 1 and result.status == "success" else 1


if __name__ == "__main__":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(main()))
