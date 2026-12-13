# iOpsDesk Python Backend

AS400 运维平台的后端服务（FastAPI + Db2 for i）。

- 控制表：固定放在默认 LPAR 的库里（登录限流、令牌版本、错误码、审计）
- 业务表：4 台 LPAR 按 `server` 上下文路由到各自本机 Db2 库（菜单、组、权限、订单等）
- 登录：用户输入 IBM i 简名 + 口令，由目标 LPAR 校验，没有表校验分支

## 环境要求

- Python >= 3.11
- [uv](https://github.com/astral-sh/uv)（依赖管理）
- IBM i 的 Db2 for i + IBM i Access ODBC 驱动（`yum install ibm-iaccess python3-pyodbc`）

## 快速启动

```bash
# 1. 安装依赖（含 dev 组）
uv sync

# 2. 准备环境配置
cp .env.example .env
#    编辑 .env：填入 IBMI_DB_USER / IBMI_DB_PASSWORD / AS400_SERVER_HOSTS 与 JWT_KEYS

# 3. 初始化数据库：每台 LPAR 建库并执行 docs/sql/ibmi-iopsdesk-ddl.sql

# 4. 启动服务
uv run backend
# 或：uv run uvicorn app.main:app --host 0.0.0.0 --port 8880
```

健康检查：`GET http://127.0.0.1:8880/actuator/health`（存活探针，不查库）；
就绪探针：`GET http://127.0.0.1:8880/actuator/health/readiness`（探测控制库与默认业务库，失败返回 503）

## 环境变量说明

核心配置见 [.env.example](./.env.example)，请勿把真实 `.env` 提交到仓库。关键项：

| 变量 | 含义 |
| --- | --- |
| `IBMI_DB_USER` / `IBMI_DB_PASSWORD` | 连库用的 IBM i 简名与口令 |
| `IBMI_LIBRARY` / `CONTROL_LIBRARY` | 业务表 / 控制表所在的库（默认 `IOPSDESK`） |
| `AS400_SERVER_HOSTS` | 每台 LPAR 的主机名或 IP |
| `AS400_SERVER_RDB` | 每台 LPAR 的关系数据库名（`WRKRDBDIRE` 查） |
| `JWT_KEYS` / `JWT_ACTIVE_KID` | 多密钥轮换池；活动 kid 启动时校验 |
| `COOKIE_SECURE` | 本地 HTTP 调试必须 `false`，生产 HTTPS 必须 `true` |
| `CORS_ALLOWED_ORIGINS` | 生产必须显式列出精确 Origin；本地调试可用 `:[*]` 通配端口 |
| `CORS_ALLOWED_METHODS` / `CORS_ALLOWED_HEADERS` | CORS 允许的请求方法与头；默认 `*`，生产可显式收紧 |
| `ACCESS_DECISION_COOLDOWN_DAYS` | 权限申请被决断后的冷却天数（0 关闭，默认 7） |
| `GRANT_EXPIRE_CLEANUP_SECONDS` | 权限过期后台清理周期（秒，0 关闭，默认 3600） |
| `MONITOR_ALERT_*` | 监控超阈值告警：评估周期 / 接收人 / 冷却时长 / 四类阈值；告警只写进触发它的 LPAR，接收人须在该 LPAR 存在，留空则兜底投给该 LPAR 管理员 |
| `DISPLAY_TIMEZONE` | 展示时区（默认 `Asia/Shanghai`）：库内统一存 UTC，API 输出与审计/授权时间入参按此转换；置 `UTC` 可关闭 |
| `REVOKED_TOKEN_CLEANUP_SECONDS` | 过期 refreshToken 吊销记录清理周期（秒，0 关闭，默认 86400） |
| `ORDER_IMPORT_MAX_*` / `ORDER_EXPORT_MAX_ROWS` | 订单导入文件大小、导入行数、导出行数上限 |

## 测试

```bash
uv run pytest
```

覆盖：缓存滑动窗口语义、HTML 白名单清洗、配置契约（JWT 校验 / CORS 通配展开）、授权参数归一化、审计导出 Excel 序列化。

## 主要模块

| 模块 | 职责 |
| --- | --- |
| `app/api/v1` | REST 路由：auth / menus / access / admin / orders / inventory / monitor / notifications |
| `app/middleware` | 认证中间件与 TraceId 追踪 |
| `app/repo` | 数据访问层（业务库按 server 路由） |
| `app/db/db2.py` | pyodbc 连接池、`?` 参数编译、分页内联、自增 ID 取回 |
| `app/db/engines.py` | 1 控制库 + N 业务库引擎工厂 |
| `services/access_evaluator.py` | 权限求值内核：EVERYONE/GROUP 叠加、个人精确行、PUBLIC 区、祖先传导 |
| `services/monitor_alerts.py` | 各 LPAR 监控采样评估与超阈值告警（写本 LPAR 通知，SSE 即时推送） |
| `core/notify_bus.py` | 通知事件总线：SSE 连接与通知写入点之间的进程内 pub/sub |
| `core/cache.py` | TTL 缓存与近似滑动窗口计数（登录限流） |

使用提示：`/api/v1/admin/audit-logs/export/excel` 复用列表同款过滤条件导出一万行内审计记录（需 `SYSTEM` 权限）；本次导出动作本身会记 `EXPORT_AUDIT` 审计。

功能与架构总览：`docs/项目功能与架构.md`；部署见 `docs/IBM-i部署运维手册.md`；上线验证见 `docs/IBM-i冒烟测试清单.md`。