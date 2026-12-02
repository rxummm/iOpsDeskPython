# iOpsDesk 后端 Python 化：前置分析与技术选型

> 工作目录：`D:\vueprojects\iOpsDeskPython`（本目录，后续 Python 版在此开发）
> 上游参考工程：`D:\vueprojects\iOpsDesk`（Spring Boot 3 后端 + Vue3 前端）
> 日期：2026-12-01
> 状态：**前置分析与选型完成，待评审决策后进入骨架搭建**

---

## 1. 背景与目标

| 项 | 现状 | 目标 |
|---|---|---|
| 后端 | Java 17 + Spring Boot 3.3.5 + MyBatis-Plus | **Python 3.11+** 生态实现 |
| 前端 | Vue 3 + Vite + Element Plus（`iOpsDesk/web`） | **保持现状，零改动** |
| 数据库 | MySQL 8 模拟（fake-mode）→ 目标 DB2 for i | 保留「MySQL 模拟 / DB2 for i」双模式 |
| 部署目标 | IBM i（IHS 反代 `/api` → 8880） | 保持同形态（详见 §6 核查） |
| 开发目录 | `iOpsDesk/api` | `iOpsDeskPython/`（本目录） |

**约束主线**：
1. 前端（`iOpsDesk/web`）**不重构、不改代码**，仅通过 Vite dev-proxy 指向 Python 后端（或部署时指向新后端地址）；
2. 因此所有 HTTP 契约（路径、方法、请求/响应格式、Cookie、SSE 事件、响应头）必须 **1:1 与 Java 版保持一致**（见 §3）；
3. 业务行为对齐：登录/刷新/登出、四台 LPAR 切换、菜单-组权限、申请审批、审计、通知 SSE、订单 Excel/PDF 导入导出、登录限流与账户锁定、强制下线。

---

## 2. 现状盘点：Java 后端能力清单

来源：`D:\vueprojects\iOpsDesk\api`（166 个 Java 源文件，10 个 module）。

### 2.1 技术栈

| 领域 | Java 版选型 |
|---|---|
| 框架 | Spring Boot 3.3.5（Web / Validation / AOP / Security / Cache / JDBC） |
| 持久化 | MyBatis-Plus 3.5.7 双 SqlSessionFactory（控制面 + 业务面），XML 复杂查询 |
| 数据源 | `RoutingDataSource`(AbstractRoutingDataSource) 按 `ServerContextHolder` 路由 4 台 LPAR |
| 数据库 | fake-mode：MySQL 8（`iopsdeskdb` 控制库 + 4 个业务模拟库）；真实：DB2 for i（jt400 `jdbc:as400://`） |
| 方言切换 | `SqlDialect`（MySQL `LIMIT` vs DB2 `FETCH FIRST n ROWS ONLY`） |
| 认证 | jjwt 0.12.x 双 token + HttpOnly Secure Cookie（SameSite=Strict），多 kid 密钥轮换 |
| 限流/锁定 | Caffeine + `LOGIN_ATTEMPT` 表：每 IP（60 次/分）+ 每用户名失败 5 次锁定 15 分钟 |
| 缓存 | Caffeine（菜单权限、错误码热加载） |
| 审计 | AOP `@AuditLog` 切面 + `AUDIT_LOG` 表（控制库，带 SERVER/TRACE_ID 列） |
| 导入导出 | FastExcel 1.3.0（导入上限 5000 行）+ Apache PDFBox 3（中文字体） |
| 通知 | SSE（`SseEmitter`，事件 connected/unread，心跳 25s 注释） |
| 初始化 | `DatabaseMigrationRunner` + `SCHEMA_VERSION`/`SCHEMA_CHECKSUM` 表（C1..C20 + B1/B2 + ibmi 版） |
| 门户门禁 | `ProductionConfigGuard`（生产必须 fake-mode=false、Secure Cookie、CORS 收紧）+ `StartupSecurityGuard` |

### 2.2 模块与接口清单（契约必须按此还原）

统一前缀 `/api/v1`（健康探针 `/actuator/health` 除外）。

| 模块 | 接口 | 说明 |
|---|---|---|
| auth | `POST /auth/login` `{username,password,server}` | 限流→Signon→签发 token→写 Cookie `access_token/refresh_token/AS400_SERVER`；响应 `LoginResultVO{expiresIn}` |
| auth | `POST /auth/refresh` | 读 refresh Cookie，轮换并改写 Cookie（`jti` 吊销旧 token） |
| auth | `POST /auth/logout` | 吊销 refresh token + 清 Cookie |
| admin/session | `POST /admin/sessions/{username}/revoke` | 递增 `USER_TOKEN_VERSION` 强制下线 |
| admin/attempt | `GET /admin/login-attempts`；`POST /admin/login-attempts/{username}/unlock` | 登录尝试查询/解锁 |
| system | `GET /servers/options`（匿名）；`GET /servers`；`POST /servers/switch` | 4 台 LPAR 列表、当前、切换 |
| menu | `GET /menus`（匿名） | PUBLIC/LOGIN/GROUP 三级菜单树，组命中 `canAccess` |
| order | `GET /orders`、`GET /orders/{id}`、`POST/PUT/DELETE /orders[/{id}]`、`GET /orders/stats`、`GET /orders/export/excel`、`GET /orders/export/pdf`、`POST /orders/import/excel`(multipart) | 分页 `page/size`（size 上限 100）、@Version 乐观锁、Excel 导入返回逐行错误 |
| inventory | `GET /inventory`、CRUD `/inventory/{id}`、`GET /inventory/locations`、库位 CRUD | 同分页/乐观锁 |
| monitor | `GET /monitor/jobs`、`/performance`、`/messages`、`/system` | 只读列表 |
| notification | `GET /notifications`、`GET /notifications/unread-count`、`POST /notifications/{id}/read`、`POST /notifications/read-all`、`GET /notifications/stream`(SSE) | 按 `USERNAME` 隔离 |
| access | `GET /access/menus`、`GET /access/catalog`、`POST /access/requests`、`GET /access/requests/mine`、`POST /access/requests/{id}/cancel`、`GET /access/requests/inbox`、`POST /access/requests/{id}/approve|reject` | 申请审批流 |
| admin/access | `GET /admin/access/grants`、`POST /admin/access/grants/batch`、`POST /admin/access/grants/{id}/revoke`、`GET .../by-menu/{menuKey}`、`GET /admin/access/approvers`、`POST /admin/access/approvers`、`POST .../batch`、`DELETE .../{id}` | 授权/审批人管理 |
| admin | `POST /admin/permissions/reload`、`POST /admin/error-codes/reload`、`GET/POST /admin/menus`、`PUT/DELETE /admin/menus/{menuKey}`、`POST /admin/routes/sync` | 权限/错误码热加载、菜单维护、前端路由同步 |
| audit | `GET /admin/audit-logs` | 审计分页查询 |
| health | `GET /actuator/health` | 无凭证探针（check.sh / Service Commander 依赖） |

### 2.3 关键业务规则（必须复刻）

1. **登录即锁 LPAR**：登录时选定 server → Cookie `AS400_SERVER`（匿名接口路由用）+ JWT 内 `srv`（权威）/`lsrv`（登录机）；后续切换只重签 token 不需重输密码。
2. **JWT claims**：`sub`(username)、`typ`(access|refresh)、`groups`、`superAdmin`、`srv`、`lsrv`、`ver`(tokenVersion)、`jti`；access 30min / refresh 7d。
3. **令牌体系**：refresh 每次刷新都轮换并吊销旧 `jti`（`REVOKED_TOKEN` 表）；强制下线递增 `USER_TOKEN_VERSION`，刷新时校验 `ver` 必须匹配。
4. **登录限流**：IP 口径支持 `remote-addr`（直连）与 `forwarded-header`（反代，必须配 `trusted-proxies` 否则拒绝启动）；每 IP 60 次/分、失败 10 次/分触发 429；每用户名失败 5 次 → 锁 15 分钟（跨 4 台 LPAR 全局计数，文案统一防枚举）。
5. **权限**：HTTP 层默认要求登录（仅 login/refresh/logout、GET /menus、GET /servers/options、health 放行）；方法级再叠加组权限与组/个人超管短路（`SUPER_ADMIN` 表）。
6. **SQL 方言**：所有手写 SQL 中分页/行限制必须按 `SqlDialect` 切换（MySQL `LIMIT n` ↔ DB2 `FETCH FIRST n ROWS ONLY`）。
7. **审计**：`LOGIN`/`LOGOUT` 等动作写 `AUDIT_LOG`（TRACE_ID/USERNAME/ACTION/TARGET/IP/RESULT/DETAIL/CREATE_TIME/SERVER），登录失败与限流拒绝也要落审计。
8. **错误码热加载**：`ERROR_CODE` 表 + 内存缓存 + `/admin/error-codes/reload`；默认错误码 1001/1002/2001/2002/2003/1006。
9. **生产自检**：fake-mode 必须 false、Cookie 必须 Secure、CORS 不得含 localhost/`*`。
10. **XSS**：富文本（订单 REMARK_HTML）经 jsoup 白名单 sanitize；通知内容同理。

---

## 3. 不可变约束：前端硬契约

前端 `iOpsDesk/web` 保持现状，以下内容 **Python 后端必须逐字满足**（依据 `web/src/api/request.js`、`vite.config.js`、`LayoutHeaderActions.vue`、`stores/menu.js`）：

1. **baseURL**：`/api/v1`，`withCredentials=true`，timeout 20s。
2. **统一信封**：`{code:number, message:string, data:any}`，成功 `code=0`；`code!=0` 视为业务错误并取 `message/data` 展示；**HTTP 200 但 code=0 包业务数据**，业务错误通常也 200（如 409 冲突走信封）。
3. **401 处理**：HTTP 401 → 若已登录则自动调 `POST /api/v1/auth/refresh`（**普通 axios 不带拦截器重入**），成功则重放原请求；失败则清状态跳登录页。因此 refresh 端点必须返回 HTTP 200 且信封 code=0。
4. **Cookie 名**：`access_token` / `refresh_token` / `AS400_SERVER`；HttpOnly；SameSite=Strict；生产 Secure。登录响应体**不得**回传 token（前端只读 `data.expiresIn`）。
5. **X-Trace-Id 响应头**：所有请求回写；5xx 时前端把 `message` 拼上 `[trace: 前8位]`。
6. **SSE**：`GET /api/v1/notifications/stream`；事件名 `connected`（连接成功，数据 `ok`）、`unread`（数据为 `{unread:n}` JSON）；心跳必须是 **comment（注释行 `:ping`）** 而非 event/data（前端监听的是 named event）；断线由前端指数退避重建。
7. **匿名可访问集合**：登录页需在未登录状态拉 `GET /servers/options` 与 `GET /menus`。
8. **导出为二进制**：`GET /orders/export/excel`、`GET /orders/export/pdf` 响应 `blob`；出错时仍返回 JSON 信封（Blob 内 JSON）。
9. **Excel 导入**：`multipart/form-data`，字段名 `file`；返回信封 `data=ImportResultVO{...}` 或逐行错误。
10. **分页字段**：入参 `page`（从 1 开始）/`size`（上限 100）；出参 `data=PageResult{records,total,page,size}`（字段名以 Java VO 为准，迁移时逐个核对 `PageResult`/VO 序列化后的 JSON 键名）。
11. **Vite dev 代理**：`/api → http://localhost:8880`。Python 后端本地默认仍监听 **8880**，前端无需改动。

> 迁移红线：**任何端点 JSON 键名、驼峰命名、错误码、HTTP 状态码不得随意改动**。建议迁移期用 contract 快照（把 Java 版真实响应 JSON 存档为 golden files）做回归比对（见 §10 路线图）。

---

## 4. 数据模型盘点

### 4.1 控制面表（MySQL `iopsdeskdb` / DB2 `IOPSCTL`）

来自 `db/migration/common/C1..C20` 与 `db/ibmi/01_control.sql`：

| 表 | 用途 | 关键列 |
|---|---|---|
| SCHEMA_VERSION / SCHEMA_CHECKSUM | 迁移版本与校验 | VERSION / CHECKSUM |
| MENU_PERMISSION | 菜单-权限树 | MENU_KEY(主键)、ACCESS_LEVEL、ALLOWED_GROUPS、MENU_TYPE、ROUTE_NAME |
| SUPER_ADMIN | 个人/组超管 | ADMIN_TYPE、ADMIN_VALUE |
| ERROR_CODE | 错误码热加载 | CODE、MESSAGE、ENABLED |
| AUDIT_LOG | 审计 | TRACE_ID、USERNAME、ACTION、TARGET、IP、RESULT、DETAIL、SERVER |
| LOGIN_ATTEMPT | 登录失败锁定 | USERNAME(唯一)、FAIL_COUNT、LOCKED_UNTIL |
| FAKE_USER / FAKE_USER_GROUP | **仅模拟**：伪用户目录与组 | 真实环境废弃 |
| NOTIFICATION | 个人通知 | USERNAME、READ_FLAG、LINK 等 |
| ACCESS_GRANT / ACCESS_REQUEST / ACCESS_APPROVER | 申请审批 | MENU_KEY / USERNAME / STATUS / APPROVER |
| USER_TOKEN_VERSION | 强制下线 | USERNAME → VERSION |
| REVOKED_TOKEN | refresh 吊销 | JTI、EXPIRES_AT |
| DEMO_USER_MENU | 演示（C2 遗留） | — |

### 4.2 业务面表（每台 LPAR 库一份：`iopsdeskdb` / `iopsdesk_us400cna` / `_hk` / `_hkd`）

来自 `B1__business.sql` 与 `db/ibmi/02_business.sql`：`ORDERS`、`INVENTORY`、`STOCK_LOCATION`、`MONITOR_JOB`、`MONITOR_PERF`、`MONITOR_MSG`、`MONITOR_SYS`（业务表带 `VERSION` 乐观锁列）。

> Python 版沿用同一套建表脚本即可；迁移方案只换「执行器」，不改 DDL。

---

## 5. 环境检查现状

### 5.1 本机开发环境（已实测）

| 检查项 | 结果 | 结论 |
|---|---|---|
| Python 解释器 | **未安装**（`python`/`py` 均为 Windows Store 占位，`pip`/`uv`/`poetry` 亦缺失） | **需安装** → 建议 Python 3.11+（3.12 亦可，但优先 3.11 以兼容 IBM i PASE 上可用的 3.11 wheel） |
| 包管理器 uv | 未安装 | 建议 `winget install astral-sh.uv`，项目锁依赖用 uv |
| Node | v24.14.1 ✅ | 满足前端 engines >=22 |
| MySQL | 8.0 ✅（`C:\Program Files\MySQL\MySQL Server 8.0`） | fake-mode 可直接连用；确认 root 口令或配置覆盖 |
| Git | `.git` 存在于 iOpsDesk（Python 目录尚未建仓） | 建议新目录独立建仓 |
| 目标目录 | `D:\vueprojects\iOpsDeskPython` 已存在（含空的 `docs/`） | 作为新工程根目录，首次需 `git init` 并新建 `backend/` 结构 |

**本机待办**（日期 2026-12-01）：
- [ ] 安装 Python 3.11.x 并勾选 Add to PATH
- [ ] 安装 uv（`winget install astral-sh.uv` 或 pipx）
- [ ] 验证 `python --version`、`uv --version`、`uv venv`，确认 MySQL 可连

### 5.2 检查清单（每个新贡献者执行）

```powershell
python --version          # ≥ 3.11
uv --version              # 存在即可
node --version            # ≥ 22
mysql --version
mysql -uroot -proot -h127.0.0.1 -e "select version();"
```

---

## 6. 部署目标环境核查（IBM i / AS400）

**这是选型最重要的外部约束**，本地开发可先用 MySQL 模拟，但框架与关键依赖必须能在目标 IBM i 上运行，因此先做目标侧核查（需在目标机执行，属环境检查前置任务）：

### 6.1 已知事实（IBM i 上的 Python 现状）

1. **Python 运行时**：IBM i 通过 5733-OPS（Open Source Runtime）/ RPM 仓库（`public.dhe.ibm.com/software/ibmi/products/pase/rpms`）提供 `python39` / `python311` 等包，安装进 PASE 环境（`/QOpenSys/pkgs`）。当前受支持的主流为 **3.9 / 3.11**。
2. **DB2 for i 访问**：Python 侧主用 **ODBC**（`pyodbc` + 系统 ODBC Driver，IBM i 自带 i Access ODBC driver 配置）；备选 `ibm_db`（需 DB2 CLI 驱动，安装较重）。两者**都必须先在目标机实测**。
3. **AS400 凭证校验**：Java 版用 JTOpen `AS400.validateSignon`。Python **没有官方等价库**，候选方案见 §8-风险 R2（需决策）。
4. **ASGI 运行**：`uvicorn` 在 PASE 上可通过 wheel / 源码安装运行；需实测（依赖 `uvloop` 可选、`httptools` 可替换为纯 Python）。
5. **部署形态建议保持**：IHS（或 nginx）反向代理 `/api` → 本机 Python 端口（仍建议 8880，前端契约/部署脚本变化最小）；由 Service Commander 或 SBMJOB 托管进程。

### 6.2 目标机核查清单（需在 IBM i 上执行）

```sh
# Python for PASE
/QOpenSys/pkgs/bin/python3 --version       # 或 python311
/QOpenSys/pkgs/bin/python3 -c "import pyodbc; print(pyodbc.version)"   # ODBC 可用性
# ODBC 驱动注册
ls /QOpenSys/QIBM/ProdData/OPS/ODBC/      # i Access ODBC 驱动路径
# 测试 DB2 连接（python 下）
#   pyodbc.connect('DSN=*LOCAL;UID=xxx;PWD=xxx')  - DSN/Q 体制需现场确认
# IHS 反代是否可指向新端口；/QOpenSys/etc/... 环境变量可用性
# 磁盘/内存预算：Python 进程比 JVM 轻，搁置即可
```

若目标机 Python ≥ 3.11 且 ODBC 通过 → 按 §7 选型执行；若仅 3.9 → 语法层面规避 3.10+ 独有特性。

---

## 7. 技术选型

### 7.1 总览（推荐方案）

| 领域 | 选型 | 理由 / 对应 Java |
|---|---|---|
| 语言 | **Python 3.11+** | IBM i PASE 有 3.11 包；本地与目标一致 |
| Web 框架 | **FastAPI** | 类型校验（对齐 DTO）、OpenAPI、异步（SSE/并发）、生态成熟；uvicorn 运行 |
| ASGI 服务器 | **uvicorn**（单进程 `--workers N` 按需） | 纯净 Python 备选（无 uvloop/httptools 也可跑） |
| 请求模型 | **Pydantic v2**（strict 关） | 对齐 `@Valid` DTO + 统一错误转信封 |
| 数据访问 | **SQLAlchemy 2.x Core**（不用 ORM 类） | MyBatis-Plus 是 SQL 中心；Core + 手写 SQL 最接近且显式可控 |
| 分页/方言 | 自研 `Dialect` 工具（配置开关） | 复刻 `SqlDialect`（MySQL LIMIT ↔ DB2 FETCH FIRST） |
| MySQL 驱动（模拟） | **PyMySQL**（或 asyncmy 备选） | 纯 Python、零编译，IBM i 上易装 |
| DB2 驱动（真实） | **pyodbc + i Access ODBC**（备选 ibm_db） | 目标机实测后二选一，以「可跑」为准 |
| 连接池 | SQLAlchemy pool（QueuePool） | 4 台 LPAR 各一 pool（对应 Hikari） |
| 认证 | **PyJWT** + 自研 Cookie 工具 | 支持 HS256、kid 头、自定义 claims，完全对齐 jjwt 行为 |
| 密码/Signon | 模拟：查 FAKE_USER 表；真实：待定（§8-R2） | 对齐 Java 双模式 |
| 缓存 | **cachetools.TTLCache** + 主动失效端点 | 菜单/错误码缓存，对应 Caffeine |
| 限流 | 自研（内存滑动窗口）或 slowapi | 对齐 LoginRateLimiter 双口径；注意多 worker 时内存不共享（默认单进程规避） |
| 任务调度 | **APScheduler** | SSE 心跳 25s、错误码周期刷新 → 替代 `@Scheduled` |
| 审计 | Starlette Middleware + 装饰器 | `@audit` → AUDIT_LOG 写库 |
| 导入导出 | **openpyxl**（Excel）+ **reportlab**（PDF，中文字体重注册）+ csv 备选 | 对齐 FastExcel/PDFBox 行为（导入 5000 行上限、错误行返回） |
| 参数校验 | Pydantic 字段约束 + Field 别名 | 对齐 Bean Validation |
| 开发体验 | FastAPI `/docs` + uvicorn `--reload` | 本地开发体验 |
| 配置 | **pydantic-settings**（.env + 环境变量） | 对齐 application.yml；生产用环境变量注入 JWT_KEYS 等 |
| 日志 | logging + JSON Formatter（可选）+ Trace ID filter | 对齐 logback + X-Trace-Id |
| 测试 | pytest + httpx + factory 造数 | 对应 spring-boot-starter-test；契约回归 golden files |
| 依赖管理 | **uv + pyproject.toml** | 锁定、快；IBM i 安装按 target 平台下载 wheel |
| 迁移执行 | 沿用现有 SQL 脚本 + 轻量 runner（或 Alembic 仅 core 模式） | 复刻 DatabaseMigrationRunner（SCHEMA_VERSION 表） |
| 生产门禁 | 启动自检模块 | 对齐 ProductionConfigGuard |
| 静态/反代 | 部署由 IHS/nginx 承载静态资源 + SPA 回退（不变） | 前端不动 |

### 7.2 框架候选对比

| 维度 | FastAPI（推荐） | Flask | Django |
|---|---|---|---|
| 类型校验/契约 | Pydantic v2 + OpenAPI | 无原生，需手动 | DRF（重） |
| SSE/异步 | 原生 StreamingResponse | 同步为主，SSE 别扭 | 需通道层 |
| 与 MyBatis-Plus 风格匹配 | 高（Core 手动 SQL） | 中 | 低（ORM 强绑定，违背「无 JPA」原则） |
| IBM i 上运行复杂度 | 中（ASGI） | 低 | 中（同步） |
| 学习/演进 | 高 | 低 | 中 |
| 结论 | **选它** | 备选（若 ASGI 在目标机受阻且要求同步） | 不选 |

> 备选触发器：若 §8 风险 R1 实测发现 uvicorn 在目标 IBM i 无法运行，则回退 Flask + gunicorn（同步）；此时 SSE 用手写 generator + 长连接即可，框架层仍是本文件的契约。
### 7.3 依赖清单（草案 pyproject.toml 核心）

```toml
[project]
requires-python = ">=3.11"
dependencies = [
  "fastapi>=0.115",
  "uvicorn[standard]>=0.30",     # 目标机无编译环境时改用 uvicorn(纯 py)
  "pydantic>=2.7",
  "pydantic-settings>=2.2",
  "SQLAlchemy>=2.0",
  "PyMySQL>=1.1",
  "pyodbc>=5.1",                  # 真实 DB2 驱动（目标机验证）
  "PyJWT>=2.8",
  "cachetools>=5.3",
  "APScheduler>=3.10",
  "openpyxl>=3.1",
  "reportlab>=4.0",
  "python-multipart",             # multipart 导入
  "bleach>=6.0",                  # HTML 白名单 sanitize（替代 jsoup）
  "httpx>=0.27",                  # 测试客户端
]
```

---

## 8. 关键技术风险与验证任务

> 以下四项 **必须在骨架开发前以 POC 收口**，否则选型可能回退。

| ID | 风险 | 候选方案 | 验证任务（POC） | 影响/兜底 |
|---|---|---|---|---|
| R1 | **uvicorn / FastAPI 在 IBM i PASE 运行** | 纯可用的 Python wheel；避免 uvloop/httptools 依赖 | 在目标机装 3.11 + fastapi/uvicorn，起最小 hello 服务 + IHS 反代打通 | 失败 → 回退 Flask + gunicorn（§7.2 备选） |
| R2 | **登录凭证校验无 JTOpen 等价** | ① pyodbc 登录性连接（用目标用户连本库，成功即密码正确）② itoolkit 调 CL（RTVUSRPRF 只能查状态）③ IBM i HTTP signon 服务 | 目标机实测各方案的成功/失败语义、副作用、时延；确认是否能区分「密码错」与「用户禁用」 | 决定真实模式 `validate_signon()` 实现；模拟模式不受影响 |
| R3 | **DB2 for i 驱动选型**（pyodbc vs ibm_db） | pyodbc + i Access ODBC（首推） | 目标机建连接 → 执行 `FETCH FIRST` 分页 + 中文字段往返；测并发池 | 若 pyodbc 受阻 → ibm_db；仍受阻 → 通过 REST/STRSQL 网关（大方案，需评审） |
| R4 | **方言切换完整性** | 统一 `Dialect.limit()` + SQL 注册表 | grep 全部手写 SQL 无遗漏；每方言跑同一条用例 | 上线切换 control/业务库才显现；用测试矩阵兜底 |
| R5 | **前端契约逐字对齐** | golden files 契约回归测试 | 对 Java 版真实响应快照 + pytest 逐端点比对 JSON 结构与键名 | 防止「能跑但坏在隐式字段」 |

---

## 9. 新工程目录结构与模块映射

```
D:\vueprojects\iOpsDeskPython\
├── docs\                       # 本目录：设计/迁移文档（已建）
├── backend\                    # Python 后端（本工程主体）
│   ├── pyproject.toml          # uv 管理
│   ├── .env.example            # JWT_KEYS / MYSQL_* / AS400_* 等（密钥不入库）
│   ├── app\
│   │   ├── main.py             # FastAPI 入口（端口 8880，挂 /api/v1）
│   │   ├── core\               # 配置、安全、信封、异常映射、TraceId、方言
│   │   │   ├── config.py       #   对应 application.yml（pydantic-settings）
│   │   │   ├── response.py     #   ApiResponse{code,message,data}
│   │   │   ├── errors.py       #   ErrorCodeRegistry + 热加载
│   │   │   ├── exceptions.py   #   业务异常 → 信封/状态码映射
│   │   │   ├── security.py     #   JWT 签发/解析、Cookie 工具、登录限流
│   │   │   └── trace.py        #   X-Trace-Id 中间件
│   │   ├── db\                 # 数据源路由 + 方言 + 迁移执行
│   │   │   ├── dialect.py      #   SqlDialect 复刻
│   │   │   ├── routing.py      #   ServerContextHolder + 4×LPAR 池
│   │   │   ├── schema.py       #   SQL 脚本执行器（SCHEMA_VERSION）
│   │   │   └── mappers\        #   复杂 SQL（XML → Python 字符串/字典）
│   │   ├── modules\            # 按 Java 模块 1:1 映射
│   │   │   ├── auth\           # login/refresh/logout/sessions/login-attempts
│   │   │   ├── system\         # servers/switch + 路由上下文
│   │   │   ├── menu\           # menus + 组权限判定
│   │   │   ├── order\          # CRUD + stats + 导入/导出
│   │   │   ├── inventory\
│   │   │   ├── monitor\
│   │   │   ├── notification\  # CRUD + SSE stream
│   │   │   ├── access\        # 申请审批 + admin 管理
│   │   │   ├── audit\         # 审计查询 + 切面
│   │   │   └── admin\         # 权限/错误码重载、菜单维护、路由同步
│   │   └── utils\             # sanitize（bleach 白名单）、normalizer、Excel/PDF 渲染
│   ├── tests\                  # pytest：单元 + 契约回归（golden files）+ 集成
│   ├── scripts\                # 启动/自检/部署辅助（对应 api/deploy/*.sh 迁移）
│   └── resources\              # 中文字体（复用 iOpsDesk/api/src/main/resources/fonts）、SQL 脚本
└── README.md                   # 本地启动指引（同 iOpsDesk/README 风格）
```

模块映射对照（Java → Python）：

| Java（iOpsDesk/api/src/main/java/com/iopsdesk） | Python（backend/app） |
|---|---|
| module.auth | modules.auth（controller/service/jwt/security → routers/service/jwt/security） |
| module.system（servers/switch/routingFilter） | modules.system |
| module.menu | modules.menu |
| module.order / inventory / monitor | modules.order / inventory / monitor |
| module.notification（含 SSE） | modules.notification（StreamingResponse 实现 SSE） |
| module.access | modules.access |
| module.audit | modules.audit |
| module.admin | modules.admin |
| common / config / util | core / db / utils |

---

## 10. 分阶段迁移路线图

### 阶段 0 — 前置收口（前置工作，本文档即产出物之一）
- [x] 现状盘点（本文档 §2–§4）
- [x] 前端硬契约清单（本文档 §3）
- [x] 本机环境检查（§5，**安装 Python/uv 待办**）
- [ ] **R1/R2/R3 POC**（§8，需目标机配合）
- [ ] 评审定稿选型（§7），必要时回退备选
- [ ] `git init` + 目录骨架 + pyproject/uv 初始化

### 阶段 1 — 骨架与横切能力
- 配置加载、统一信封、异常映射、TraceId 中间件、健康端点 `/actuator/health`（与 Spring 语义一致）
- SQLAlchemy Core 初始化 + MySQL（fake-mode）连接 + 双路由骨架（4 池占位）
- 迁移执行器（SCHEMA_VERSION）+ 建表跑通现有 C1/B1 脚本
- pytest 基线 + golden-file 目录设施

### 阶段 2 — 认证与安全
- JWT 签发/解析（kid 轮换、claims 对齐）、Cookie 工具、refresh 轮换 + REVOKED_TOKEN、强制下线 USER_TOKEN_VERSION
- 登录限流（双口径 + 失败计数/锁定）、登录接口（模拟模式 FAKE_USER；真实模式待 R2 结论）
- 审计切面 + AUDIT_LOG
- 冒烟：登录→刷新→登出，前端 dev-proxy 直连可走通

### 阶段 3 — 只读业务（对拍 Java 响应）
- menus（匿名三级树）、servers/options/switch、monitor 四端点、notifications（读/未读数/标记读/SSE stream 事件对齐）
- 每端点 golden 对拍（§R5）

### 阶段 4 — 读写业务与导入导出
- orders 全套（含 stats、Excel 导入逐行错误、Excel/PDF 导出 blob）、inventory + locations、access 申请审批 + admin 管理、admin 热加载/菜单维护/路由同步
- 前端 E2E 全量页面回归（`iOpsDesk/web` 直接指向 Python 后端）

### 阶段 5 — 硬化与部署
- 生产自检门禁、CORS/Secure Cookie、日志 JSON、错误码热加载收尾
- real DB2 模式（控制库/业务库切 DB2）联调，IHS/SBMJOB 部署脚本迁移
- 回切矩阵：fake/mysql ↔ real/db2 双态验证

---

## 11. 待决策事项清单

| # | 事项 | 建议 |
|---|---|---|
| D1 | Python 版本定级（3.11 vs 3.12） | 3.11（目标机可装） |
| D2 | 依赖管理（uv/poetry） | uv |
| D3 | 登录真实模式凭证校验实现（R2） | POC 后定 |
| D4 | DB2 驱动（pyodbc/ibm_db）（R3） | 先 pyodbc |
| D5 | 端口沿用 8880 与 `/actuator/health` 保留 | 沿用（部署脚本最小改动） |
| D6 | 前端目录归属：保持 `iOpsDesk/web`（不复制） | 保持原位，dev-proxy/部署指向新后端 |
| D7 | 通知 SSE 多实例策略 | 单进程阶段可沿用进程内；如需横向再评估 |
| D8 | 审计/限流/会话落地库与 Java 完全同表 | 是（golden 对齐） |
| D9 | 真机 POC 时间窗（R1–R3） | 进入骨架前必须完成 |

---

## 附：迁移中禁止触碰的前端行为（速查）

- 改动 `iOpsDesk/web` 下任何文件。
- 改变 `/api/v1` 前缀、信封 `code/message/data` 键名。
- 改变 Cookie 名/SameSite/HttpOnly；登录响应体回传 token。
- 改变 SSE 事件名（connected/unread）与心跳注释格式。
- 移除 `X-Trace-Id` 响应头或改变 401/429/409 的状态码语义。
- 改变分页入参/出参字段名与 `size` 上限。

---

*本文件为前置工作产出一：环境检查、现状盘点、契约锁定与选型。后续各阶段设计与实现细化文档按 §10 里程碑在本目录 `docs/` 下继续沉淀。*
