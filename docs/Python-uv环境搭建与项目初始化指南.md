# iOpsDeskPython 开发环境搭建实战指南（Python 3.11 + uv）

> 适用目录：`D:\vueprojects\iOpsDeskPython`（Python 版后端工作目录）
> 记录日期：2026-12-01
> 状态：**环境部分全部实测通过**；工程初始化 `uv init` 待 PATH 重启后执行
> 前置文档：见同目录《iOPSDesk-Python后端迁移前置分析与技术选型.md》（§5 环境、§7 选型、§9 目录规划）

---

## 1. 文档目的与适用范围

本文档是一份**可完整复现的操作手册**，覆盖从裸机检查 → Python 安装 → uv 安装 → PATH 环境设置 → 验证 → 后端工程初始化 的每一步：

- 每一步都给出**命令、预期输出、备选来源、注意事项**；
- 整理了实际踩过的坑（VS Code 环境快照、Store 占位程序、PATH 不刷新等）以及解法；
- 新加入的同事可直接照着跑完，几分钟内得到可用的开发环境。

适用操作系统：**Windows 10/11 + PowerShell**；IBM i PASE 侧的安装见迁移方案文档 §6（暂缓，另行协调）。

---

## 2. 本机环境现状（2026-12-01 实测）

| 检查项 | 实际结果 | 结论 |
|---|---|---|
| 操作系统 | Windows（PowerShell 5.x） | ✅ |
| `python` / `py` / `pip` | 均为 Windows Store **占位程序**，非真实解释器 | ❌ 需安装 3.11 |
| `uv` | 未安装 | ❌ 需安装 |
| `winget` | v1.29.380 | ✅ 后续用它装（或官网/镜像手动装） |
| Node.js | v24.14.1 | ✅ 前端用，不涉及 |
| MySQL | 8.0 已装 | ✅ fake-mode 开发用 |
| 目标目录 | `D:\vueprojects\iOpsDeskPython` 已存在（含空的 `docs\`） | ✅ 工程根目录 |

> 重要提示：检出环境中 `python --version` 有输出但版本号是 0.x 或者来自 `C:\Windows\...WindowsApps\`，都说明是 **Store 占位程序**，不能被当作可用解释器，务必按本文安装真实 Python。

---

## 3. 工具来源与选择建议（先说"为什么"）

| 工具 | 为什么选 | 推荐来源（按优先级） |
|---|---|---|
| Python 3.11 | 与目标机 IBM i PASE 可装的 3.11 wheel 对齐（见迁移方案 §6）；3.11 语法对 ecosystem 兼容最稳 | ① winget：`Python.Python.3.11` ② 官网 python.org ③ 华为云/阿里镜像（下载加速） |
| uv 0.13.x | Rust 实现，替代 pip+venv+requirements 的组合；`uv.lock` 保证依赖一致（对应 Java 的 pom 锁定）；IBM i 有同款 RPM | ① winget：`astral-sh.uv` ② 官方安装脚本 `irm https://astral.sh/uv/install.ps1` ③ 安装完补 PATH（本文 §6 有避坑） |
| (后续) PyPI 依赖 | 国内网络下载 PyPI 包慢 | 可配置 `UV_DEFAULT_INDEX` 指向阿里/清华镜像（见 §8.4） |

**amd64 说明**：winget 下载的文件名含 `amd64`，指 **x86-64 架构**（与 AMD 品牌无关，Intel CPU 同样适用）。检测方式 `$env:PROCESSOR_ARCHITECTURE`，正常输出 `AMD64` 或 `ARM64`。

---

## 4. 第 1 步：安装 Python 3.11（三选一）

### 方式 A：winget（推荐，无脑）

```powershell
winget install -e --id Python.Python.3.11 --scope user
```

- 静默下载 `python-3.11.9-amd64.exe` 并自动安装；
- `--scope user`：仅当前用户安装，**无需管理员权限**，安装到 `C:\Users\admin\AppData\Local\Programs\Python\Python311\`，自动注册用户级 PATH；
- 想全用户共享请用 `--scope machine`（**必须管理员终端**），装到 `C:\Program Files\Python311\`，写入系统级 PATH —— 注意 `Program Files` 目录对普通用户只读，后续 pip 装 CLI 工具可能没写权限。

### 方式 B：官网/镜像手动下载（网络原因兜底）

官方源：`https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe`
镜像源（更快，MD5 一致）：`https://mirrors.huaweicloud.com/python/3.11.9/python-3.11.9-amd64.exe`

下载后双击安装，**务必勾选 "Add python.exe to PATH"**；默认 `Install Now` 装当前用户；若要多用户选择 "Customize installation → Advanced Options → Install for all users"。

### 方式 C：命令行静默安装（需要无人值守/参数精确）

```powershell
# 当前用户安装（等价 --scope user）
C:\Users\admin\Downloads\python-3.11.9-amd64.exe /quiet InstallAllUsers=0 PrependPath=1
# 全用户安装（等价 --scope machine，需要管理员终端）
C:\Users\admin\Downloads\python-3.11.9-amd64.exe /quiet InstallAllUsers=1 PrependPath=1
```

参数：`/quiet` 静默；`PrependPath=1` 等价勾选 Add to PATH。可直接用浏览器/下载器拉文件后离线装。

### 第 1 步验证（新开终端）

```powershell
python --version
python -c "import sys, os; print(os.path.dirname(sys.executable))"
```

**实测结果**（本机，已通过）：

```text
PS C:\Users\admin> python --version
Python 3.11.9
PS C:\Users\admin> python -c "import sys, os; print(os.path.dirname(sys.executable))"
C:\Users\admin\AppData\Local\Programs\Python\Python311
```
---

## 5. 第 2 步：安装 uv（二选一）

### 方式 A：winget

```powershell
winget install -e --id astral-sh.uv
```

### 方式 B：官方安装脚本（本机实测采用此方式）

```powershell
irm https://astral.sh/uv/install.ps1 | iex
```

**实测输出**（本机）：

```text
downloading uv 0.13.10 (x86_64-pc-windows-msvc)
installing to C:\Users\admin\.local\bin
  uv.exe
  uvx.exe
  uvw.exe
everything's installed!
```

安装位置：`C:\Users\admin\.local\bin\uv.exe`。

> 立刻会踩的坑：安装脚本**不会自动更新 PATH**。当前终端运行 `uv --version` 会报 `无法将"uv"项识别为 cmdlet...`——这是**正常的**，解法在下一节（PATH 设置）。

---

## 6. 第 3 步：PATH 环境设置（核心，务必整节看完）

### 6.1 为什么新装工具的报 "无法识别"

Windows 是通过 PATH 环境变量找到命令的。脚本方式装 uv 只是把 `uv.exe` 放到了 `C:\Users\admin\.local\bin`，但**没有写进环境变量**，所以 shell 找不到它。

### 6.2 临时刷新（仅当前会话，用于立即验证）

```powershell
$env:Path = "C:\Users\admin\.local\bin;$env:Path"
uv --version
```

预期输出 `uv 0.13.10 (...x86_64-pc-windows-msvc)`。**注意**：这个刷新只对当前终端生效，**新开的终端依然会失忆**。

### 6.3 永久写入用户环境变量（推荐做法）

```powershell
$uvDir = "C:\Users\admin\.local\bin"
$old = [Environment]::GetEnvironmentVariable("Path", "User")
[Environment]::SetEnvironmentVariable("Path", "$old;$uvDir", "User")
$env:Path = "$uvDir;$env:Path"
uv --version
```

- 第 2~3 行：读取当前**用户级** PATH 追加 uv 目录后写回（**不动系统级** PATH，风险最小）；
- 第 4 行：顺带刷新当前会话让 uv 立即可用。

> **实测结果**：本机执行后当前会话 `uv --version` 正常输出 `uv 0.13.10`，且 `[Environment]::GetEnvironmentVariable("Path","User")` 末尾已含 `...\.local\bin`，持久化成功。

备选（仅当 SetEnvironmentVariable 报权限错）：
```powershell
setx PATH "$env:Path;C:\Users\admin\.local\bin"
```
> 注意 `setx` 存在 1024 字符截断风险，本机 PATH 短可用；始终优先 6.3 的写法。

### 6.4 VS Code 环境快照机制（另一个必踩的坑）

- VS Code **在应用启动瞬间**读取一次环境变量并"快照"给所有集成终端；
- 因此**注册表里已写好的新 PATH，VS Code 里新开的终端仍然看不到**，直到 **完整关闭并重新打开 VS Code**；
- 规避动作：先做完工程初始化（本文 §7），再安排一次完整的 VS Code 重启，之后所有终端永久可用；
- 判断方法：`[Environment]::GetEnvironmentVariable("Path","User")` 输出能看到 `.local\bin`，说明持久化正确，问题只在 VS Code 缓存了旧快照。

### 6.5 PATH 设置完成后的最终验证（新终端 OR 重启 VS Code 后）

```powershell
uv --version
```

预期输出 `uv 0.13.10 (e3e7c1eac ...)`。看到它，说明 Python 与 uv 双链全部就绪。
---

## 7. 第 4 步：初始化 backend 工程骨架

> 现状说明：工程初始化停在了 `uv init backend` 报"无法识别 uv"（PATH 未生效）。PATH 修复（§6）完成、Vitual Code 重启后即可执行本节命令。

### 7.1 初始化项目

```powershell
cd D:\vueprojects\iOpsDeskPython
uv init backend --python 3.11
```

预期输出：`Initialized project backend`，生成：

```text
backend\
├── pyproject.toml      # 项目描述 + 依赖声明
├── .python-version     # 锁定 3.11
├── .venv\              # 虚拟环境（自动创建）
└── README.md           # uv 自动生成的说明
```

> 若报 "already exists"：可能是之前失败命令残留了半成品目录，先 `Get-ChildItem D:\vueprojects\iOpsDeskPython\backend` 查看，必要时清空后重跑 `uv init`。

### 7.2 安装基础依赖（FastAPI 全家桶）

```powershell
cd D:\vueprojects\iOpsDeskPython\backend
uv add fastapi "uvicorn[standard]" pydantic pydantic-settings
```

预期：自动创建 `.venv`、完成依赖解析、输出 `Installed N packages`，并自动写入 `pyproject.toml`。
> 如果下载慢/超时，先配置国内镜像再执行 add（见 §8.4）。

### 7.3 验证 venv 使用的 Python 版本

```powershell
uv run python --version
```

预期输出 `Python 3.11.9` —— 表示 uv 与系统 Python 联动成功（uv 会找到本机 3.11 解释器建立虚拟环境）。

### 7.4 预期目录结构（阶段 1 起步的延伸）

后续 `app/` 骨架（main.py + config.py + response.py + trace.py + 健康端点 `/actuator/health`）将在初始化通过后按迁移方案阶段 1 落地，结构对齐迁移方案文档 §9。启动命令形态：

```powershell
uv run uvicorn app.main:app --host 0.0.0.0 --port 8880
```

---

## 8. 常见问题（FAQ）与排查

| 现象 | 原因 | 解法 |
|---|---|---|
| `python` 有输出但版本很怪/来自 WindowsApps | Windows Store 占位程序 | 从官网/镜像装真实 3.11（§4） |
| `uv : 无法将“uv”项识别为 cmdlet` | PATH 未生效 | §6.2 临时刷新 / §6.3 永久写入 / §6.4 重启 VS Code |
| 上一终端能用，新终端不能用 | VS Code 环境快照 / 未重启 | §6.4 完整重启 VS Code |
| 下载 Python 安装包太慢 | 网络问题 | 用华为云/阿里镜像（§3、§4 方式B） |
| `uv add` 下载 PyPI 依赖慢/超时 | 默认源在国外 | §8.4 换国内镜像 |
| VS Code 里改环境变量后其他窗口不生效 | 环境变量读取时机 | 新进程才会读到；VS Code 需整个重启 |
| `--scope machine` 报权限错 | 需要管理员权限 | 在管理员终端执行，或用 user scope |
| 不确定当前 CPU 架构 | —— | `$env:PROCESSOR_ARCHITECTURE` 应为 `AMD64` 或 `ARM64` |

### 8.4 国内 PyPI 镜像（可选加速）

```powershell
# 当前会话生效
$env:UV_DEFAULT_INDEX = "https://mirrors.aliyun.com/pypi/simple/"
```

或持久化：后续在项目 `pyproject.toml` 的 `[tool.uv]` 段配置 index（骨架阶段再做）。镜像候选：阿里云 `https://mirrors.aliyun.com/pypi/simple/`、清华 `https://pypi.tuna.tsinghua.edu.cn/simple`、华为云。
---

## 9. 里程碑与后续衔接

| 里程碑 | 状态 |
|---|---|
| 环境检查（Python/uv/winget 现状确认） | ✅ 完成（§2 记录） |
| Python 3.11.9 安装 + PATH 验证 | ✅ 完成（§4，实测通过） |
| uv 0.13.10 安装 | ✅ 完成（§5，实测通过） |
| uv PATH 永久写入用户环境变量 | ✅ 完成（§6.3，实测通过） |
| VS Code 完整重启后 uv 全终端可用 | ⏳ 待执行（§6.4） |
| `uv init backend` + `uv add fastapi ...` + `uv run python --version` | ⏳ 待 PATH 修复后执行（§7） |
| 进入阶段 1：`app/` 骨架 + `/actuator/health` 健康端点 | ⏭ 下一步 |

衔接路径：本文完成后 → 重启 VS Code 并执行 §7 命令 → 返回主线，由开发助手生成 `app/` 骨架代码（对应迁移方案阶段 1）。

---

## 10. 附：关键命令速查卡

```powershell
# Python
python --version
python -c "import sys, os; print(os.path.dirname(sys.executable))"

# uv
uv --version
uv init backend --python 3.11
uv add fastapi "uvicorn[standard]" pydantic pydantic-settings
uv run python --version
uv run uvicorn app.main:app --host 0.0.0.0 --port 8880

# PATH（写入用户级环境变量 + 验证）
$uvDir = "C:\Users\admin\.local\bin"
$old = [Environment]::GetEnvironmentVariable("Path", "User")
[Environment]::SetEnvironmentVariable("Path", "$old;$uvDir", "User")
[Environment]::GetEnvironmentVariable("Path", "User")   # 验证持久化
```

*本文件由实测对话整理而成，命令与输出均为本机真实结果；工程初始化后的详细结构见迁移方案文档。*