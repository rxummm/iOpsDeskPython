"""服务器列表接口。

一个会话只属于一台 LPAR：登录时选了哪台，菜单、权限、业务数据就全部来自那台。
各 LPAR 的简名与口令互相独立，因此切换 LPAR 必须重新登录，这里不提供
「切换」接口，只下发当前会话所在的 LPAR 与可选的 LPAR 列表。
"""

from fastapi import APIRouter, Request

from app.db.as400_servers import get_as400_servers
from app.db.server_context import get_server
from app.security.login_user import LoginUser

router = APIRouter(prefix="/api/v1/servers", tags=["servers"])


def _current_server() -> str:
    servers = get_as400_servers()
    context = get_server()
    return servers.normalize(context) if servers.contains(context) else servers.get_default_server()


def _server_vo(current: str, servers: list[str]) -> dict:
    return {
        "current": current,
        "servers": servers,
    }


@router.get("/options")
def options():
    """登录页用：匿名可读的 LPAR 列表（不含任何用户态信息）。"""
    servers = get_as400_servers()
    return {
        "code": 0,
        "message": "success",
        "data": _server_vo(servers.get_default_server(), servers.servers()),
    }


@router.get("")
def current(request: Request):
    """当前会话所在的 LPAR。token 里的 srv 声明已在中间件里写进请求上下文。"""
    user: LoginUser | None = request.state.user if hasattr(request.state, "user") else None
    servers = get_as400_servers()
    vo = _server_vo(_current_server(), servers.servers())
    return {"code": 0, "message": "success", "data": vo}
