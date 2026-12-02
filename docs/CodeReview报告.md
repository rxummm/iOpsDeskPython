# iOpsDesk-Python 代码审查报告

> 审查范围：Python 后端全模块（FastAPI 单实例，uvicorn 监听 8880）+ Vue3 前端核心链路。
> 审查方式：逐行阅读核心文件（认证、权限求值、授权 upsert、缓存协同、双数据源路由、异常体系、前端 router/stores/api 拦截器）。
> 审查日期：2026-12-02。

## 一、总体评价

整体代码质量高，与 Java 原版设计对齐度高：

- 认证链路完整且安全：JWT 双 Token + kid 多密钥轮换 + 令牌版本强制下线 + refreshToken 黑名单 + HttpOnly Cookie（SameSite=Strict）+ IP 限流（双档计数 + 可信代理解析）。
- 权限求值内核规范：四区叠加、OPS 区 ADMIN 来源过滤、封禁子树、向上继承，缓存键带 server 前缀防 LPAR 切换串味。
- 授权写入语义正确：`upsert_grant` 按唯一键复用 REVOKED 行（INSERTED/UPDATED/UNCHANGED 三态），彻底解决重复授权撞唯一键与"重复授权白计数"两个问题。
- 双数据源路由无缝隙：token `srv` 声明优先于 Cookie，切换 LPAR 后菜单/权限/用户组三缓存按 server 前缀隔离。
- 前端健壮性到位：401 单飞刷新防刷新风暴、登录态一律以服务端为准（不从 localStorage 推断）、路由守卫 fail-closed、LPAR 切换失败回滚。
- 错误处理统一：错误码枚举 + 全局异常处理器 + 错误码文案热加载，HTTP 状态与业务 code 映射对齐 Java 侧。

未发现高严重级别缺陷。以下问题按严重程度分级，均为可改进项，不影响当前闭环可用性。

## 二、问题清单

### 中（建议近期处理）

#### M1. 权限申请缺少"待审批去重"
`app/api/v1/access.py` 的 `submit_request` 仅检查 `recent_decided`（7 天内是否已被决定 APPROVED/REJECTED），**未检查是否已存在 PENDING 状态的同 (user, menu) 申请**。用户可对同一菜单重复提交多条 PENDING 申请，审批收件箱出现重复待办，亦可能造成后续审批竞态。

建议：提交前增加一个查询，若已存在 `STATUS='PENDING'` 的同键申请，提示"已有待审批申请"或直接复用原申请 ID。

#### M2. 审批"授权写入"与"申请状态更新"非同一事务
`approve_request` 先执行 `upsert_grant`（独立连接/事务），再执行 `decide_request`。若并发下另一审批人先完成决策，后到者的 `decide_request` 因 `STATUS != 'PENDING'` 更新 0 行而抛异常，但**前一步授权已写入/激活**，出现"申请状态未批，但权限已生效"的窗口。

建议二选一：
1. 将 `upsert_grant` 与 `decide_request` 放入同一事务；
2. 先 `decide_request` 成功后再 `upsert_grant`（失败则回滚或提示）。

### 低（可选优化）

#### L1. `order_stats` 接口签名声明了 `status` 参数但未真正过滤
`orders.py order_stats` 接收 `status` 并做 `_validate_status` 校验，随后直接返回全部分组统计。签名与行为不一致，易误导调用方。

建议：要么按 status 过滤分组，要么移除该参数并在文档中说明"返回全部分组"。

#### L2. 授权唯一键匹配依赖 MySQL Collation 的大小写不敏感行为
`upsert_grant` 对 USER 类型 `subject_id` **不转大写**存储，而 `active_grants_for_user` 查询用 `UPPER(SUBJECT_ID) = :username`。当前 MySQL utf8mb4_general_ci 下 `find_grant` 的等值匹配对大小写不敏感，行为正确；但若未来数据库排序规则改为 `_bin`/`_cs`，将出现"重复 INSERT 撞唯一键"或"同键不同行"。

建议：写入授权时对 USER/GROUP/EVERYONE 统一 `strip().upper()` 后再落库，消除对外部 collation 的隐式依赖。

#### L3. `CountAtCache` 窗口语义是"最近访问后 N 秒"，与固定窗口注释有偏差
`increment` 每次命中都把 `entry[0]` 刷新为 `now`，得到的是近似滑动窗口（统计最近 N 秒内请求数），并非注释所暗示的固定窗口。对登录限流而言该行为合理（低频率尝试不会误伤，高频率会被拦截），但建议在类注释中明确"刷新式滑动窗口"语义，避免后续维护者误解为固定窗口。

#### L4. `sanitize_html` 白名单放行 `style` 属性
`htmlsanitizer._clean_attrs` 允许 `style` 属性原文吐出（含 `url(...)` 等 CSS 载荷）。现代浏览器下无法直接执行脚本，但可造成 CSS 样式注水/数据外泄探测。后端若能移除 `style` 或对 `url(` 做 CIDR/协议校验会更稳；当前前端渲染前还有 DOMPurify 二次清洗兜底，风险可控。

#### L5. SSE 经 BaseHTTPMiddleware 的头设置时机
`notifications` 的 `/stream` 是长连接流，`TraceMiddleware`/认证中间件基于 `BaseHTTPMiddleware`，在响应头未发出前追加头的行为对流式响应不可靠（如 `X-Trace-Id` 可能无法随 SSE 首包送达）。当前无功能性问题，仅记录为已知机制差异。

### 观察（无需修改，记录即可）

- `approve`/`reject` 中 `_is_approver_for` 使用原生 SQL 子查询，参数化良好、无注入风险，可接受。
- `upsert_grant` 返回 `UNCHANGED` 时应用层不计数、不写库，正确。
- `recent_decided` 固定 7 天冷却，可考虑配置化。
- `TokenVersionService` 本地缓存最多 10s 延迟，多实例部署时强制下线存在短暂窗口，已注释说明，符合设计。
- `htmlsanitizer` 前后端两道防线（后端 HTMLParser 白名单 + 前端 DOMPurify），纵深防御配置合理。

## 三、值得保持的亮点

1. **授权幂等写入**：`upsert_grant` 三态返回 + `evict_all()` 全局失效，是本次唯一键冲突修复的核心，也是后续授权功能的地基。
2. **三缓存协同**：`EFFECTIVE_ACCESS_CACHE / MENUS_CACHE / USER_GROUPS_CACHE` 由 admin reload 统一清空，且缓存键均以 server 前缀隔离，多 LPAR 切换不会串味。
3. **前端拦截器质量**：401 单飞刷新（`refreshPromise` 单例）、blob 错误体读取、匿名 401 不触发刷新、会话过期清状态跳登录，边界处理完整。
4. **LPAR 切换回滚**：`server.js switchTo` 先暂存旧状态，拉菜单失败即回滚并恢复旧 LPAR 菜单，交互稳定。
5. **路由守卫 fail-closed**：菜单未下发 / `canAccess=false` 一律拒绝并给出原因文案，不会因 `find()` 返回 undefined 放行。
6. **异常体系契约统一**：`BusinessException` + 错误码热加载 + HTTP 状态映射，前端按信封 code 精准提示。

## 四、建议的后续改进顺序

1. M1（申请去重）——改动小、收益直接，避免审批收件箱堆积。
2. M2（审批事务化）——消除授权/状态不一致窗口。
3. L2（授权键统一大写）——一次小重构，消除对 MySQL collation 的隐式依赖。
4. L3/L4/L5 视迭代节奏酌情处理。

## 五、结论

项目已达到前端可完整登录、切换 LPAR、进入工作台的闭环目标；权限申请 → 审批 → 即时生效链路（含 REVOKED 行复用）已通过端到端验证。当前代码可直接交付使用，M1/M2 建议在下一个迭代窗口处理。