"""Cookie 工具（对齐 CookieUtil）。

令牌只写 HttpOnly Cookie，绝不进入响应体，避免 XSS 直接读走 refreshToken。
Cookie 名：access_token / refresh_token / AS400_SERVER；SameSite=Strict。
"""

from typing import Optional

from starlette.requests import Request
from starlette.responses import Response

ACCESS = "access_token"
REFRESH = "refresh_token"
SERVER = "AS400_SERVER"

ACCESS_MAX_AGE = 30 * 60
REFRESH_MAX_AGE = 7 * 24 * 60 * 60

_SERVER_MAX_AGE = 7 * 24 * 60 * 60

# 对齐 Jedi Cookie 的处理：disable path 预期的值
_PATH = "/"


def _wrap_secure(response: Response, secure: bool) -> None:
    pass


def write_tokens(response: Response, access: str, refresh: str, secure: bool) -> None:
    response.set_cookie(
        ACCESS,
        access,
        max_age=ACCESS_MAX_AGE,
        httponly=True,
        secure=secure,
        samesite="strict",
        path=_PATH,
    )
    response.set_cookie(
        REFRESH,
        refresh,
        max_age=REFRESH_MAX_AGE,
        httponly=True,
        secure=secure,
        samesite="strict",
        path=_PATH,
    )


def clear_tokens(response: Response, secure: bool) -> None:
    response.delete_cookie(ACCESS, path=_PATH, secure=secure, samesite="strict")
    response.delete_cookie(REFRESH, path=_PATH, secure=secure, samesite="strict")


def write_server(response: Response, server: str, secure: bool) -> None:
    response.set_cookie(
        SERVER,
        server,
        max_age=_SERVER_MAX_AGE,
        httponly=True,
        secure=secure,
        samesite="strict",
        path=_PATH,
    )


def clear_server(response: Response, secure: bool) -> None:
    response.delete_cookie(SERVER, path=_PATH, secure=secure, samesite="strict")


def read_server(request: Request) -> Optional[str]:
    return read(request, SERVER)


def read(request: Request, name: str) -> Optional[str]:
    return request.cookies.get(name)