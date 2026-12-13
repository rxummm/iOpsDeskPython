# iOpsDesk Python —— IBM i 冒烟测试清单

在真实 IBM i 上，用最少步骤确认「登录 + 权限 + 四个业务页 + 监控 + 通知 + 审计 + 多 LPAR」都通。

前提：

- 已按《IBM-i部署运维手册》完成建库、建表、授权；
- 后端已启动在 `127.0.0.1:8880`，前端可访问；
- 每台 LPAR 都执行 §1；§2 之后在默认 LPAR（`US400CND`）上做。

> 下文用 `<简名>`、`<口令>`、`<LPAR>` 等占位符，执行时替换为现场值。
> 令牌只写在 HttpOnly Cookie 里，响应体不会返回 token；curl 用 `-c/-b` 保存并携带 Cookie。

---

## §1 库与表（每台 LPAR）

### 1.1 库存在、表齐全（期望 17）

```sql
SET SCHEMA IOPSDESK;
SELECT COUNT(*) AS TABLES FROM QSYS2.SYSTABLES
 WHERE TABLE_SCHEMA = 'IOPSDESK' AND TABLE_TYPE = 'T';
```

### 1.2 自增列就位

```sql
SELECT TABLE_NAME, COLUMN_NAME, IDENTITY
  FROM QSYS2.SYSCOLUMNS
 WHERE TABLE_SCHEMA = 'IOPSDESK' AND IDENTITY = 'YES'
 ORDER BY TABLE_NAME;
```

### 1.3 索引齐全

```sql
SELECT INDEX_NAME, TABLE_NAME FROM QSYS2.SYSINDEXES
 WHERE TABLE_SCHEMA = 'IOPSDESK'
 ORDER BY TABLE_NAME, INDEX_NAME;
```

### 1.4 避开保留字的列名存在（期望 8 行）

```sql
SELECT COLUMN_NAME FROM QSYS2.SYSCOLUMNS
 WHERE TABLE_SCHEMA = 'IOPSDESK'
   AND COLUMN_NAME IN ('ROUTE_PATH','ZONE_CODE','NOTIFY_TYPE','GRANT_SOURCE',
                       'AUDIT_ACTION','AUDIT_RESULT','ROW_VERSION','TOKEN_VERSION')
 ORDER BY COLUMN_NAME;
```

---

## §2 健康检查

```bash
# 存活：不查库，恒 UP
curl -s http://127.0.0.1:8880/actuator/health

# 就绪：实际连控制库与默认业务库
curl -s http://127.0.0.1:8880/actuator/health/readiness
```

期望：

- 第一个返回 `{"code":0,"message":"success","data":{"status":"UP"}}`；
- 第二个返回 `data.dependencies.control = "UP"`、`business = "UP"`；
- 数据库不可用时第二个返回 HTTP 503。

---

## §3 登录（IBM i 简名 + 口令校验）

### 3.1 正确口令

```bash
curl -s -c cookies.txt -X POST http://127.0.0.1:8880/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"<简名>","password":"<口令>","server":"US400CNA"}'
```

期望：

- HTTP 200，响应体只有 `{"code":0,"message":"success","data":{"expiresIn":...}}`；
- **响应体里没有 token**；
- `cookies.txt` 中有 `access_token`、`refresh_token`、`AS400_SERVER=US400CNA`，且前两者为 HttpOnly。

### 3.2 错误口令

同上，口令写错一位。期望：HTTP 401 / 业务码 2002，控制库计数加 1：

```sql
SELECT SERVER, USERNAME, FAIL_COUNT, LOCKED_UNTIL, UPDATE_TIME
  FROM LOGIN_ATTEMPT ORDER BY UPDATE_TIME DESC FETCH FIRST 5 ROWS ONLY;
```

### 3.3 禁用用户

```sql
SELECT AUTHORIZATION_NAME, STATUS FROM QSYS2.USER_INFO
 WHERE AUTHORIZATION_NAME = '<简名>';
```

期望：`STATUS = '*DISABLED'` 的账号登录返回 401。

### 3.4 连续错 5 次

期望：达到阈值后即使口令正确也提示锁定；`LOCKED_UNTIL` 有值。
管理端解锁后（`POST /api/v1/admin/login-attempts/<简名>/unlock`）可再次登录。

### 3.5 刷新与登出

```bash
# 刷新：依赖 refresh_token Cookie
curl -s -b cookies.txt -c cookies.txt -X POST http://127.0.0.1:8880/api/v1/auth/refresh

# 登出：吊销 refresh、清 Cookie
curl -s -b cookies.txt -c cookies.txt -X POST http://127.0.0.1:8880/api/v1/auth/logout
```

期望：刷新后拿到新的 Cookie；登出后 `cookies.txt` 中的令牌被清空，
`REVOKED_TOKEN` 新增一行。

---

## §4 权限（菜单与授权）

### 4.1 菜单至少有一条

```sql
SELECT COUNT(*) FROM MENU_PERMISSION;
```

### 4.2 本人现有授权

```sql
SELECT MENU_KEY, CAP, GRANT_SOURCE, STATUS, EXPIRE_AT
  FROM ACCESS_GRANT
 WHERE SUBJECT_TYPE = 'USER' AND SUBJECT_ID = '<简名>' AND STATUS = 'ACTIVE';
```

### 4.3 菜单接口

```bash
curl -s -b cookies.txt http://127.0.0.1:8880/api/v1/menus
```

期望：只返回有 VIEW/USE 的菜单；无授权的账号返回空列表（登录本身仍成功）。

### 4.4 授予 → 撤销

管理端做一次授权，再撤销，然后查：

```sql
SELECT ID, SUBJECT_ID, MENU_KEY, CAP, STATUS, UPDATE_TIME
  FROM ACCESS_GRANT WHERE SUBJECT_ID = '<简名>'
 ORDER BY CREATE_TIME DESC FETCH FIRST 5 ROWS ONLY;
```

期望：先出现 ACTIVE 行；撤销后同一行变成 `STATUS = 'REVOKED'`（不是新插一行）。

### 4.5 权限申请与审批

1. 用普通账号 `POST /api/v1/access/requests` 提交申请；
2. 审批人 `GET /api/v1/access/requests/inbox` 能看到；
3. `POST /api/v1/access/requests/{id}/approve` 后授权立即生效；
4. 重复审批同一申请返回已处理，不重复生成授权。

---

## §5 业务页（自增主键 + 乐观锁）

### 5.1 订单

```bash
curl -s -b cookies.txt "http://127.0.0.1:8880/api/v1/orders?page=1&size=10"
curl -s -b cookies.txt http://127.0.0.1:8880/api/v1/orders/1
```

新建/编辑/删除后检查：

```sql
SELECT ORDER_ID, CUSTOMER_NAME, ROW_VERSION, CREATE_TIME, UPDATE_TIME
  FROM ORDERS ORDER BY ORDER_ID DESC FETCH FIRST 5 ROWS ONLY;
```

期望：`ORDER_ID` 连续自增；编辑后 `ROW_VERSION` +1。
用旧版本号更新应返回业务码 1006 / HTTP 409。

### 5.2 库存与库位

```sql
SELECT INVENTORY_ID, ITEM_NO, UNIT_NAME, ROW_VERSION FROM INVENTORY
 ORDER BY INVENTORY_ID DESC FETCH FIRST 5 ROWS ONLY;

SELECT LOCATION_ID, LOCATION_CODE, ROW_VERSION FROM STOCK_LOCATION
 ORDER BY LOCATION_ID DESC FETCH FIRST 5 ROWS ONLY;
```

### 5.3 中文与富文本

订单备注写中文加粗文本。期望：`REMARK_HTML`（CLOB）不乱码，页面渲染已清洗的富文本。

### 5.4 导入导出

- `GET /api/v1/orders/export/excel`、`/export/pdf` 能下载；
- `POST /api/v1/orders/import/excel`（multipart，字段 `file`）能导入并返回逐行错误；
- 超过大小/行数上限时返回明确错误。

---

## §6 监控与通知

### 6.1 采样表有数据

```sql
SELECT COUNT(*) FROM MONITOR_JOB;
SELECT PERF_ID, METRIC_NAME, METRIC_VALUE, METRIC_UNIT FROM MONITOR_PERF
 ORDER BY PERF_ID DESC FETCH FIRST 3 ROWS ONLY;
```

期望：四个监控页（作业/性能/消息/系统）都有值，单位显示正确。

### 6.2 通知与 SSE

```bash
curl -s -b cookies.txt http://127.0.0.1:8880/api/v1/notifications/unread-count
```

```sql
SELECT ID, USERNAME, NOTIFY_TYPE, READ_FLAG, LINK FROM NOTIFICATION
 ORDER BY ID DESC FETCH FIRST 5 ROWS ONLY;
```

期望：页头铃铛数字 +1；点开后 `READ_FLAG = 1`；SSE `/notifications/stream`
能收到 `connected` 与 `unread` 事件。

### 6.3 告警按 LPAR 隔离

- 告警只写进触发它的那台 LPAR；
- 接收人必须在该 LPAR 存在且启用，否则跳过并写日志；
- 未配置接收人时投给该 LPAR 的管理员；
- 在另一台 LPAR 登录看不到这台的告警，这是预期行为。

```sql
SELECT ID, USERNAME, TITLE, SERVER, CREATE_TIME FROM NOTIFICATION
 ORDER BY ID DESC FETCH FIRST 10 ROWS ONLY;
```

---

## §7 审计与令牌

### 7.1 审计落库

```sql
SELECT ID, TRACE_ID, USERNAME, AUDIT_ACTION, AUDIT_RESULT, SERVER, CREATE_TIME
  FROM AUDIT_LOG ORDER BY ID DESC FETCH FIRST 10 ROWS ONLY;
```

期望：登录、建单、导出都有行，`AUDIT_ACTION` / `AUDIT_RESULT` 非空。

### 7.2 Excel 导出

`GET /api/v1/admin/audit-logs/export/excel`。期望：下载成功，ACTION / RESULT 两列有内容。

### 7.3 强制下线

```sql
SELECT USERNAME, TOKEN_VERSION FROM USER_TOKEN_VERSION;
```

期望：管理端 bump 后 +1；旧 access token 下一次请求返回 401。

### 7.4 刷新令牌吊销

```sql
SELECT JTI, EXPIRES_AT FROM REVOKED_TOKEN
 ORDER BY EXPIRES_AT DESC FETCH FIRST 5 ROWS ONLY;
```

期望：登出后新增一行；清理任务删除已过期的行。

---

## §8 多 LPAR 与失败路径

### 8.1 切换服务器（需重新登录）

登录 `US400CNA` 后，在顶栏切到 `US400CND`。期望：

- 弹窗提示需要重新登录，确认后回登录页并预选 `US400CND`；
- 用 `US400CND` 的口令登录后，菜单与业务数据来自 `US400CND` 的库；
- 用 `US400CNA` 的口令在 `US400CND` 登录失败（口令按机独立）。

### 8.2 一台机输错不影响另一台

在 `US400CNA` 连输 5 次错误口令后，同账号仍能在 `US400CND` 正常登录。

### 8.3 某台 LPAR 主机写错

期望：该 LPAR 请求报错并写日志，其他 LPAR 正常，启动不失败。

### 8.4 无效/过期令牌

手工改坏 `access_token` Cookie 或等待过期。期望：请求按匿名处理或返回 401，
不出现 500；用有效 `refresh_token` 可以恢复。

---

## §9 现场记录

- IBM i 版本 / Db2 版本：________________
- ODBC 驱动版本：________________
- Python / pyodbc 版本：________________
- 执行日期 / 执行人：________________
- 未通过项与现象：________________
