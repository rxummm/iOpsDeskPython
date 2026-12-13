# iOpsDesk Python 项目 —— Git / GitHub 推送与协作完整指南

> 适用仓库：https://github.com/rxummm/iOpsDeskPython.git（全新独立仓库，与原 Java 版互不影响）
> 目标读者：本项目开发者、需要 clone 本项目的协作者
> 环境：Windows + PowerShell

---

## 一、核心概念：先建立一个正确的心智模型

Git 的日常操作围绕**三个区域**与**两个仓库**展开：

```
你电脑本地                                GitHub（远程）
┌─────────────────────────┐              ┌─────────────────┐
│  .git 仓库（本地）        │    push 复制   │   origin 远程仓库  │
│   ├── 工作区  修改        │  ───────────▶ │  云端备份一份历史   │
│   ├── 暂存区 git add     │              │                 │
│   └── 历史 git commit    │  ◀───────────│  pull 拉取       │
│                          │    clone 首次复制关 ┌────────────────
└─────────────────────────┘                 │  其他人电脑的仓库 │
                                            └─────────────────┘
```

| 命令 | 区域 | 作用 | 是否需要联网 |
|------|------|------|-------------|
| `git init` | 本地 | 把一个目录变成 Git 仓库（生成 `.git` 文件夹） | ❌ |
| `git add` | 本地 | 把修改放入"暂存区" | ❌ |
| `git commit` | 本地 | 把暂存区快照永久写入本地历史 | ❌ |
| `git push` | 本地→远程 | 把本地提交"寄到"GitHub | ✅ |
| `git pull` | 远程→本地 | 把远程最新提交拉回本地合并 | ✅ |
| `git clone` | 远程→本地 | 首次把远程仓库完整复制到本地 | ✅ |

**最重要的认知：`commit` 只存在自己电脑，`push` 才会同步到 GitHub。** 凡是在本地做的操作（init / add / commit）都绝对不会影响远程仓库，更不会碰其他仓库（如原 Java 版本）。

---

## 二、首次推送流程（本项目本次实操全记录）

整体顺序是：**本地初始化 → 排除敏感文件 → 首次提交 → GitHub 建仓库 → 关联 → 推送**。

### 第 1 步 检查现状

```powershell
# 进入项目根目录
cd D:\vueprojects\iOpsDeskPython

# 查看目录是否已是 git 仓库
git status
# 若提示 "fatal: not a git repository"，说明还不是仓库
```

以下是本项目当时的状态（重要背景，别踩坑）：

| 路径 | Git 状态 |
|------|---------|
| 根目录 | 不是仓库（无 `.git`） |
| `backend\` | 有一个**空的、无提交、无远端**的 `.git`（开发中途在 backend 目录里 `git init` 过） |
| `web\`、`docs\` | 未纳入版本管理 |

### 第 2 步 在根目录统一初始化

决定**整个项目使用单一仓库**之后：

```powershell
git init                    # 根目录建立仓库
git branch -M main          # 将默认分支改名为 main（GitHub 主流规范）
```

> **为什么统一到根目录而不让 backend 独立成一个仓库？**
> 本项目是"Python 后端 + web 前端 + 文档"一起交付的项目，采用单仓库后一次推送拿到全部，前后端同一次提交、同一版本号，可追溯性与回滚同步性都更好。

### 第 2.1 步 处理 backend 里残留的嵌套仓库

`git init` 之后执行 `git add .` 时会发现 `backend/` 被当作"子模块/嵌套仓库"（因为它自己还有 `.git`），界面表现为 backend 整体被折叠、点不开也进不去暂存区。

处理前提：确认 backend 那个 `.git` **没有任何提交、没有远端**（`git -C backend log` 报 "does not have any commits" 即无提交，零损失可直接删）。

```powershell
# 删除 backend 中的残留 .git 目录（Windows 资源管理器可能看不到，用命令删）
Remove-Item -Recurse -Force D:\vueprojects\iOpsDeskPython\backend\.git
```

删除后重新 `git add`，backend 的每个源码文件都变成普通文件正常入库。

### 第 3 步 排除敏感文件（必须！）

仓库里 `.env` 存放数据库密码、JWT 密钥（见 `backend\.env`），一旦上传即公开泄露。根目录 `.gitignore` 必须加入以下规则：

```gitignore
# ---- 敏感配置：禁止上传，否则数据库密码等将公开到 GitHub ----
.env
*.env
.env.*
!.env.example

# ---- Python 运行时/依赖 ----
__pycache__/
*.py[oc]
.venv/
.venv
venv/
build/
*.egg-info

# ---- 前端构建产物与依赖 ----
node_modules/
web/node_modules/
web/dist/
dist/

# ---- IDE 与系统文件 ----
.idea/
.vscode/
.DS_Store
Thumbs.db
```

> **注意 `!.env.example` 这行的妙用**：`*.env` 会误伤 `.env.example`（配置模板文件），这个"取反规则"保证接口定义不会被排除——给协作者留一个可参考的模板。缺失公开的配置模板时，建议维护一份不含真实密码的 `backend\.env.example`。

**推送前务必验证（两步）：**

```powershell
# ① 确认 .env 被规则命中（输出 backend\.env 表示命中）
git check-ignore backend\.env

# ② 确认暂存清单里没有任何敏感文件（应看不到 .env / .venv / node_modules）
git add .
git status --short
```

### 第 4 步 暂存并首次提交

```powershell
git add .                              # 把所有源码纳入暂存区
git status --short                     # 核对暂存内容（数量可用 Measure-Object 统计）
git commit -m "init: iOpsDesk Python 后端与前端项目"
```

成功标志：输出 `[main (root-commit) 6f3a2c1] init: ...`，其中 `(root-commit)` 表示这是仓库的第一次提交。

查看历史：`git log --oneline`。

### 第 5 步 在 GitHub 网页新建空白仓库

浏览器操作，登录 github.com 后：

1. 右上角 **+ → New repository**；
2. 仓库名填 `iOpsDeskPython`；
3. 可见性按需选择（见下节）；
4. **不要勾选** "Add a README" / ".gitignore" / "license"（保持完全空白，否则会和本地历史冲突，导致 push 被拒）；
5. 点 Create repository，页面上会给出地址：`https://github.com/rxummm/iOpsDeskPython.git`。

#### ★ 可见性（Public / Private）决策表

| 项目 | Public（公开） | Private（私有） |
|------|---------------|-----------------|
| 其他人直接 clone | ✅ 任何人无需账号 | ❌ 必须被添加为协作者 |
| 搜索引擎 / 站内搜索 | ✅ 可被搜到 | ❌ 不可见 |
| 谁可以看 | 全互联网 | 仅你与被邀请协作者 |
| 适用场景 | 开源、简历展示、分享学习 | 内部项目、含业务逻辑不对外 |

> ⚠️ **Public 的代码一旦被 clone 就无法撤回**，后续改 Private 也收不回已复制出去的副本。开源有风险，务必先确认 `.env` 等敏感文件排除干净。

### 第 6 步 关联远程并推送

```powershell
# 关联远程（origin 是 Git 约定的第一个远程别名）
git remote add origin https://github.com/rxummm/iOpsDeskPython.git

# 查看关联结果（应打印两行 fetch / push 地址）
git remote -v

# 推送 main 分支并建立跟踪关系（-u：设置默认上游，以后写 git push 即可）
git push -u origin main
```

成功标志：

```
To https://github.com/rxummm/iOpsDeskPython.git
 * [new branch]      main -> main
branch 'main' set up to track 'origin/main'.
```

浏览器打开 https://github.com/rxummm/iOpsDeskPython 即可看到代码与提交记录。

### 第 7 步 常见小疑问：为什么看不到 `.git` 文件夹？

Git 在 Windows 上创建仓库时会把 `.git` 目录标记为 **Hidden（隐藏）** 属性，资源管理器和 IDE 默认不显示，这是正常现象。

- 资源管理器查看：菜单「查看」→ 勾选「隐藏的项目」；
- 命令行查看：`dir D:\vueprojects\iOpsDeskPython /a`；
- 无需刻意操作：`.git` 只是 Git 的"记账本"，日常由命令代管。

---

## 三、其他人 clone 到本地

### 前提检查

- 仓库为 **Public**：任何人可直接 clone，无需账号；
- 仓库为 **Private**：对方必须有 GitHub 账号，且你在仓库 **Settings → Collaborators → Add people** 中添加对方（如只读可给 `Read` 权限）。

### 方式 A：HTTPS（推荐，最简单）

```powershell
git clone https://github.com/rxummm/iOpsDeskPython.git
cd iOpsDeskPython
```

Private 仓库 HTTPS 推送时需要认证（输入 GitHub 用户名 + 个人访问令牌 PAT；2021-08-13 起密码已不可用于 Git 操作，需在 Settings → Developer settings → Personal access tokens 生成，勾选 `repo` 权限）。

### 方式 B：SSH（免密，需一次性配置）

1. 对方生成密钥：`ssh-keygen -t ed25519 -C "对方邮箱"`（一路回车，默认存 `~\.ssh\id_ed25519`）；
2. 把 `~\.ssh\id_ed25519.pub` 内容贴到仓库 **Settings → Deploy keys**（或多个账号协作则加到本人 GitHub → Settings → SSH and GPG keys）；
3. clone：
   ```powershell
   git clone git@github.com:rxummm/iOpsDeskPython.git
   ```

### clone 后如何跑起来（重点）

> ⚠️ **`.env` 不会随 clone 出现**（被 `.gitignore` 排除），必须自行创建 `backend\.env`，否则连不上数据库。

```powershell
cd iOpsDeskPython

# ① 后端：按 backend\.env.example（或文档模板）创建真实 .env 后安装并启动
uv sync --frozen --directory backend
uv run --directory backend uvicorn app.main:app --host 0.0.0.0 --port 8880

# ② 前端：
cd web
npm install
npm run dev        # Vite 开发服务器，默认 http://localhost:5173
```

`.env` 必填键（值参考本地真实配置，禁止提交到仓库）：

```dotenv
# IBM i / Db2 连接（控制库 + 4 台 LPAR 业务库）
IBMI_ODBC_DRIVER=IBM i Access ODBC Driver
IBMI_ODBC_DATABASE=*LOCAL
IBMI_DB_USER=IOPSDESK
IBMI_DB_PASSWORD=你的密码
IBMI_LIBRARY=IOPSDESK
CONTROL_LIBRARY=
AS400_DEFAULT_SERVER=US400CND
AS400_SERVERS=US400CND,US400CNA,US400HK,US400HKD
AS400_SERVER_HOSTS=US400CND=10.0.0.11,US400CNA=10.0.0.12,US400HK=10.0.0.13,US400HKD=10.0.0.14
AS400_SERVER_RDB=US400CND=RDBUS400CND,US400CNA=RDBUS400CNA,US400HK=RDBUS400HK,US400HKD=RDBUS400HKD

# JWT 密钥（kid=b64:<base64 32字节> 或 ≥32字节原始字符串）
JWT_KEYS=k1=你的密钥1,k2=你的密钥2
JWT_ACTIVE_KID=k1
JWT_ACCESS_MINUTES=30
JWT_REFRESH_DAYS=7

# Cookie 与 CORS（本地 HTTP 调试 false）
COOKIE_SECURE=false
CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

---

## 四、日常协作工作流

### 单人开发：修改 → 提交 → 推送

```powershell
git add .                 # 暂存所有修改
git commit -m "feat: 说明本次改动"     # 提交信息规范：feat/fix/docs/refactor...
git push                  # 推送到 origin/main（-u 已记住上游）
```

### 多人协作：先拉再推

```powershell
git pull --rebase origin main    # 拉取远程新提交并把自己的改动重放到顶端
# 如有冲突：手动解决冲突文件 → git add . → git rebase --continue
git push
```

推荐习惯：
- **每台机器/每个任务用分支**：`git branch -b feature/xxx` → 改完 → `git push -u origin feature/xxx` → 在 GitHub 发 Pull Request → 合入 main；
- **提交前检查差异**：`git diff`（未暂存）/ `git diff --cached`（已暂存）；
- **不要提交产物**：确认 `.gitignore` 覆盖 `node_modules/`、`dist/`、`.venv/`。

### 常用命令速查

| 命令 | 用途 |
|------|------|
| `git status --short` | 简略查看工作区状态 |
| `git log --oneline -n 5` | 查看最近 5 条提交 |
| `git diff` | 查看未暂存的改动 |
| `git restore <file>` | 丢弃工作区单个文件改动 |
| `git reset HEAD~1` | 撤销上一条提交（保留文件改动） |
| `git branch -a` | 查看本地与远程全部分支 |
| `git remote -v` | 查看远程关联 |
| `git fetch origin` | 仅拉取远程引用不合并 |

---

## 五、常见问题排查（FAQ）

**Q1：clone / push 报 `fatal: Authentication failed`**
HTTPS 方式按提示输入账号 + **PAT 个人访问令牌**（不是账号密码）；或改用 SSH 方式。

**Q2：push 报 `! [rejected] non-fast-forward`**
远程存在本地没有的提交（例如远端仓库非空创建时勾了 README）。先 `git pull --rebase origin main` 合并后再推；**严禁** `git push -f` 强推（会覆盖远程历史，误操作将毁掉团队代码）。

**Q3：push 报 `fatal: 'origin' does not appear to be a git repository`**
没有正确关联，执行 `git remote add origin <仓库地址>`。

**Q4：`git add .` 后 backend 显示为折叠的绿色项、进不来**
又是嵌套仓库问题，见第 2.1 步删除 `backend\.git`（提前确认该仓库无提交）。

**Q5：push 被拒提示 `src refspec main does not match any`**
本地没有 `main` 分支，先 `git branch -M main` 或检查是否还没有任何 commit。

**Q6：误把 `.env` 提交了怎么办**
- 立即把仓库改 **Private**、把密码改掉；
- `.gitignore` 补规则防止再犯；
- 如需从历史中彻底抹除可咨询 git filter-repo 方案（操作复杂且有风险，谨慎）。

**Q7：`git commit` 报 `Please tell me who you are`**
未配置身份，先执行：
```powershell
git config user.name "你的名字"
git config user.email "你的邮箱@example.com"
# 或全局配置（对所有仓库生效）：
git config --global user.name "你的名字"
git config --global user.email "你的邮箱@example.com"
```

---

## 六、本次实操的最终成果回顾（供对照）

| 里程碑 | 结果 |
|--------|------|
| 根目录 `git init` + `main` 分支 | ✅ 建立 |
| 根目录 `.gitignore` 排除 `.env` 等敏感文件 | ✅ `git check-ignore` 验证命中 |
| 首个提交 | `97603aa init: iOpsDesk Python 后端与前端项目`（174 个文件） |
| 远程关联 | `origin → https://github.com/rxummm/iOpsDeskPython.git` |
| 首次推送 | `main -> main` 成功，跟踪关系建立 |
| 原 Java 版本 | ✅ 完全未受影响（全新独立仓库） |

日常只需 `git add` → `git commit` → `git push` 三连，即可持续维护。