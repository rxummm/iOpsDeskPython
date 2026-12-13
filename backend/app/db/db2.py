"""Db2 for i 连接层（pyodbc）。

所有数据都放在各台 LPAR 本机的 Db2 库里，经 IBM i Access ODBC 驱动访问：
控制表在默认 LPAR 的库里，业务表在各自 LPAR 的库里。

pyodbc 来自 IBM i 的 yum 包（`yum install ibm-iaccess python3-pyodbc`），
不做 pip 安装，因此这里延迟导入，缺失时给出可执行的提示。
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from app.core.config import get_settings
from app.db.as400_servers import get_as400_servers
from app.db.sql import Sql, compile_sql

logger = logging.getLogger(__name__)


class DatabaseError(Exception):
    """驱动层错误的统一包装：路由层据此返回 500 信封，而不是裸异常。"""


_lock = threading.Lock()
_pool: dict[str, list[Any]] = {}
_POOL_MAX = 8


def _pyodbc():
    try:
        import pyodbc  # noqa: PLC0415 - 延迟导入：未部署 ODBC 时也能导入应用
    except ImportError as exc:  # pragma: no cover - 依赖安装环境相关
        raise RuntimeError(
            "缺少 pyodbc：在 IBM i 上执行 yum install ibm-iaccess python3-pyodbc，"
            "并用 --system-site-packages 创建虚拟环境"
        ) from exc
    return pyodbc


def connect_args(server: str, username: str | None = None, password: str | None = None) -> dict:
    """ODBC 连接参数。

    用关键字而不是拼接连接串：口令里出现 `;`、`{` 等字符时不会被当成分隔符。
    username/password 为空时用应用账号（IBMI_DB_USER）。
    """
    settings = get_settings()
    servers = get_as400_servers()
    return {
        "driver": settings.ibmi_odbc_driver,
        "server": servers.host_of(server),
        "database": servers.rdb_of(server),
        "uid": username if username is not None else settings.ibmi_db_user,
        "pwd": password if password is not None else settings.ibmi_db_password,
    }


def _open(server: str, library: str):
    pyodbc = _pyodbc()
    conn = pyodbc.connect(
        **connect_args(server), timeout=get_settings().ibmi_odbc_timeout
    )
    cursor = conn.cursor()
    try:
        # 每台 LPAR 的表都在同一个库里；未加模式名的 SQL 都走它
        cursor.execute(f"SET SCHEMA {library}")
    finally:
        cursor.close()
    return conn


def _alive(conn) -> bool:
    """复用的连接先探活：跨夜闲置、主机重启后旧连接会失效。"""
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM SYSIBM.SYSDUMMY1")
        cursor.fetchone()
        return True
    except Exception:  # pragma: no cover - 依赖数据库状态
        return False
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:  # pragma: no cover
                pass


def _acquire(key: str, server: str, library: str):
    with _lock:
        idle = _pool.get(key)
        conn = idle.pop() if idle else None
    if conn is not None:
        if _alive(conn):
            return conn
        try:
            conn.close()
        except Exception:  # pragma: no cover
            pass
    return _open(server, library)


def _release(key: str, conn, broken: bool = False) -> None:
    if broken:
        try:
            conn.close()
        except Exception:  # pragma: no cover
            pass
        return
    with _lock:
        idle = _pool.setdefault(key, [])
        if len(idle) < _POOL_MAX:
            idle.append(conn)
            return
    try:
        conn.close()
    except Exception:  # pragma: no cover
        pass


class Cursor:
    """pyodbc 游标的最小包装：只暴露本项目用到的几个方法。"""

    def __init__(self, conn, raw):
        self._conn = conn
        self._raw = raw
        # 连接上下文退出时会关闭游标；先把 rowcount 留住，调用方在 with 外读取才安全
        self._rowcount: int | None = None

    def fetchall(self) -> list[Any]:
        return self._raw.fetchall()

    def fetchone(self):
        return self._raw.fetchone()

    @property
    def description(self):
        return getattr(self._raw, "description", None)

    def scalar(self):
        row = self._raw.fetchone()
        return None if row is None else row[0]

    @property
    def rowcount(self) -> int:
        if self._rowcount is not None:
            return self._rowcount
        return int(getattr(self._raw, "rowcount", 0) or 0)

    @property
    def lastrowid(self):
        """INSERT 后取自增主键：Db2 for i 用 IDENTITY_VAL_LOCAL()。"""
        raw = self._conn.cursor()
        try:
            raw.execute("SELECT IDENTITY_VAL_LOCAL() FROM SYSIBM.SYSDUMMY1")
            row = raw.fetchone()
            return None if row is None else int(row[0])
        finally:
            raw.close()

    def close(self) -> None:
        try:
            self._rowcount = int(getattr(self._raw, "rowcount", 0) or 0)
        except Exception:  # pragma: no cover
            self._rowcount = 0
        try:
            self._raw.close()
        except Exception:  # pragma: no cover
            pass


class Connection:
    """一个事务内的连接；`with` 退出时提交或回滚，然后归还连接池。"""

    def __init__(self, server: str, library: str):
        self.server = server
        self.library = library
        self.key = f"{server}|{library}"
        self._conn = None
        self._failed = False
        self._cursors: list[Cursor] = []

    def __enter__(self) -> "Connection":
        self._conn = _acquire(self.key, self.server, self.library)
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if self._conn is None:
            return False
        try:
            if exc_type is None:
                try:
                    self._conn.commit()
                except Exception:
                    # 提交失败说明连接状态不可信：回滚并丢弃，绝不归还连接池
                    self._failed = True
                    try:
                        self._conn.rollback()
                    except Exception:  # pragma: no cover
                        pass
                    raise
            else:
                self._failed = True
                try:
                    self._conn.rollback()
                except Exception:  # pragma: no cover
                    pass
        finally:
            self._close_cursors()
            _release(self.key, self._conn, broken=self._failed)
            self._conn = None
        return False

    def execute(self, sql: Sql | str, params: dict | None = None) -> Cursor:
        if self._conn is None:
            raise RuntimeError("连接未打开：请用 with ... as conn 使用")
        statement, values = compile_sql(sql, params)
        raw = self._conn.cursor()
        try:
            if values:
                raw.execute(statement, values)
            else:
                raw.execute(statement)
        except Exception as exc:
            self._failed = True
            try:
                raw.close()
            finally:
                raise DatabaseError(str(exc)) from exc
        cursor = Cursor(self._conn, raw)
        self._cursors.append(cursor)
        return cursor

    def _close_cursors(self) -> None:
        for cursor in self._cursors:
            cursor.close()
        self._cursors.clear()


class Engine:
    """连接入口。`connect()` 与 `begin()` 形状相同：事务边界由 Connection 统一处理。"""

    def __init__(self, server: str, library: str | None = None):
        self.server = server
        self.library = library or get_as400_servers().library_of(server)

    def connect(self) -> Connection:
        return Connection(self.server, self.library)

    def begin(self) -> Connection:
        return Connection(self.server, self.library)


def dispose() -> None:
    """进程退出时清空连接池。"""
    with _lock:
        for conns in _pool.values():
            for conn in conns:
                try:
                    conn.close()
                except Exception:  # pragma: no cover
                    pass
        _pool.clear()
