"""结构化日志。

普通日志是一行文本，人看得懂，但机器不好筛选。
结构化日志输出 JSON，每条日志都有固定字段，方便被日志平台收集和搜索。

本项目的约定：
- 日志输出到标准输出（stdout），不写本地文件。
  这样本地直接看，线上由 Docker / 云平台统一收集。
- 每条请求日志带 request_id，能把一次请求的多条日志串起来。
- 不记录消息正文、令牌、密码等敏感内容。
  唯一例外：开发环境 EMAIL_DELIVERY=console 时会把登录验证码写进日志（方便本地调试），
  生产环境使用 smtp，验证码不会进入日志。
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any


class JsonFormatter(logging.Formatter):
    """把日志记录格式化成一行 JSON。

    这个类继承 logging.Formatter，重写 format()。
    logging 模块在输出每条日志前都会调用 format()，把 LogRecord 变成字符串。
    """

    # 这些字段是业务代码通过 extra={...} 传进来的，需要额外放进 JSON。
    # email / code / ttl_minutes 只用于开发环境的 console 邮件模式：
    # 本地没有邮件服务器时，验证码直接打印到日志，方便开发者复制登录。
    # 生产环境把 EMAIL_DELIVERY 设为 smtp，这条分支不会执行，验证码不会进入日志。
    EXTRA_FIELDS = (
        "request_id",
        "method",
        "path",
        "status_code",
        "duration_ms",
        "user_id",
        "admin_id",
        "email",
        "code",
        "ttl_minutes",
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # 把业务附加字段放进 JSON；没有传就不放。
        for field in self.EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value

        # 异常堆栈只在有异常时输出。
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """配置根日志器。

    参数：
    - level：日志级别字符串，例如 INFO、DEBUG。

    为什么先清空 handlers：
    开发时 uvicorn --reload 会重复导入模块，如果每次都追加 handler，
    同一条日志会被打印多次。先清空可以保证只有一个输出口。
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(level.upper())

    # 清空已有 handler，避免重复输出。
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root_logger.addHandler(handler)

    # 让 uvicorn 的日志也走同一套格式，避免一半 JSON、一半普通文本。
    for logger_name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(logger_name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
