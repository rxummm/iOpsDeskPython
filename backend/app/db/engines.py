"""引擎工厂：控制库固定在默认 LPAR，业务库按当前 LPAR 路由。

控制库与业务库都在 Db2 for i 上，通过 ODBC 连接（见 app/db/db2.py）。
调用形状保持 `engine.connect()` / `engine.begin()`，仓库层不必跟着改。
"""

from app.db import db2
from app.db.as400_servers import get_as400_servers


def get_control_engine() -> db2.Engine:
    servers = get_as400_servers()
    return db2.Engine(servers.control_server(), servers.control_schema())


def get_business_engine(server: str) -> db2.Engine:
    """按 LPAR 取业务引擎（同一个 LPAR 共用一个连接池）。"""
    return db2.Engine(server)


def dispose_all() -> None:
    """应用关闭时释放全部连接。"""
    db2.dispose()
