# iOpsDesk Python —— IBM i 冒烟测试清单

在真实 IBM i 上，用最少步骤确认「登录 + 权限 + 四个业务页 + 审计」都通。

前提：已按《IBM-i部署运维手册》完成建库、建表、授权，后端已启动。
每台 LPAR 各执行一次 §1；§2 之后在默认 LPAR 上做。

## §1 库与表（每台 LPAR）

### 1.1 库存在、表齐全（期望 17）

```sql
SET SCHEMA IOPSDESK;
SELECT COUNT(*) AS TABLES FROM QSYS2.SYSTABLES
 WHERE TABLE_SCHEMA = 'IOPSDESK' AND TABLE_TYPE = 'T';
```

### 1.2 自增列就位（期望每张表都有 IDENTITY = YES 的列）

```sql
SELECT TABLE_NAME, COLUMN_NAME, IDENTITY
  FROM QSYS2.SYSCOLUMNS
 WHERE TABLE_SCHEMA = 'IOPSDESK' AND IDENTITY = 'YES'
 ORDER BY TABLE_NAME;
```

### 1.3 索引齐全

```sql
SELECT INDEX_NAME, TABLE_NAME FROM QSYS2.SYSINDEXES
 WHERE TABLE_SCHEMA = 'IOPSDESK' ORDER BY TABLE_NAME, INDEX_NAME;
```

### 1.4 避开保留字的列名存在（期望 8 行）

```sql
SELECT COLUMN_NAME FROM QSYS2.SYSCOLUMNS
 WHERE TABLE_SCHEMA = 'IOPSDESK'
   AND COLUMN_NAME IN ('ROUTE_PATH','ZONE_CODE','NOTIFY_TYPE','GRANT_SOURCE',
                       'AUDIT_ACTION','AUDIT_RESULT','ROW_VERSION','TOKEN_VERSION')
 ORDER BY COLUMN_NAME;
```

## §2 登录（后端 + IBM i 口令校验）

### 2.1 正确口令

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login \
     -H 'Content-Type: application/json' \
     -d '{"username":"<IBM i 简名>","password":"<口令>","server":"US400CNA"}'
```

期望：HTTP 200，返回 `accessToken` / `refreshToken`，cookie 里带 `AS400_SERVER=US400CNA`。

### 2.2 错误口令

同上请求，口令写错一位。期望：HTTP 401（用户名或口令错误），控制库计数加 1。

```sql
SELECT USERNAME, FAIL_COUNT, LOCKED_UNTIL, UPDATE_TIME FROM LOGIN_ATTEMPT;
```

### 2.3 禁用用户

```sql
SELECT AUTHORIZATION_NAME, STATUS FROM QSYS2.USER_INFO WHERE AUTHORIZATION_NAME = '<简名>';
```

期望：`STATUS = '*DISABLED'` 的账号返回 401，不落 `FAIL_COUNT`。

### 2.4 连续错 5 次

期望：第 6 次直接提示锁定，`LOCKED_UNTIL` 有值。

## §3 权限（菜单与授权）

### 3.1 菜单至少有一条

```sql
SELECT COUNT(*) FROM MENU_PERMISSION;
```

### 3.2 本人现有授权

```sql
SELECT MENU_KEY, CAP, GRANT_SOURCE, STATUS, EXPIRE_AT FROM ACCESS_GRANT
 WHERE SUBJECT_TYPE = 'USER' AND SUBJECT_ID = '<简名>' AND STATUS = 'ACTIVE';
```

### 3.3 菜单接口

```bash
curl -s http://127.0.0.1:8000/api/v1/menus -H "Authorization: Bearer <accessToken>"
```

期望：只返回有 VIEW/USE 的菜单；无授权的账号返回空列表（登录仍成功）。

### 3.4 授予 → 撤销

管理端做一次授权，再撤销，然后查：

```sql
SELECT * FROM ACCESS_GRANT WHERE SUBJECT_ID = '<简名>' ORDER BY CREATE_TIME DESC;
```

期望：先出现 ACTIVE 行；撤销后同一行变成 `STATUS = 'REVOKED'`（不是新插一行）。

## §4 增删改查（自增主键 + 乐观锁）

### 4.1 订单新建与编辑

```sql
SELECT ORDER_ID, CUSTOMER_NAME, ROW_VERSION, CREATE_TIME FROM ORDERS
 ORDER BY ORDER_ID DESC FETCH FIRST 5 ROWS ONLY;
```

期望：`ORDER_ID` 连续自增（`IDENTITY_VAL_LOCAL()` 取值正确），编辑后 `ROW_VERSION` +1。

### 4.2 用旧版本号更新，模拟并发

```sql
UPDATE ORDERS SET ROW_VERSION = ROW_VERSION + 1
 WHERE ORDER_ID = <id> AND ROW_VERSION = <旧值>;
```

期望：影响 0 行，接口返回「版本冲突」。

### 4.3 库存与库位

```sql
SELECT INVENTORY_ID, ITEM_NO, UNIT_NAME, ROW_VERSION FROM INVENTORY
 ORDER BY INVENTORY_ID DESC FETCH FIRST 5 ROWS ONLY;
SELECT LOCATION_ID, LOCATION_CODE, ROW_VERSION FROM STOCK_LOCATION
 ORDER BY LOCATION_ID DESC FETCH FIRST 5 ROWS ONLY;
```

### 4.4 中文与富文本

订单备注写中文加粗文本。期望：`REMARK_HTML`（CLOB）不乱码。

## §5 监控与通知

### 5.1 采样表有数据（等一轮采集）

```sql
SELECT COUNT(*) FROM MONITOR_JOB;
SELECT PERF_ID, METRIC_NAME, METRIC_VALUE, METRIC_UNIT FROM MONITOR_PERF
 ORDER BY PERF_ID DESC FETCH FIRST 3 ROWS ONLY;
```

期望：job / perf / msg / sys 四页有值，单位显示正确。

### 5.2 通知与 SSE

```sql
SELECT ID, USERNAME, NOTIFY_TYPE, READ_FLAG, LINK FROM NOTIFICATION
 ORDER BY ID DESC FETCH FIRST 5 ROWS ONLY;
```

期望：页头铃铛数字 +1；点开后 `READ_FLAG = 1`。

## §6 审计与令牌

### 6.1 审计落库

```sql
SELECT ID, TRACE_ID, USERNAME, AUDIT_ACTION, AUDIT_RESULT, SERVER, CREATE_TIME
  FROM AUDIT_LOG ORDER BY ID DESC FETCH FIRST 10 ROWS ONLY;
```

期望：登录、建单、导出都有行，`AUDIT_ACTION` / `AUDIT_RESULT` 非空。

### 6.2 Excel 导出

`GET /api/v1/admin/audit-logs/export/excel`。期望：下载成功，ACTION / RESULT 两列有内容。

### 6.3 强制下线

```sql
SELECT USERNAME, TOKEN_VERSION FROM USER_TOKEN_VERSION;
```

期望：bump 后 +1；旧 accessToken 下一次请求 401。

### 6.4 刷新令牌吊销

```sql
SELECT JTI, EXPIRES_AT FROM REVOKED_TOKEN
 ORDER BY EXPIRES_AT DESC FETCH FIRST 5 ROWS ONLY;
```

期望：登出后新增一行；清理任务删除已过期的行。

## §7 多 LPAR 与失败路径

### 7.1 切换服务器（需重新登录）

登录 US400CNA 后，在顶栏切到 US400CND。期望：

- 弹窗提示需要重新登录，确认后回到登录页，服务器已预选 US400CND。
- 用 US400CND 的口令登录后，菜单与业务数据来自 US400CND 的库。
- 用 US400CNA 的口令在 US400CND 登录失败（口令按机独立）。

### 7.2 一台机输错不影响另一台

在 US400CNA 连输 5 次错误口令后，同账号仍能在 US400CND 正常登录。

### 7.3 某台 LPAR 主机写错

期望：该 LPAR 请求报错并写日志，其他 LPAR 正常，启动不失败。

### 7.4 健康检查

```bash
curl -s http://127.0.0.1:8000/api/v1/health/ready
```

期望：`control=UP`、`business=UP`。

## §8 现场记录

- IBM i 版本 / Db2 版本：________________
- ODBC 驱动版本：________________
- 执行日期 / 执行人：________________
- 未通过项与现象：________________
