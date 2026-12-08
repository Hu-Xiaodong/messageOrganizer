# ============================================================
# 服务端生产镜像
#
# 名词解释：
# - 镜像（Image）：把“代码 + 运行环境 + 依赖”打包成的一个只读文件，
#   任何机器上跑起来结果都一样，避免“我这里有环境所以能跑”。
# - 容器（Container）：镜像跑起来的实例。
# - 多阶段构建（Multi-stage build）：一个 Dockerfile 里写多个 FROM，
#   前面的阶段负责“编译/安装”，最后阶段只保留运行必需的文件，
#   这样最终镜像里没有编译工具链，体积小、攻击面也小。
#
# 构建（在项目根目录，因为需要同时拿到 apps/api 代码）：
#   docker build -f apps/api/Dockerfile -t message-organizer-api:latest .
# ============================================================

# ---------- 阶段一：依赖安装 ----------
# python:3.12-slim：官方精简版 Python 镜像，不含编译器和文档，体积小。
# slim 版缺少 psycopg（PostgreSQL 驱动）依赖的系统库，
# 所以下面要装 libpq5（PostgreSQL 的客户端运行库）。
FROM python:3.12-slim AS builder

# 安装构建期需要的系统包。
# --no-install-recommends：不装“推荐包”，减少体积。
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# uv：Rust 写的 Python 包管理器，比 pip 快很多，并且能用 lock 文件保证
# 每次安装的依赖版本完全一致（可复现构建）。
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv

# 先只复制依赖清单，再装依赖。
# 这是 Docker 的“分层缓存”技巧：只要 pyproject.toml 和 uv.lock 没变，
# 上面这层装好的依赖就会被复用，改业务代码时不用重新装一遍依赖。
WORKDIR /app
COPY apps/api/pyproject.toml apps/api/uv.lock ./

# --no-dev：不装 pytest、ruff 等开发依赖。
# --frozen：严格按 uv.lock 安装，不允许解析出新版本。
ENV UV_PROJECT_ENVIRONMENT=/app/.venv
RUN uv sync --frozen --no-dev

# ---------- 阶段二：运行时镜像 ----------
FROM python:3.12-slim AS runtime

# 运行期只需要 PostgreSQL 客户端库（psycopg 的二进制包要用到 libpq）。
# curl 用来做容器健康检查（HEALTHCHECK 里请求 /health/live）。
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpq5 \
        curl \
        tzdata \
    && rm -rf /var/lib/apt/lists/*

# 创建一个不能登录的普通用户。
# 为什么不用 root 跑应用：容器里的 root 一旦被攻击者利用，
# 能对容器做更多破坏性操作。业界规范是“应用进程用非特权用户运行”。
RUN useradd --create-home --uid 10001 appuser

WORKDIR /app

# 把第一阶段装好的虚拟环境搬过来（只搬 venv，不搬编译器）。
COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv
# 再复制业务代码。放在最后，是因为代码改动最频繁，放后面能最大利用缓存。
COPY --chown=appuser:appuser apps/api/app ./app
COPY --chown=appuser:appuser apps/api/alembic ./alembic
COPY --chown=appuser:appuser apps/api/alembic.ini ./alembic.ini
COPY --chown=appuser:appuser apps/api/scripts ./scripts

# 附件目录。生产环境会把这个目录挂成数据卷，容器删了文件还在。
RUN mkdir -p /app/var/wechat_attachments \
    && chown -R appuser:appuser /app/var

# 把虚拟环境里的可执行文件（uvicorn、gunicorn、alembic）放进 PATH。
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=UTC

USER appuser

EXPOSE 8000

# 健康检查：Docker 会定时执行它，连续失败会把容器标记为 unhealthy。
# 用 /health/live 而不是 /health/ready，因为 ready 要连数据库，
# 数据库短暂抖动不应该导致容器被反复重启。
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health/live || exit 1

# 默认启动命令。docker-compose 里会为 worker 角色覆盖成别的命令。
# --workers 4：4 个进程。小机器够用；正式环境按 CPU 核数调整（通常 2×核数+1）。
CMD ["gunicorn", "app.main:app", \
     "--worker-class", "app.gunicorn_worker:AppWorker", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "4", \
     "--timeout", "60", \
     "--graceful-timeout", "30", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
