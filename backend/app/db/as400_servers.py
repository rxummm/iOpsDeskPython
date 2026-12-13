"""LPAR 连接配置：服务器列表、主机、关系数据库名（RDB）、库名。

4 台 LPAR 各是一台独立 IBM i，各自有本机 Db2 库；控制表固定放在默认 LPAR
的库里（可用 CONTROL_LIBRARY 指定别处）。这里不区分“模拟/真实”模式。
"""

import logging
import re
import threading

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Db2 库名会拼进 `SET SCHEMA`，只接受合法标识符，避免配置写错变成 SQL
_LIBRARY = re.compile(r"^[A-Z0-9_$#]{1,10}$")


class As400Servers:
    def __init__(self) -> None:
        settings = get_settings()
        self.default_server = self._norm(settings.as400_default_server)
        self._servers = sorted({self._norm(s) for s in _split(settings.as400_servers)})
        self._hosts = _pairs(settings.as400_server_hosts)
        self._rdbs = _pairs(settings.as400_server_rdb)
        self.library = self._library_name(settings.ibmi_library or "IOPSDESK")
        self.control_library = self._library_name(settings.control_library or self.library)
        if self.default_server not in self._servers:
            raise ValueError(f"默认 AS400 服务器 {self.default_server} 不在 servers 列表中")
        self.missing_hosts = [s for s in self._servers if not self._hosts.get(s)]
        if self.missing_hosts:
            # 不阻断启动：首次连库会在日志与就绪检查里暴露出来
            logger.warning(
                "未配置 AS400_SERVER_HOSTS 的 LPAR: %s，这些 LPAR 会使用 AS400_HOST=%s",
                ", ".join(self.missing_hosts), get_settings().as400_host,
            )

    def contains(self, server: str | None) -> bool:
        # 显式拒绝空值：_norm 会把空串回落成默认服务器，导致 contains("") 为真（L2）
        if server is None or not str(server).strip():
            return False
        return self._norm(server) in self._servers

    def normalize(self, server: str | None) -> str:
        return self.default_server if server is None else self._norm(server)

    def library_of(self, server: str) -> str:
        """LPAR 上存放业务表的库名（所有 LPAR 默认同名，由 IBMI_LIBRARY 指定）。"""
        return self.library

    def rdb_of(self, server: str) -> str:
        """LPAR 的关系数据库名：优先 AS400_SERVER_RDB，否则用 IBMI_ODBC_DATABASE。"""
        settings = get_settings()
        return self._rdbs.get(self.normalize(server)) or settings.ibmi_odbc_database

    def host_of(self, server: str) -> str:
        host = self._hosts.get(self.normalize(server))
        return host or get_settings().as400_host

    def control_server(self) -> str:
        """控制表所在的 LPAR（默认 LPAR）。"""
        return self.default_server

    def control_schema(self) -> str:
        return self.control_library

    def servers(self) -> list[str]:
        return list(self._servers)

    @staticmethod
    def _library_name(value: str) -> str:
        name = (value or "").strip().upper()
        if not _LIBRARY.match(name):
            raise ValueError(f"IBMI_LIBRARY / CONTROL_LIBRARY 不是合法的 IBM i 库名: {value!r}")
        return name

    @staticmethod
    def _norm(value: str | None) -> str:
        value = (value or "").strip().upper()
        if value:
            return value
        try:
            from app.core.config import get_settings

            return (get_settings().as400_default_server or "").strip().upper()
        except Exception:
            return ""

    def get_default_server(self) -> str:
        return self.default_server


def _split(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _pairs(value: str | None) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for part in _split(value):
        key, sep, rest = part.partition("=")
        if sep and key.strip():
            pairs[key.strip().upper()] = rest.strip()
    return pairs


_instance: As400Servers | None = None
_lock = threading.Lock()


def get_as400_servers() -> As400Servers:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = As400Servers()
    return _instance
