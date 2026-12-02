import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging_setup import bind_log_context, clear_log_context


class TraceMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        trace_id = request.headers.get("X-Trace-Id") or uuid.uuid4().hex
        # 下游（审计、异常日志）统一从 request.state 取，避免只写响应头导致审计
        # TRACE_ID 恒为空（H3）。同时放进 scope，方便其它中间件/扩展读取。
        request.state.trace_id = trace_id
        request.scope["trace_id"] = trace_id
        # 让本次请求内所有日志自动带上 traceId（登录后的 user/server 由认证中间件补）
        bind_log_context(traceId=trace_id)
        try:
            response = await call_next(request)
        finally:
            clear_log_context()
        response.headers["X-Trace-Id"] = trace_id
        return response