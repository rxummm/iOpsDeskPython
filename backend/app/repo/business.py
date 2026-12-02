"""业务数据源访问（对齐 RoutingDataSource + businessJdbcTemplate）。

根据当前 ServerContextHolder 选中的 LPAR 路由到对应业务库；
fake-mode=true 时业务库 = 本机 MySQL 的 LPAR 库，否则为外部 AS400 JDBC。
"""

from contextlib import contextmanager
from typing import Iterator

from app.core.config import get_settings
from app.db.as400_servers import get_as400_servers
from app.db.engines import get_business_engine
from app.db.server_context import get_server


def current_engine():
    """当前上下文的路由引擎。无上下文用默认 server 的库。"""
    settings = get_settings()
    if not settings.fake_mode:
        raise RuntimeError("真实 AS400 模式尚未实现，当前仅支持 fake-mode=true")
    servers = get_as400_servers()
    selected = get_server() or servers.get_default_server()
    database = servers.database_of(selected)
    return get_business_engine(database)


@contextmanager
def current_business_conn() -> Iterator:
    """当前业务库的连接上下文管理器，自动提交/回滚与关闭。"""
    engine = current_engine()
    conn = engine.connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()