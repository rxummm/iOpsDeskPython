"""认证接口（对齐 AuthController）。"""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.errors import BusinessException, ErrorCode
from app.db.as400_servers import get_as400_servers
from app.security import cookies
from app.services.auth_service import get_auth_service
from app.services.login_rate_limiter import get_login_rate_limiter

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginDTO(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)
    server: str | None = None


def _resolve_server(requested: str | None) -> str:
    servers = get_as400_servers()
    if requested is None or not requested.strip():
        return servers.get_default_server()
    if not servers.contains(requested):
        raise BusinessException(ErrorCode.BAD_REQUEST, "未知的 AS400 服务器: " + requested)
    return servers.normalize(requested)


def _cookie_secure() -> bool:
    return get_settings().cookie_secure


@router.post("/login")
def login(dto: LoginDTO, request: Request, response: Response):
    servers = get_as400_servers()
    limiter = get_login_rate_limiter()
    # IP 限流放在最前面：脚本化的密码喷洒在到达 Signon 之前就该被拦住
    limiter.check(request, dto.username)
    server = _resolve_server(dto.server)
    auth_service = get_auth_service()
    try:
        token = auth_service.login(dto.username, dto.password, server)
    except BusinessException as exc:
        if exc.code == 2002:  # LOGIN_FAILED
            # 按 IP 汇总失败：密码喷洒在每用户名锁定之前就会被拦住
            limiter.record_failure(request)
        raise

    limiter.record_success(request)
    secure = _cookie_secure()
    # 登录即锁定 LPAR：cookie 供未登录请求路由，token 内的 srv 声明才是权威
    cookies.write_server(response, server, secure)
    cookies.write_tokens(response, token.access_token, token.refresh_token, secure)
    # 令牌只走 HttpOnly Cookie，响应体不再回传
    return {"code": 0, "message": "success", "data": {"expiresIn": token.expires_in}}


@router.post("/refresh")
def refresh(request: Request, response: Response):
    refresh_token = cookies.read(request, cookies.REFRESH)
    if refresh_token is None or not refresh_token.strip():
        raise BusinessException(ErrorCode.UNAUTHORIZED)
    token = get_auth_service().refresh(refresh_token)
    secure = _cookie_secure()
    cookies.write_tokens(response, token.access_token, token.refresh_token, secure)
    return {"code": 0, "message": "success", "data": {"expiresIn": token.expires_in}}


@router.post("/logout")
def logout(request: Request, response: Response):
    # 登出即吊销当前 refreshToken；access token 30 分钟寿命，不额外维护黑名单
    get_auth_service().revoke_refresh(cookies.read(request, cookies.REFRESH))
    secure = _cookie_secure()
    cookies.clear_tokens(response, secure)
    cookies.clear_server(response, secure)
    return {"code": 0, "message": "success", "data": None}