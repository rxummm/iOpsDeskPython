"""登录态与功能权限守卫（对齐 Java 侧 HttpServletRequest 取 LoginUser + MenuPermissionService.canXxx）。

所有受保护的业务接口统一从这里取当前用户并做 level 校验：
- 未登录访问 -> 1002 / HTTP 401
- level < 期望值 -> 2003 / HTTP 403
"""

from typing import Optional

from fastapi import Request

from app.core.errors import BusinessException, ErrorCode
from app.security.login_user import LoginUser
from app.services.access_evaluator import get_access_evaluator
from app.services.group_query import query_groups


def current_user(request: Request) -> Optional[LoginUser]:
    return request.state.user if hasattr(request.state, "user") else None


def require_login(request: Request) -> LoginUser:
    user = current_user(request)
    if user is None:
        raise BusinessException(ErrorCode.UNAUTHORIZED)
    return user


def _level_of(user: LoginUser, menu_key: str) -> int:
    if not menu_key:
        return 0
    return get_access_evaluator().level_of(user.username, query_groups(user.username), menu_key)


def require_can_view(request: Request, menu_key: str) -> LoginUser:
    """canView(menuKey)：当前用户 level >= 1。"""
    user = require_login(request)
    if _level_of(user, menu_key) < 1:
        raise BusinessException(ErrorCode.NO_PERMISSION)
    return user


def require_can_use(request: Request, menu_key: str) -> LoginUser:
    """canUse(menuKey)：当前用户 level >= 2。"""
    user = require_login(request)
    if _level_of(user, menu_key) < 2:
        raise BusinessException(ErrorCode.NO_PERMISSION)
    return user