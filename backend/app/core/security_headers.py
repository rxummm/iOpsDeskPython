"""基础安全响应头（A4）。

注意：HTML 页面的 CSP 需要由托管前端静态文件的 Web 服务器下发（本仓库不包含
该配置），这里只覆盖 API 响应，避免把 CSP 写在 API 上产生"看起来有、实际不生效"
的错觉。生产环境请在前端站点上加：

    Content-Security-Policy: default-src 'self'; img-src 'self' data:;
        style-src 'self' 'unsafe-inline'; script-src 'self';
        connect-src 'self'; frame-ancestors 'none'; base-uri 'self'
"""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        for name, value in _HEADERS.items():
            response.headers.setdefault(name, value)
        # API 响应含个性化数据，禁止中间层缓存；SSE 已自带 no-cache，不会被覆盖
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response


def create_security_headers_middleware(app):
    return SecurityHeadersMiddleware(app)
