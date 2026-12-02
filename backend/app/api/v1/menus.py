"""菜单接口（对齐 MenuController）。

必须匿名可访问：无有效 JWT 只返回 PUBLIC 菜单。
"""

from fastapi import APIRouter, Request

from app.security.login_user import LoginUser
from app.services.menu_service import get_menu_service

router = APIRouter(prefix="/api/v1/menus", tags=["menus"])


@router.get("")
def menus(request: Request):
    user: LoginUser | None = request.state.user if hasattr(request.state, "user") else None
    data = get_menu_service().get_menus(user)
    return {"code": 0, "message": "success", "data": data}