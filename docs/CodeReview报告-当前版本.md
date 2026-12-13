# iOpsDesk Python 代码审查报告（当前版本）

> 审查日期：2026-12-13
> 审查范围：`backend/`（FastAPI + pyodbc/Db2 for i）、`web/`（Vue 3）、依赖清单、仓库文档。
> 审查方式：逐文件阅读关键链路（连接层、认证、LPAR 上下文、数据访问、监控告警、配置），
> 并结合本地测试、前端契约检查与生产构建验证。
> 说明：历史阶段（MySQL / `fake_mode` / SQLAlchemy）的旧报告已删除，本文只描述当前实现。

---

## 一、结论

当前代码已经统一为 **IBM i Db2 for i + pyodbc**，没有 MySQL 连接或访问路径。
本轮修复了 5 个代码问题和 2 类部署/文档问题，本地验证全部通过。

仍需在真实 IBM i 上完成的验证：ODBC 驱动与库权限、真实简名登录、17 张表、就绪探针、
多 LPAR 切换。按《IBM-i冒烟测试清单》执行即可。

---

## 二、发现与修复

| # | 严重度 | 问题 | 位置 | 修复 |
| --- | --- | --- | --- | --- |
| 1 | 高 | `rowcount` 在连接上下文退出、游标已关闭后才被读取。pyodbc 游标关闭后该属性不可靠，多处更新/删除的返回值会受影响 | `app/db/db2.py` 的 `Cursor`；多个 repo/service 调用点 | `Cursor.close()` 先缓存 `rowcount`，属性优先返回缓存值；所有调用点无需改动 |
| 2 | 高 | 事务 `commit()` 失败时，连接仍被当作健康连接归还池中，可能把坏连接借给下一个请求 | `app/db/db2.py` → `Connection.__exit__` | 提交失败即标记 broken、回滚并抛出；坏连接只关闭不回池 |
| 3 | 高 | 刷新令牌时，如果 token 里的 LPAR 已不在配置中，会静默改用默认 LPAR 重签令牌，等于无重新登录就换了机器 | `app/services/auth_service.py` → `refresh` | token 的 LPAR 必须仍在配置中，否则返回 401 |
| 4 | 中 | 新增审批人后，在事务外读取 `lastrowid`。连接已归还池，可能被其他线程复用 | `app/repo/access_data.py` → `create_approver` | 在 `with` 块内读取并保存 ID |
| 5 | 中 | Cookie 的 `max_age` 写死 30 分钟 / 7 天，与 `JWT_ACCESS_MINUTES` / `JWT_REFRESH_DAYS` 配置不一致 | `app/security/cookies.py` | `max_age` 改为从配置计算 |
| 6 | 中 | `uvicorn[standard]` 会拉 `uvloop`、`httptools`、`watchfiles` 等 C/Rust 扩展，IBM i PASE 上难以安装 | `backend/pyproject.toml`、`uv.lock` | 改为纯 Python `uvicorn`，锁文件已重新生成 |
| 7 | 中 | 多份文档仍描述 MySQL / `fake_mode` / SQLAlchemy / 旧端口与旧接口 | `docs/` | 删除过时文档，重写冒烟清单，修正部署手册与依赖说明 |

---

## 三、验证结果

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| 后端测试 | `uv run pytest -q` | ✅ 123 passed |
| 后端导入 | `uv run python -c "import app.main"` | ✅ OK |
| 前端契约 | `npm run check` | ✅ i18n 375 key、23 条路由 |
| 前端单测 | `npm test` | ✅ 21 passed |
| 前端构建 | `npm run build` | ✅ 构建成功 |

前端构建的非阻塞提示：`vendor` 与 `vendor-vue` 存在循环 chunk；echarts/editor/element 三个 vendor chunk 超过 500 kB。
不影响部署，后续可调整 `manualChunks` 优化首屏体积。

---

## 四、当前架构确认

- **单一数据源**：所有数据访问都走 `app/db/db2.py` 的 pyodbc 连接池；没有 ORM、没有 MySQL 分支。
- **SQL 方言**：分页统一用 `OFFSET ... ROWS FETCH NEXT ... ROWS ONLY` / `FETCH FIRST n ROWS ONLY`，
  由 `app/db/sql.py` 编译；命名参数统一转成 ODBC `?`。
- **LPAR 隔离**：控制表固定在默认 LPAR；业务表按 `server` 上下文路由；缓存键带 server 前缀。
- **认证**：IBM i 简名 + 口令由目标 LPAR 的 ODBC 连接校验；令牌只进 HttpOnly Cookie；
  一个会话只属于一台 LPAR，切换必须重新登录。
- **进程模型**：单 worker。权限缓存、告警线程、SSE 总线都在进程内，多 worker 会不一致。

---

## 五、遗留风险与建议

| 风险 | 影响 | 建议 |
| --- | --- | --- |
| `pydantic-core` 是 Rust 扩展 | IBM i 上若没有匹配 wheel，pip 安装会失败 | 优先使用 IBM i OSS 仓库预编译包；否则准备 Rust 工具链并在目标机实测 |
| 本地测试不连真实 Db2 | SQL 语法、CCSID、时间类型等只能靠真机验证 | 每次发布按冒烟清单跑一遍；有条件时增加目标机集成测试 |
| 单 worker 硬约束 | 无法水平扩展；进程重启期间 SSE/后台任务中断 | 保持 `--workers 1`；若要多实例，需先把缓存、告警、SSE 改为共享存储 |
| 登出后 access token 仍有效至过期 | 最长 30 分钟的窗口 | 已通过强制下线（token version）覆盖高风险场景；如需即时失效可加黑名单 |
| 监控告警状态只在内存 | 重启后冷却计时重置 | 当前可接受；如需精确去重可落库 |

---

## 六、发布建议

**可以进入 IBM i 部署验证阶段。** 本地代码质量、依赖与文档已一致；最终是否能“完全真实部署”
取决于目标机的 ODBC 驱动、`pydantic-core` 安装方式、库权限与真实口令校验，这些必须在
IBM i 上按《IBM-i冒烟测试清单》确认。
