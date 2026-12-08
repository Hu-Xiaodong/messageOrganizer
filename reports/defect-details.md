# 缺陷详情 · 发布前验收（2026-12-07）

本文档对 `test-summary.md` 中每个缺陷给出：现象、复现条件、根因、证据、修复方式、验证结果。
按“已修复”和“未修复”两段排列，已修复项均附代码位置。

---

## 一、已修复缺陷

### DEF-01 后台登录：不存在的邮箱导致 500（致命）

**现象**
`POST /api/admin/v1/auth/login`，请求体里的邮箱在 `admin_users` 表里不存在时，服务端不是返回“账号或密码错误”，而是抛出未捕获异常。

**复现条件**
1. 任意密码、任意 TOTP 码；
2. 邮箱填一个从未创建过的地址，例如 `no-such-admin@example.com`。

**根因**
[service.py#L167-L191](file:///e:/项目/messageOrganizer/apps/api/app/modules/admin_auth/service.py#L167-L191)：

```python
admin = await db.scalar(select(AdminUser).where(...).with_for_update())

if admin is None:
    await _register_failure(db, admin=None, ...)   # 只记了审计和失败次数

if admin.status != "active":                      # ← admin 还是 None，直接崩
```

`_register_failure` 内部对 `admin is None` 做了判断，但调用完之后**没有中断流程**，继续往下执行访问了 `admin.status`。这是典型的“空对象解引用”。

**影响面**
- 后台登录接口对任意不存在的邮箱都会返回 500，不是 401；
- 等价于对外暴露“这个邮箱不存在”的另一种信号（500 有栈、401 没有），与代码里自己写的“不区分邮箱不存在和密码错误”的安全目标相反；
- 压测、爬虫、漏扫只要 POST 一个随机邮箱就能制造 500 错误。

**修复**
把“账号不存在”建模成显式异常，由路由层翻译成统一的 401：
- [service.py#L152-L159](file:///e:/项目/messageOrganizer/apps/api/app/modules/admin_auth/service.py#L152-L159) 新增 `AdminNotFoundError`；
- [service.py#L188-L190](file:///e:/项目/messageOrganizer/apps/api/app/modules/admin_auth/service.py#L188-L190) 在 `admin is None` 分支抛该异常，后续代码在类型上就保证 `admin: AdminUser`；
- [router.py#L60-L86](file:///e:/项目/messageOrganizer/apps/api/app/modules/admin_auth/router.py#L60-L86) 捕获后抛 `AppError("INVALID_CREDENTIALS", "邮箱或密码错误", 401)`，与密码错误完全同一个错误码与文案。

**验证**
```
POST /api/admin/v1/auth/login  {"email":"no-such-admin@example.com", ...}
→ HTTP 401
```
且 `/metrics` 中出现 `http_requests_total{method="POST",path="/api/admin/v1/auth/login",status="401"} 1.0`，没有新出现的 500 样本。

---

### DEF-02 定时任务：未导入的 JOB_RUNS 导致任务必失败（致命）

**现象**
任何后台定时任务（附件清理、用户删除、评测回归、去重清理、分类膨胀检查等）执行到收尾阶段时抛 `NameError`，被外层 `except Exception` 捕获，任务被记为 `failed`。

**根因**
[jobs_service.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/system_admin/jobs_service.py#L408) 用了 `JOB_RUNS.labels(...).inc()`，但文件顶部的 import 里没有 `from app.core.metrics import JOB_RUNS`。`JOB_RUNS` 定义在 [metrics.py#L41](file:///e:/项目/messageOrganizer/apps/api/app/core/metrics.py#L41)。

**为什么之前没被发现**
1. `except Exception` 把 `NameError` 一起吞下，只写一条 `scheduled_job_failed` 日志；
2. 任务仍然会写一条 failed 记录，页面能看到“失败”，但不会去链式推断原因；
3. 没有针对定时任务的自动化用例。

**修复**
- [jobs_service.py#L23-L25](file:///e:/项目/messageOrganizer/apps/api/app/modules/system_admin/jobs_service.py#L23-L25) 增加 `from app.core.metrics import JOB_RUNS`。

**验证**
用 `reports/runs/20261207-185723/verify_job_metric.py` 直接调用 `jobs_service.run_job()` 跑只读任务 `classification.growth_check`：
```
run_status = success
run_detail = {'new_topics': 2, 'alert_created': False}
metric_background_job_runs_total = 1.0
```
说明任务正常结束，且 Prometheus 计数器确实 +1。

---

### DEF-03 后端静态类型检查 26 条错误（严重）

**现象**
`uv run mypy app` 报 26 个错误，分布在 8 个文件。最危险的一类是 `AdminUser | None` 的未判空解引用（与 DEF-01 同源）。

**修复清单**

| 文件 | 修复内容 |
|---|---|
| [admin_auth/service.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/admin_auth/service.py) | 用 `AdminNotFoundError` 让类型收敛，消除 9 处 `union-attr` 与返回类型错误（见 DEF-01） |
| [admin_auth/router.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/admin_auth/router.py) | 捕获 `AdminNotFoundError` → 401 |
| [system_admin/jobs_service.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/system_admin/jobs_service.py) | 失败分支改用新变量 `failed_run` / `failed_job`，避免与上面已确定的非空变量冲突；`rowcount` 改用 `getattr(result, "rowcount", 0)`（SQLAlchemy 实际返回 `CursorResult`，类型标注写的是通用 `Result`） |
| [system_admin/accounts_service.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/system_admin/accounts_service.py) | 同上处理 `rowcount` |
| [wechat/service.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/wechat/service.py) | `effective_status` 返回类型从 `str` 改为 `BindingStatus`（`Literal` 联合类型），用 `cast` 收敛 |
| [wechat/router.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/wechat/router.py) | 由上面的返回类型修复自动解决 |
| [wechat/fake_adapter.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/wechat/fake_adapter.py) | Redis 哈希值可能是 `bytes`，新增 `_decode`，`_parse_time` 支持 `bytes` 输入 |
| [ai/admin_service.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/ai/admin_service.py) | 变量名强制 `str()`；`confidence` 过滤 `None` 后再 `float()` |
| [dashboard/service.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/dashboard/service.py) | 字典推导的键显式 `str()` 并过滤 `None` |
| [governance/classification_service.py](file:///e:/项目/messageOrganizer/apps/api/app/modules/governance/classification_service.py) | `merge_suggestions` 补类型标注 `list[dict]` |

**验证**：`Success: no issues found in 93 source files`。

---

### DEF-04 ruff 代码规范 3 条（严重）

| 位置 | 问题 | 修复 |
|---|---|---|
| [main.py#L117](file:///e:/项目/messageOrganizer/apps/api/app/main.py#L117) | `E501` 行宽 102 > 100 | 注释折行 |
| [jobs_service.py#L408](file:///e:/项目/messageOrganizer/apps/api/app/modules/system_admin/jobs_service.py#L408) | `F821` `JOB_RUNS` 未定义 | 见 DEF-02 |
| [jobs_service.py#L430](file:///e:/项目/messageOrganizer/apps/api/app/modules/system_admin/jobs_service.py#L430) | `F821` 同上 | 见 DEF-02 |

**为什么 F821 值得当“严重”**：它属于静态可判定的“运行时必然报错”，不是风格问题。这次幸好只有指标统计这一处，如果落在主流程上就是线上 500。

**验证**：`All checks passed!`。

---

### DEF-05 后台三处 CSV 导出静默失败（一般）

**现象**
「用户管理」「变更审计」「分类治理」三个页面的“导出 CSV”按钮，点击后如果后端报错（无权限 403、参数错误 400、服务端 500），页面**没有任何提示**，用户会以为点了没反应。

**根因**
```tsx
onClick={() => void downloadCsv('/admin/v1/users/export', '用户列表.csv')}
```
`void` 只是丢弃返回值，`downloadCsv` 内部 `throw new ApiError(...)` 变成了**未处理的 Promise rejection**，没有任何 UI 反馈。

**对比**：[MetricsPage.tsx#L92-L99](file:///e:/项目/messageOrganizer/apps/admin/src/pages/MetricsPage.tsx#L92-L99) 的正确写法是 `try/catch` + `message.error(...)`，说明这三处是遗漏。

**修复**
三个页面统一改为：
```tsx
onClick={() => {
  downloadCsv(...).catch((error) => {
    message.error(error instanceof ApiError ? error.message : '导出失败');
  });
}}
```
涉及：[UsersPage.tsx#L196-L205](file:///e:/项目/messageOrganizer/apps/admin/src/pages/UsersPage.tsx#L196-L205)、[AuditLogsPage.tsx#L95-L104](file:///e:/项目/messageOrganizer/apps/admin/src/pages/AuditLogsPage.tsx#L95-L104)、[ClassificationPage.tsx#L291-L301](file:///e:/项目/messageOrganizer/apps/admin/src/pages/ClassificationPage.tsx#L291-L301)。三个文件都已有 `const { message } = App.useApp()`，无需新增依赖。

**验证**：`pnpm run build`（含 `tsc --noEmit`）退出码 0。

---

## 二、未修复缺陷（含环境阻塞）

### DEF-06 Redis 未启动，/health/ready 恒为 503（严重，环境）

**现象**：`GET /health/ready` → 503，`{"status":"degraded","checks":{"database":{"ok":true,"latency_ms":1.2},"redis":{"ok":false}}}`。

**说明**：这是[设计行为](file:///e:/项目/messageOrganizer/apps/api/app/modules/system/router.py#L43-L61)——数据库和 Redis 都通才算就绪。Docker Desktop 守护进程本次未运行，`docker ps` 报 `The system cannot find the file specified`。

**后果**：所有冒烟脚本（`m1_smoke.py ~ m5_smoke.py`）在 `wait_until_ready` 阶段直接 `RuntimeError: API 未就绪`，端到端链路全部未验证。

**建议**：以管理员身份启动 Docker Desktop，确认 `redis` 容器 Running 后，重新执行五个冒烟脚本。

---

### DEF-07 收件轮询日志噪音（一般，环境）

**现象**：单次验收运行内 `wechat_binding_process_failed` 共 **126 条**，每条都是完整的 Redis 连接拒绝栈。

**根因**：[poller.py#L160-L170](file:///e:/项目/messageOrganizer/apps/api/app/modules/wechat/poller.py#L160-L170) 对单绑定异常用 `logger.exception`（打全栈）。当故障是“基础设施不可用”时，这是每绑定每轮一条，量随绑定数线性增长。

**影响**：不影响功能（异常被正确隔离，不会杀死主循环），但会淹没真正的业务异常，也会让日志采集成本上升。

**建议**：对 `redis.exceptions.ConnectionError` / `OSError` 单独分支，按固定间隔（如每 60 秒）打一条汇总告警，其余降到 debug。

---

### DEF-08 真实微信适配器未实现（严重，功能缺失）

**位置**：[factory.py#L33-L37](file:///e:/项目/messageOrganizer/apps/api/app/modules/wechat/factory.py#L33-L37)

```python
raise RuntimeError("真实 ClawBot 适配器待平台协议核验后接入")
```

**含义**：`wechat_adapter` 只能配 `fake`。当前所有微信收件能力都建立在 Redis 模拟适配器上。生产形态不可发布。

**这是有意的范围限制**，不是遗漏，但必须在发布说明里写清楚，避免误以为“微信收件已上线”。

---

### DEF-09 AI 模型连通性测试只支持本地供应商（一般，功能缺失）

**位置**：[admin_service.py#L445-L455](file:///e:/项目/messageOrganizer/apps/api/app/modules/ai/admin_service.py#L445-L455)。非 `local` 供应商直接返回 400 `MODEL_ADAPTER_MISSING`。后台「AI 模型」页面的“测试”按钮对云端供应商点了只会看到错误提示。

---

### DEF-10 生产环境根路径仍返回 /docs 地址（轻微）

**位置**：[main.py#L249-L258](file:///e:/项目/messageOrganizer/apps/api/app/main.py#L249-L258)。
生产环境 `docs_url=None`，但根路径的 `service_info` 仍写死 `"docs": "/docs"`，访问是 404。

**建议**：按 `settings.is_production` 决定是否返回该字段。

---

### DEF-11 收件异常日志分级（轻微）

同 DEF-07，属于同一处代码的另一个侧面（日志级别选择不当），已合并说明。

---

### DEF-12 flutter analyze 在中文路径下崩溃（一般，工具链）

**现象**：退出码 255，`FormatException: Unexpected end of input (at character 334)`，栈里是 `LspByteStreamServerChannel`，即 analysis server 输出的 JSON 被截断。

**说明**：与项目在 [README](file:///e:/项目/messageOrganizer/README.md) 里记录的“中文路径下 `flutter analyze` 报 LSP 错误”一致。已改用 `dart analyze`，`No issues found!`，两者底层分析器相同，结论可信。

**建议**：换到纯英文路径（例如把项目放到 `E:\projects\messageOrganizer`）或改用 `dart analyze` 作为日常检查命令。

---

### DEF-13 pytest 汇总行被抑制（轻微，待处理）

**现象**：`uv run pytest` 只打印进度点，看不到 `N passed`。

**根因**：[pyproject.toml](file:///e:/项目/messageOrganizer/apps/api/pyproject.toml) 中 `addopts = "-q"`。pytest 的 `-q` 会替换掉默认的汇总输出行为，只剩进度。

**建议**：把 `addopts` 改成 `"-q -ra"` 或直接去掉 `-q`，保证 CI 日志能看到统计与跳过原因。

---

### DEF-14 开发默认凭据写在源码里（一般，可接受）

**位置**：[config.py#L51-L54](file:///e:/项目/messageOrganizer/apps/api/app/core/config.py#L51-L54)（数据库账号密码）、[config.py#L68](file:///e:/项目/messageOrganizer/apps/api/app/core/config.py#L68)（`security_pepper` 默认值）。

**评估**：生产环境由 `app/core/production.py` 门禁拦截，属于“开发便利默认值 + 生产硬门禁”的常见做法，**可接受**。列出仅为完整性。

---

## 三、复测结论

| 缺陷 | 修复后复测 | 结果 |
|---|---|---|
| DEF-01 | 直接 POST 不存在邮箱 | PASS（401） |
| DEF-02 | 脚本调用 run_job + 读指标 | PASS（success，指标 1.0） |
| DEF-03 | `mypy app` | PASS（93 文件 0 错误） |
| DEF-04 | `ruff check .` | PASS |
| DEF-05 | `pnpm run build` | PASS |
| DEF-06~14 | 环境/功能缺失/工具链，需发布方决策 | 未复测 |

**未发现**因本次修改引入的新失败：修改后 `pytest` 仍为 83 passed / 1 skipped，`flutter test` 仍 25 passed，后台构建产物大小变化 <1 kB。
