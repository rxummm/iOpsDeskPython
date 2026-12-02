# iOpsDesk Python 复刻 - 已确认契约记录

> 本文件记录所有已确认且不可重复勘察的结论，作为后续实现的唯一依据。
> 后续开发只依赖本文件内容 + `backend/_schema.txt`（表结构），不再回到 Java 源码勘察。

## 1. 数据源拓扑（已确认）

- 1 个控制库：`iopsdeskdb`（全局表：login_attempt / user_token_version / revoked_token / error_code）
- 4 台 LPAR 业务库（fake_mode）：`US400CND→iopsdeskdb`、`US400CNA→iopsdesk_us400cna`、`US400HK→iopsdesk_us400hk`、`US400HKD→iopsdesk_us400hkd`
- 账号密码：root / root，MySQL 在 127.0.0.1:3306
- 所有业务库表结构完整可用，无需建表/迁移。列名全大写，值统一大写存储。

## 2. HTTP 信封契约（已确认）

- 成功：`{code: 0, message: "success", data: ...}`，HTTP 200
- 失败：`{code: <业务码>, message: <文案>, data: ...}` + 对应 HTTP 状态
- 业务码：0 SUCCESS | 1001 BAD_REQUEST | 1002 UNAUTHORIZED | 2001 RECORD_NOT_FOUND | 2002 LOGIN_FAILED | 2003 NO_PERMISSION | 1006 ORDER_VERSION_CONFLICT | 429 TOO_MANY_REQUESTS | 500 INTERNAL_ERROR
- 权限不足返回 2003 + HTTP 403
- 所有返回值通过路由函数返回 dict 信封（与 auth.py/menus.py 相同模式），非 JSONResponse 封装

## 3. 分页契约（已确认）

```json
{ "records": [...], "total": <long>, "page": <int>, "size": <int> }
```
- 默认 page=1，size=10；最大 size=1000（超限 400）
- filter 参数：`｛field｝` 精确下推 SQL；时间用 ISO-8601 字符串

## 4. 鉴权（已确认，对齐 AccessChecker）

- `canUse(menuKey)` = 当前用户 level >= 2
- `canView(menuKey)` = 当前用户 level >= 1
- `canUse('SYSTEM')` 保护管理接口
- 权限求值走 `app.services.access_evaluator.get_access_evaluator().level_of(username, groups, menu_key)`
- 用户组查询走 `app.services.group_query.query_groups`
- 未登录访问受保护接口：统一 1002 + HTTP 401

## 5. 业务接口契约（已确认，路径前缀 /api/v1）

### 5.1 orders（权限：canUse('ORDER')）
- GET `/orders` → PageResult<OrderVO>；参数 page/size/customerName/status
- GET `/orders/{id}` → OrderVO
- POST `/orders` → OrderVO（body：customerName≥1、amount≥0、status≥1、remarkHtml 可选）
- PUT `/orders/{id}` → OrderVO（body 同上 + version 必填；乐观锁冲突 1006 + HTTP 409）
- DELETE `/orders/{id}` → data: null
- GET `/orders/stats` → List<OrderStatsVO>，参数 status 可选
- GET `/orders/export/excel` → xlsx 二进制（Content-Disposition: orders.xlsx）
- GET `/orders/export/pdf` → pdf 二进制（orders.pdf）
- POST `/orders/import/excel` → ImportResultVO（multipart，字段名 file）
- OrderVO：{orderId, customerName, amount, status, remarkHtml, version, createTime, updateTime}
- OrderStatsVO：{status, count, totalAmount}
- ImportResultVO：{total, success, errors:[{row, field, message}]}

### 5.2 inventory（VIEW: INVENTORY_QUERY，USE: INVENTORY_MANAGE，USE: LOCATION）
- GET `/inventory` → PageResult<InventoryVO>；参数 page/size/itemNo/warehouse/status
- GET `/inventory/{id}` → InventoryVO
- POST `/inventory` / PUT `/inventory/{id}` / DELETE `/inventory/{id}`（PUT 带版本，冲突 1006）
- GET `/inventory/locations` → PageResult<LocationVO>；参数 page/size/warehouse/status
- GET `/inventory/locations/{id}`；POST/PUT/DELETE `/inventory/locations` 系列
- InventoryVO：{inventoryId, itemNo, itemName, warehouse, locationCode, qty, unit, safetyQty, status, version, createTime, updateTime}
- LocationVO：{locationId, warehouse, locationCode, locationName, capacity, usedQty, status, version, createTime, updateTime}

### 5.3 monitor（canUse: MONITOR_JOB / MONITOR_PERF / MONITOR_MSG / MONITOR_SYS）
- GET `/monitor/jobs` → List（最近 200 条，按 createTime 降序）
- GET `/monitor/performance` → List（按 sampleTime 降序，200 条）
- GET `/monitor/messages` → List（按 createTime 降序，200 条）
- GET `/monitor/system` → List（按 collectTime 降序，200 条）

### 5.4 notifications（只要求已登录）
- GET `/notifications?page=1&size=20` → PageResult<NotificationVO>
- GET `/notifications/unread-count` → number
- POST `/notifications/{id}/read` → boolean
- POST `/notifications/read-all` → number
- NotificationVO：{id, title, content, type, link, readFlag, createTime}，不暴露 username
- 注：`/notifications/stream` SSE 可为空实现（前端 EventSource 自动回落轮询）

### 5.5 access（使用者接口，只要求已登录）
- GET `/access/menus` → List<MenuVO>（当前用户菜单树，节点带 level）
- GET `/access/catalog` → List<CatalogItemVO>；只返回 ZONE=WORK 的 MENU 叶子，且当前 level < 2
  - {menuKey, menuName, zone, ownerGroup, level}
- POST `/access/requests` → id；body {menuKey, reason(10..500), expireDays(1..365)}
- GET `/access/requests/mine?status&page&size` → PageResult<AccessRequestVO>
- POST `/access/requests/{id}/cancel` → null；仅本人 + PENDING
- GET `/access/requests/inbox?page&size` → PageResult<AccessRequestVO>（当前用户为审批人）
- POST `/access/requests/{id}/approve` body {note?} → null
- POST `/access/requests/{id}/reject` body {note?}（note 必填）→ null
- AccessRequestVO：{id, username, menuKey, reason, expireDays, status, approver, approveNote, grantId, createTime, decideTime, level, banned, scope}

### 5.6 /api/v1/admin/access（canUse('SYSTEM')）
- GET `/admin/access/grants?subjectType&subjectId&menuKey` → List<AccessGrantVO>
- POST `/admin/access/grants/batch` → count；body {subjectType:USER|GROUP|EVERYONE, subjectIds[], menuKeys[], cap:USE|VIEW|NONE, reason?, expireAt?(ISO)}
- POST `/admin/access/grants/{id}/revoke` → null
- GET `/admin/access/grants/by-menu/{menuKey}` → List<AccessGrantVO>
- GET `/admin/access/approvers?scopeType&scopeId` → List<AccessApproverVO>
- POST `/admin/access/approvers` body {scopeType:GROUP|ZONE|ALL, scopeId, username, remark?}
- POST `/admin/access/approvers/batch` body {scopeType, scopeId, usernames[], remark?}
- DELETE `/admin/access/approvers/{id}` → null
- AccessGrantVO：{id, subjectType, subjectId, menuKey, cap, source, status, reason, requestedBy, approvedBy, effectiveFrom, expireAt, createTime, updateTime}
- AccessApproverVO：{id, scopeType, scopeId, username, enabled, remark}

### 5.7 /api/v1/admin（菜单 + 系统，canUse('SYSTEM')）
- POST `/admin/permissions/reload` → null
- POST `/admin/error-codes/reload` → null
- GET `/admin/menus` → List<MenuAdminVO>
- POST `/admin/menus` body MenuCreateDTO → null
- PUT `/admin/menus/{menuKey}` body MenuUpdateDTO → null
- DELETE `/admin/menus/{menuKey}` → null
- POST `/admin/routes/sync` body List<RouteSyncDTO> → count
- MenuAdminVO：{menuKey, menuName, sortOrder, parentKey, menuType, routeName, icon, enabled, visible, path, component, zone, ownerGroup}

### 5.8 /api/v1/admin/sessions（canUse('SYSTEM')）
- POST `/admin/sessions/{username}/revoke` → 新版本号

### 5.9 /api/v1/admin/login-attempts（canUse('SYSTEM')）
- GET `/admin/login-attempts` → List<LoginAttemptVO>（控制库全局表）
- POST `/admin/login-attempts/{username}/unlock` → boolean
- LoginAttemptVO：{username, failCount, lockedUntil, locked}

### 5.10 /api/v1/admin/audit-logs（canUse('SYSTEM')，只读）
- GET `/admin/audit-logs` → PageResult<AuditLogVO>；参数 username/action/server/traceId/from/to/page/size
- 审计表全局集中在控制库，SERVER 只是筛选维度不受当前 LPAR 影响；默认 size=20
- AuditLogVO：{id, traceId, username, action, target, server, ip, result, detail, createTime}

## 6. 审计日志（已确认）

- 审计表 = 控制库 audit_log；写接口不暴露，只有读
- 由路由显式调用 `audit_service.log(...)` 或提供便捷函数写入；对齐 Java AuditLogService 的异步落库
- 行为编码（ACTION）：SIGNON / REFRESH / SWITCH / LOGOUT / ACCESS_REQUEST_SUBMIT / ACCESS_REQUEST_CANCEL / ACCESS_REQUEST_APPROVE / ACCESS_REQUEST_REJECT / GRANT_BATCH / GRANT_REVOKE / APPROVER_ADD / APPROVER_REMOVE / MENU_CREATE / MENU_PERMISSION_CHANGE / MENU_DELETE / ROUTE_SYNC / PERMISSION_RELOAD / ERROR_CODE_RELOAD / SESSION_REVOKE / LOGIN_UNLOCK / EXPORT_EXCEL / EXPORT_PDF / IMPORT_EXCEL

## 7. 字段格式化（已确认）

- 时间：ISO-8601 字符串（`YYYY-MM-DDTHH:mm:ss`），对应 Java LocalDateTime（前后端已按此对齐）
- 金额/数量：Decimal 序列化为数字（Java BigDecimal 输出 number）
- 布尔：对应 Java Boolean（readFlag 等）
- 枚举值统一大写（USE/VIEW/NONE、ACTIVE/REVOKED、PENDING/APPROVED/REJECTED、GROUP/ZONE/ALL）

## 8. 状态流转（access_request，已确认）

- 状态：PENDING → APPROVED（生成 ACTIVE grant）/ REJECTED / CANCELLED
- 仅 PENDING 且本人可 cancel；approve/reject 均可带 note，reject 必填 note
- approve 生成 grant：SUBJECT_TYPE=USER, SUBJECT_ID=username, SOURCE=SELF, STATUS=ACTIVE, EFFECTIVE_FROM=now, EXPIRE_AT=now+expireDays；EXPIRE_DAYS 为空则永久
- 7 天冷却期：同一用户同一菜单在 APPROVED/REJECTED 决定后 7 天内禁止再次提交
- 兜底审批人不越位：APPROVER 只落 primary 归属组审批人，找不到时才落到 ZONE/ALL 兜底审批人