"""AS400 服务器逻辑配置（对齐 As400Servers）：解析 servers / databases / hosts 映射。"""

import threading

from app.core.config import get_settings


class As400Servers:
    """4 台 AS400 服务器的逻辑配置。当前 fake-mode=true，用 MySQL 库模拟。"""

    def __init__(self) -> None:
        settings = get_settings()
        self.fake_mode = settings.fake_mode
        self.default_server = self._norm(settings.as400_default_server)
        self._servers = sorted({self._norm(s) for s in _split(settings.as400_servers)})
        self._databases: dict[str, str] = {}
        for pair in _split(settings.as400_server_databases):
            if "=" in pair:
                key, _, value = pair.partition("=")
                self._databases[self._norm(key)] = value.strip()
        self._hosts: dict[str, str] = {}
        for pair in _split(settings.as400_server_hosts):
            if "=" in pair:
                key, _, value = pair.partition("=")
                self._hosts[self._norm(key)] = value.strip()
        if self.default_server not in self._servers:
            raise ValueError(f"默认 AS400 服务器 {self.default_server} 不在 servers 列表中")
        if not self.fake_mode:
            missing = [s for s in self._servers if not self._hosts.get(s)]
            if missing:
                raise ValueError(f"真实 AS400 模式必须为每个 LPAR 配置 server-hosts，缺失: {missing}")

    def contains(self, server: str | None) -> bool:
        # 显式拒绝空值：_norm 会把空串回落成默认服务器，导致 contains("") 为真（L2）
        if server is None or not str(server).strip():
            return False
        return self._norm(server) in self._servers

    def normalize(self, server: str | None) -> str:
        return self.default_server if server is None else self._norm(server)

    def database_of(self, server: str) -> str:
        db = self._databases.get(self.normalize(server))
        if not db:
            raise ValueError(f"未配置 AS400 服务器对应的数据库: {server}")
        return db

    def server_of(self, database: str | None) -> str | None:
        """库名 -> LPAR 名（database_of 的反向查询）。

        模拟模式下监控表 SERVER_NAME 存的是 MySQL 库名，而界面列头是「服务器」，
        接口层需要把库名换回 LPAR；真实 AS400 模式没有这层映射，返回 None
        由调用方原样保留。
        """
        name = (database or "").strip().lower()
        if not name:
            return None
        for server, mapped in self._databases.items():
            if mapped.lower() == name:
                return server
        return None

    def host_of(self, server: str) -> str:
        host = self._hosts.get(self.normalize(server))
        return host or get_settings().as400_host

    def servers(self) -> list[str]:
        return list(self._servers)

    def is_fake_mode(self) -> bool:
        return self.fake_mode

    @staticmethod
    def _norm(value: str | None) -> str:
        value = (value or "").strip().upper()
        return value or "US400CND"

    # 按 server 获取数据库的便捷方法
    def get_default_server(self) -> str:
        return self.default_server


def _split(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


_instance: As400Servers | None = None
_lock = threading.Lock()


def get_as400_servers() -> As400Servers:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = As400Servers()
    return _instance