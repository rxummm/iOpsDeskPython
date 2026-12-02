"""服务器列表与切换接口（对齐 ServerController）。"""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.errors import BusinessException, ErrorCode
from app.db.as400_servers import get_as400_servers
from app.db.server_context import get_server, set_server as context_set_server
from app.security import cookies
from app.security.login_user import LoginUser
from app.services.auth_service import get_auth_service

router = APIRouter(prefix="/api/v1/servers", tags=["servers"])


class ServerSwitchDTO(BaseModel):
    server: str = Field(..., min_length=1)


def _cookie_secure() -> bool:
    return get_settings().cookie_secure


def _server_vo(current: str, login_server: str | None, servers, fake_mode: bool, can_switch: bool) -> dict:
    return {
        "current": current,
        "loginServer": login_server,
        "servers": servers,
        "switchable": servers,
        "fakeMode": fake_mode,
        "canSwitch": can_switch,
    }


def _current_server() -> str:
    servers = get_as400_servers()
    context = get_server()
    return servers.normalize(context) if servers.contains(context) else servers.get_default_server()


def _login_server_of(user: LoginUser | None, fallback: str) -> str:
    servers = get_as400_servers()
    if user is None or user.login_server is None or not servers.contains(user.login_server):
        return fallback
    return servers.normalize(user.login_server)


@router.get("/options")
def options():
    """登录页用：匿名可读的 LPAR 列表（不含任何用户态信息）。"""
    servers = get_as400_servers()
    default_server = servers.get_default_server()
    all_servers = servers.servers()
    return {
        "code": 0,
        "message": "success",
        "data": _server_vo(default_server, None, all_servers, servers.is_fake_mode(), False),
    }


@router.get("")
def current(request: Request):
    servers = get_as400_servers()
    user: LoginUser | None = request.state.user if hasattr(request.state, "user") else None
    current_server = _current_server()
    can_switch = user is not None
    login_server = _login_server_of(user, current_server)
    return {
        "code": 0,
        "message": "success",
        "data": _server_vo(current_server, login_server, servers.servers(),
                          servers.is_fake_mode(), can_switch),
    }


@router.post("/switch")
def switch_server(dto: ServerSwitchDTO, request: Request, response: Response):
    servers = get_as400_servers()
    auth_service = get_auth_service()
    user: LoginUser | None = request.state.user if hasattr(request.state, "user") else None
    if not servers.contains(dto.server):
        raise BusinessException(ErrorCode.BAD_REQUEST, "未知的 AS400 服务器: " + dto.server)
    if user is None:
        raise BusinessException(ErrorCode.UNAUTHORIZED)
    target = servers.normalize(dto.server)
    from_server = _current_server()
    login_server = _login_server_of(user, from_server)
    # 审计细节（对齐 AUDIT_DETAIL）
    request.scope["audit_detail"] = f"from={from_server}, to={target}, loginServer={login_server}"
    escape_to_login_server = target == login_server
    # 各 LPAR 用户目录独立：目标机上没有该用户或未启用就不允许进入
    if not escape_to_login_server and not auth_service.exists_enabled(target, user.username):
        raise BusinessException(
            ErrorCode.NO_PERMISSION,
            f"用户 {user.username} 在 {target} 上不存在或未启用，无法切换",
        )
    context_set_server(target)
    # 权限/菜单/用户组都随 LPAR 变化，token 必须重签
    token = auth_service.reissue(user.username, target, login_server)
    secure = _cookie_secure()
    # 旧的 refreshToken 立即吊销（L13）：否则旧 LPAR 的会话在有效期内仍可续期，
    # 同一账号会同时存在两套有效会话。
    auth_service.revoke_refresh(cookies.read(request, cookies.REFRESH))
    cookies.write_server(response, target, secure)
    cookies.write_tokens(response, token.access_token, token.refresh_token, secure)
    # 切换后当前请求视角里的 current 就是目标机
    return {
        "code": 0,
        "message": "success",
        "data": _server_vo(target, login_server, servers.servers(), servers.is_fake_mode(), True),
    }