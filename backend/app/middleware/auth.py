"""认证 + 服务器路由中间件（对齐 JwtAuthenticationFilter + ServerRoutingFilter）。

- 读取 access_token Cookie -> 解析 + 版本比对，失败一律按匿名处理（不抛异常）
- token 里的 srv 声明优先于 cookie/请求头，避免客户端伪造 X-AS400-Server
- 未带有效 token 时按 AS400_SERVER Cookie 路由，都没有用默认 server
"""

import logging
from contextlib import asynccontextmanager

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.logging_setup import bind_log_context
from app.db.as400_servers import get_as400_servers
from app.db.server_context import set_server as context_set_server
from app.security.cookies import ACCESS, SERVER, read
from app.security.jwt import get_jwt_provider
from app.security.login_user import LoginUser
from app.services.token_version import get_token_version_service

logger = logging.getLogger(__name__)


class AuthAndRoutingMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.servers = get_as400_servers()
        self.jwt_provider = get_jwt_provider()
        self.token_version = get_token_version_service()

    async def dispatch(self, request: Request, call_next):
        user = self._authenticate(request)
        # 无有效 token 或版本不匹配 -> 匿名
        if user is not None:
            request.state.user = user
            if user.server and self.servers.contains(user.server):
                context_set_server(user.server)
            bind_log_context(username=user.username, server=user.server)
        else:
            request.state.user = None
            requested = read(request, SERVER)
            if self.servers.contains(requested):
                server = self.servers.normalize(requested)
            else:
                server = self.servers.get_default_server()
            context_set_server(server)
            bind_log_context(server=server)

        response = await call_next(request)
        return response

    def _authenticate(self, request: Request) -> LoginUser | None:
        token = read(request, ACCESS)
        if not token:
            return None
        try:
            user = self.jwt_provider.parse_access(token)
            if not self.token_version.matches(user.username, user.token_version):
                logger.debug("令牌版本已失效（强制下线）username=%s", user.username)
                return None
            return user
        except Exception as exc:
            logger.debug("忽略无效 access token: %s", exc)
            return None


def create_auth_middleware(app):
    return AuthAndRoutingMiddleware(app)