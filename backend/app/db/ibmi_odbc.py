"""IBM i 真实口令校验（ODBC）。

用用户输入的 IBM i 简名 + 口令，向「登录页选中的 LPAR」发起一次 ODBC 连接。
IBM i 只在简名与口令都正确、且简名可用时才允许连接，因此“连接成功”就是
口令正确。等价于 JTOpen 的 `validateSignon()` / 系统 API `QSYGETPH`：

* 口令不落库、不比对哈希，由 IBM i 的安全机制判定；
* 连续输错的计数由系统值 `QMAXSIGN` / `QMAXSGNACN` 管理，与 5250 登录共用策略；
* 连接串里用用户自己的简名，不用应用账号，避免“用应用账号校验所有人”。
"""

import logging

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# ODBC 的 SQLSTATE：28000 = 简名或口令无效
_INVALID_CREDENTIAL_STATES = ("28000",)


def _driver():
    """延迟导入 pyodbc：未安装时给出可执行的安装提示。"""
    try:
        import pyodbc  # noqa: PLC0415 - 延迟导入，便于开发机跑单元测试
    except ImportError as exc:  # pragma: no cover - 依赖安装环境相关
        raise RuntimeError(
            "真实登录校验需要 pyodbc 与 IBM i Access ODBC 驱动："
            "在 IBM i 上执行 yum install ibm-iaccess python3-pyodbc"
        ) from exc
    return pyodbc


def _sqlstate(exc: Exception) -> str:
    args = getattr(exc, "args", ())
    first = str(args[0]) if args else ""
    return first[:5].strip()


def validate_password(server: str, username: str, password: str) -> bool:
    """校验 IBM i 简名 + 口令。口令错或连不上都返回 False（失败即拒绝）。"""
    user = (username or "").strip()
    if not user or not password:
        return False
    from app.db.db2 import connect_args

    pyodbc = _driver()
    settings = get_settings()
    try:
        conn = pyodbc.connect(
            **connect_args(server, user, password),
            timeout=settings.ibmi_odbc_timeout,
            autocommit=True,
        )
    except Exception as exc:  # pyodbc.Error 及驱动层的其他异常
        state = _sqlstate(exc)
        if state in _INVALID_CREDENTIAL_STATES:
            # 口令错是正常业务结果，只记 info，避免日志被密码喷洒刷爆
            logger.info("IBM i 口令校验失败：server=%s user=%s sqlstate=%s", server, user, state)
        else:
            logger.warning(
                "IBM i 口令校验无法连接：server=%s user=%s sqlstate=%s error=%s",
                server, user, state or "-", exc,
            )
        return False
    else:
        conn.close()
        logger.info("IBM i 口令校验通过：server=%s user=%s", server, user)
        return True
