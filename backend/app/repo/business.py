"""业务数据源访问：按当前 LPAR 路由到该机本机 Db2 库。

数据全部来自 IBM i，不存在 MySQL 或其他模拟库分支。
"""

from contextlib import contextmanager
from typing import Iterator

from app.db.as400_servers import get_as400_servers
from app.db.engines import get_business_engine
from app.db.server_context import get_server


def current_engine():
    """当前上下文的路由引擎。无上下文用默认 server 的库。"""
    servers = get_as400_servers()
    selected = get_server() or servers.get_default_server()
    return get_business_engine(selected)


@contextmanager
def current_business_conn() -> Iterator:
    """当前业务库的连接上下文管理器，自动提交/回滚与归还连接。"""
    with current_engine().connect() as conn:
        yield conn
