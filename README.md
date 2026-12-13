# iOpsDesk Python

面向 IBM i（AS/400）的多 LPAR 运维管理平台：FastAPI 后端 + Vue 3 前端。
数据全部存放在 IBM i 的 Db2 for i 中，通过 IBM i Access ODBC（pyodbc）访问。

## 能力概览

- 一个会话绑定一台 LPAR：登录时选 LPAR，用 IBM i 简名 + 口令校验，切换 LPAR 必须重新登录。
- 控制表集中放在默认 LPAR，业务表按 LPAR 路由到各自本机库。
- 菜单/权限/审批、订单、库存与库位、作业/性能/消息队列/系统监控、站内通知（SSE）、审计日志。
- JWT 双令牌 + HttpOnly Cookie，多密钥轮换，强制下线，登录限流与失败锁定。
- 单进程单 worker：权限缓存、告警线程和 SSE 总线都在进程内。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | Python 3.11+、FastAPI、Uvicorn（纯 Python） |
| 数据访问 | pyodbc + IBM i Access ODBC Driver（无 ORM） |
| 数据库 | Db2 for i |
| 前端 | Vue 3、Vite、Pinia、vue-router、Element Plus、ECharts |
| 测试 | pytest（后端）、Vitest（前端） |

## 目录结构

```text
iOpsDeskPython/
├── backend/
│   ├── app/                 # FastAPI 应用：api / db / repo / services / security / middleware
│   ├── tests/               # pytest
│   ├── docs/sql 的建表脚本见仓库 docs/sql/
│   ├── .env.example         # 环境变量模板
│   └── pyproject.toml       # uv 依赖与项目配置
├── web/
│   ├── src/                 # Vue 3 源码
│   └── package.json
└── docs/                    # 部署、架构、测试、开发环境等文档
```

## 快速启动

### 后端

```powershell
cd backend
uv sync
Copy-Item .env.example .env    # 然后填写 IBM i 主机、库名、账号口令与 JWT 密钥
uv run uvicorn app.main:app --host 0.0.0.0 --port 8880
```

健康检查：

- `GET http://127.0.0.1:8880/actuator/health`：存活探针，不查库。
- `GET http://127.0.0.1:8880/actuator/health/readiness`：就绪探针，实际连接控制库与默认业务库。

### 前端

```powershell
cd web
npm install
npm run dev        # http://localhost:5173，代理到 8880
```

## 配置

所有配置通过 `backend/.env` 提供，完整键名与默认值见 `backend/.env.example`。
生产部署必须修改：`IBMI_DB_USER`、`IBMI_DB_PASSWORD`、`IBMI_LIBRARY`、`AS400_SERVER_HOSTS`、
`AS400_SERVER_RDB`、`JWT_KEYS`、`JWT_ACTIVE_KID`、`COOKIE_SECURE`、`CORS_ALLOWED_ORIGINS`。

## 验证

```powershell
# 后端
cd backend
uv run pytest -q

# 前端
cd web
npm run check      # i18n 与路由契约
npm test           # Vitest
npm run build      # 生产构建
```

## 部署

目标平台：IBM i V7R3+（PASE），Python 3.11，Db2 for i，IBM i Access ODBC。
完整步骤见 [IBM-i部署运维手册](docs/IBM-i部署运维手册.md)，上线前按
[IBM-i冒烟测试清单](docs/IBM-i冒烟测试清单.md) 验证。

## 文档

文档索引见 [docs/README.md](docs/README.md)。
