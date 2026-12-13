# iOpsDesk-Python 三方复审报告

> 审查视角：项目经理（交付/风险/运维）、Python 工程师（并发/事务/安全/可维护性）、IBM i 工程师（Db2/ODBC/SQL/部署）。
> 审查日期：2026-12-13。
> 审查范围：后端 `backend/app` 全模块 + 前端 `web/src` 核心链路 + 文档与配置。

## 一、三方结论摘要

- 代码整体结构清晰，分层稳定，认证、权限、缓存、双数据源路由的主链路可运行。
- 后端测试：`pytest -q` **119 passed**；前端：`npm run build` 通过（仅 chunk 体积警告）；`import app.main` 正常。
- 主要风险不在功能正确性，而在**真实 IBM i 环境未验证**、**生产配置未收口**、**单进程部署约束**。
- 未发现阻断性高危缺陷；剩余问题以低/中优先级改进为主。

## 二、项目经理视角

### 2.1 交付就绪度

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| 单 LPAR 会话语义 | ✅ | 切换 LPAR = 重新登录，已移除 switch/reissue |
| 告警投递 | ✅ | 只写触发告警的 LPAR；无接收人时兜底管理员 |
| 通知已读同步 | ✅ | 已去掉跨库同步，避免额外复杂度 |
| 登录失败锁定 | ✅ | 按 `(SERVER, USERNAME)` 计数 |
| 真实 IBM i 验证 | ⚠️ | 本机无 IBM i/Db2/pyodbc，DDL 与流程未实测 |
| 生产配置 | ⚠️ | `.env.example` 仍为占位值；`AS400_SERVER_HOSTS` 默认 localhost |

### 2.2 主要风险

1. **环境风险**：真实 Db2 for i、ODBC 驱动、库表 DDL 尚未在目标环境验证。
2. **部署风险**：后端必须单 worker 运行；缓存、告警线程、SSE 都在进程内。
3. **迁移风险**：已有库若建过旧 `LOGIN_ATTEMPT` 表，需要重建或 `ALTER` 增加 `SERVER` 列。
4. **运维风险**：`COOKIE_SECURE`、CORS、JWT 密钥、数据库账号必须按生产环境收口。

### 2.3 建议行动

- 先按 `docs/IBM-i冒烟测试清单.md` §7 在真实环境执行切换重登与按 LPAR 锁定验证。
- 完成生产配置收口后再上线。
- 保留 `test_dsh.md` 为未跟踪文件，不提交。

## 三、Python 工程师视角

### 3.1 已确认的优点

- 认证链路完整：JWT 双 Token、kid 轮换、令牌版本、refresh 黑名单、HttpOnly Cookie。
- 权限求值内核规则集中，缓存键带 server 前缀，避免 LPAR 串味。
- 授权 upsert 三态返回，审批通过与状态更新在同一事务。
- SQL 全部参数化，无字符串拼接。
- 前端登录态以服务端为准，路由守卫 fail-closed。

### 3.2 仍需关注

| 优先级 | 问题 | 位置 | 说明 |
| --- | --- | --- | --- |
| 中 | SSE 每连接轮询数据库 | `notifications.py` | 连接数上升后 DB 压力增加 |
| 中 | 分页逻辑重复 | `orders/inventory/notifications/access/admin` | 建议抽 `core/pagination.py` |
| 低 | JWT 无 `iss/aud/nbf` | `security/jwt.py` | ✅ 已修复：签发与解析均带 `iss`/`aud` |
| 低 | 默认分页 1000 | `useTablePage` | 首屏拉取量大 |
| 低 | 标签栏持久化无上限 | `tags` store | 长期使用可能增长 |
| 低 | i18n 检查噪音 | `check-i18n.mjs` | 178 个动态 key 提示 |

### 3.3 并发与事务

- `approve_request_and_upsert_grant` 已将 grant upsert 与 request 状态更新放在同一连接/事务中。
- `insert_request` 使用原子 `INSERT ... WHERE NOT EXISTS` 去重 PENDING。
- 连接池最大 8，单 worker 约束下可接受；多 worker 会破坏缓存与后台线程一致性。

## 四、IBM i 工程师视角

### 4.1 已确认的优点

- 数据访问全部走 Db2 for i，ODBC 参数使用关键字传入，避免口令分隔符问题。
- `SET SCHEMA` 库名经过正则校验，防止配置错误变成 SQL。
- 连接池有探活与释放逻辑，适合跨夜闲置场景。
- `IDENTITY_VAL_LOCAL()` 用于取自增主键，符合 Db2 for i 习惯。
- SQL 分页使用 `OFFSET ... ROWS FETCH NEXT ... ROWS ONLY`。

### 4.2 仍需关注

| 优先级 | 问题 | 位置 | 说明 |
| --- | --- | --- | --- |
| 中 | 真实 DDL 未验证 | `docs/sql/ibmi-iopsdesk-ddl.sql` | 需在现场按 Db2 for i 执行 |
| 中 | `lastrowid` 依赖 identity 列 | `db/db2.py` | 若表无 identity 列，返回可能为 0 |
| 低 | `_norm` 空值回落硬编码 `US400CND` | `as400_servers.py` | ✅ 已修复：回落到配置的默认 LPAR |
| 低 | 单例配置不可热更新 | `get_as400_servers()` | 修改 LPAR 配置需重启 |
| 低 | 连接池无获取超时 | `db/db2.py` | 高并发下可能阻塞 |

### 4.3 部署检查

- 安装驱动：`yum install ibm-iaccess python3-pyodbc`
- 虚拟环境使用 `--system-site-packages`
- 每台 LPAR 的库名、主机、RDB 必须在 `.env` 中正确配置
- 控制表固定在默认 LPAR 库中

## 五、已修复问题记录

| 编号 | 问题 | 状态 |
| --- | --- | --- |
| M1 | 权限申请缺少待审批去重 | ✅ 已修复 |
| M2 | 审批授权与状态更新非同一事务 | ✅ 已修复 |
| M1（全面审查） | `REVOKED_TOKEN` 永不清扫 | ✅ 已修复 |
| M2（全面审查） | 重复申请校验非原子 | ✅ 已修复 |

## 六、结论

项目代码质量良好，主链路完整，测试通过。但在真实 IBM i 环境验证、生产配置收口、单 worker 部署约束明确之前，**不建议直接上线**。建议完成真实环境冒烟测试后再发布。
