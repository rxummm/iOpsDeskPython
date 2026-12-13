# iOpsDesk Python — IBM i 部署与运维手册

> 适用代码版本：`backend/` + `web/`（FastAPI + Vue 3）
> 目标平台：IBM i（AS/400），V7R3 及以上，启用 PASE
> 本文覆盖：环境检查 → **必须修改的配置清单（§1.4）** → 数据库 → 后端 → 前端 → 反向代理 → 启动 → 验证 → 日常运维 → 升级回滚 → 功能与结构附录
> 照着本文从头做到 §6 检查清单全部通过，即可完成一次完整部署。

---

## 0. 先读这一节：当前版本的能力边界

数据全部存放在 IBM i 的 Db2 库里，经 IBM i Access ODBC 驱动访问。
数据源只有 Db2 for i，没有“模拟数据”开关。

| 项目 | 当前状态 | 部署影响 |
| --- | --- | --- |
| 数据源 | **只支持 Db2 for i**（ODBC）。控制表与业务表都在 IBM i 的库里 | 每台 LPAR 各一个库（默认 `IOPSDESK`），见 §1.3、§3 |
| 登录 | 用户输入 IBM i 简名 + 口令，由目标 LPAR 校验（等价 `QSYGETPH` / `validateSignon`） | 账号就是 IBM i 简名；输错计数受系统值 `QMAXSIGN` 约束 |
| 用户组与账号状态 | 读目标 LPAR 的 `QSYS2.GROUP_PROFILE_ENTRIES` / `QSYS2.USER_INFO` | 连库简名需要 `QSYS2` 的查询权限 |
| 进程内缓存与通知总线 | 缓存在进程内，SSE 通知走进程内 pub/sub | **后端只能开 1 个 worker**；多 worker 会导致权限缓存不一致、告警重复、SSE 收不到 |
| 建表脚本 | 仓库提供 `docs/sql/ibmi-iopsdesk-ddl.sql`（17 张表） | 每台 LPAR 各执行一次；老数据由 DBA 迁移，见 §3.5 |

部署时还必须修改一批配置（主机、库名、口令、域名、路径等）。完整清单见 §1.4。
权限仍来自项目库的 `ACCESS_GRANT` / `MENU_PERMISSION`：能登录不等于能看菜单。

---

## 1. 部署总览

### 1.1 组件

| 组件 | 技术 | 部署位置 | 端口 |
| --- | --- | --- | --- |
| 前端 | Vue 3 + Vite 构建的静态文件 | IBM i `/home/iopsdesk/web/dist` | 80 / 443（由 Web 服务器提供） |
| 后端 | Python 3.11 + FastAPI + Uvicorn | IBM i PASE `/home/iopsdesk/backend` | 8880（只监听 127.0.0.1） |
| 数据库 | Db2 for i（本机） | 每台 LPAR 的 `IOPSDESK` 库 | ODBC（IBM i Access） |
| Web 服务器 | nginx（推荐）或 IBM i Apache | IBM i | 80 / 443 |

请求链路：

```
浏览器 → nginx :443
           ├── /            → /home/iopsdesk/web/dist（静态文件 + SPA 回退）
           ├── /api/        → 127.0.0.1:8880（FastAPI）
           └── /actuator/   → 127.0.0.1:8880（健康检查）
                                   ↓
                    Db2 for i：1 个库（控制 + 业务），每台 LPAR 一套
```

### 1.2 目录规划

```
/home/iopsdesk/
├── backend/
│   ├── .venv/                  # Python 虚拟环境
│   ├── app/                    # 后端代码
│   ├── .env                    # 生产配置（权限 600）
│   ├── requirements.txt
│   └── pyproject.toml
├── web/
│   └── dist/                   # 前端构建产物
├── logs/
│   ├── app.log                 # 后端 JSON 日志（可轮转）
│   └── uvicorn.out             # 控制台输出
├── run/
│   └── backend.pid
└── scripts/
    ├── start.sh
    ├── stop.sh
    └── status.sh
```

### 1.3 LPAR 与库

每台 LPAR 是一台独立的 IBM i，用它本机的 Db2 库。

| 逻辑名 | 主机 | 关系数据库名（RDB） | 库（schema） |
| --- | --- | --- | --- |
| 控制表 + 默认业务表 | 默认 LPAR（`US400CND`） | 该机 RDB，或 `*LOCAL` | `IOPSDESK` |
| US400CND | 10.0.0.11 | `RDBUS400CND` | `IOPSDESK` |
| US400CNA | 10.0.0.12 | `RDBUS400CNA` | `IOPSDESK` |
| US400HK | 10.0.0.13 | `RDBUS400HK` | `IOPSDESK` |
| US400HKD | 10.0.0.14 | `RDBUS400HKD` | `IOPSDESK` |

> 控制表和业务表默认在同一个库；要分开就设 `CONTROL_LIBRARY`，并在那个库也执行 §3.4 的 5 张控制表。
> 每台 LPAR 的往返地址用 `AS400_SERVER_HOSTS`，RDB 名用 `AS400_SERVER_RDB`，库名用 `IBMI_LIBRARY`。

### 1.4 IBM i 上必须修改的配置清单（速查）

本节是全部需要改动的汇总。每项后面标注了详细位置。部署时按顺序改完，再进入 §4.6 启动。

**A. 后端 `.env`（`/home/iopsdesk/backend/.env`，权限 600）**

| # | 参数 | 开发机默认值 | IBM i 上改成 | 不改的后果 | 详见 |
| --- | --- | --- | --- | --- | --- |
| 1 | `IBMI_DB_USER` | 空 | 连库专用简名，如 `IOPSDESK` | 空值时所有数据访问失败 | §3.3、§4.4 |
| 2 | `IBMI_DB_PASSWORD` | 空 | 该简名的口令 | 连不上库 | §3.3、§4.4 |
| 3 | `IBMI_LIBRARY` | `IOPSDESK` | 现场实际的库名 | 找不到表 | §1.3、§3.2 |
| 4 | `AS400_SERVER_HOSTS` | 空 | 每台 LPAR 的主机名或 IP | 连不上对应 LPAR | §1.3、§4.4 |
| 5 | `AS400_SERVER_RDB` | 空 | 每台 LPAR 的 RDB 名（`WRKRDBDIRE` 查） | 连不上库 | §1.3、§4.4 |
| 6 | `AS400_DEFAULT_SERVER` | `US400CND` | 控制表所在 LPAR | 控制表读不到 | §1.3、§4.4 |
| 7 | `AS400_SERVERS` | 4 个 LPAR | 按现场实际的 LPAR 列表增删 | 菜单与切换器出现不存在的 LPAR | §4.4 |
| 8 | `IBMI_ODBC_DRIVER` | IBM i Access ODBC Driver | 驱动名不同才改 | 找不到驱动 | §2.4、§4.4 |
| 9 | `CONTROL_LIBRARY` | 空 | 控制表另放别的库时填写 | 控制表放在业务库里 | §1.3、§4.4 |
| 10 | `JWT_KEYS` | 空 / 占位文字 | 现场生成 2 把 32 字节密钥 | 为空时启动直接报错退出 | §4.4 |
| 11 | `JWT_ACTIVE_KID` | `k1` | 必须是 `JWT_KEYS` 里存在的 kid | 密钥池校验失败，启动报错 | §4.4 |
| 12 | `COOKIE_SECURE` | `false` | 上 HTTPS 后改 `true` | 配错会“登录成功但立刻掉线” | §4.4、§5.5 |
| 13 | `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | 实际访问地址，如 `https://iopsdesk.公司域名` | 浏览器跨域拦截；写 `*` 会被拒 | §4.4 |
| 14 | `LOGIN_RATE_LIMIT_CLIENT_IP_SOURCE` | `remote-addr` | 走 nginx 时改 `forwarded-header` | 所有用户共用 nginx 一个 IP 额度 | §4.4 |
| 15 | `LOGIN_RATE_LIMIT_TRUSTED_PROXIES` | 空 | `127.0.0.1`（nginx 与后端同机）或 nginx 的 IP/CIDR | 同上，10 次失败后整站登录被限流 | §4.4 |
| 16 | `LOG_FILE` | 空 | `/home/iopsdesk/logs/app.log` | 日志只进控制台，排查困难 | §4.4、§7.2 |
| 17 | `LOG_LEVEL` | `info` | `info`；排查时可临时 `debug` | — | §4.4 |
| 18 | `DEBUG` | `false` | **保持 `false`** | 暴露调试信息 | §4.4 |
| 19 | `DISPLAY_TIMEZONE` | `Asia/Shanghai` | 现场时区（数据库仍存 UTC） | 页面时间显示偏差 | §4.4 |
| 20 | `MONITOR_ALERT_RECEIVERS` | 空 | 1～2 个实际运维账号，逗号分隔 | 告警只发给各 LPAR 管理员兜底账号 | §4.4、§7.5 |
| 21 | `MONITOR_CPU_THRESHOLD` 等 5 个阈值 | 90 / 90 / 90 / 5000 / 120 | 按现场基线调整 | 告警过多或过少 | §4.4、§7.5 |
| 22 | `APP_PORT` | `8880` | 仅当 8880 被占用时改，**必须同步**改 `start.sh`、`status.sh`、nginx `proxy_pass` | 前后端端口不一致，502 | §4.4、§4.5、§5.3 |

**B. 后端以外的配置**

| # | 位置 | 项目 | 默认值 | IBM i 上改成 | 详见 |
| --- | --- | --- | --- | --- | --- |
| 23 | `scripts/start.sh`、`stop.sh`、`status.sh` | `APP_HOME`、`PID_FILE`、`LOG_FILE` | `/home/iopsdesk` | 部署目录不同就要改，三个脚本保持一致 | §4.5 |
| 24 | `scripts/start.sh` | `--host` / `--port` / `--workers` | `127.0.0.1` / `8880` / `1` | 只可改 host 与 port；**`--workers` 必须保持 1** | §0、§4.5 |
| 25 | nginx 配置 | `server_name` | `iopsdesk.example.com` | 实际域名或 IP | §5.3 |
| 26 | nginx 配置 | `root` | `/home/iopsdesk/web/dist` | 前端实际目录 | §5.3 |
| 27 | nginx 配置 | `proxy_pass` 端口 | `127.0.0.1:8880` | 与 `.env` 的 `APP_PORT` 一致 | §5.3 |
| 28 | nginx 配置 | `/actuator/` 的 `allow` | `127.0.0.1`、`10.0.0.0/8` | 加现场运维网段，或按需关闭 | §5.3 |
| 29 | nginx 配置 | 前端静态目录属主 | root | 改成 `IOPSDESK`，否则 nginx 读不到文件 | §2.7、§5.3 |
| 30 | HTTPS 段 | `ssl_certificate` / `ssl_certificate_key` | `/home/iopsdesk/certs/...` | 实际证书路径，权限 600 | §5.5 |
| 31 | IBM i 侧 | 运行用户 | 示例 `IOPSDESK` | 现场实际用户；`chown -R` 到该用户 | §2.7 |
| 32 | IBM i 侧 | `ADDJOBSCDE` 作业与启动时间 | `07:00:00` | 按现场维护窗口调整 | §4.7 |
| 33 | 数据库侧 | 建表脚本执行 | 每台 LPAR 执行一次 | 缺表时启动自检报错，页面报错 | §3.4 |

**C. 不需要改的项（不要误改）**

| 位置 | 当前值 | 原因 |
| --- | --- | --- |
| 前端 `web/src/api/request.js` | `baseURL: '/api/v1'` | 相对路径，经 nginx 同域转发，换域名不用重新构建 |
| `web/vite.config.js` 的 `server.proxy` | `http://localhost:8880` | 只在开发机 `npm run dev` 用，构建产物不带此配置 |
| `.env` 的 `IBMI_ODBC_DATABASE` | `*LOCAL` | 本机 LPAR 用 `*LOCAL`；跨 LPAR 靠 `AS400_SERVER_RDB` |
| 启动命令 `--workers` | `1` | 权限缓存、告警线程、SSE 总线都在进程内，多 worker 会出错 |

**D. 改完自检**

```bash
cd /home/iopsdesk/backend

# 1. 不应再有占位文字、localhost、example.com
grep -nE '替换|example\.com|localhost' .env

# 2. 配置能加载，JWT 校验通过
python -c "from app.core.config import get_settings; s=get_settings(); print(s.app_port, s.jwt_active_kid)"

# 3. 权限与属主
ls -l .env            # 应为 -rw------- IOPSDESK

# 4. 启动并验证
/home/iopsdesk/scripts/start.sh && sleep 3 && /home/iopsdesk/scripts/status.sh
```

`grep` 有输出时，逐条确认是否属于有意保留（例如本机数据库就是 `127.0.0.1`）。

---

## 2. 部署前检查

### 2.1 IBM i 版本与许可程序

要求：

- IBM i **V7R3 或更高**（V7R4 / V7R5 更好）。
- 已安装：
  - `5770-SS1 Option 33`：PASE（Portable App Solutions Environment）
  - `5733-OPS`：IBM i Open Source Runtime
  - `5733-SC1`：IBM Portable Utilities（提供 `yum`）

检查命令（5250 命令行）：

```
DSPSFWRSC OUTPUT(*PRINT)
```

或直接看系统版本：

```
DSPSYSVAL SYSVAL(QSYSLVL)
```

PASE 可用性：

```bash
uname -a
```

能输出 AIX/PASE 风格信息，说明 PASE 已启用。

### 2.2 开启 SSH

日常部署建议用 SSH，而不是 5250 逐条敲。

```
STRTCPSVR SERVER(*SSHD)
```

检查 22 端口：

```
NETSTAT *CNN
```

### 2.3 Python 3.11

IBM i 的 OSS 命令通常不在默认 PATH。先查包数据库：

```bash
/QOpenSys/pkgs/bin/yum list installed | grep -i python
```

预期看到 `python311`。再确认版本：

```bash
/QOpenSys/pkgs/bin/python3.11 --version
```

判断：

| 结果 | 处理 |
| --- | --- |
| 已有 3.11.x | 跳过安装 |
| 只有 3.9 / 3.10 | 安装 `python311`，不要覆盖旧版本 |
| 没有 Python | 执行下面的安装 |

安装：

```bash
/QOpenSys/pkgs/bin/yum install python311 python311-pip
/QOpenSys/pkgs/bin/python3.11 --version
```

配置 PATH（写入 `~/.profile`）：

```bash
echo 'export PATH=/QOpenSys/pkgs/bin:$PATH' >> ~/.profile
source ~/.profile
python3.11 --version
```

### 2.4 数据库：Db2 for i

数据就在每台 LPAR 的本机 Db2 里，不需要额外的数据库服务器。

所需软件：

```bash
/QOpenSys/pkgs/bin/yum install ibm-iaccess        # IBM i Access ODBC 驱动 + unixODBC
/QOpenSys/pkgs/bin/yum install python3-pyodbc      # Python 用（不要用 pip 编译）
```

检查：

```bash
odbcinst -j
/QOpenSys/pkgs/bin/python3.11 -c "import pyodbc; print(pyodbc.version, pyodbc.drivers())"
```

输出里应看到 `IBM i Access ODBC Driver`。

现场要确认的点：

| 项目 | 要求 |
| --- | --- |
| 库 | 每台 LPAR 有 `IOPSDESK` 库（或现场约定的库名），见 §3.2 |
| 连库简名 | 对各 LPAR 的库有 `*CHANGE` 权限，并能读 `QSYS2` |
| 登录失败策略 | 系统值 `QMAXSIGN` / `QMAXSGNACN` 与安全规范一致 |
| 主机与 RDB | `WRKRDBDIRE` 查每台 LPAR 的 RDB 名，填进 `AS400_SERVER_RDB` |

### 2.5 Node.js（只在构建机需要）

IBM i 不需要 Node.js。前端在开发机或构建机打包，只上传 `dist`。

构建机要求：

- Node.js **22 或更高**（`web/package.json` 中 `engines.node >= 22`）
- npm 10+

如果必须在 IBM i 上构建：

```bash
/QOpenSys/pkgs/bin/yum install nodejs22 npm
```

### 2.6 Web 服务器

推荐 nginx：

```bash
/QOpenSys/pkgs/bin/yum install nginx
/QOpenSys/pkgs/bin/nginx -v
```

如果现场规范要求使用 IBM i 自带 Apache，可跳过 nginx，见 §5.4。

### 2.7 创建系统用户与目录

建议为应用单独建 IBM i 用户（示例 `IOPSDESK`），不要用 `QSECOFR` 运行 Web 应用。

```bash
# 以具备权限的账号执行
mkdir -p /home/iopsdesk/{backend,web,logs,run,scripts}
chown -R IOPSDESK:IOPSDESK /home/iopsdesk
chmod 750 /home/iopsdesk
```

PASE 中文件名区分大小写。后文统一使用小写路径 `/home/iopsdesk`。

---

## 3. 数据库部署（Db2 for i）

### 3.1 表清单

控制表 5 张，业务表 12 张，共 17 张。建表脚本：`docs/sql/ibmi-iopsdesk-ddl.sql`。

#### 控制表（5 张，默认与业务表同库）

| 表 | 用途 | 关键列 |
| --- | --- | --- |
| `LOGIN_ATTEMPT` | 登录失败计数与锁定（按 LPAR 区分） | `ID, SERVER, USERNAME, FAIL_COUNT, LOCKED_UNTIL, UPDATE_TIME` |
| `USER_TOKEN_VERSION` | 用户令牌版本（强制下线） | `USERNAME, TOKEN_VERSION` |
| `REVOKED_TOKEN` | 已吊销 refreshToken | `JTI, EXPIRES_AT` |
| `ERROR_CODE` | 业务错误码文案（可热加载） | `CODE, MESSAGE, ENABLED` |
| `AUDIT_LOG` | 审计日志 | `ID, TRACE_ID, USERNAME, AUDIT_ACTION, TARGET, SERVER, IP, AUDIT_RESULT, DETAIL, CREATE_TIME` |

#### 业务表（12 张，每台 LPAR 各一套）

| 表 | 用途 | 关键列 |
| --- | --- | --- |
| `MENU_PERMISSION` | 菜单树、区域、归属组 | `MENU_KEY, MENU_NAME, ZONE_CODE, PARENT_KEY, MENU_TYPE, ROUTE_NAME, ROUTE_PATH, COMPONENT, ICON, SORT_ORDER, ENABLED, VISIBLE, OWNER_GROUP` |
| `ACCESS_GRANT` | 授权记录 | `ID, SUBJECT_TYPE, SUBJECT_ID, MENU_KEY, CAP, GRANT_SOURCE, STATUS, REASON, REQUESTED_BY, APPROVED_BY, EFFECTIVE_FROM, EXPIRE_AT, CREATE_TIME, UPDATE_TIME` |
| `ACCESS_REQUEST` | 权限申请单 | `ID, USERNAME, MENU_KEY, REASON, EXPIRE_DAYS, STATUS, APPROVER, APPROVE_NOTE, GRANT_ID, CREATE_TIME, DECIDE_TIME` |
| `ACCESS_APPROVER` | 审批人配置 | `ID, SCOPE_TYPE, SCOPE_ID, USERNAME, ENABLED, REMARK` |
| `ORDERS` | 订单 | `ORDER_ID, CUSTOMER_NAME, AMOUNT, STATUS, REMARK_HTML, ROW_VERSION, CREATE_TIME, UPDATE_TIME` |
| `INVENTORY` | 库存 | `INVENTORY_ID, ITEM_NO, ITEM_NAME, WAREHOUSE, LOCATION_CODE, QTY, UNIT_NAME, SAFETY_QTY, STATUS, ROW_VERSION, CREATE_TIME, UPDATE_TIME` |
| `STOCK_LOCATION` | 库位 | `LOCATION_ID, WAREHOUSE, LOCATION_CODE, LOCATION_NAME, CAPACITY, USED_QTY, STATUS, ROW_VERSION, CREATE_TIME, UPDATE_TIME` |
| `MONITOR_JOB` | 作业监控采样 | `JOB_ID, SERVER_NAME, JOB_NAME, JOB_STATUS, ELAPSED_SECONDS, CPU_PERCENT, CREATE_TIME` |
| `MONITOR_PERF` | 性能监控采样 | `PERF_ID, SERVER_NAME, METRIC_NAME, METRIC_VALUE, METRIC_UNIT, SAMPLE_TIME` |
| `MONITOR_MSG` | 消息队列采样 | `MSG_ID, SERVER_NAME, QUEUE_NAME, MSG_COUNT, OLDEST_MSG_MINUTES, STATUS, CREATE_TIME` |
| `MONITOR_SYS` | 系统状态采样 | `SYS_ID, SERVER_NAME, SYS_STATUS, ACTIVE_JOBS, DISK_USED_PERCENT, MEM_USED_PERCENT, COLLECT_TIME` |
| `NOTIFICATION` | 通知中心 | `ID, USERNAME, TITLE, CONTENT, NOTIFY_TYPE, READ_FLAG, CREATE_TIME, LINK` |

> 后端启动时自检这些表。缺表不会阻止启动，但会把错误写进日志，相关页面随之报错。
> 自检清单见 `backend/app/main.py` 的 `_REQUIRED_CONTROL_TABLES` 与 `_REQUIRED_BUSINESS_TABLES`。
> 登录账号来自 IBM i 简名，不再有 `FAKE_USER` 表。

### 3.2 建库

每台 LPAR 各做一次（库名按现场约定，下面用 `IOPSDESK`）：

```cl
CRTLIB LIB(IOPSDESK) TEXT('iOpsDesk') TYPE(*TEST)
```

已存在同名库时跳过，不要删库。

### 3.3 建连库简名并授权

不要用 `QSECOFR` 连库。

```cl
CRTUSRPRF USRPRF(IOPSDESK) PWD('替换为强密码') USRCLS(*USER) +
  TEXT('iOpsDesk 服务账号') SPCAUT(*NONE)

GRTOBJAUT OBJ(IOPSDESK) OBJTYPE(*LIB) USER(IOPSDESK) AUT(*CHANGE)
```

`QSYS2` 视图一般已对 `*PUBLIC` 开放 `*USE`；如果现场收紧了权限，补一条：

```cl
GRTOBJAUT OBJ(QSYS2/USER_INFO) OBJTYPE(*FILE) USER(IOPSDESK) AUT(*USE)
GRTOBJAUT OBJ(QSYS2/GROUP_PROFILE_ENTRIES) OBJTYPE(*FILE) USER(IOPSDESK) AUT(*USE)
```

这个简名同时用于：连库、查 `QSYS2`。把它填进 `IBMI_DB_USER` / `IBMI_DB_PASSWORD`。

### 3.4 建表

上传 `docs/sql/ibmi-iopsdesk-ddl.sql`，每台 LPAR 执行一次。三种方式任选：

```bash
# 方式 1：用 db2util（已安装 ibm-iaccess 时通常自带）
/QOpenSys/pkgs/bin/db2util -o "SET SCHEMA IOPSDESK"
```

```sql
-- 方式 2：STRSQL 里执行
SET SCHEMA IOPSDESK;
-- 再把脚本里的 CREATE TABLE / CREATE INDEX 逐段粘贴执行
```

方式 3：ACS → Run SQL Scripts，连接目标 LPAR，先执行 `SET SCHEMA IOPSDESK;`，再执行整个脚本。

脚本执行完后检查：

```sql
SELECT COUNT(*) FROM QSYS2.SYSTABLES WHERE TABLE_SCHEMA = 'IOPSDESK';
```

预期 17 张表（或更多，含系统生成的索引视图）。

### 3.5 从现有库迁移数据

表结构由 DDL 建好，数据由 DBA 迁移。要点：

1. **列名、列顺序一致**：DDL 与原有表一一对应，可以按列名导入，不要按位置。
2. **主键**：自增列用 `GENERATED ALWAYS AS IDENTITY`，迁移时可以 `OVERRIDING SYSTEM VALUE` 保留原 ID，
   迁完后用 `ALTER TABLE ... ALTER COLUMN ... RESTART WITH <最大值+1>` 对齐自增起点。
3. **时间**：库里统一存 UTC（展示时区由 `DISPLAY_TIMEZONE` 换算），迁移时不要再做一次时区转换。
4. **布尔**：`ENABLED`、`VISIBLE`、`READ_FLAG` 用 `SMALLINT`（1/0），与代码判断一致。
5. **菜单与授权**：`MENU_PERMISSION`、`ACCESS_GRANT`、`ACCESS_APPROVER` 必须一起迁移，否则登录后没有菜单。
6. **账号**：账号本身来自 IBM i 简名，不需要迁用户表；但要确认每个用户名在 `ACCESS_GRANT` 里有授权。

### 3.6 迁移后校验

```sql
-- 每台 LPAR 各查一次
SELECT TABLE_NAME FROM QSYS2.SYSTABLES
WHERE TABLE_SCHEMA = 'IOPSDESK'
  AND TABLE_NAME IN ('LOGIN_ATTEMPT','USER_TOKEN_VERSION','REVOKED_TOKEN','ERROR_CODE',
                     'AUDIT_LOG','MENU_PERMISSION','ACCESS_GRANT','ACCESS_REQUEST',
                     'ACCESS_APPROVER','ORDERS','INVENTORY','STOCK_LOCATION',
                     'MONITOR_JOB','MONITOR_PERF','MONITOR_MSG','MONITOR_SYS','NOTIFICATION')
ORDER BY TABLE_NAME;
```

预期 17 行。

检查管理员授权（`is_admin` 要求 `(USER, 本人, '*')` + `SOURCE=ADMIN` + `CAP=USE` + 未过期）：

```sql
SELECT ID, SUBJECT_TYPE, SUBJECT_ID, MENU_KEY, CAP, SOURCE, STATUS
FROM IOPSDESK.ACCESS_GRANT
WHERE SUBJECT_TYPE = 'USER' AND MENU_KEY = '*' AND SOURCE = 'ADMIN' AND STATUS = 'ACTIVE';
```

一条都没有就没人能进系统管理页。

---

## 4. 后端部署

### 4.1 在开发机打包

```bash
cd backend

# 导出生产依赖
uv export --no-dev --no-emit-project -o requirements.txt

# 打包源码（排除虚拟环境、缓存、.env）
tar czf iopsdesk-backend.tar.gz \
  --exclude='.venv' \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  --exclude='.env' \
  --exclude='logs' \
  app/ pyproject.toml requirements.txt
```

### 4.2 上传并解压

```bash
scp iopsdesk-backend.tar.gz IOPSDESK@ibmi:/home/iopsdesk/

# IBM i 上
cd /home/iopsdesk
tar xzf iopsdesk-backend.tar.gz -C backend
ls backend/app/main.py
```

### 4.3 创建虚拟环境并安装依赖

```bash
cd /home/iopsdesk/backend
/QOpenSys/pkgs/bin/python3.11 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

**PASE 注意：uvicorn 只装纯 Python 版**

`pyproject.toml` 已声明 `uvicorn`（不带 `[standard]`），不会再拉取 `uvloop`、`httptools` 等 C 扩展。
如果现场 `requirements.txt` 里仍出现 `uvicorn[standard]` 的附加包，说明导出的是旧依赖，重新在开发机执行：

```bash
uv export --no-dev --no-emit-project -o requirements.txt
```

`uvicorn` 不带 `[standard]` 也能正常运行，只是没有 uvloop 加速。对本项目的并发量足够。

**PASE 注意：带原生扩展的依赖**

- `pydantic-core`（pydantic v2 的底层）是 Rust 扩展。若 pip 在 IBM i 上找不到匹配 wheel，会尝试源码编译，需要 Rust 工具链；优先使用 IBM i OSS 仓库提供的预编译包。
- `reportlab` 的 C 加速是可选的，缺失时会退回纯 Python 实现，不影响 PDF 导出。
- 安装失败时先看日志里具体是哪个包，再决定装编译工具链还是换 yum 包；不要用 `--no-deps` 跳过。

验证依赖：

```bash
python -c "import fastapi, jwt, openpyxl, reportlab, pyodbc; print('deps OK')"
```

### 4.4 生产配置 `.env`

下面只给一份完整示例。**每个参数在 IBM i 上应该改成什么，先看 §1.4 的清单**。

```bash
cd /home/iopsdesk/backend
cp .env.example .env
chmod 600 .env
vi .env
```

生产示例：

```ini
# ---------- IBM i / Db2 连接 ----------
IBMI_ODBC_DRIVER=IBM i Access ODBC Driver
# 后端所在机器就是本机 LPAR 时用 *LOCAL
IBMI_ODBC_DATABASE=*LOCAL
IBMI_ODBC_TIMEOUT=10
# 连库专用简名（不是登录用户；见 §3.3）
IBMI_DB_USER=IOPSDESK
IBMI_DB_PASSWORD=替换为库账号口令
# 业务表所在的库；控制表默认同库
IBMI_LIBRARY=IOPSDESK
CONTROL_LIBRARY=

# ---------- LPAR ----------
AS400_DEFAULT_SERVER=US400CND
AS400_SERVERS=US400CND,US400CNA,US400HK,US400HKD
# 每台 LPAR 的主机名或 IP
AS400_SERVER_HOSTS=US400CND=10.0.0.11,US400CNA=10.0.0.12,US400HK=10.0.0.13,US400HKD=10.0.0.14
# 每台 LPAR 的关系数据库名（WRKRDBDIRE 查）
AS400_SERVER_RDB=US400CND=RDBUS400CND,US400CNA=RDBUS400CNA,US400HK=RDBUS400HK,US400HKD=RDBUS400HKD
AS400_HOST=localhost

# ---------- JWT ----------
# 生成：python -c "import base64,os;print(base64.b64encode(os.urandom(32)).decode())"
JWT_KEYS=k1=b64:替换为32字节密钥的base64, k2=b64:替换为第二把密钥的base64
JWT_ACTIVE_KID=k1
JWT_ACCESS_MINUTES=30
JWT_REFRESH_DAYS=7

# ---------- Cookie / CORS ----------
# 使用 HTTPS 时必须 true
COOKIE_SECURE=true
CORS_ALLOWED_ORIGINS=https://iopsdesk.example.com
CORS_ALLOWED_METHODS=*
CORS_ALLOWED_HEADERS=*

# ---------- 反向代理 ----------
# 走 nginx 时改为 forwarded-header，并填写 nginx 所在地址
LOGIN_RATE_LIMIT_CLIENT_IP_SOURCE=forwarded-header
LOGIN_RATE_LIMIT_TRUSTED_PROXIES=127.0.0.1
LOGIN_RATE_LIMIT_MAX_ATTEMPTS_PER_IP=60
LOGIN_RATE_LIMIT_MAX_FAILURES_PER_IP=10
LOGIN_RATE_LIMIT_WINDOW_SECONDS=60

# ---------- 日志 ----------
LOG_LEVEL=info
LOG_FILE=/home/iopsdesk/logs/app.log
LOG_FILE_MAX_BYTES=10485760
LOG_FILE_BACKUP_COUNT=5

# ---------- 业务参数 ----------
DISPLAY_TIMEZONE=Asia/Shanghai
ACCESS_DECISION_COOLDOWN_DAYS=7
GRANT_EXPIRE_CLEANUP_SECONDS=3600
REVOKED_TOKEN_CLEANUP_SECONDS=86400
AUTH_TOKEN_VERSION_CACHE_SECONDS=10
ERROR_CODE_REFRESH_MS=60000

# ---------- 资源上限 ----------
ORDER_IMPORT_MAX_BYTES=5242880
ORDER_IMPORT_MAX_ROWS=5000
ORDER_EXPORT_MAX_ROWS=20000

# ---------- 监控告警 ----------
MONITOR_ALERT_CHECK_SECONDS=60
MONITOR_ALERT_RECEIVERS=
MONITOR_ALERT_COOLDOWN_SECONDS=1800
MONITOR_CPU_THRESHOLD=90
MONITOR_MEM_THRESHOLD=90
MONITOR_DISK_THRESHOLD=90
MONITOR_QUEUE_THRESHOLD=5000
MONITOR_JOB_DURATION_MINUTES=120
```

配置要点：

1. `JWT_KEYS` 不能为空。启动时会校验，`JWT_ACTIVE_KID` 必须在密钥池里。
2. `COOKIE_SECURE=true` 时浏览器只通过 HTTPS 发送 Cookie。HTTP 访问会表现为“登录成功但立刻掉线”。
3. `CORS_ALLOWED_ORIGINS` 必须写实际访问域名。不能写 `*`。
4. 如果 nginx 与后端同机，`LOGIN_RATE_LIMIT_TRUSTED_PROXIES=127.0.0.1`。不配这项，所有用户会共用 nginx 的 IP 额度，10 次失败后整站登录被限流。
5. `MONITOR_ALERT_RECEIVERS` 留空时，告警兜底发给各 LPAR 的管理员。建议明确填写 1～2 个运维账号。
6. `AS400_SERVER_HOSTS`、`AS400_SERVER_RDB`、`IBMI_LIBRARY` 必须与现场一致；启动日志会打印 LPAR 列表与库名。

### 4.4.1 登录与连接验证

登录只有一个方式：用户输入 IBM i 简名 + 口令，后端向「登录页选中的 LPAR」发起一次 ODBC 连接。
IBM i 只在两者都正确、且简名可用时才允许连接，所以“连接成功”就是口令正确。
等价于 Java 原版的 JTOpen `validateSignon()`，也等价于系统 API `QSYGETPH`。

**步骤 1：先手工验证一次**（把主机、RDB、简名、口令换成真实值）

```bash
/QOpenSys/pkgs/bin/python3.11 - <<'PY'
import pyodbc
conn = pyodbc.connect(
    "DRIVER={IBM i Access ODBC Driver};SYSTEM=10.0.0.11;DATABASE=RDBUS400CND;UID=ALICE;PWD=口令",
    timeout=10,
)
print("signon ok")
conn.close()
PY
```

能打印 `signon ok`，登录就能通过。连不上时先查主机、RDB 名与网络。

**步骤 2：确认库账号能读数据**

```bash
/QOpenSys/pkgs/bin/python3.11 - <<'PY'
import pyodbc, os
conn = pyodbc.connect(
    "DRIVER={IBM i Access ODBC Driver};SYSTEM=10.0.0.11;DATABASE=RDBUS400CND;"
    "UID=IOPSDESK;PWD=库口令", timeout=10)
cur = conn.cursor()
cur.execute("SET SCHEMA IOPSDESK")
cur.execute("SELECT COUNT(*) FROM MENU_PERMISSION")
print("menus:", cur.fetchone()[0])
conn.close()
PY
```

**步骤 3：重启后端并看启动日志**

```bash
/home/iopsdesk/scripts/stop.sh
/home/iopsdesk/scripts/start.sh
grep -E '数据源|启动自检' /home/iopsdesk/logs/app.log
```

预期：

```
数据源：Db2 for i；LPAR=US400CND,US400CNA,US400HK,US400HKD；业务库=IOPSDESK；控制库=IOPSDESK@US400CND
启动自检：控制库连通，必需表齐全
```

**必须知道的 4 件事**

| 事项 | 说明 |
| --- | --- |
| 需要授权才有菜单 | 能登录 ≠ 能看菜单。每个人的 `ACCESS_GRANT`（或所属用户组）要有授权，否则页面显示无权限（业务码 2003） |
| 输错计数 | 由 IBM i 系统值 `QMAXSIGN` / `QMAXSGNACN` 管理，和 5250 登录共用；连续输错可能禁用简名 |
| 后端限流仍生效 | `LOGIN_RATE_LIMIT_*` 还在：同一 IP 短时间大量失败仍会返回 429 |
| 跨 LPAR 登录 | 用户在哪台 LPAR 有简名，就在登录页选哪台；其他 LPAR 没有简名会登录失败，属正常 |
| 切换 LPAR | 顶栏切换会先登出再回登录页（目标机已预选）；各 LPAR 口令独立，必须重输 |
| 失败锁定按机 | 一台 LPAR 连输 5 次只锁那台，同账号在其它 LPAR 仍可登录 |

### 4.5 启动脚本

创建 `/home/iopsdesk/scripts/start.sh`：

```bash
#!/QOpenSys/pkgs/bin/bash
set -u

APP_HOME=/home/iopsdesk
PID_FILE=$APP_HOME/run/backend.pid
LOG_FILE=$APP_HOME/logs/uvicorn.out

cd "$APP_HOME/backend" || exit 1

if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "backend already running, pid=$(cat "$PID_FILE")"
  exit 0
fi

source .venv/bin/activate

# 只开 1 个 worker：权限缓存、告警线程、SSE 通知总线都在进程内。
# 多 worker 会造成缓存不一致和重复告警。
nohup uvicorn app.main:app \
  --host 127.0.0.1 \
  --port 8880 \
  --workers 1 \
  --proxy-headers \
  --log-level info \
  >> "$LOG_FILE" 2>&1 &

echo $! > "$PID_FILE"
echo "backend started, pid=$(cat "$PID_FILE")"
```

创建 `/home/iopsdesk/scripts/stop.sh`：

```bash
#!/QOpenSys/pkgs/bin/bash
set -u

PID_FILE=/home/iopsdesk/run/backend.pid

if [ ! -f "$PID_FILE" ]; then
  echo "pid file not found"
  exit 0
fi

PID=$(cat "$PID_FILE")
if kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  for i in 1 2 3 4 5 6 7 8 9 10; do
    kill -0 "$PID" 2>/dev/null || break
    sleep 1
  done
  if kill -0 "$PID" 2>/dev/null; then
    kill -9 "$PID"
  fi
  echo "backend stopped"
else
  echo "process $PID not running"
fi

rm -f "$PID_FILE"
```

创建 `/home/iopsdesk/scripts/status.sh`：

```bash
#!/QOpenSys/pkgs/bin/bash
PID_FILE=/home/iopsdesk/run/backend.pid

if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "backend RUNNING, pid=$(cat "$PID_FILE")"
else
  echo "backend STOPPED"
fi

curl -s http://127.0.0.1:8880/actuator/health || echo "health check failed"
echo
```

赋权：

```bash
chmod 750 /home/iopsdesk/scripts/*.sh
```

### 4.6 启动后端

```bash
/home/iopsdesk/scripts/start.sh
sleep 3
/home/iopsdesk/scripts/status.sh
```

预期输出：

```
backend RUNNING, pid=123456
{"code":0,"message":"success","data":{"status":"UP"}}
```

查看启动日志：

```bash
tail -n 50 /home/iopsdesk/logs/uvicorn.out
grep '启动自检' /home/iopsdesk/logs/uvicorn.out
```

日志应出现：

```
启动自检：控制库连通，必需表齐全
```

如果出现“业务库缺少表”，回到 §3.1 补表。

### 4.7 开机自启与后台作业

IBM i 没有 systemd。用以下两种方式之一。

**方式一：立即后台作业（SBMJOB）**

```cl
SBMJOB CMD(CALL PGM(QP2SHELL) PARM('/home/iopsdesk/scripts/start.sh')) +
  JOB(IOPSDESK) JOBQ(QSYSNOMAX) TEXT('Start iOpsDesk backend')
```

**方式二：作业调度（推荐，可跨 IPL 自动拉起）**

```cl
ADDJOBSCDE JOB(IOPSDESK) +
  CMD(CALL PGM(QP2SHELL) PARM('/home/iopsdesk/scripts/start.sh')) +
  FRQ(*WEEKLY) SCDDAY(*ALL) SCDTIME('07:00:00') +
  JOBQ(QSYSNOMAX) TEXT('Start iOpsDesk backend')
```

`start.sh` 是幂等的：进程已在运行就只打印 PID 并退出，不会重复启动。

查看调度：

```cl
WRKJOBSCDE
```

**方式三：IPL 开机自启（高级）**

把启动命令放进系统启动程序。先创建 CL 程序，再修改系统值：

```cl
CHGSYSVAL SYSVAL(QSTRUPPGM) VALUE(IOPSDESK/QSTRUP)
```

修改前确认 `QSTRUPPGM` 原值，并在程序里保留原有启动逻辑。生产变更前先在测试机验证。

> 不要用 `nohup ... &` 直接在 5250 交互作业里跑。交互作业一断，子进程可能被回收。

### 4.8 健康检查

| 路径 | 用途 | 行为 |
| --- | --- | --- |
| `GET /actuator/health` | 存活探针 | 不查库，恒返回 `UP` |
| `GET /actuator/health/readiness` | 就绪探针 | 实际连接控制库与默认业务库，失败返回 HTTP 503 |

```bash
curl -s http://127.0.0.1:8880/actuator/health
curl -s http://127.0.0.1:8880/actuator/health/readiness
```

---

## 5. 前端部署

### 5.1 构建

在开发机：

```bash
cd web
npm ci
npm run check     # i18n 与路由契约检查
npm run test      # 单元测试
npm run build     # 产物在 web/dist
```

构建使用相对路径 `/api/v1`，不需要在生产环境改 API 地址。

### 5.2 上传

```bash
scp -r web/dist/* IOPSDESK@ibmi:/home/iopsdesk/web/dist/
```

第一次部署先清空旧目录：

```bash
rm -rf /home/iopsdesk/web/dist/*
```

### 5.3 nginx 配置

先确认配置路径：

```bash
/QOpenSys/pkgs/bin/nginx -V 2>&1 | grep conf-path
```

IBM i OSS 版通常在 `/QOpenSys/pkgs/etc/nginx/`。

新建 `/home/iopsdesk/scripts/iopsdesk.conf`：

```nginx
server {
    listen 80;
    server_name iopsdesk.example.com;

    # 生产启用 HTTPS 时，把 80 端口改成跳转
    # return 301 https://$host$request_uri;

    root /home/iopsdesk/web/dist;
    index index.html;

    client_max_body_size 10m;

    # SPA 路由回退
    location / {
        try_files $uri $uri/ /index.html;
    }

    # 后端 API
    location /api/ {
        proxy_pass http://127.0.0.1:8880;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # SSE 通知流：必须关闭缓冲，并延长读超时
    location /api/v1/notifications/stream {
        proxy_pass http://127.0.0.1:8880;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header Connection '';
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 3600s;
    }

    # 健康检查（只给内网运维用，可按需限制来源）
    location /actuator/ {
        proxy_pass http://127.0.0.1:8880;
        proxy_set_header Host $host;
        allow 127.0.0.1;
        allow 10.0.0.0/8;
        deny all;
    }

    # 带 hash 的静态资源长缓存
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2)$ {
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    gzip on;
    gzip_types text/plain text/css application/json application/javascript application/xml;
    gzip_min_length 1024;
}
```

把配置放进 nginx 主配置的 `http {}` 块：

```bash
# 示例：复制到 conf.d，并在 nginx.conf 的 http 块中 include conf.d/*.conf
cp /home/iopsdesk/scripts/iopsdesk.conf /QOpenSys/pkgs/etc/nginx/conf.d/
/QOpenSys/pkgs/bin/nginx -t
```

启动 / 重载：

```bash
/QOpenSys/pkgs/bin/nginx
/QOpenSys/pkgs/bin/nginx -s reload
```

停止：

```bash
/QOpenSys/pkgs/bin/nginx -s stop
```

自启用 SBMJOB：

```cl
SBMJOB CMD(CALL PGM(QP2SHELL) PARM('/QOpenSys/pkgs/bin/nginx')) +
  JOB(NGINX) JOBQ(QSYSNOMAX)
```

### 5.4 IBM i Apache 备选方案

如果现场必须用系统自带 Apache：

1. 用 IBM Web Administration 或 `WRKHTTPCFG` 创建服务器实例 `IOPSDESK`。
2. 文档根目录设为 `/www/iopsdesk/htdocs`。
3. 把 `web/dist` 内容复制到 `/www/iopsdesk/htdocs`。
4. 在 `httpd.conf` 加入：

```apache
DocumentRoot /www/iopsdesk/htdocs

<Directory /www/iopsdesk/htdocs>
    Require all granted
    FallbackResource /index.html
</Directory>

ProxyPass /api/ http://127.0.0.1:8880/api/
ProxyPassReverse /api/ http://127.0.0.1:8880/api/

ProxyPass /actuator/ http://127.0.0.1:8880/actuator/
ProxyPassReverse /actuator/ http://127.0.0.1:8880/actuator/
```

5. 确认 `mod_proxy`、`mod_proxy_http` 已加载。
6. 启动：

```
STRTCPSVR SERVER(*HTTP) HTTPSVR(IOPSDESK)
```

7. 停止：

```
ENDTCPSVR SERVER(*HTTP) HTTPSVR(IOPSDESK)
```

Apache 对 SSE 同样需要关闭代理缓冲。若配置复杂，优先用 nginx。

### 5.5 HTTPS

1. 取得证书（企业 CA 或 IBM i DCM 导出）。
2. 放到 `/home/iopsdesk/certs/server.crt` 与 `server.key`，权限 `600`。
3. nginx server 块增加：

```nginx
listen 443 ssl;
ssl_certificate     /home/iopsdesk/certs/server.crt;
ssl_certificate_key /home/iopsdesk/certs/server.key;
ssl_protocols       TLSv1.2 TLSv1.3;
```

4. 80 端口改为 `return 301 https://$host$request_uri;`
5. `.env` 保持 `COOKIE_SECURE=true`。
6. `CORS_ALLOWED_ORIGINS` 写 `https://` 域名。
7. 重载 nginx。

---

## 6. 首次上线检查清单

按顺序执行，全部通过再交付。

```bash
# 1. 后端存活
curl -s http://127.0.0.1:8880/actuator/health

# 2. 后端就绪（数据库连通）
curl -s http://127.0.0.1:8880/actuator/health/readiness

# 3. 前端首页
curl -I https://iopsdesk.example.com/

# 4. 登录（换成真实账号）
curl -i -X POST https://iopsdesk.example.com/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"ADMIN","password":"替换为真实密码","server":"US400CND"}'

# 5. 看日志
tail -n 100 /home/iopsdesk/logs/app.log
tail -n 100 /home/iopsdesk/logs/uvicorn.out
```

手工验收：

- [ ] 浏览器打开首页，能跳转登录页。
- [ ] 登录成功，侧边栏菜单按账号权限显示。
- [ ] 用现场真实 IBM i 简名 + 正确口令能登录，错口令提示“用户名或密码错误”。
- [ ] 顶栏切换 LPAR 会提示需重新登录，确认后回到登录页并预选目标 LPAR。
- [ ] 在目标 LPAR 用该机口令登录成功，菜单与数据来自该机。
- [ ] 订单列表、库存、库位页面能打开并查询。
- [ ] 4 个监控页能显示数据。
- [ ] 通知中心角标可消失；告警只出现在触发它的那台 LPAR。
- [ ] 系统管理 → 权限管理、菜单管理、审计日志可访问。
- [ ] 审计日志 Excel 导出成功。
- [ ] 普通账号访问无权限页面被拦截（HTTP 403 / 业务码 2003）。

---

## 7. 日常运维

### 7.1 启停与状态

```bash
/home/iopsdesk/scripts/status.sh
/home/iopsdesk/scripts/start.sh
/home/iopsdesk/scripts/stop.sh
```

查看端口：

```bash
netstat -an | grep 8880
```

查看后端作业：

```cl
WRKACTJOB SBS(QUSRWRK)
```

### 7.2 日志

| 文件 | 内容 |
| --- | --- |
| `/home/iopsdesk/logs/app.log` | 应用 JSON 行日志，带 `traceId`、`username`、`server` |
| `/home/iopsdesk/logs/uvicorn.out` | 标准输出与未捕获异常 |

`app.log` 由应用自身轮转：

```ini
LOG_FILE=/home/iopsdesk/logs/app.log
LOG_FILE_MAX_BYTES=10485760
LOG_FILE_BACKUP_COUNT=5
```

超过 10MB 自动切分，保留 5 份。无需额外配置 logrotate。

排查一次请求：

```bash
grep 'TRACE_ID' /home/iopsdesk/logs/app.log
grep '"traceId": "..."' /home/iopsdesk/logs/app.log
```

前端报错时会显示 `X-Trace-Id` 前 8 位，可直接定位。

### 7.3 备份

数据库是核心资产。`AUDIT_LOG`、`ACCESS_GRANT`、`ACCESS_REQUEST` 丢失后无法从代码恢复。
每台 LPAR 的库都要备份。

**方式 1：库保存（推荐，IBM i 原生）**

```cl
CRTSAVF FILE(QGPL/IOPSDESK)
SAVLIB LIB(IOPSDESK) DEV(*SAVF) SAVF(QGPL/IOPSDESK) ENDOPT(*LEAVE)
```

建议开启日志（journal），以便库保存期间应用可以继续运行：

```cl
CRTJRNRCV JRNRCV(IOPSDESK/JRNRCV0001)
CRTJRN JRN(IOPSDESK/IOPSDESK) JRNRCV(IOPSDESK/JRNRCV0001)
STRJRNLIB LIB(IOPSDESK)
```

每天用作业调度执行一次：

```cl
ADDJOBSCDE JOB(IOPSDESKSAV) CMD(SAVLIB LIB(IOPSDESK) DEV(*SAVF) +
  SAVF(QGPL/IOPSDESK)) FRQ(*WEEKLY) SCDDAY(*ALL) SCDTIME('01:00:00')
```

保存文件按日期改名后传到备份服务器。

**方式 2：数据导出**

用 ACS → Data Transfer 或 `db2util` 把关键表导出成 CSV 存档，适合临时备份。

同时备份：

- `backend/.env`
- nginx / Apache 配置
- 当前版本代码 tar 包
- 前端 `dist`（可由代码重新构建）

### 7.4 升级与回滚

**升级**

```bash
# 1. 开发机构建
#    后端 tar + 前端 dist

# 2. 上传到临时目录
scp iopsdesk-backend.tar.gz IOPSDESK@ibmi:/home/iopsdesk/upload/

# 3. IBM i 上备份当前版本
STAMP=$(date +%Y%m%d%H%M)
cp -r /home/iopsdesk/backend /home/iopsdesk/backend.bak.$STAMP
cp -r /home/iopsdesk/web/dist /home/iopsdesk/web/dist.bak.$STAMP

# 4. 停止后端
/home/iopsdesk/scripts/stop.sh

# 5. 覆盖代码（保留 .env 与 .venv）
tar xzf /home/iopsdesk/upload/iopsdesk-backend.tar.gz -C /home/iopsdesk/backend

# 6. 依赖有变化时更新
cd /home/iopsdesk/backend
source .venv/bin/activate
pip install -r requirements.txt

# 7. 启动并验证
/home/iopsdesk/scripts/start.sh
curl -s http://127.0.0.1:8880/actuator/health/readiness
```

前端升级：

```bash
rm -rf /home/iopsdesk/web/dist/*
scp -r web/dist/* IOPSDESK@ibmi:/home/iopsdesk/web/dist/
/QOpenSys/pkgs/bin/nginx -s reload
```

**回滚**

```bash
/home/iopsdesk/scripts/stop.sh
rm -rf /home/iopsdesk/backend
mv /home/iopsdesk/backend.bak.$STAMP /home/iopsdesk/backend
rm -rf /home/iopsdesk/web/dist
mv /home/iopsdesk/web/dist.bak.$STAMP /home/iopsdesk/web/dist
/home/iopsdesk/scripts/start.sh
```

数据库结构变更必须单独评估。本次部署不包含自动 migration。

### 7.5 监控告警运维

配置项：

| 变量 | 作用 |
| --- | --- |
| `MONITOR_ALERT_CHECK_SECONDS` | 评估周期，0 关闭 |
| `MONITOR_ALERT_RECEIVERS` | 接收人，逗号分隔；留空兜底各 LPAR 管理员 |
| `MONITOR_ALERT_COOLDOWN_SECONDS` | 同指标冷却时间 |
| `MONITOR_CPU_THRESHOLD` | CPU 告警阈值（%） |
| `MONITOR_MEM_THRESHOLD` | 内存告警阈值（%） |
| `MONITOR_DISK_THRESHOLD` | 磁盘告警阈值（%） |
| `MONITOR_QUEUE_THRESHOLD` | 队列积压条数 |
| `MONITOR_JOB_DURATION_MINUTES` | 作业超时分钟 |

行为：

1. 后台线程按周期逐台读取各 LPAR 的 `monitor_*` 表。
2. 超阈值后，只写入**触发告警的那台 LPAR** 的 `notification` 表；接收人必须在该 LPAR 上存在且启用，否则跳过并写日志。
3. 接收人为空时，投给该 LPAR 的管理员账号。
4. 没有可投递对象时不占用冷却位，下轮继续尝试。
5. 通知按 LPAR 分库，不跨库复制；在另一台 LPAR 登录看不到这台的告警，这是预期行为。

运维动作：

- 改完 `.env` 后必须重启后端。
- 验证告警链路：手工在 `monitor_sys` 插入一条超阈值数据，等待一个评估周期，检查 `notification` 与页面角标。
- 告警日志被节流，5 分钟内同类消息只打一条。不要因为日志少就认为线程没跑。

### 7.6 账号、权限与审计

| 操作 | 页面 | 说明 |
| --- | --- | --- |
| 菜单管理 | 系统管理 → 菜单管理 | 增删改菜单，变更后自动清缓存 |
| 权限管理 | 系统管理 → 权限管理 | 批量授权、撤销、审批人配置 |
| 权限申请 | 权限申请 | 用户提交，审批人处理，通过后立即生效 |
| 会话吊销 | 系统管理 | 让指定用户立即下线 |
| 登录解锁 | 系统管理 | 清除失败锁定 |
| 审计日志 | 系统管理 → 审计日志 | 查询与 Excel 导出（上限 1 万行） |
| 缓存重载 | `POST /api/v1/admin/permissions/reload` | 全量刷新菜单与权限缓存 |
| 错误码重载 | `POST /api/v1/admin/error-codes/reload` | 重新加载 `ERROR_CODE` |

强制下线机制：管理员吊销会话后，用户令牌版本 +1。后端本地缓存 10 秒，最多 10 秒后生效。

### 7.7 数据库维护

| 项目 | 做法 |
| --- | --- |
| 空间检查 | `WRKDSKSTS`；库占用 `SELECT SUM(DATA_SIZE)/1024/1024 AS MB FROM QSYS2.SYSTABLES WHERE TABLE_SCHEMA='IOPSDESK'` |
| 表整理 | `RGZPFM LIBRARY(IOPSDESK) FILE(表名)`，低峰期执行 |
| 采样表清理 | `MONITOR_*` 只保留最近数据；按时间删除即可，例如 `DELETE FROM MONITOR_JOB WHERE CREATE_TIME < CURRENT_TIMESTAMP - 90 DAYS` |
| 审计表 | `AUDIT_LOG` 只增不删；按合规要求定期归档后删除旧行 |
| 索引 | DDL 已带主键与常用索引；新增查询条件时再补索引，改完用 `ANALYZE` 收集统计 |
| 备份验证 | 每季度做一次恢复到测试库的验证 |

### 7.8 故障排查

| 现象 | 可能原因 | 处理 |
| --- | --- | --- |
| 启动即退出，日志报 `JWT_KEYS 为空` | `.env` 未配置 JWT | 配置 `JWT_KEYS` 与 `JWT_ACTIVE_KID` |
| 启动报 `JWT_ACTIVE_KID 不在 JWT_KEYS 中` | kid 拼写不一致 | 对齐 kid |
| 登录成功但马上掉线 | `COOKIE_SECURE=true` 但用 HTTP 访问 | 配 HTTPS，或调试期临时改 false |
| 所有人登录被限流 | 位于 nginx 后但未配可信代理 | 改 `forwarded-header` + `trusted-proxies` |
| 页面 404，刷新后更明显 | SPA 未回退 | nginx `try_files` / Apache `FallbackResource` |
| 接口 502 | 后端未启动或端口不对 | `status.sh`、`netstat`、uvicorn 日志 |
| 通知角标不动 | SSE 被代理缓冲 | 为 `/stream` 关闭 `proxy_buffering` |
| 告警重复发 | 开了多个 worker | 改回 `--workers 1` |
| 告警只在一台 LPAR 可见 | 这是按 LPAR 隔离的预期行为 | 如需每台都收到，在每台 LPAR 上都配置该接收人简名；留空则走该机管理员兜底 |
| 审批后仍 403 | 缓存未失效或连到旧进程 | 调 `permissions/reload`；确认监听 PID 是新进程 |
| 导出 Excel 报错 | `openpyxl` 未安装 | 重新 `pip install -r requirements.txt` |
| 上传导入 413 | nginx 请求体上限太小 | 调 `client_max_body_size` |
| 中文乱码 | 源数据或客户端 CCSID 与库不一致 | 核对库 CCSID（建议 1208/UTF-8）与导入时的客户端 CCSID |
| 时间差 8 小时 | 展示时区配置不对 | 设 `DISPLAY_TIMEZONE=Asia/Shanghai` |

### 7.9 安全加固

1. 只对外开放 80/443。8880 只允许本机；ODBC 用到的 Db2 端口只允许内网。
2. `.env` 权限 `600`，属主为应用账号。
3. 禁止用 `QSECOFR` 连接数据库，使用最小权限的应用简名。
4. `JWT_KEYS` 使用 32 字节随机值，至少保留两把用于轮换。
5. 生产强制 HTTPS，`COOKIE_SECURE=true`。
6. `CORS_ALLOWED_ORIGINS` 只写实际域名。
7. 定期检查 `audit_log` 中的失败登录与导出动作。
8. 前端 `dist` 与后端代码目录不要给 `*PUBLIC` 写权限。
9. 数据库备份文件加密或放在受限目录。

---

## 附录 A：环境变量完整清单

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_NAME` | iOpsDesk Python Backend | 应用名 |
| `APP_HOST` | 0.0.0.0 | 监听地址（启动脚本显式覆盖为 127.0.0.1） |
| `APP_PORT` | 8880 | 监听端口 |
| `DEBUG` | false | 调试模式 |
| `LOG_LEVEL` | info | 日志级别 |
| `LOG_FILE` | 空 | JSON 日志文件路径；空则不落盘 |
| `LOG_FILE_MAX_BYTES` | 10485760 | 单个日志文件上限 |
| `LOG_FILE_BACKUP_COUNT` | 5 | 日志保留份数 |
| `IBMI_ODBC_DRIVER` | IBM i Access ODBC Driver | ODBC 驱动名 |
| `IBMI_ODBC_DATABASE` | *LOCAL | 默认关系数据库名 |
| `IBMI_ODBC_TIMEOUT` | 10 | 连接超时（秒） |
| `IBMI_DB_USER` | 空 | 连库用的 IBM i 简名 |
| `IBMI_DB_PASSWORD` | 空 | 连库简名口令 |
| `IBMI_LIBRARY` | IOPSDESK | 业务表所在的库 |
| `CONTROL_LIBRARY` | 空 | 控制表所在的库；空 = `IBMI_LIBRARY` |
| `AS400_DEFAULT_SERVER` | US400CND | 默认 LPAR（控制表所在机） |
| `AS400_SERVERS` | 4 个 LPAR | LPAR 列表 |
| `AS400_SERVER_HOSTS` | 空 | LPAR → 主机名或 IP（`US400CNA=10.0.0.12`） |
| `AS400_SERVER_RDB` | 空 | LPAR → 关系数据库名（`US400CNA=RDBUS400CNA`） |
| `AS400_HOST` | localhost | 未配置主机时的兜底值 |
| `JWT_KEYS` | 空 | `kid=密钥` 列表 |
| `JWT_ACTIVE_KID` | 空 | 当前签名密钥 |
| `JWT_ACCESS_MINUTES` | 30 | Access Token 有效期 |
| `JWT_REFRESH_DAYS` | 7 | Refresh Token 有效期 |
| `COOKIE_SECURE` | true | Cookie Secure 标志 |
| `CORS_ALLOWED_ORIGINS` | 本地地址 | 允许的前端 Origin |
| `CORS_ALLOWED_METHODS` | * | 允许的方法 |
| `CORS_ALLOWED_HEADERS` | * | 允许的请求头 |
| `LOGIN_RATE_LIMIT_CLIENT_IP_SOURCE` | remote-addr | `remote-addr` 或 `forwarded-header` |
| `LOGIN_RATE_LIMIT_TRUSTED_PROXIES` | 空 | 可信代理地址 / CIDR |
| `LOGIN_RATE_LIMIT_MAX_ATTEMPTS_PER_IP` | 60 | 每 IP 请求上限 |
| `LOGIN_RATE_LIMIT_MAX_FAILURES_PER_IP` | 10 | 每 IP 失败上限 |
| `LOGIN_RATE_LIMIT_WINDOW_SECONDS` | 60 | 统计窗口 |
| `LOGIN_RATE_LIMIT_PROXY_SUSPECT_THRESHOLD` | 10 | 代理误配告警阈值 |
| `AUTH_TOKEN_VERSION_CACHE_SECONDS` | 10 | 强制下线生效延迟 |
| `ACCESS_DECISION_COOLDOWN_DAYS` | 7 | 申请决断冷却天数 |
| `ERROR_CODE_REFRESH_MS` | 60000 | 错误码刷新周期 |
| `GRANT_EXPIRE_CLEANUP_SECONDS` | 3600 | 授权过期清理周期 |
| `DISPLAY_TIMEZONE` | Asia/Shanghai | 展示时区 |
| `REVOKED_TOKEN_CLEANUP_SECONDS` | 86400 | 吊销记录清理周期 |
| `ORDER_IMPORT_MAX_BYTES` | 5242880 | 导入文件大小上限 |
| `ORDER_IMPORT_MAX_ROWS` | 5000 | 导入行数上限 |
| `ORDER_EXPORT_MAX_ROWS` | 20000 | 导出行数上限 |
| `MONITOR_ALERT_CHECK_SECONDS` | 60 | 告警评估周期 |
| `MONITOR_ALERT_RECEIVERS` | 空 | 告警接收人 |
| `MONITOR_ALERT_COOLDOWN_SECONDS` | 1800 | 告警冷却 |
| `MONITOR_CPU_THRESHOLD` | 90 | CPU 阈值 |
| `MONITOR_MEM_THRESHOLD` | 90 | 内存阈值 |
| `MONITOR_DISK_THRESHOLD` | 90 | 磁盘阈值 |
| `MONITOR_QUEUE_THRESHOLD` | 5000 | 队列阈值 |
| `MONITOR_JOB_DURATION_MINUTES` | 120 | 作业时长阈值 |

---

## 附录 B：功能清单

### B.1 后端功能

| 模块 | 功能 |
| --- | --- |
| 认证 `auth` | 登录、刷新令牌、退出；JWT 多密钥轮换；Cookie 会话；登录限流；失败锁定 |
| 服务器 `servers` | LPAR 列表与当前会话所在 LPAR（切换 LPAR = 重新登录） |
| 菜单 `menus` | 按当前用户返回菜单树（含 level 与不可用原因） |
| 权限 `access` | 可申请菜单目录、提交申请、我的申请、取消、审批收件箱、通过、拒绝 |
| 管理 `admin` | 菜单 CRUD、路由同步、权限缓存重载、错误码重载、批量授权、撤销授权、审批人维护、会话吊销、登录解锁、审计查询与导出 |
| 订单 `orders` | 分页查询、详情、新建、修改（乐观锁）、删除、统计、Excel 导出、PDF 导出、Excel 导入 |
| 库存 `inventory` | 库存分页/详情/增改删；库位分页/详情/增改删 |
| 监控 `monitor` | 作业、性能、消息队列、系统状态，各取最近 200 条 |
| 通知 `notifications` | 分页列表、未读数、单条已读、全部已读、SSE 实时推送（按 LPAR 分库） |
| 健康检查 | 存活探针、就绪探针 |
| 审计 | 关键动作异步写 `AUDIT_LOG`；输出 `X-Trace-Id` |
| 后台任务 | 授权过期清理、吊销记录清理、监控告警评估 |

### B.2 前端页面

| 路由 | 页面 | 权限 |
| --- | --- | --- |
| `/` | 首页 Dashboard | 公开 |
| `/login` | 登录 | 公开 |
| `/help` | 帮助 | 公开 |
| `/about` | 关于 | 公开 |
| `/workbench` | 工作台 | 登录 |
| `/orders` | 订单管理 | `ORDER` |
| `/inventory-query` | 库存查询 | `INVENTORY_QUERY` |
| `/location` | 库位管理 | `LOCATION` |
| `/sales-report` | 销售报表 | `SALES_REPORT` |
| `/fin-report` | 财务对账 | `FIN_REPORT` |
| `/monitor/job` | 作业监控 | `MONITOR_JOB` |
| `/monitor/performance` | 性能监控 | `MONITOR_PERF` |
| `/monitor/messages` | 消息队列 | `MONITOR_MSG` |
| `/monitor/system` | 系统状态 | `MONITOR_SYS` |
| `/access` | 权限申请 | 登录 |
| `/system/menu` | 菜单管理 | `SYSTEM` |
| `/system/permission` | 权限管理 | `SYSTEM` |
| `/system/route` | 路由管理 | `SYSTEM` |
| `/system/audit` | 审计日志 | `SYSTEM` |
| `/system` | 系统管理 | `SYSTEM` |
| `/tabs-demo` | Tab 示例 | 登录（演示） |
| `/showcase` | 组件示例 | 公开（演示） |
| `/:pathMatch(.*)*` | 404 | 公开 |

### B.3 权限模型

- 三个区域：`PUBLIC`（公开）、`WORK`（业务）、`OPS`（运维）。
- 三种主体：`USER`、`GROUP`、`EVERYONE`。
- 三种能力：`USE`（level 2）、`VIEW`（level 1）、`NONE`（0）。
- 求值顺序：
  1. `PUBLIC` 区直接 level 2。
  2. `base = max(EVERYONE, 各组授权)`。
  3. 个人授权覆盖：`NONE` 强制隐藏。
  4. 父节点向上传导：子节点可用时，祖先至少 level 1。
- `OPS` 区只接受 `SOURCE=ADMIN` 的用户授权。
- 管理员：拥有 `(USER, 本人, '*')` 且 `SOURCE=ADMIN` 的 `USE` 授权。

### B.4 数据流

```
登录 → 向目标 LPAR 校验 IBM i 简名 + 口令 → 签发 JWT（access + refresh）
     → 写 Cookie → 前端拉 /access/menus → 菜单按 level 渲染

业务请求 → 认证中间件解析 JWT → 取 srv 声明选择业务库
        → 权限求值（缓存）→ 查询/写入当前 LPAR 业务库

告警 → 后台线程采样 monitor_* → 超阈值 → 逐台 LPAR 校验账号
     → 写 notification → SSE 推送 → 用户已读 → 同步其它 LPAR 副本
```

---

## 附录 C：项目结构

```
iOpsDeskPython/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI 入口、中间件、后台线程、启动自检
│   │   ├── api/v1/
│   │   │   ├── auth.py              # 登录/刷新/退出
│   │   │   ├── servers.py           # LPAR 列表与当前 LPAR
│   │   │   ├── menus.py             # 当前用户菜单树
│   │   │   ├── access.py            # 权限申请与审批
│   │   │   ├── admin.py             # 系统管理全部接口
│   │   │   ├── orders.py            # 订单与导入导出
│   │   │   ├── inventory.py         # 库存与库位
│   │   │   ├── monitor.py           # 四类监控
│   │   │   ├── notifications.py     # 通知与 SSE
│   │   │   └── health.py            # 健康检查
│   │   ├── core/                    # 配置、错误码、缓存、日志、响应、分页、时区
│   │   ├── db/                      # 引擎工厂、LPAR 配置、请求上下文
│   │   ├── middleware/              # 认证与请求路由中间件
│   │   ├── repo/                    # 数据访问：业务、权限、菜单、表结构
│   │   ├── security/                # JWT、Cookie、登录用户
│   │   └── services/                # 认证、权限求值、审计、告警、限流
│   ├── tests/                       # pytest 用例
│   ├── pyproject.toml
│   ├── .env.example
│   └── README.md
├── web/
│   ├── src/
│   │   ├── api/                     # axios 封装与各模块接口
│   │   ├── components/              # 通用组件
│   │   ├── composables/             # 组合式函数
│   │   ├── i18n/                    # 中英文文案
│   │   ├── layout/                  # 布局、侧边栏、顶栏、标签页
│   │   ├── router/                  # 路由与权限守卫
│   │   ├── stores/                  # Pinia：菜单、服务器、通知等
│   │   ├── views/                   # 页面
│   │   └── styles/                  # 样式
│   ├── package.json
│   └── vite.config.js
├── docs/                            # 部署、架构、审查文档
└── README 类说明文件
```

### C.1 后端分层

| 层 | 目录 | 职责 |
| --- | --- | --- |
| 路由 | `app/api/v1` | 参数校验、权限守卫、组装响应信封 |
| 中间件 | `app/middleware` | 解析令牌、确定当前 LPAR、TraceId |
| 服务 | `app/services` | 认证、权限求值、审计、告警、业务规则 |
| 数据访问 | `app/repo` | SQL 与行对象转换 |
| 基础设施 | `app/core`、`app/db` | 配置、缓存、日志、连接池、上下文 |

### C.2 关键文件

| 文件 | 作用 |
| --- | --- |
| `backend/app/core/config.py` | 全部环境变量与启动校验 |
| `backend/app/db/db2.py` | Db2 for i 连接池、事务、`:name` → `?` 参数、自增主键回读 |
| `backend/app/db/sql.py` | `text()` / `bindparam()`，SQL 里统一写命名参数 |
| `backend/app/db/engines.py` | 控制库 / 按 LPAR 的业务库引擎 |
| `backend/app/db/as400_servers.py` | LPAR → 主机、RDB、库的映射 |
| `backend/app/db/ibmi_odbc.py` | 登录口令校验（IBM i 简名 + 口令） |
| `docs/sql/ibmi-iopsdesk-ddl.sql` | 17 张表的建表脚本 |
| `backend/app/services/access_evaluator.py` | 权限求值内核 |
| `backend/app/services/monitor_alerts.py` | 告警采样、冷却去重、写本 LPAR 通知 |
| `backend/app/services/audit_service.py` | 审计异步落库与导出查询 |
| `web/src/router/index.js` | 路由与前端权限守卫 |
| `web/src/api/request.js` | Cookie 会话、401 刷新、统一错误信封 |
| `web/vite.config.js` | 开发代理与生产拆包 |

---

## 附录 D：接口总览

所有业务接口前缀 `/api/v1`，统一返回：

```json
{ "code": 0, "message": "success", "data": {} }
```

| 模块 | 方法与路径 |
| --- | --- |
| 认证 | `POST /auth/login`、`POST /auth/refresh`、`POST /auth/logout` |
| 服务器 | `GET /servers/options`、`GET /servers`（切换 LPAR 需重新登录，无切换接口） |
| 菜单 | `GET /menus` |
| 权限申请 | `GET /access/menus`、`GET /access/catalog`、`POST /access/requests`、`GET /access/requests/mine`、`POST /access/requests/{id}/cancel`、`GET /access/requests/inbox`、`POST /access/requests/{id}/approve`、`POST /access/requests/{id}/reject` |
| 订单 | `GET /orders`、`GET /orders/stats`、`GET /orders/export/excel`、`GET /orders/export/pdf`、`POST /orders/import/excel`、`POST /orders`、`GET /orders/{id}`、`PUT /orders/{id}`、`DELETE /orders/{id}` |
| 库存 | `GET /inventory`、`POST /inventory`、`GET /inventory/{id}`、`PUT /inventory/{id}`、`DELETE /inventory/{id}` |
| 库位 | `GET /inventory/locations`、`POST /inventory/locations`、`GET /inventory/locations/{id}`、`PUT /inventory/locations/{id}`、`DELETE /inventory/locations/{id}` |
| 监控 | `GET /monitor/jobs`、`GET /monitor/performance`、`GET /monitor/messages`、`GET /monitor/system` |
| 通知 | `GET /notifications`、`GET /notifications/unread-count`、`POST /notifications/{id}/read`、`POST /notifications/read-all`、`GET /notifications/stream`（SSE） |
| 管理 | `POST /admin/permissions/reload`、`POST /admin/error-codes/reload`、`GET/POST /admin/menus`、`PUT/DELETE /admin/menus/{key}`、`POST /admin/routes/sync`、`GET /admin/access/grants`、`GET /admin/access/grants/by-menu/{key}`、`POST /admin/access/grants/batch`、`POST /admin/access/grants/{id}/revoke`、`GET/POST /admin/access/approvers`、`DELETE /admin/access/approvers/{id}`、`POST /admin/sessions/{username}/revoke`、`GET /admin/login-attempts`、`POST /admin/login-attempts/{username}/unlock`、`GET /admin/audit-logs`、`GET /admin/audit-logs/export/excel` |
| 健康 | `GET /actuator/health`、`GET /actuator/health/readiness` |

业务码：

| code | 含义 | HTTP |
| --- | --- | --- |
| 0 | 成功 | 200 |
| 1001 | 参数错误 | 400 |
| 1002 | 未登录 / 令牌无效 | 401 |
| 1006 | 版本冲突 | 409 |
| 2001 | 记录不存在 | 404 |
| 2002 | 登录失败 | 401 |
| 2003 | 无权限 | 403 |
| 429 | 限流 | 429 |
| 500 | 服务内部错误 | 500 |

---

## 附录 E：部署命令速查

```bash
# Python
/QOpenSys/pkgs/bin/python3.11 --version
/QOpenSys/pkgs/bin/yum list installed | grep -i python

# 后端
/home/iopsdesk/scripts/start.sh
/home/iopsdesk/scripts/stop.sh
/home/iopsdesk/scripts/status.sh
tail -f /home/iopsdesk/logs/app.log
tail -f /home/iopsdesk/logs/uvicorn.out

# 健康检查
curl -s http://127.0.0.1:8880/actuator/health
curl -s http://127.0.0.1:8880/actuator/health/readiness

# nginx
/QOpenSys/pkgs/bin/nginx -t
/QOpenSys/pkgs/bin/nginx -s reload
/QOpenSys/pkgs/bin/nginx -s stop

# 数据库
odbcinst -j
/QOpenSys/pkgs/bin/python3.11 -c "import pyodbc; print(pyodbc.drivers())"

# 进程与端口
ps -ef | grep uvicorn
netstat -an | grep 8880
```

IBM i 原生命令：

```
WRKACTJOB SBS(QUSRWRK)
WRKJOBSCDE
WRKOUTQ QEZJOBLOG
DSPLOG
```

---

## 附录 F：上线交付物清单

| 交付物 | 位置 | 备注 |
| --- | --- | --- |
| 后端代码包 | `/home/iopsdesk/backend` | 含 `.venv`、`.env` |
| 前端静态文件 | `/home/iopsdesk/web/dist` | 构建产物 |
| 建表脚本 | `docs/sql/ibmi-iopsdesk-ddl.sql` | 每台 LPAR 各执行一次 |
| 数据库备份 | DBA 指定位置 | 4 台 LPAR 的库 |
| 配置文件 | `backend/.env`、nginx/Apache 配置 | 单独备份 |
| 启动脚本 | `/home/iopsdesk/scripts/` | start / stop / status |
| 部署记录 | 本文档 + 现场变更记录 | 记录版本号、日期、操作人 |
| 回滚包 | `/home/iopsdesk/backend.bak.*`、`dist.bak.*` | 保留至少 1 个版本 |

---

**文档维护**：代码或配置变更后同步更新本文档。重点检查 §0 能力边界、§4.4 环境变量、附录 A 变量表、附录 B 功能清单。
