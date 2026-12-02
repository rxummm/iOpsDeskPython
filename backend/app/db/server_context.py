"""当前请求选中的 AS400 服务器。

对齐 Java 的 ServerContextHolder：路由/切换后所有业务查询都路由到该服务器
的业务数据源。缓存键必须带 server 前缀，避免切换 LPAR 后缓存串味。
"""

import contextvars
from typing import Callable, TypeVar

from app.core.config import get_settings

T = TypeVar("T")

_SERVER: contextvars.ContextVar[str] = contextvars.ContextVar("as400_server", default=None)  # type: ignore[arg-type]

NO_CONTEXT = "DEFAULT"


def set_server(server: str) -> None:
    _SERVER.set(server)


def get_server() -> str | None:
    return _SERVER.get()


def cache_key(suffix: str) -> str:
    server = _SERVER.get()
    return (server or NO_CONTEXT) + "|" + suffix


def clear() -> None:
    _SERVER.set(None)


def run_with(server: str, action: Callable[[], T]) -> T:
    """在指定 LPAR 上下文执行并恢复原值：切换逻辑只写这一处。"""
    previous = _SERVER.get()
    _SERVER.set(server)
    try:
        return action()
    finally:
        if previous is None:
            _SERVER.set(None)
        else:
            _SERVER.set(previous)


def resolve_effective_server(requested: str | None) -> str:
    from app.db.as400_servers import get_as400_servers

    servers = get_as400_servers()
    return servers.normalize(requested)


def default_server() -> str:
    return get_settings().as400_default_server.upper()