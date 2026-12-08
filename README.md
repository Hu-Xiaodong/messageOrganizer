# 个人文档助手 · 消息归类与阅读

把散落在微信、截图、链接、语音里的信息，收进一个本机资料库，按主题归类，需要时快速找回。

当前进度：**M6 后台完整模块**（总览与指标看板、判定质量热力图、分类治理、用户管理、功能开关与灰度、告警与值班、后台账号与权限、接口密钥、定时任务、系统健康、帮助与支持、变更审计均已完成，并通过接口冒烟与浏览器页面核对）。

## 项目结构

```text
messageOrganizer/
├── apps/
│   ├── api/       Python 服务端（FastAPI）
│   ├── admin/     PC 管理后台（React 18 + Ant Design）
│   └── mobile/    移动端 App（Flutter）
├── packages/
│   └── api-contract/   接口契约（OpenAPI 描述与生成的类型）
├── infra/
│   └── docker/         本地开发依赖的 Docker Compose
├── docs/
│   ├── 技术方案.md
│   └── 面试题/
└── README.md
```

## 环境要求

| 工具 | 版本 | 用途 |
|---|---|---|
| Python | 3.12 及以上 | 服务端 |
| uv | 0.11 及以上 | Python 包管理与虚拟环境 |
| Node.js | 22 及以上 | 管理后台 |
| pnpm | 12 及以上 | 管理后台包管理 |
| Flutter | 3.47 及以上 | 移动端 |
| Android Studio | 任意较新版本 | 提供 Android SDK 与 JDK |
| Docker Desktop | 任意较新版本 | 启动 Redis（当前）及后续的 MinIO、Mailpit |
| MuMu 模拟器 | 12 | 运行 Android App |

> 本机 Flutter 在 `E:\Tools\flutter`。如果终端里直接敲 `flutter` 找不到，把 `E:\Tools\flutter\bin` 加进系统 PATH，或者使用完整路径 `E:\Tools\flutter\bin\flutter.bat`。

### 本机环境补充说明（Windows + MuMu）

1. **JDK**：Flutter 使用 Android Studio 自带的 JDK，路径是 `D:\Soft\AndroidStudio\jbr`，不需要单独安装。
2. **中文路径**：项目在 `E:\项目\messageOrganizer`，Android Gradle Plugin 默认拒绝中文路径。`android/gradle.properties` 已加 `android.overridePathCheck=true`，当前构建验证通过。
3. **Gradle 下载慢**：`android/gradle/wrapper/gradle-wrapper.properties` 已改用腾讯云镜像；`android/settings.gradle.kts` 和 `android/build.gradle.kts` 优先走阿里云 Maven 镜像。
4. **MuMu 截图白屏**：MuMu 对 Flutter 的 Impeller 渲染后端兼容性不稳定。`AndroidManifest.xml` 已关闭 Impeller，改用 Skia；真机发布前可以移除这一项再验证。
5. **`flutter analyze` 报 LSP 错误**：当前含中文路径的目录下，`flutter analyze` 可能报 analysis server 的 JSON 解析错误；用 `dart analyze` 代替，结果一致。
6. **Docker Desktop**：需要手动以管理员身份启动。启动后再执行 `docker compose`；如果 Docker 未启动，API 的 `/health/ready` 会返回 503，这是设计行为。
7. **数据库使用本机 PostgreSQL 18**：本机已安装 PostgreSQL 18（端口 5432，数据目录 `E:\PostgreSQL18_data`），M1 直接使用它，不再依赖 Docker 的数据库容器。首次使用需创建数据库与账号（见 1.1）。Compose 里的 PostgreSQL 仍映射到 5433，作为备用方案。
8. **Docker 目前只用于 Redis**：Docker Hub 直连 `registry-1.docker.io` 长时间卡住，`postgres:15-alpine` 未能拉取成功；Redis 镜像已通过 `docker.m.daocloud.io` 拉取并打上官方标签。后续 MinIO、Mailpit 需要时再单独拉取。

## 1. 启动开发依赖

M1 实际使用的组合是：**本机 PostgreSQL 18 + Docker Redis**。

### 1.1 本机 PostgreSQL（首次使用）

用安装 PostgreSQL 时设置的超级管理员密码登录：

```powershell
psql -U postgres -h 127.0.0.1 -p 5432 -d postgres
```

在 psql 里执行：

```sql
CREATE ROLE message_organizer LOGIN PASSWORD 'message_organizer_dev';
CREATE DATABASE message_organizer OWNER message_organizer ENCODING 'UTF8' TEMPLATE template0;
\c message_organizer
CREATE EXTENSION IF NOT EXISTS citext;
\q
```

数据库连接串已写在 `apps/api/.env`：

```text
postgresql+psycopg://message_organizer:message_organizer_dev@localhost:5432/message_organizer
```

### 1.2 Redis（Docker）

```powershell
# 在项目根目录
docker compose --env-file .env -f infra/docker/docker-compose.dev.yml up -d redis
```

启动后：

| 服务 | 地址 | 用途 |
|---|---|---|
| PostgreSQL（本机） | `localhost:5432` | 关系型数据库 |
| Redis（Docker） | `localhost:6379` | 缓存、锁、队列 |

检查状态：

```powershell
docker compose -f infra/docker/docker-compose.dev.yml ps
```

MinIO 与 Mailpit 属于后续里程碑的依赖，需要时再启动；其中 Mailpit 可在配置 `EMAIL_DELIVERY=smtp` 时接收本地验证码邮件。

### 1.3 如果 Docker Hub 拉取超时（国内网络）

先通过可用镜像源拉取，再打成 Compose 使用的官方标签：

```powershell
docker pull docker.m.daocloud.io/library/redis:7-alpine
docker tag docker.m.daocloud.io/library/redis:7-alpine redis:7-alpine
```

本机已验证 `docker.m.daocloud.io` 可以拉取 Redis。`postgres:15-alpine` 在本机网络下未拉取成功，因此数据库改用本机 PostgreSQL（见 1.1）。

## 2. 启动服务端

```powershell
cd apps/api
Copy-Item .env.example .env   # 如果还没有 .env
uv sync
uv run alembic upgrade head
uv run python -m scripts.run_dev --port 8000
```

> 不要用 `uvicorn app.main:app` 直接启动：Windows 上 uvicorn 默认使用 Proactor 事件循环，psycopg 异步会报错。启动入口 `scripts/run_dev.py` 已指定 Selector 事件循环，原因详见面试文档 Q33。

验证：

- 存活检查：<http://localhost:8000/health/live>
- 就绪检查：<http://localhost:8000/health/ready>
- 接口文档：<http://localhost:8000/docs>

`/health/live` 只表示进程活着；`/health/ready` 会检查 PostgreSQL 和 Redis，依赖没启动时返回 503。

### 创建后台管理员（M1）

```powershell
cd apps/api
uv run python -m scripts.create_admin --email admin@example.com --password "至少12位的强密码"
```

脚本只创建账号，不绑定验证器。创建后：

1. 打开 <http://localhost:8000/docs>，调用 `POST /api/admin/v1/auth/totp/setup`，提交邮箱与密码。
2. 把返回的密钥或 otpauth 链接导入验证器 App（Google Authenticator、Microsoft Authenticator 等）。
3. 调用 `POST /api/admin/v1/auth/totp/bind`，提交邮箱、密码和验证器当前的 6 位码。
4. 妥善保存返回的 10 个恢复码（只显示一次）。

之后即可用“邮箱 + 密码 + 验证器动态码”登录后台。

## 3. 启动管理后台

```powershell
cd apps/admin
Copy-Item .env.example .env
pnpm install
pnpm dev
```

打开 <http://localhost:5173>。M1 已是真实登录页：邮箱 + 密码 + 验证器动态码；未绑定验证器时会自动进入绑定向导。

## 4. 启动 Flutter App（MuMu 模拟器）

先确认 MuMu 的 adb 端口：

```powershell
& 'D:\Soft\MuMuPlayer\nx_main\MuMuManager.exe' adb -v 0 devices
```

正常情况下会看到：

```text
127.0.0.1:16384    device
```

如果 Flutter 看不到设备，用 Android SDK 的 adb 再连一次：

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" connect 127.0.0.1:16384
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" devices
```

然后：

```powershell
cd apps/mobile
flutter pub get
flutter devices
flutter run -d 127.0.0.1:16384 --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

`10.0.2.2` 是安卓模拟器访问宿主机的地址；真机调试改成电脑的局域网 IP。

M1 的 App 仍是三个底部导航页，但“设置 → 账号与登录”已接入真实登录流程：邮箱、滑块验证、邮件验证码。登录依赖服务端与数据库，数据库未启动时会在滑块或发码步骤提示网络/请求失败。

## 5. 常用检查命令

```powershell
# 服务端
cd apps/api
uv run ruff check .
uv run pytest
uv run python -m scripts.create_admin --email admin@example.com --password "AdminPassw0rd!2026" --reset
uv run python -m scripts.m1_smoke   # 需要数据库已迁移；上面一条命令让管理员处于“未绑定验证器”状态
uv run python -m scripts.m2_smoke   # 微信收件端到端：绑定 → 测试消息 → 去重 → 限流 → 后台监控
uv run python -m scripts.m3_smoke   # AI 归类端到端：阈值灰度回滚 → Prompt 门禁 → 评测 → Worker → R4 红线
uv run python -m scripts.m4_smoke   # 移动端同步与人工决定端到端
uv run python -m scripts.m5_smoke   # 附件下载、410 过期、14/21 天清理与越权校验
uv run python -m scripts.purge_attachments   # 手动执行附件保留期清理（生产由定时任务触发）
uv run python -m scripts.seed_wechat_demo   # 写入微信监控演示数据（幂等，可重复执行）

# 管理后台
cd apps/admin
pnpm typecheck
pnpm build

# 移动端
cd apps/mobile
dart analyze
flutter test
```

## 里程碑进度

### M0 工程底座（已完成）

- 单仓库目录结构。
- Docker Compose 只启动开发依赖，应用在本机运行。
- FastAPI 配置、结构化日志、请求 ID、统一错误响应、健康检查。
- PostgreSQL 与 Redis 连接检查。
- Alembic 初始迁移（`users`、`admin_users`）。
- React 管理后台空壳、侧边栏布局。
- Flutter App 空壳、主题、底部导航。

### M1 账号与会话（已完成，真实数据库联调通过）

- 移动端：滑块验证码、邮箱验证码发送（60 秒冷却、每日上限、幂等）、验证码登录、180 天会话、最多 5 个会话、设备登记、会话校验与退出。
- **首次登录自动注册**：未注册的邮箱通过验证码后直接创建账号，不区分“注册”和“登录”。登录页提前提示“首次使用无需注册”，成功后就弹出“账号已创建”说明（账号即邮箱、换设备如何找回、本机内容不丢）。已删除或被停用的账号不会被当成新用户重新注册，避免绕过封禁。
- **注销冷静期**：管理员删除账号后，云端数据物理清除时记下 `deleted_at`；同一邮箱需等满 7 天（`RE_REGISTER_COOLDOWN_DAYS` 可配）才能重新注册，未满时提示还需等待多久。满期后重新注册得到的是**全新空账号**（新 user_id，登录次数从 1 开始），不继承旧账号任何数据。
- 后台：密码 + TOTP 双因素、首次绑定向导、连续失败锁定、恢复码、会话、RBAC 基础、审计日志、审计日志页面。
- 安全：Argon2id 密码哈希、令牌与验证码只存哈希、IP 哈希、滑块图片动态生成。
- 前端：React 真实登录页与路由守卫；Flutter 登录页与安全存储。
- 迁移：`0002_auth` 新增 10 张表并补充管理员安全字段。

**联调结果**：本机 PostgreSQL 18 上迁移成功；`uv run python -m scripts.m1_smoke` 完整通过“滑块 → 发码 → 登录 → 会话校验 → 设备 → 退出 → 退出后 401”和后台“setup → bind → 登录 → 审计 → 退出”。管理后台已在真实浏览器中完成“绑定向导 → 登录 → 审计日志 → 退出”。联调中发现并修复了两个问题：Windows 事件循环（改用自定义 loop 工厂）、审计函数漏写 `await`（改为同步函数，并补回归测试）。详见面试文档 Q33、Q35。

### M2 微信收件（已完成，端到端联调通过）

- 移动端：微信收件绑定页，覆盖“未绑定 → 等待扫码 → 待验证 → 收件正常”，以及二维码过期、授权失效、限流暂停三种异常；测试消息复制与倒计时；断开确认。
- 服务端：微信适配器接口 + fake 适配器（Redis 模拟扫码确认、消息投递、授权失效、-14 限流）；后台轮询器按 bot 加 Redis 分布式锁，持久化游标，消息与游标同事务提交。
- 去重与附件：`(bot_id, from_user_id, wechat_msg_id)` 唯一索引 + `ON CONFLICT DO NOTHING`；附件元数据入库，fake 内容落本地目录，保留期 14 天。
- 后台：微信收件监控页，展示已绑定、收件正常、待验证、需重新授权、限流中五个指标，近 12 小时健康度、近 7 天失败原因、Worker 与游标表格。
- 调试：仅本地可用 `WECHAT_ADAPTER=fake` 时开放模拟事件接口，生产环境强制关闭。
- 迁移：`0003_wechat` 新增 5 张表（含 `topics`，供后续归类使用）。

**联调结果**：`scripts.m2_smoke` 完整通过“登录 → 二维码 → 模拟确认 → 测试消息 → 收件正常 → 重复投递只入库 1 条 → -14 限流 → 后台监控”；后台监控页已在真实浏览器中核对。

### M3 AI 归类（已完成，端到端联调通过）

- 配置版本：阈值与 Prompt 只增不改；发布全量时旧生产版本自动归档，回滚只挪 `production` 标签。
- 灰度发布：`hash(user_id + config_key) % 100 < rollout_percent`，同一用户稳定命中同一个桶。
- Prompt：新建草稿、变量声明校验、运行时渲染预览、预发/生产发布门禁；没有评测分数时必须填写至少 20 字理由才能紧急发布。
- 模型：注册、密钥加密与脱敏展示、Schema 连通测试、能力路由、连续失败熔断（20 次 / 10 分钟）。
- 评测：固定样本回归，记录准确率、Schema 合法率与逐条明细；评测结果回写到 Prompt 版本。
- 归类 Worker：扫描 `pending_ai` 消息，本地规则模型先跑通链路；失败重试，连续失败熔断；人工决定不被覆盖（R4 红线）。
- 后台：判定质量台、阈值调试台、模型管理、Prompt 管理、评测与回归五个页面，均对照原型实现。
- 迁移：`0004_ai` 新增 7 张表并写入生产阈值、Prompt v1、本地规则模型与归类路由。

**联调结果**：`scripts.m3_smoke` 完整通过“阈值灰度 → 全量 → 回滚 → 回放；Prompt 门禁 → 紧急发布 → 回滚 → 渲染；模型 Schema 测试；10 条样本评测 100%；Worker 自动归类；人工决定不被 AI 覆盖”；后台五个页面已在真实浏览器中核对。

### M4 移动端消息归类（已完成，端到端联调与模拟器页面核对通过）

- 本地库：Drift + SQLite，`messages`、`attachments`、`topics`、`library_meta` 四张表；正文、附件与人工决定优先落本机。
- 消息页：全部 / 未归类筛选、按本地自然日分组、组内倒序、待审核数量角标、下拉刷新。
- 未归类四动作：确认 AI 建议、内联改选已有分类、新建分类、不归类；不归类支持恢复。所有动作先改本地，再进入离线队列上报。
- 归类页：分类卡片与消息计数、分类详情按原始时间正序；详情内可直接新增内容。
- 新增内容：文字、链接、附件、音频；附件复制到 App 私有目录并记录 SHA-256 校验值；断网可用。
- 同步：服务端按 `updated_at + message_id` 键集分页，设备保存 `since + after_id` 游标；AI 后到的旧消息状态也能拉到。
- 后台接口：`GET /api/v1/messages/sync`、`POST /api/v1/messages/{id}/decision`、`POST /api/v1/messages/{id}/restore`；`device_sync_state` 记录设备同步水位与台账。
- 设置：设置概览、个人信息、退出登录；退出登录保留本机资料库。
- 迁移：`0005_mobile_sync` 增加 `wechat_messages.updated_at`、同步索引与 `device_sync_state`。

**联调结果**：`scripts.m4_smoke` 完整通过“首次同步 → 确认建议 → 改选分类 → 新建分类（沿用客户端 ID）→ 不归类 → 恢复 → 游标增量 → 设备台账”；移动端 `dart analyze` 无问题，11 项组件/仓库测试通过，Android 调试包构建成功，并在 MuMu 模拟器上核对消息页、未归类页、内联改选、归类页、分类详情、新增内容与设置页。

### M5 本地存储与备份恢复（已完成，端到端与模拟器页面核对通过）

- 附件下载：`GET /api/v1/attachments/{attachment_id}/download`，按消息归属校验；`active` 与 `soft_deleted` 可下载，`purged` 返回 410；响应头带 SHA-256、到期时间与状态。
- 保留期：云端 14 天到期转 `soft_deleted`（仍可下载），第 21 天物理删除并标记 `purged`；`scripts/purge_attachments.py` 支持定时循环清理，文件删除失败会保留状态下一轮重试。
- 自动下载：默认开启；同步完成后后台保存新附件。关闭后仍可单条保存；设置页提供“立即下载全部”。
- 过期提醒：剩余 4–7 天消息行浅色提示，剩余 1–3 天警示色；进入本地存储页弹窗提醒，同一剩余天数 24 小时内只提醒一次。
- 资料库位置：引导文件 `library_location.json` 记录根目录与 `library_id`；支持在 App 默认目录与应用专属外部目录之间迁移，复制后逐文件校验，最后原子切换。
- 备份：`.mobak` 为 ZIP，包含 `manifest.json`、`library.db`、`attachments/`；manifest 记录格式/结构版本、消息与附件数量、总大小和逐文件 SHA-256；通过原生 `ACTION_CREATE_DOCUMENT` 保存到用户选择的位置。
- 恢复：先校验 ZIP、版本、SQLite 头与全部校验值；目标库非空时可选覆盖或合并。覆盖采用“旧文件改名 → 换入新文件 → 失败回滚”；合并按 `message_id` 去重、备份优先，分类按名称复用，附件按 `attachment_id` 去重。
- 设备库：Drift `schemaVersion=2`，附件增加 `cloud_expires_at`、`purge_state`，新增 `backup_records`、`restore_records`。
- 修复：离线队列遇到服务端 404 时丢弃该条，避免换账号后整个同步队列被一条旧决定卡死。

**联调结果**：服务端 `ruff` 通过、51 项 `pytest` 通过、`scripts.m5_smoke` 通过（正常下载、软删除仍可下载、410 过期、越权 404、14/21 天状态与文件清理）；移动端 `dart analyze` 无问题、18 项测试通过、Android 调试包构建成功；MuMu 模拟器核对自动下载、手动保存、过期提示、本地存储页、系统保存界面、备份文件校验（manifest 与 SHA-256 全部通过）、合并恢复和目录迁移。

### M6 后台完整模块（已完成，接口冒烟与浏览器页面核对通过）

- 总览与指标看板：用户、消息、待审核、自动归入率、未处理告警；M1–M9 业务指标与 A-M1–A-M6 后台指标。未接入埋点的指标返回“待采集”，不用 0 冒充真实数据。
- 判定质量热力图：按 AI 置信度分桶 × 分类统计改判率，发现“高分但经常被改”的问题区间。
- 分类治理：分类总览、增长趋势、膨胀预警、合并建议、命名问题、孤儿分类归档、CSV 导出；合并会把消息整体迁移到目标分类并归档源分类。
- 用户管理：列表与详情、邮箱默认脱敏、完整邮箱仅管理员可查看且写审计、禁用/恢复、异步删除。删除先进入 `deleting`，后台任务清理附件、消息、分类、绑定、会话、设备后标记 `deleted`，全程写审计。
- 功能开关与灰度：关闭与 0% 灰度语义分开；灰度按“用户标识 + 开关标识”的 SHA-256 稳定分桶；高风险开关必须二次确认；支持对指定用户评估是否命中。
- 告警与值班：八条规则实时检查（质量下降、阈值回滚、待审核积压、微信轮询异常、限流、模型熔断、分类膨胀、后台登录异常），事件 1 小时内去重，支持认领与解决。
- 账号与权限：后台账号创建、角色调整、重置密码、重置验证器、在线会话、强制下线；禁止禁用自己和修改自己的角色；禁用账号时撤销会话及其创建的接口密钥。
- 鉴权与密钥：API Key 明文只返回一次，数据库只存 HMAC 哈希；支持权限范围、过期时间、IP 白名单、撤销和调用次数统计；开放接口用 `X-API-Key` 调用，不要求后台登录。
- 定时任务：应用内每 60 秒检查一次的轻量调度，9 个任务（评测回归、存量重跑、游标检查、去重清理、告警检查、附件清理、用户清理等），支持启停、立即执行和执行历史。
- 系统健康与帮助：依赖状态、队列积压、数据规模、生产配置、版本发布说明；帮助手册、值班表、用户反馈处理入口。
- 变更审计：阈值、Prompt、模型、评测、开关、用户、任务等写操作统一记录前后值与操作人；审计支持按动作前缀、结果、对象、时间筛选与 CSV 导出。
- 迁移：`0006_m6_admin_ops` 新建 7 张运营表，扩展用户删除状态与分类归档字段，写入 7 个默认开关、9 个定时任务、3 个值班联系人。

**联调结果**：`uv run ruff check .` 通过，65 项 `pytest` 通过；`0006` 迁移在本机 PostgreSQL 18 执行成功；接口冒烟覆盖看板、分类、用户、开关、告警、账号、密钥、任务、健康、帮助、审计导出，并验证了“客服角色访问账号管理返回 403 且写审计”“用户异步删除完成并写两条审计”“API Key 权限不足返回 403、撤销后返回 401”。浏览器逐页核对 M6 十三个页面，修复了三个真实问题：开关更新后读取数据库自动生成的时间触发异步懒加载错误、越权审计的请求路径超过字段长度导致 403 变 500、健康接口的 `data` 字段被前端误判为统一响应信封。

### 双端界面对齐交互原型（已完成）

- 后台：放弃 Ant Design 默认外观，18 个业务页（登录、总览、指标、质量、阈值、模型、Prompt、评测、用户、分类、微信、审计、开关、告警、账号、密钥、任务、健康、帮助）全部按原型重做样式层；保留 Antd 的表格排序、表单校验、弹窗等交互能力。
- 后台样式：新增一组 `--mo-*` CSS 变量（页面底色、卡片、描边、主色、琥珀/绿/红语义色、圆角、侧栏宽度），同时映射到 `--ant-color-primary` 等 Ant Design 主题变量，做到“组件用 Antd、外观用原型”。
- 移动端：新增 `AppTokens` 设计令牌（颜色、圆角、图标块尺寸、字号、页面左右内边距），重写主题与消息页、归类页、设置页、本地存储页、微信收件页；底部改为“悬浮胶囊工具条 + 两格导航”，标题区改为浅蓝渐变，与原型一致。
- 逐页比对时修复的真实问题：分类治理页 AI 建类占比显示 5000%（前端把已是百分比的数值又乘 100）、质量热力表格子被拉成长条、审计日志行文字重叠、定时任务直接显示原始 cron 表达式、系统健康把调度器误判为异常、Redis 未启动时微信监控接口 500（改为降级并提示原因）。
- 移动端截图：本机没有安卓模拟器镜像，新增 `test/screenshot_test.dart`，用 `flutter_test` 渲染真实组件树并注册中文字体输出 PNG，与原型截图逐页叠图核对。

**核对结果**：后台 `pnpm build` 通过；后端 `ruff` 通过、65 项 `pytest` 通过；移动端 `dart analyze` 无问题、25 项 `flutter test` 通过。

### 长消息折叠与消息详情页

超长消息会把消息列表撑开，滚动时很难扫到其它内容，所以列表改为“摘要 + 详情”两级：

- **列表最多两行**：正文超过两行时截断并显示省略号，下方给一个“全文”入口。判断是否超长用字符数与换行数量估算，不用逐帧排版测量，避免长列表滚动掉帧。
- **详情页看全文**：点“全文”进入新页面，正文用可选中文本完整展示，下方列出来源、类型、时间、归类、AI 建议与理由，附件可单独保存。右上角可一键复制正文。
- 消息页与分类详情页共用同一套折叠规则；详情页只读不放审核按钮，需要处理时返回列表操作。

**验证**：新增 `test/message_detail_test.dart` 9 项，覆盖折叠阈值（短文本、超长文本、三行以上、两行短句、语音转写）与详情页展示；移动端共 34 项测试通过。

### 移动端顶部留白与归类页文件夹造型（已完成）

- **去掉大标题后的空白**：消息页与归类页删除大标题后，顶部渐变装饰带一并移除，内容直接从首屏顶部开始，左右内边距仍用 `AppTokens.gutter` 按屏宽自适应。
- **文件夹卡片**：归类卡片改为一条闭合轮廓，由 `CustomPainter` 画填充与描边、`CustomClipper` 裁剪内容，轮廓依次是“标签页 → 斜边 → 内凹折角 → 主体圆角”，不再用“标签色块 + 白色卡片”两块拼贴，因此没有接缝。
- **几何共用**：轮廓计算抽成 `_FolderShape`，裁剪、描边、标签填色三处用同一份路径；标签宽度随分类名长度在 46%–62% 之间变化，一排卡片有长短起伏。
- **斜边上端圆角**：标签顶边与斜边的交点原本是尖角，改为二次贝塞尔曲线过渡（半径 8 逻辑像素），控制点取原尖角位置，曲线起点切线水平、终点切线沿斜边方向，放大后是一个被磨圆的折角而非剪切口。
- **配色**：标签 `#BBCEE9`、描边 `#B9CCE6`、主体渐变落到 `#F7FAFF`，全部走 `AppTokens`，与项目蓝色系一致。

**验证**：`dart analyze lib test` 无问题；34 项 `flutter test` 通过；`test/screenshot_test.dart` 重新生成三张黄金图并放大核对斜边圆润效果；在 MuMu 模拟器上重新构建安装并启动核对。

### 生产部署准备（M7，上线动作暂缓）

按用户要求先做本地验证，不实际开服务器。已完成的工程条件：

- **生产配置门禁**：`app/core/production.py` 在启动时检查密钥强度、调试开关、邮件方式、跨域地址等，任何一项不合格就拒绝启动并一次列出全部问题（fail-fast）。环境名先归一化，`PROD` / ` production ` 也能正确识别。
- **生产启动方式**：新增 `app/gunicorn_worker.py`（Gunicorn 管进程 + Uvicorn 管协议），配置常量抽到 `app/core/worker_config.py`，让 Windows 也能对配置做单元测试。
- **镜像**：`apps/api/Dockerfile` 两阶段构建、非 root 用户运行、内置 `/health/live` 健康检查；`.dockerignore` 排除 `.env` 与虚拟环境。
- **编排**：`infra/docker/docker-compose.prod.yml` 含 postgres、redis、一次性迁移容器、api、后台任务 worker、nginx，按健康状态排序启动，数据库与 Redis 不对外暴露端口。
- **反向代理**：`infra/nginx/nginx.conf` 提供前端静态托管、SPA 路由回退、接口反代、限流与压缩，`/metrics` 限制内网访问，并附 HTTPS 启用步骤。
- **备份**：`apps/api/scripts/backup_database.py` 支持 `backup` / `list` / `prune` / `verify` 四个子命令，带 SHA-256 校验与恢复演练。
- **监控**：`app/core/metrics.py` 与 `/metrics` 接口，提供请求总量、耗时直方图、任务成败计数、AI 队列积压；标签使用路由模板避免基数爆炸。
- **配置模板**：`.env.production.example`，每一项标注是否必须修改。

**本地验证**：新增 `tests/test_m7_deploy.py`（18 项）覆盖门禁各条规则、环境名归一化、`/metrics` 与文档页行为；后端 `pytest` 共 89 项通过、1 项按平台跳过（Gunicorn 只支持 Linux）。Docker 镜像与编排未在本机实跑，需在 Linux 环境验证。

### 后续里程碑

- M7：生产部署、监控、备份、CI/CD。

## 文档

- [技术方案](docs/技术方案.md)
- [面试题与知识点](docs/面试题/面试题与知识点.md)
- [移动端 PRD](个人文档助手-消息归类与阅读-PRD.md)
- [后台 PRD](管理后台-产品需求文档-PRD.md)
- [数据库设计](数据库设计.md)
