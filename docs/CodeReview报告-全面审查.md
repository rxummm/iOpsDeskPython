# iOpsDesk-Python 全量代码审查报告

| 项目 | 内容 |
| --- | --- |
| 审查对象 | `backend/`（FastAPI + SQLAlchemy 双数据源）+ `web/`（Vue 3 + Element Plus） |
| 代码规模 | 后端 `app` 6,309 行 / `tests` 686 行；前端 `src` 7,896 行、20 个视图、23 条路由 |
| 审查日期 | 2026-12-02 |
| 审查方式 | 逐文件静态阅读（认证、鉴权、权限求值、双数据源路由、审批事务、通知/SSE、监控告警、导入导出、前端路由守卫/拦截器/状态管理），并实际执行现有测试与契约检查 |
| 是否改动代码 | 否（仅新增本文档） |

**实际执行的验证**

| 命令 | 结果 |
| --- | --- |
| `uv run ... pytest -q`（backend） | ✅ 66 passed |
| `npm test`（web，vitest） | ✅ 6 个测试文件 / 21 个用例通过 |
| `npm run check`（i18n + 路由契约） | ✅ 通过（另提示 178 个 key 未被静态引用，仅为噪音） |

> 说明：测试全部通过不代表下述问题不存在——现有测试集中在纯函数与工具层（缓存、清洗、配置、导出序列化、composable），没有覆盖任何 HTTP 路由、数据库事务和前端页面交互。

---

## 一、结论摘要

整体工程质量**良好且高于同规模项目平均水平**：分层清晰（api / services / repo / db / core），认证链路完整，权限求值内核设计严谨，SQL 全部参数化，前端对 401、路由守卫、LPAR 切换失败等边界处理比较到位。与 Java 原版的行为契约（信封、分页、错误码、状态流转）对齐度高。

但本次全量审查发现了 **6 个高优先级缺陷**，其中 3 个会直接造成功能不可用或数据不一致，1 个与安全相关（权限变更最长 5 分钟不生效）：

1. **PDF 导出必然 500**：代码 `import reportlab`，但 `pyproject.toml` / `uv.lock` 中都没有该依赖。
2. **审计日志时间下界筛选静默失效**：前端传 `from`，后端参数名是 `from_`。
3. **审计日志 TRACE_ID 恒为空**：中间件生成的 traceId 没有写回请求上下文，审计只读请求头；前端也不发送该头。
4. **审批/申请在业务事务之外写通知**：通知失败会把已成功的审批变成 500。
5. **菜单增删改后不失效权限缓存**：删除菜单后最长 5 分钟内旧权限仍可通过 `require_can_use` 校验（安全相关）。
6. **`async def` 路由里做同步阻塞 I/O**：Excel 导入会阻塞整个事件循环；SSE 生成器每 15 秒同步查库同样阻塞。

**发布建议**：当前代码适合作为 `fake_mode` 联调/演示环境交付；在修复 H1–H6、并补上"真实 AS400 登录校验尚未实现"这一阻塞项之前，不建议投产。多 worker / 多实例部署会破坏多处进程内状态（见第八节），上线前必须显式选择"单 worker"或改为共享存储。

---

## 二、问题总览

| 编号 | 严重度 | 模块 | 问题 | 影响 |
| --- | --- | --- | --- | --- |
| H1 | 高 | orders | PDF 导出依赖 `reportlab` 未声明 | 接口 500，功能完全不可用 |
| H2 | 高 | admin / web | 审计时间筛选参数名 `from_` ↔ `from` 不匹配 | 时间下界被忽略，导出/查询结果错误且无报错 |
| H3 | 高 | trace / audit | traceId 未进入请求上下文，审计只读请求头 | 审计无法与访问日志/响应头关联，排障链路断裂 |
| H4 | 高 | access | 通知写入在审批事务之外 | 已提交的审批因通知失败返回 500；重试造成重复授权/重复通知 |
| H5 | 高 | admin | 菜单 CRUD 后不清理 `MENUS_CACHE` / `EFFECTIVE_ACCESS_CACHE` | 删菜单后最长 5 分钟仍可调用其接口；新菜单/权限最长 5 分钟不生效 |
| H6 | 高 | orders / notifications | `async def` 中执行同步阻塞操作 | Excel 导入期间整站请求被阻塞；SSE 连接多时事件循环抖动 |
| M1 | 中 | token_revocation | `cleanup_expired` 从未被调用 | `REVOKED_TOKEN` 表无界增长，与注释承诺不符 |
| M2 | 中 | access | 重复申请校验非原子（无唯一约束/锁） | 并发下仍可产生多条 PENDING |
| M3 | 中 | access | 审批人判定未实现"GROUP 优先、ZONE/ALL 仅兜底" | 兜底审批人可越位处理本应由归属组审批的申请 |
| M4 | 中 | orders | 导入单行状态非法直接抛 400 | 与"全量预校验 + 错误行清单"设计不一致，一次只暴露一行错误 |
| M5 | 中 | orders | 导入/导出无体积与行数上限 | 大文件全量入内存；导出无 LIMIT 可打满内存/连接 |
| M6 | 中 | access | 列表 VO 逐行查菜单（N+1） | 收件箱 20 行 = 20 次额外 DB 查询 |
| M7 | 中 | admin | 批量授权逐条 upsert、无整体事务 | 中途失败留下部分写入，且不触发缓存失效 |
| M8 | 中 | admin | 删除菜单与级联删授权分属两个事务 | 第二步失败留下孤儿授权 |
| M9 | 中 | ci/工程化 | `.env.example` 首行 `[TEMPLATE]` 不是合法 dotenv | 按 README `cp` 后可能出现解析告警/异常 |
| M10 | 中 | admin | Pydantic v2 中仍用 `.dict()` | 已弃用，未来升级会失败 |
| M11 | 中 | orders/inventory | 金额用 `float` 接收后转 `Decimal` | 金额精度风险（`str(float)` 二次转换） |
| M12 | 中 | core/handler | 校验错误直接把 `exc.errors()` 放入 JSON | 含 `ctx` 异常对象时可能序列化失败 → 500 |
| M13 | 中 | main | 已弃用的 `on_event`；无 shutdown 钩子 | 连接池未释放、审计线程池未 drain、后台线程无停止信号 |
| L1 | 低 | 多模块 | 死代码/占位函数 | 阅读成本与误导 |
| L2 | 低 | db/as400_servers | `_norm("")` 回落默认值导致 `contains("")` 为真 | 空/空白 server 参数可能被当作合法 |
| L3 | 低 | 多模块 | 分页与状态校验重复实现且规则不一致 | 维护成本，行为不统一 |
| L4 | 低 | serde/audit | 两套时间格式化实现 | 微秒/格式不一致 |
| L5 | 低 | core/cache | `TTLCache` 淘汰按插入序；加载在锁外 | 可能挤掉热点；并发重复加载（cache stampede） |
| L6 | 低 | core/cache | `CountAtCache` 无清理机制 | 高基数 key（伪造 XFF）下内存增长 |
| L7 | 低 | security/jwt | 无 `iss`/`aud`/`nbf`；刷新无重放检测 | 防御纵深不足（当前可接受） |
| L8 | 低 | access | 申请 VO 的 `level` 是"查看者"的级别而非申请人的 | 语义易误解 |
| L9 | 低 | web/router | GROUP 路由每次导航都 `fetchMenus` | 每次页面切换多一次 RTT |
| L10 | 低 | web | `useTablePage` 默认 `size=1000` | 多数列表首屏拉 1000 行 |
| L11 | 低 | web/tags | 访问标签持久化无上限 | localStorage 无界增长 |
| L12 | 低 | web/orders | 手写 `response?.data` 解包 | 与 `unwrap()` 风格不一致 |
| L13 | 低 | auth/servers | 切换 LPAR 不撤销旧 refreshToken | 同一用户可同时持有两套有效 refresh |
| L14 | 低 | web/i18n | 178 个"未静态引用"提示 | 检查输出噪音，真问题容易被淹没 |

---

## 三、高危问题详述

### H1. PDF 导出依赖缺失（`reportlab`）

**位置**：`backend/app/api/v1/orders.py` → `export_pdf`（`from reportlab...` 为函数内导入）；`backend/pyproject.toml`、`backend/uv.lock`。

**现象**：依赖清单只有 fastapi / pydantic / pydantic-settings / uvicorn / sqlalchemy / pymysql / pyjwt / cachetools / openpyxl。已核验 `uv.lock` 中 `reportlab` 出现 0 次。

**影响**：`GET /api/v1/orders/export/pdf` 抛 `ModuleNotFoundError`，被兜底异常处理器转成 500 + `INTERNAL_ERROR`。前端"导出 PDF"按钮 100% 失败，且错误文案无法提示真正原因（本地 `python -c "import reportlab"` 之外的环境尤其隐蔽）。

**附带问题**（同一函数）：
- 表格字体固定 `Helvetica`，中文客户名/备注会渲染为空白或方块，需注册 CJK 字体（`STSong-Light` / 思源黑体）；
- 备注列直接塞入 `remark_html` 原始 HTML 字符串，PDF 中会显示 `<p>...</p>` 标签，应走 `sanitize_html` + 纯文本化（`html.unescape` + 去标签）。

**建议**：把 `reportlab>=4`（或换 `fpdf2`/`weasyprint`）加入 `pyproject.toml` 并 `uv lock`；导出前对备注做纯文本化；增加一条"导出 PDF 能生成非空字节流"的冒烟测试。

---

### H2. 审计日志时间下界筛选静默失效

**位置**：`backend/app/api/v1/admin.py` → `list_audit_logs` / `export_audit_logs` 形参 `from_: str | None`；`web/src/views/AuditLog.vue` → `defaultParams: () => ({ ..., from: '', to: '' })`。

**现象**：FastAPI 未给 `from_` 声明 `alias`，对外查询参数名就是字面量 `from_`；前端实际发送的是 `from`。结果是 `to` 生效、`from` 被忽略。前端没有做任何告警，用户以为筛了"最近 7 天"，实际拿到全量。

**影响**：审计查询/导出的结果集偏大，导出接口尤其严重（最多 1 万行），既影响性能，也可能让审计结论失真。

**建议**：后端改为 `from_: str | None = Query(None, alias="from")`，或前端改传 `from_`；并在契约文档与测试里固定参数名（`test_audit_export` 目前直接以关键字 `from_=` 调用函数，绕过了 HTTP 层，因此测试没发现）。

---

### H3. 审计 TRACE_ID 恒为空，trace 链路断裂

**位置**：`backend/app/core/trace.py`、`backend/app/services/audit_service.py`（`log_request` 中 `request.headers.get("X-Trace-Id")`）。

**现象**：`TraceMiddleware` 生成 `trace_id = uuid4().hex` 后只写入**响应头**，既没有 `request.state.trace_id = trace_id`，也没有向下游注入请求头。而 `audit_service` 只从请求头取 `X-Trace-Id`；前端 `web/src/api/request.js` 从不发送该头。因此所有审计记录的 `TRACE_ID` 都是空串。

**影响**：
- 前端 5xx 提示里展示的 `[trace: xxxxxxxx]` 无法在审计表/日志中检索；
- `audit-log` 的 `traceId` 过滤条件永远查不到数据；
- 排障时无法把"用户看到的报错"与"服务端审计/异常日志"关联起来。

**建议**：`TraceMiddleware` 里 `request.state.trace_id = trace_id`，并把它写进 `request.scope["headers"]`（或直接在 `log_request` 优先读 `request.state.trace_id`）；同时让 `logging` 的 formatter 输出 traceId，形成可检索链路。

---

### H4. 审批/申请在业务事务之外写通知

**位置**：`backend/app/api/v1/access.py` → `approve_request`（`repo.approve_request_and_upsert_grant(...)` 之后 `bd.insert_notification(...)`）、`reject_request`；`backend/app/repo/access_data.py` → `insert_request`（插入后立刻写通知）。

**现象**：审批的"授权 upsert + 申请状态更新"已经正确地放进同一事务（这点值得肯定），但紧接着的 `insert_notification` 是一个**独立连接、独立事务**的写操作，且没有 try/except。

**影响**：
- 通知表所在 LPAR 库瞬时不可用 / 表结构异常时，审批已提交却返回 500，前端提示失败，用户重试 → 第二次进入"该申请已处理"分支，体验与数据观感错乱；
- `insert_request` 同理：申请已创建，接口却报错，用户重复提交，再叠加 M2 的非原子校验，容易堆出多条 PENDING；
- 反向也成立：通知已写入并触发 SSE，但后续审计写失败（虽有 try）时提示与事实不一致。

**建议**：通知落库改为"尽力而为"——`try/except` 记录日志后不改变主流程返回值；或把通知写入并入同一事务（需要同一数据源连接，收益更彻底）。同时在 `insert_request` 中采用同样策略。

---

### H5. 菜单 CRUD 后不失效菜单/权限缓存（安全相关）

**位置**：`backend/app/api/v1/admin.py` → `create_menu` / `update_menu` / `delete_menu` / `sync_routes`；`backend/app/core/namespace.py`（`MENUS_CACHE` TTL 300s、`EFFECTIVE_ACCESS_CACHE` TTL 300s）。

**现象**：只有 `POST /admin/permissions/reload` 会 `MENUS_CACHE.clear()` + `EFFECTIVE_ACCESS_CACHE.clear()`。菜单增删改之后没有任何失效动作。而 `AccessEvaluator.evaluate` 使用缓存的菜单快照，`require_can_use` 依赖求值结果：

- **删除菜单**：`delete_menu` 删掉菜单行与授权行，但求值缓存里该 menuKey 的 level 仍在 → 最长 5 分钟内 `require_can_use("XXX")` 依然放行，`menuKey` 对应的业务接口仍可被调用（树不展示，但接口可打）。
- **新增菜单**：菜单树走 `select_all_menus()`（不读缓存）会立刻出现，但求值器缓存里没有该 key → 新菜单 level=0，最长 5 分钟对所有人不可见，管理员会误判"创建失败"。
- **修改 zone/ownerGroup**：影响 OPS 区直授过滤与审批人判定，同样延迟 5 分钟。

**影响**：权限收紧的生效延迟是安全问题（撤销访问的预期是"立即"），权限放宽的延迟是运维体验问题。

**建议**：在所有菜单写操作成功后统一调用一个 `invalidate_menu_caches()`（`MENUS_CACHE.clear()` + `EFFECTIVE_ACCESS_CACHE.clear()`），与 `revoke_grant` 的做法保持一致；`delete_menu` 还应确保级联删授权与缓存失效在同一成功路径上。

---

### H6. `async def` 路由中执行同步阻塞 I/O

**位置一**：`backend/app/api/v1/orders.py` → `import_excel`（`async def`），内部 `workbook = openpyxl.load_workbook(...)`、随后同步 `repo.insert_order(...)` 逐行写库。
**位置二**：`backend/app/api/v1/notifications.py` → `notification_stream`（`async def` + 异步生成器），在超时分支里调用同步的 `_count_unread_safe()` → `repo.count_notifications()`（SQLAlchemy 同步查询）。

**现象**：FastAPI 中 `async def` 路由直接跑在事件循环线程上，任何阻塞调用都会卡住**所有**请求（包括健康检查）。同步 `def` 路由则会被扔进 AnyIO 线程池，反而是安全的。

**影响**：
- 导入一个几千行的 Excel（解析 + 逐行 INSERT）期间，整个服务会失去响应；
- 每个 SSE 连接每 15 秒做一次同步 DB 查询，连接数上升后事件循环周期性抖动，长连接越多越明显。

**建议**：`import_excel` 改为 `def`（让 FastAPI 用线程池），或 `await run_in_threadpool(...)` 包裹解析与写库；SSE 里改为 `await run_in_threadpool(_count_unread_safe, user.username)`，或干脆只推"脏标记"，由前端轮询未读数。

---

## 四、中危问题

### M1. `REVOKED_TOKEN` 永不清扫
`TokenRevocationService.cleanup_expired()` 只有定义，全项目无调用点（已全库搜索确认），`main.py` 也没有调度。文件头注释写着"条目按令牌自身过期时间清理，避免无界增长"，与实际行为不符。登出/刷新轮换频繁时该表会持续增长。
**建议**：复用现有的后台线程模式，在 `_start_grant_expire_cleanup` 中顺带按天调用 `cleanup_expired()`；或加一条启动时的清理。

### M2. 重复申请校验非原子
`submit_request` 先 `has_pending_request()` 再 `insert_request()`，两步之间无锁、无唯一约束。并发双击/多标签页仍可产生多条 PENDING（这正是上一版审查 M1 想解决的问题，当前只做到"查询去重"）。
**建议**：对 `(USERNAME, MENU_KEY, STATUS)` 无法直接建唯一索引时可改用"插入前 `SELECT ... FOR UPDATE`"或应用层幂等键；至少在前端提交按钮上加 loading 防抖。

### M3. 审批人判定与设计契约不一致
`access.py::_is_approver_for` 和 `access_data.py::page_pending_for_approver` 的 SQL 语义是"GROUP / ZONE / ALL 任一命中即可"。而 `CONFIRMED_CONTRACT.md` §8 明确要求"APPROVER 只落 primary 归属组审批人，找不到时才落到 ZONE/ALL 兜底审批人"。当前实现让全局兜底审批人可以处理所有申请，归属组审批人的优先权形同虚设；同时 `_is_approver_for` 与收件箱查询是两套独立 SQL，逻辑重复、容易再次跑偏。
**建议**：抽出一个 `resolve_approver_scope(menu_key)`，先查 GROUP，再 ZONE，最后 ALL，判定与收件箱共用同一实现。

### M4. 导入遇到非法状态直接中断
`import_excel` 的循环里对 `status_raw` 调用 `_validate_status`，该函数**抛** `BusinessException` 而不是返回错误项。因此只要有一行状态写错，整个请求立刻 400，前面的 `errors` 列表也丢失，用户无法一次看全所有问题行。
**建议**：循环内 `try: status = _validate_status(...) except BusinessException: errors.append({row, field:"status", ...}); continue`。

### M5. 导入/导出缺少体积与行数上限
- `import_excel`：`await file.read()` 全量读入内存后交给 openpyxl，没有文件大小、行数、sheet 数量限制；一个超大 xlsx 足以打爆进程内存。
- `export_excel` / `export_pdf`：`query_orders_for_export` 无 `LIMIT`，全表加载。审计导出至少有 1 万行上限，订单导出没有。
**建议**：上传限制（例如 5 MB / 5000 行）并在超限时返回明确业务错误；订单导出加上限（或流式写出）。

### M6. 访问申请列表的 N+1 查询
`_to_request_vo` 对**每一行**调用 `find_menu_by_key(row.menu_key)`（一次 DB 往返），并调用 `evaluator.evaluate`（有缓存）。`/requests/mine`、`/requests/inbox` 默认 20 行 → 每次列表多 20 次查询。
**建议**：列表前一次性 `select_all_menus()` 建 `menu_by_key`，VO 从字典取；`evaluate` 在循环内只算一次并复用。

### M7. 批量授权逐条 upsert 且无整体事务
`batch_grants` 在双重循环里对每个组合调用 `repo.upsert_grant`（每次都新开连接、独立提交）。500 个组合 = 500 次连接获取 + 提交；中途 `_validate_grant` 抛错时前面的组合已提交，且不会执行 `evict_all()`，导致"库里有授权、内存里没生效"。
**建议**：先对全部 `(subject, menu)` 做校验再写；写入使用单连接单事务；把 `evict_all()` 放进 `finally`。

### M8. 删除菜单与级联删授权分属两个事务
`delete_menu` 先 `DELETE` 菜单，再 `grant_related_to_menu(key)`。第二步失败会留下指向不存在菜单的授权行（求值时被忽略，但管理端列表会出现脏数据）。
**建议**：合并到一个事务（同一 `current_business_conn()` 连接）。

### M9. `.env.example` 首行不是合法 dotenv 语法
`backend/.env.example` 第一行是 `[TEMPLATE]`，而 README 指示 `cp .env.example .env`。python-dotenv 对无 `=` 的行通常只告警跳过，但在部分版本/严格解析下会抛解析错误，新同学首次启动就可能卡住。
**建议**：改为 `# ===== 模板...` 注释行。

### M10. Pydantic v2 仍使用 `.dict()`
`admin.py` 的 `create_menu` / `update_menu`（`payload.dict()`）在 Pydantic 2 中已弃用，会持续产生 `DeprecationWarning`，并在未来主版本移除。
**建议**：统一改 `model_dump()`。

### M11. 金额精度
`OrderCreatePayload.amount: float` → `Decimal(str(payload.amount))`。`str(0.1)` 没问题，但 `float` 本身就可能在解析 JSON 的 `1234567890123456.78` 时丢精度；`fmt_number` 又把 `Decimal` 转 `float` 输出。金额属于强一致场景，建议全链路 `Decimal`（Pydantic `condecimal` 或字符串入参），输出也保留 `Decimal` → `json` 用字符串/定点数字。

### M12. 校验错误响应的序列化风险
`handler.py` 的 `RequestValidationError` 分支把 `exc.errors()` 原样放进 `JSONResponse`。Pydantic v2 的 `errors()` 中 `ctx` 可能包含 `ValueError` 实例等不可 JSON 序列化对象，此时 `JSONResponse` 构造会抛 `TypeError`，最终被兜底处理器转成 500——把"参数错误"变成"服务端错误"。
**建议**：`jsonable_encoder(exc.errors())` 或只保留 `loc/msg/type`。

### M13. 生命周期管理
`@app.on_event("startup")` 已弃用（FastAPI 建议 `lifespan`）；同时**没有 shutdown 钩子**：`db/engines.dispose_all()` 定义了却从未被调用，审计线程池没有 `shutdown(wait=True)`，后台 daemon 线程没有停止信号。进程退出时连接池与队列中的审计记录会被直接丢弃。
**建议**：改为 `lifespan` 上下文，yield 后调用 `dispose_all()`、`_executor.shutdown(wait=True)`，并给两个后台循环传入 `threading.Event` 作为停止信号。

---

## 五、低危与改进项

- **L1 死代码**：`security/cookies.py::_wrap_secure`（空函数）；`security/jwt.py::verify_and_get`（原样返回入参，且 docstring 声称"验证并解析"，实际什么都没做，容易误导）；`db/engines.py::dispose_all` 末尾的 `from app.db import engines as _self` 无任何作用；`db/as400_servers.py` 的 `get_default_server()` 与 `default_server` 属性重复；`core/text.py::upper_or_original_empty` 只是 `upper_or_empty` 的别名。
- **L2 `_norm` 语义**：`As400Servers._norm(None/"")` 返回 `"US400CND"`，导致 `contains("")`、`contains("   ")` 为真。当前调用点都先判断了空值，但这是"空值等于默认值"的隐式约定，建议 `contains` 里先 `if not server: return False`。
- **L3 重复实现**：`_pagination` / `_validate_status` / `_page_result` 在 `orders`、`inventory`、`notifications`、`access`、`admin` 各写一份，且规则不完全一致（`size=0` 在 orders 里回落默认值，在 access 里也被静默修正，而 `size>1000` 一个报错一个静默）。建议抽 `core/pagination.py`。
- **L4 时间格式化两套**：`core/serde.fmt_datetime` 用 `strftime("%Y-%m-%dT%H:%M:%S")`；`AuditService._fmt` 用 `str(value).replace(" ", "T")[:19]`（会截断微秒、依赖 DB 返回 `datetime`）。建议审计也走 `fmt_datetime`。
- **L5 `TTLCache`**：① 淘汰是"按键插入顺序"，不是 LRU，也不是"先淘汰已过期"，高基数 key 时可能把热点挤掉；② `get()` 在锁外执行 loader，并发下同一 key 会被重复加载（缓存击穿）。当前缓存对象以用户/菜单维度、基数可控，风险可接受，建议在注释中写明。
- **L6 `CountAtCache` 无回收**：每个不同 key 永久保留一条。`forwarded-header` 模式下攻击者可伪造不同 `X-Forwarded-For` 制造大量 key（`trusted-proxies` 已缓解，但不能消除）。建议加"最近最少使用 + 容量上限"或定期清理过期项。
- **L7 JWT 纵深**：无 `iss`/`aud`/`nbf`；refresh 轮换只靠 jti 黑名单，没有"旧 token 被重放"的检测（若攻击者先于用户刷新，用户端只是被登出，不会告警）。当前单租户内可接受。
- **L8 `AccessRequestVO.level` 语义**：`_to_request_vo(row, user)` 里的 `level` 是**当前查看者**对 `row.menu_key` 的级别，而非申请人级别。收件箱里展示"该用户当前是 level 1/2"会误导审批人。建议改名或明确文档语义。
- **L9 前端 GROUP 路由重复拉取**：`router.beforeEach` 对每条 `accessLevel: 'GROUP'` 路由都 `await menuStore.fetchMenus()`，每次页面切换多一次 RTT。建议用后端下发的 `version`/`ETag` 做条件请求，或仅在 `loggedIn` 变化 / LPAR 切换 / 权限变更事件后刷新。
- **L10 前端默认分页 1000**：`useTablePage` 的 `defaultSize = 1000`，`AuditLog` 还显式写了 `defaultSize: 1000`。首屏拉 1000 行对审计/订单这种重表不友好。建议默认 20/50，用户主动切换大页。
- **L11 标签栏持久化无上限**：`tags` store 把 `visitedViews` 全量写入 `localStorage`，长期使用会无界增长（虽有 `keep-alive` 上限 20，但持久化列表没有）。建议最多保留 N 条。
- **L12 解包风格不统一**：`Orders.vue::loadStats` 用 `Array.isArray(response?.data)`，其它页面用 `unwrap()`；`AccessManage` 混用 `unwrap` / `unwrapList`。统一后可读性更好。
- **L13 LPAR 切换不撤销旧 refreshToken**：`switch_server` 重新签发访问令牌，但旧 refreshToken 仍在有效期内（未 revoke）。同一账号可同时持有"旧 LPAR"与"新 LPAR"两套 refresh；登出只撤销当前 cookie 里的 jti。
- **L14 i18n 检查噪音**：`check-i18n.mjs` 每次输出 178 个"未被静态引用"的 key（`menu.*` 由 `t('menu.' + key)` 动态使用），属预期行为。建议加白名单前缀，只对真正的死文案告警。

---

## 六、安全专项

| 维度 | 结论 | 说明 |
| --- | --- | --- |
| SQL 注入 | ✅ 未发现 | 全部 `text(...)` 均使用绑定参数；动态拼接只出现在固定列名/占位符（`_GRANT_COLS`、`f":g{i}"`、`.format(cols=...)`），无用户输入拼接 |
| 认证 | ✅ 基本完备 | HttpOnly + SameSite=Strict Cookie；kid 多密钥轮换；启动强制校验密钥；令牌版本强制下线；refresh 轮换 + jti 黑名单；失败 5 次锁定 15 分钟 |
| 授权 | ⚠️ 有延迟 | 求值模型（EVERYONE/GROUP 叠加、个人精确行、NONE 强制封禁 + 子树封禁、向上继承、OPS 区只认 ADMIN 来源）实现严谨；但菜单变更不失效缓存（H5），且审批人优先级与契约不符（M3） |
| CSRF | ⚠️ 依赖 SameSite | 无 CSRF token。`SameSite=Strict` + 全部写操作为 POST/PUT/DELETE + CORS 白名单，风险较低；但同站子域被攻陷时仍可发起请求。生产建议再加 `Origin`/`Referer` 校验（`CORS_ALLOWED_ORIGINS` 已是现成配置） |
| XSS | ✅ 双重防线 | 后端 `HTMLParser` 白名单（禁 `script/iframe/form`、`on*`、`javascript:`、`url(`/`@import`/`expression`）+ 前端 `v-html` 前 DOMPurify。唯一 `v-html` 使用点在 `Orders.vue`，已清洗 |
| 密码存储 | ⚠️ 仅演示 | `fake_mode` 下 `FAKE_USER.PASSWORD` 明文比对（SQL 内比较）。仅用于模拟环境，投产前必须切换真实 AS400 的 `validateSignon`（当前抛 `NotImplementedError`） |
| 限流 | ⚠️ 单进程 | 双档（请求数/失败数）+ 可信代理链路解析，`forwarded-header` 模式强制要求 `trusted-proxies`（设计正确）。但计数在进程内存，多 worker 下额度被放大 N 倍（见第八节） |
| 审计 | ⚠️ 可篡改/不全 | 异步落库失败只记 warning（设计如此）；TRACE_ID 恒空（H3）；导出本身记 `EXPORT_AUDIT` 值得肯定。审计表无写入接口，只读，方向正确 |
| 敏感信息 | ✅ 未见泄露 | 令牌只进 Cookie 不回包体；通知 VO 不含 username；`SQLAlchemyError` 只记日志并返回通用文案；`.env` 被根 `.gitignore` 覆盖（已 `git check-ignore` 验证）。注意 `backend/.gitignore` 自身没有 `.env` 规则，只靠根级规则兜底 |

---

## 七、契约一致性核对（`CONFIRMED_CONTRACT.md` vs 实现）

| 契约条目 | 实现 | 结论 |
| --- | --- | --- |
| 信封 `{code,message,data}` + 业务码/HTTP 映射 | `core/response.py`、`core/handler.py` | ✅ 一致 |
| 分页 `{records,total,page,size}`、size ≤ 1000 | orders/inventory/notifications/access | ✅ 基本一致（access/notifications 的超限文案不同，见 L3） |
| 登录/切换/登出/刷新 | `auth.py`、`servers.py`、`auth_service` | ✅ 一致（切换额外做了"目标机用户存在且启用"校验，属增强） |
| 菜单匿名只返回 PUBLIC | `menu_service.get_menus` | ✅ 一致 |
| 可申请目录：WORK + MENU 叶子 + level<2 | `access_catalog` | ✅ 一致（叶子判定用 O(n²) 扫描，规模小可接受） |
| 审批：仅 PENDING 可处理、approve 生成 USER/SELF/USE/ACTIVE、reject 必填 note | `access.py`、`access_data.py` | ✅ 状态机一致；⚠️ 审批人优先级不一致（M3）；事务边界外的通知（H4） |
| 冷却期 7 天 | `recent_decided` + 配置 | ✅ 已配置化（比契约更好） |
| 审计查询参数 `username/action/server/traceId/from/to/page/size` | `admin.list_audit_logs` | ❌ `from` 实际不可用（H2） |
| 审计 `AuditLogVO.traceId` | `audit_service` | ❌ 恒为空（H3） |
| 订单 `GET /orders/stats` 支持 status 过滤 | `sum_orders_grouped` | ✅ 已修复（上一版报告 L1 的遗留问题已解决） |
| PDF 导出 | `export_pdf` | ❌ 依赖缺失（H1） |
| 权限键统一大写 | `_grant_base` / `access_data` | ✅ 已修复（上一版 L2 已落实） |
| 审批事务化 | `approve_request_and_upsert_grant` | ✅ 已修复（上一版 M2 已落实） |
| 待审批去重 | `has_pending_request` | ⚠️ 部分修复，非原子（M2） |

---

## 八、架构与部署风险（多 worker / 多实例）

当前设计在多处依赖**进程内状态**，`uvicorn --workers N`（N>1）或多副本部署会出现以下语义漂移，必须在部署文档中显式约束：

| 组件 | 单进程行为 | 多 worker 后果 |
| --- | --- | --- |
| `CountAtCache` 登录限流 | 全局限流 | 额度 × N；锁定仍由 DB 保证（`LOGIN_ATTEMPT`），可接受 |
| `TTLCache`（菜单/权限/用户组） | 写操作即时失效 | 只能失效当前 worker；其它 worker 最长 300s 脏数据（叠加 H5 更明显） |
| `NotificationBus`（SSE） | 落库即推送 | 只有写库所在 worker 的 SSE 连接会即时收到；其它连接退化为 15s 轮询 |
| `MonitorAlertService` 冷却表 | 同指标 30 分钟一次 | 每个 worker 各发一次 → 告警风暴（N 倍重复通知） |
| 后台线程（过期清理/告警） | 各跑一份 | 过期清理重复执行（幂等，无害）；告警重复（有害） |
| `TokenVersionService` 本地缓存 | 强制下线 ≤10s 生效 | 每个 worker 各自缓存，仍 ≤10s，可接受 |
| 连接池 | 5 个引擎 × (5+10) 连接 | 每 worker 一份；40 个 AnyIO 线程 > 单引擎 15 连接，高并发会排队 |

**建议**：要么明确"当前仅支持单 worker"并写入 README/部署脚本；要么把限流计数、告警冷却、通知广播迁到 Redis（或在引入 Redis 前用 DB 表做最小实现）。

---

## 九、健壮性与性能补充

- **同步路由 + 同步 SQLAlchemy**：除 H6 指出的两处外，其余路由均为 `def`，由线程池承载，与同步引擎匹配，方向正确。
- **连接池**：`pool_size=5, max_overflow=10, pool_pre_ping=True, pool_recycle=1800` 合理；但 AnyIO 默认线程池 40，单引擎上限 15，突发时会阻塞等待——可在压测后调 `pool_size` 或限制线程池。
- **审计写入串行化**：`ThreadPoolExecutor(max_workers=2)` + 无界队列，高峰期写审计成为隐含瓶颈，队列也无法在 shutdown 时 drain（M13）。建议加 `max_workers` 配置、队列长度监控与丢弃计数。
- **导出**：审计 ≤1 万行是好的保护；订单导出缺失同类限制（M5）。
- **SSE**：0.5s 超时轮询队列 + 15s 心跳，实现简单可用；但每连接 15s 一次 DB 查询（H6），连接数上升后需要改为推送未读数或使用共享广播。
- **`fmt_number`**：`Decimal → float` 在金额场景有精度损失（M11）；`int(value) if value.is_integer()` 对超大数会丢有效位。

---

## 十、值得保持的工程亮点

1. **权限求值内核**：EVERYONE/GROUP 叠加、个人行 `NONE` 强制封禁、封禁子树传播、向上继承、OPS 区仅接受 ADMIN 来源——规则集中、注释清晰、缓存键带 server 前缀避免 LPAR 串味。
2. **双数据源路由**：`contextvars` + `run_with` 的显式上下文恢复，切换逻辑只有一处；缓存键统一走 `server_cache_key`。
3. **认证边界处理**：`parse_access` 失败一律降级匿名而非抛错；强制下线走版本号（跨节点）；refresh 轮换 + jti 黑名单；登录限流区分"请求数/失败数"两档，避免 NAT 下的互相伤害，并在 `forwarded-header` 模式强制要求可信代理（防伪造）。
4. **审批事务化**：`approve_request_and_upsert_grant` 把授权 upsert 与状态更新合并，并用 `WHERE STATUS='PENDING'` 兜住并发，`rowcount=0` 抛错回滚——这是上一轮审查后最扎实的修复。
5. **授权 upsert 三态**：`INSERTED/UPDATED/UNCHANGED` + REVOKED 行复用，消除唯一键冲突与"白计数"。
6. **前端登录态唯一来源**：启动时先 `fetchMenus()` 再挂载、绝不从 localStorage 推断登录态；路由守卫 fail-closed；`refreshPromise` 单飞防刷新风暴；401 区分"匿名访问"与"会话过期"。
7. **LPAR 切换回滚**：先暂存旧状态，拉菜单失败即回滚并重取旧菜单，交互不中断。
8. **输入清洗纵深**：后端白名单 HTML 清洗 + 前端 DOMPurify 二次清洗；`useTablePage` 对 URL query 做白名单、标量收敛与长度截断（防 `?a[]=1` 与超长 URL）。
9. **参数化 SQL 与统一异常信封**：无一处字符串拼 SQL；错误码文案支持热加载；HTTP 状态与业务码映射与 Java 侧一致。

---

## 十一、建议修复顺序

| 顺序 | 事项 | 理由 |
| --- | --- | --- |
| 1 | H1 补 `reportlab` 依赖 + 中文字体 + 备注纯文本化 | 一行依赖缺失导致整条功能不可用，成本最低 |
| 2 | H2 `from` 参数别名 + 补 HTTP 层测试 | 契约错误，静默出错最难发现 |
| 3 | H3 traceId 写入 `request.state` 并用于审计/日志 | 打通排障链路，改动小 |
| 4 | H5 菜单写操作统一失效缓存 | 安全（权限收紧延迟）+ 运维体验 |
| 5 | H4 通知写入改为尽力而为 | 消除"已成功却报错/重复提交" |
| 6 | H6 导入与 SSE 去阻塞 | 单次导入就能拖垮整站 |
| 7 | M2/M3/M4/M7/M8 | 审批幂等与审批人语义、导入错误收集、批量授权事务 |
| 8 | M1/M5/M13 | 后台清理、体积上限、生命周期收尾 |
| 9 | L1/L3/L4/L10/L14 | 清理死代码、抽公共工具、降噪 |
| 10 | 多实例方案（Redis 或显式单 worker） | 上线前必须做出的架构决策 |

---

## 十二、本次审查未覆盖

- **数据库 schema 与索引**：未获取建表脚本，无法评估 `access_grant(SUBJECT_TYPE, SUBJECT_ID, MENU_KEY)` 唯一约束、通知表按 `USERNAME+READ_FLAG` 的索引、审计表按 `CREATE_TIME` 的索引是否合理。M2 的"加唯一约束"建议需先确认现有索引。
- **运行时行为验证**：未启动服务、未登录、未在浏览器中点击页面、未做接口联调与并发压测；所有结论均来自静态阅读 + 现有单元测试。
- **真实 AS400 模式**：`fake_mode=false` 分支（JTOpen、DB2 方言、`QSYS2` 查询）当前只有占位实现，未评审其可行性。
- **依赖安全与许可证**：未做 `pip-audit` / `npm audit`，未核对许可证兼容性。
- **部署与网关**：未审查 Nginx/反向代理配置、TLS、SSE 超时与缓冲设置；H6/SSE 的实际表现与网关配置强相关。

---

## 附录：模块审查清单（全部已阅读）

| 层 | 文件 | 关注点 |
| --- | --- | --- |
| 入口 | `app/main.py` | 中间件顺序、生命周期、后台线程 |
| 配置 | `core/config.py`、`.env.example` | JWT 校验、CORS 展开、新建配置项覆盖度 |
| 核心 | `core/{cache,errors,handler,response,serde,text,trace,namespace,notify_bus,htmlsanitizer,constants}.py` | 缓存语义、异常映射、序列化、trace、清洗 |
| 安全 | `security/{jwt,cookies,login_user}.py`、`middleware/auth.py` | 令牌、Cookie、匿名降级、server 上下文 |
| 数据源 | `db/{engines,server_context,as400_servers}.py`、`repo/business.py` | 引擎工厂、路由、事务 |
| 服务 | `services/{auth,guard,access_evaluator,menu,group_query,audit,login_rate_limiter,login_attempt_store,token_version,token_revocation,trusted_proxy,monitor_alerts}.py` | 认证、求值、审计、限流、告警 |
| 仓储 | `repo/{tables,access_data,business_data}.py` | SQL 参数化、upsert、过期过滤、通知 |
| 路由 | `api/v1/{auth,servers,menus,access,admin,orders,inventory,monitor,notifications,health}.py` | 权限守卫、状态机、导入导出、SSE |
| 前端 | `router/index.js`、`api/request.js`、`stores/*`、`utils/*`、`composables/useTablePage.js`、`views/{Orders,AccessManage,AuditLog}.vue`、`scripts/check-*.mjs` | 守卫、拦截器、状态、URL 同步、XSS、i18n/路由契约 |

---

*本报告仅陈述审查发现，未对仓库代码做任何修改。*

---

## 十三、本轮修复记录（基于当前 MySQL + fake_mode 环境）

> A1（真实 AS400 链路：validateSignon / QSYS2 / DB2 方言）按要求**暂缓**。
> 以下为在现有 MySQL 环境下已落地并通过验证的修复。

### 已修复

| 编号 | 修复方式 |
| --- | --- |
| H1 | `reportlab`、`tzdata`、`python-multipart` 加入依赖并更新 `uv.lock`；PDF 使用 reportlab 内置 CJK 字体 `STSong-Light`；备注列先转纯文本 |
| H2 | 审计查询/导出参数改为 `Annotated[str \| None, Query(alias="from")]`，前端 `from` 生效（OpenAPI 已确认参数名为 `from`） |
| H3 | `TraceMiddleware` 写入 `request.state.trace_id` 与 `scope`；审计与异常日志优先读 state |
| H4 | 审批/拒绝/提交申请的通知改为 `notify_best_effort`，通知失败不再影响主流程 |
| H5 | 新增 `_invalidate_menu_caches()`，菜单增删改、路由同步、权限重载统一失效菜单与求值缓存 |
| H6 | Excel 解析与写库移入 `run_in_threadpool`；SSE 未读数查询同样移入线程池 |
| M1 | 新增 `REVOKED_TOKEN_CLEANUP_SECONDS`，启动后台线程定期 `cleanup_expired()` |
| M2 | 改用 `INSERT ... SELECT ... WHERE NOT EXISTS` 原子插入 PENDING 申请 |
| M3 | 新增 `_approver_match_sql()`：GROUP 优先、ZONE 次之、ALL 仅兜底；收件箱与单条审批共用 |
| M4 | 导入时单行状态非法改为收集错误项，不再中断整批 |
| M5 | 导入文件大小/行数、导出行数全部配置化并强制上限；仓库层导出支持 `LIMIT` |
| M6 | 申请列表新增 `_RequestVoContext`，菜单与求值各取一次，消除逐行查库 |
| M7 | 批量授权改为"先全量校验 + 单事务 `upsert_grants_bulk` + finally 失效缓存" |
| M8 | 新增 `delete_menu_cascade()`，菜单与授权同一事务删除 |
| M9 | `.env.example` 首行改为注释，补全新配置项 |
| M10 | `payload.dict()` → `model_dump()` |
| M11 | 订单金额、库存数量/容量改用 `Decimal` 接收，去掉 `Decimal(str(float))` |
| M12 | 校验错误统一 `jsonable_encoder`，并兼容不可序列化的 `ctx` |
| M13 | `on_event` → `lifespan`；关闭时停止后台线程、`dispose_all()`、`shutdown_audit_executor()` |
| L1 | 删除 `_wrap_secure` / `verify_and_get` / `dispose_all` 中的无效导入 / 异常捕获占位 |
| L2 | `As400Servers.contains()` 显式拒绝空值 |
| L3 | 新增 `core/pagination.py`，orders/inventory/notifications/access/admin 统一分页规则 |
| L4 | 审计时间格式化改用 `fmt_datetime`，与其它接口一致 |
| L8 | 申请 VO 的 `level` / `banned` 改为申请人视角 |
| L10 | `useTablePage` 默认 `size=20`，审计页 50 |
| L11 | 访问标签最多保留 12 条 |
| L12 | `Orders.loadStats` 改用 `unwrap()` |
| L13 | 切换 LPAR 时吊销旧 refreshToken |
| L14 | i18n 检查纳入 `showError/showWarning` 的 fallbackKey，并排除动态 `menu.*` |
| A3 | 新增 `core/timeutil.py` 与 `DISPLAY_TIMEZONE`（默认 Asia/Shanghai）：库内 UTC、出口与审计/授权时间入参按展示时区转换 |
| A4 | 新增安全响应头中间件（nosniff / DENY / Referrer-Policy / Permissions-Policy / API `no-store`）；CSP 需由静态站点下发，已在代码注释中给出建议值 |
| A6 | 启动自检：控制库与默认业务库连通性、必需表缺失告警；新增 `/actuator/health/readiness` 就绪探针 |
| — | `sanitize_html` 加固：拦截协议相对地址 `//host`、含反斜杠的 `style` |

### 验证结果

- `uv run pytest -q`：**74 passed**
- `npm test`：**21 passed**；`npm run check`：i18n + 23 条路由契约通过
- `npm run build`：成功
- 真实 MySQL 只读冒烟：UTC→展示时区转换正确；带时间范围的审计查询生效（304 → 34）；审批人 SQL 与收件箱 SQL 可执行
- PDF：`%PDF` 字节流生成成功（CJK 字体可用）
- HTTP 冒烟（127.0.0.1:8899）：`/actuator/health`、`/actuator/health/readiness`（控制库/业务库均 UP）、匿名菜单、`X-Trace-Id` 与安全响应头均正常

### 仍未处理（需决策或跨仓库）

- **A1** 真实 AS400 链路（按要求暂缓）
- **A2** 建表脚本版本化 / 幂等 seed 脚本
- **A5** 数据库唯一约束与索引 DDL（M2 的彻底解法）、迁移工具
- **B1/B2** HTTP 层集成测试、OpenAPI 契约快照
- **B4** CI 流水线（当前仓库无 `.github/`）
- **B5/B6** 审计变更前后值、写操作幂等键
- **C/D 类** 指标暴露、多实例方案、权限变更推送、软删除等产品化工作

> 本地环境备注：`uv sync` 曾把 Pillow 解包成残缺包（只剩 `.pyd`），本轮已用镜像 wheel 手工补齐；新机器执行 `uv sync` 会自动安装 `reportlab + pillow`，如遇同类问题可重装 `pillow`。
