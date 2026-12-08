# 发布前验收 · 测试汇总（messageOrganizer）

- 执行时间：2026-12-07 18:57 ~ 19:30（Asia/Shanghai）
- 受影响版本：**未提交的本地工作区**（该目录不是 Git 仓库，无法给出 commit 号）
- 验收对象：`apps/api`（FastAPI 后端）、`apps/admin`（React 管理后台）、`apps/mobile`（Flutter 移动端）
- 运行目录（本次唯一证据目录）：`reports/runs/20261207-185723/`

---

## 第一屏：结论 + 缺陷表

### 结论：**有条件发布**

判定依据（三条硬性缺口，发布前必须补齐）：

1. **Redis 未启动**，`/health/ready` 返回 **503**，按设计“未就绪就不接流量”，因此依赖 Redis 的收件轮询、AI 归类队列、限流、分布式锁全部没有经过真实链路验证。
2. **端到端冒烟脚本 M1~M5 全部无法执行**（脚本自带启动检测，Redis 未就绪直接退出）。用户登录、后台 TOTP 登录与绑定、微信绑定、同步、附件下载与清理这几条核心业务路径，本次只有单元/结构级覆盖，没有端到端覆盖。
3. **真实微信（ClawBot）适配器未实现**，`wechat_adapter` 配成非 `fake` 会直接抛运行时错误。当前只能用模拟适配器，生产形态不可发布。

同时说明：本次验收**修复了 2 类代码缺陷**（其中 1 类会导致后台登录、定时任务在运行时直接崩），修复后全部静态检查与测试通过。

### 缺陷表（完整）

| 编号 | 页面/接口 | 触发条件 | 严重度 | 状态 | 证据 |
|---|---|---|---|---|---|
| DEF-01 | 管理后台 `POST /api/admin/v1/auth/login` | 用**不存在的邮箱**登录，并带任意错误密码 | **致命** | 已修复、已验证 | 修复前 [service.py#L171](file:///e:/项目/messageOrganizer/apps/api/app/modules/admin_auth/service.py#L171) 记录失败后继续往下执行，`admin` 为 `None` 仍访问 `admin.status` → 运行期 `AttributeError` → 500。修复后实测返回 401，响应体为空（见 `api_8010b.log`、`metrics` 里 `path="/api/admin/v1/auth/login",status="401"`） |
| DEF-02 | 后台定时任务 `classification.growth_check` 等全部任务 | 任何任务执行到成功/失败记账 | **致命** | 已修复、已验证 | 修复前 [jobs_service.py#L408](file:///e:/项目/messageOrganizer/apps/api/app/modules/system_admin/jobs_service.py#L408) 引用未导入的名称 `JOB_RUNS`，任何定时任务一跑就 `NameError`，被 except 捕获后任务永远记为 failed。修复后脚本实跑：`run_status = success`，`metric_background_job_runs_total = 1.0` |
| DEF-03 | 全后端 / 全后台 | 静态类型检查 `mypy app` | **严重** | 已修复 | 修复前 26 个类型错误（8 个文件），含 `admin_auth/service.py` 中 9 处 `AdminUser \| None` 解引用、`jobs_service.py` 变量类型覆盖、`wechat/{router,service,fake_adapter}.py` 状态字段类型不符。修复后 `Success: no issues found in 93 source files` |
| DEF-04 | 后端代码规范 | `ruff check .` | 严重 | 已修复 | 修复前 3 条：`main.py:117` 行宽超限、`jobs_service.py:408/430` 未定义名称。修复后 `All checks passed!` |
| DEF-05 | 管理后台「用户管理 / 变更审计 / 分类治理」导出 CSV | 后端导出接口失败（403/500/网络中断） | **一般** | 已修复 | 三个页面的导出按钮原来是 `onClick={() => void downloadCsv(...)}`，异常被 `void` 吞掉，用户点击后**无任何反馈**。已改为 `.catch()` + `message.error`，与 [MetricsPage.tsx#L92](file:///e:/项目/messageOrganizer/apps/admin/src/pages/MetricsPage.tsx#L92) 已有写法对齐 |
| DEF-06 | 就绪检查 `GET /health/ready` | Redis 未启动 | **严重（环境）** | 未修复（环境阻塞） | 实测 `503`，`{"status":"degraded","checks":{"database":{"ok":true},"redis":{"ok":false}}}`。这是设计行为，不计为代码缺陷，但阻塞了全部端到端验收 |
| DEF-07 | 微信收件轮询 | 有 `active/qr_wait/pending_verify` 绑定且 Redis 不可用 | **一般（环境）** | 未修复（环境阻塞） | 单次运行内 `wechat_binding_process_failed` 记录 **126 条**（见 `api_8010b.log` 统计），每条都是 Redis 连接拒绝的完整栈。日志噪音大，但属降级容错路径，不影响接口可用性 |
| DEF-08 | 微信适配器 `app/modules/wechat/factory.py` | `wechat_adapter` 配成非 `fake` | **严重（功能缺失）** | 未修复 | [factory.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/wechat/factory.py#L33) 明确 `raise RuntimeError("真实 ClawBot 适配器待平台协议核验后接入")`。生产环境无法接入真实微信 |
| DEF-09 | AI 模型「连通性测试」 | 供应商不是 `local` | **一般（功能缺失）** | 未修复 | [admin_service.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/ai/admin_service.py#L450) 对非 `local` 供应商直接返回 400「适配器尚未接入」 |
| DEF-10 | 根路径 `GET /` | 生产环境 | 轻微 | 未修复 | [main.py](file:///e:/项目/messageOrganizer/apps/api/app/main.py#L249) 无条件返回 `"docs": "/docs"`，而生产环境 `docs_url=None`，该地址实际 404，会误导运维 |
| DEF-11 | 收件异常日志分级 | Redis 不可用 | 轻微 | 未修复 | [poller.py#L166](file:///e:/项目/messageOrganizer/apps/api/app/modules/wechat/poller.py#L166) 对“基础设施不可用”用 `logger.exception` 打完整栈，每个绑定每轮一条，属噪音 |
| DEF-12 | 移动端静态分析 | `flutter analyze` | 一般（工具链） | 未修复（工具链限制） | 中文路径下成绩解析 `FormatException: Unexpected end of input`，analysis server 崩溃，退出码 255。已用 `dart analyze` 替代，`No issues found!`。见 `flutter_analyze.log` |
| DEF-13 | 后端单元测试 | `pytest` 输出 | 轻微 | 待处理 | `pyproject.toml` 的 `addopts = "-q"` 抑制了汇总行，`pytest` 只打印进度条，看不到 `N passed`。需加 `-o addopts=""` 才能看到统计 |
| DEF-14 | 后端 `app/core/config.py` | 未配置环境变量 | 一般（可接受） | 保留 | 默认值里含开发库账号密码 `message_organizer:message_organizer_dev` 与 `security_pepper="dev-only-pepper-change-me"`。生产门禁 `production.py` 会拦截，但源码明文存在默认凭据 |

---

## 二、测试数量与执行结果

| 层次 | 命令 | 结果 | 耗时 | 日志 |
|---|---|---|---|---|
| 后端单元+结构测试 | `uv run pytest -o addopts=""` | **83 passed, 1 skipped** | 1.35s | `pytest_after_fix.log` |
| 后端静态规范 | `uv run ruff check .` | **All checks passed** | <1s | 终端 |
| 后端静态类型 | `uv run mypy app` | **93 files, no issues** | ~40s | 终端 |
| 后台类型检查 | `pnpm run typecheck`（`tsc --noEmit`） | 退出码 0 | ~20s | 终端 |
| 后台生产构建 | `pnpm run build` | 成功，产物 1426.38 kB（gzip 447.15 kB） | 4.5s | 终端 |
| 移动端单元/组件测试 | `flutter test` | **25 passed**（All tests passed） | ~1s | `flutter_test.log` |
| 移动端静态分析 | `dart analyze` | **No issues found!** | ~60s | `dart_analyze.log` |
| 浏览器：登录页渲染 | 人工驱动浏览器 | PASS（表单 3 个输入框 + 提交按钮齐全，控制台无 error） | - | 会话记录 |
| 浏览器：后台登录异常路径 | 直接请求 + 浏览器 | PASS（不存在账号返回 **401**，非 500） | - | `metrics` 中 401 样本 |
| 端到端冒烟 M1 | `python -m scripts.m1_smoke` | **阻塞**（`API 未就绪：redis.ok=false`） | - | `m1_smoke.log` |
| 端到端冒烟 M2~M5 | 同构脚本 | **未执行**（同一 Redis 阻塞原因，无意义重跑） | - | - |
| 定时任务指标验证 | `verify_job_metric.py` | PASS（`run_status=success`，指标值 1.0） | 3s | 脚本输出 |

**合计**：后端 84 条用例、移动端 25 条用例，共 **109 条自动化用例通过**；后端 1 条 skipped。

### 覆盖率口径（必须明说）

- 后端 `pytest` 的 83 条中，绝大多数是**结构测试与纯函数测试**（路由是否注册、表是否建在元数据里、安全函数、AI 纯逻辑），文件注释明确写「不需要数据库和 Redis」。
- **没有真实数据库读写、没有真实 Redis、没有真实 HTTP 全链路**的自动化用例。真实链路原本由 `scripts/m1_smoke.py ~ m5_smoke.py` 覆盖，本次因 Redis 不可用未能执行。
- 因此“109 条通过”**不能**理解为“产品功能全部验证过”，只能理解为“结构、纯逻辑、编译、类型、渲染层面健康”。

## 三、未覆盖与风险清单

| 未覆盖项 | 风险 | 建议动作 |
|---|---|---|
| 用户邮箱验证码登录全链路 | 登录主路径未端到端验证 | 启动 Redis 后执行 `scripts/m1_smoke.py` |
| 后台 TOTP 绑定/登录/审计 | 后台准入主路径未端到端验证 | 同上 |
| 微信绑定（扫码、确认、断开、限流） | 收件主路径完全未验证 | 启动 Redis 后执行 `scripts/m2_smoke.py`、`m3_smoke.py` |
| 消息归类审核、同步增量/全量 | 核心业务未验证 | 执行 `scripts/m3_smoke.py`、`m4_smoke.py` |
| 附件下载权限、保留期清理 | 越权与清理逻辑未验证 | 执行 `scripts/m5_smoke.py` |
| 后台 19 个业务页面的真实数据渲染 | 只验证了登录页 | 启动后端后逐页核对（本次因跨域 + Redis 未完成） |
| 移动端真机/模拟器交互 | 只有组件级测试 | 用 MuMu 模拟器跑一遍主流程 |
| 无障碍（axe）、性能压测、安全渗透 | 完全未做 | 明确声明：本次不是安全认证，也不是真实设备测试 |

## 四、环境与隔离审计

- 数据库：本机 PostgreSQL 18（5432），已执行 `alembic upgrade head`。
- Redis：**未启动**（6379 连接被拒绝），Docker Desktop 守护进程未运行。
- 浏览器：仅使用 Playwright 内置 Chromium（单实例、单标签）。项目本身没有 Playwright/E2E 测试套件，也不存在 `run-parallel.ps1`，因此**未按三浏览器并行执行**，改为逐项串行验证，避免破坏隔离。
- 端口隔离：验收使用 8010（API）与 5288（前端），避开开发常用的 8000/5173 和冒烟脚本占用的 8001~8005。
- 数据隔离：未写入任何真实订单或生产数据；仅创建/重置了本地冒烟管理员 `admin@example.com`（开发库），并跑了一条只读统计型定时任务。
- 进程清理：验收结束后 8010、5288 进程已终止，浏览器已关闭。

## 五、归档路径

```
reports/
├── test-summary.md              ← 本文件
├── defect-details.md            ← 每个缺陷的详细复现步骤与修复说明
├── defects.json                 ← 机器可读缺陷清单
└── runs/20261207-185723/
    ├── pytest.log               ← 首次全量（仅进度条）
    ├── pytest_after_fix.log     ← 修复后全量
    ├── mypy.log                 ← 修复前 26 条错误
    ├── m1_smoke.log             ← M1 被 Redis 阻塞的证据
    ├── flutter_test.log
    ├── dart_analyze.log
    ├── flutter_analyze.log      ← analysis server 崩溃证据
    ├── api_server.log / api_server2.*.log / api_8010.log / api_8010b.log
    ├── admin_vite.log
    └── verify_job_metric.py     ← 定时任务指标回归脚本（验收临时产物）
```
