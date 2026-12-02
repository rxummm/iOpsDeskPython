"""SQLAlchemy 引擎工厂：1 个控制库 + 按 LPAR 延迟创建的 4 个业务库。

控制库永远固定（CONTROL_DATABASE），业务库按当前请求路由的 server 选择，
对齐 Java 的 RoutingDataSource + 多数据源配置。
"""

import threading
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.config import get_settings

_lock = threading.Lock()
_business_engines: dict[str, Engine] = {}


def _url(database: str) -> str:
    settings = get_settings()
    params = settings.mysql_params.lstrip("?").strip() or "charset=utf8mb4"
    return (
        f"mysql+pymysql://{settings.mysql_username}:{settings.mysql_password}"
        f"@{settings.mysql_host}:{settings.mysql_port}/{database}?{params}"
    )


@lru_cache(maxsize=1)
def get_control_engine() -> Engine:
    """控制库引擎（iopsdeskdb）：LOGIN_ATTEMPT / USER_TOKEN_VERSION / REVOKED_TOKEN / ERROR_CODE。"""
    settings = get_settings()
    return create_engine(
        _url(settings.mysql_control_database),
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=5,
        max_overflow=10,
    )


def get_business_engine(database: str) -> Engine:
    """按库名取业务引擎，首次访问才创建连接池。"""
    with _lock:
        engine = _business_engines.get(database)
        if engine is None:
            engine = create_engine(
                _url(database),
                pool_pre_ping=True,
                pool_recycle=1800,
                pool_size=5,
                max_overflow=10,
            )
            _business_engines[database] = engine
        return engine


def dispose_all() -> None:
    """应用关闭时释放全部连接池。"""
    with _lock:
        for engine in _business_engines.values():
            engine.dispose()
        _business_engines.clear()
    get_control_engine.cache_clear()
    from app.db import engines as _self