"""权限申请与审批接口（对齐 AccessRequestController + AccessRequestService）。

用户接口 /api/v1/access/*，只需已登录：
- 菜单树（带 level）/ 可申请目录
- 提交/撤回/我的申请/待办收件箱
- 审批通过（生成 ACTIVE grant）+ 拒绝
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.core.errors import BusinessException, ErrorCode
from app.core.pagination import paginate
from app.core.serde import fmt_datetime
from app.core.config import get_settings
from app.repo import access_data as repo
from app.repo.tables import find_menu_by_key, select_all_menus
from app.services.access_evaluator import get_access_evaluator
from app.services.audit_service import get_audit_service
from app.services.group_query import query_groups
from app.services.guard import require_login
from app.services.menu_service import MenuPermissionService

router = APIRouter(prefix="/api/v1/access", tags=["access"])

_GRANT_SOURCE_SELF = "SELF"
_GRANT_STATUS_ACTIVE = "ACTIVE"
_GRANT_CAP_USE = "USE"


class AccessRequestPayload(BaseModel):
    menuKey: str = Field(..., min_length=1, max_length=64)
    reason: str = Field(..., min_length=10, max_length=500)
    expireDays: int = Field(..., ge=1, le=365)


class ApprovePayload(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class RejectPayload(BaseModel):
    note: str = Field(..., min_length=1, max_length=500)


class _RequestVoContext:
    """列表 VO 上下文：菜单与用户求值各取一次，避免逐行查询（M6）。

    level/banned 反映的是**申请人**对该菜单的当前状态（L8），而不是查看者；
    审批人需要这个信息判断"批了之后用户能不能真的用上"。
    """

    def __init__(self) -> None:
        self._menus = {str(menu.menu_key).upper(): menu for menu in select_all_menus()}
        self._evaluator = get_access_evaluator()
        self._levels: dict[tuple[str, str], tuple[int, bool]] = {}

    def _level_of(self, username: str, menu_key: str) -> tuple[int, bool]:
        key = ((username or "").upper(), (menu_key or "").upper())
        cached = self._levels.get(key)
        if cached is None:
            evaluation = self._evaluator.evaluate(username, query_groups(username))
            cached = (evaluation.level(menu_key), key[1] in evaluation.banned)
            self._levels[key] = cached
        return cached

    def describe(self, row: repo.AccessRequestRow) -> dict:
        menu = self._menus.get((row.menu_key or "").upper())
        level, banned = self._level_of(row.username, row.menu_key)
        return {
            "id": row.id,
            "username": row.username,
            "menuKey": row.menu_key,
            "reason": row.reason,
            "expireDays": row.expire_days,
            "status": row.status,
            "approver": row.approver or "",
            "approveNote": row.approve_note or "",
            "grantId": row.grant_id,
            "createTime": fmt_datetime(row.create_time),
            "decideTime": fmt_datetime(row.decide_time),
            "level": level,
            "banned": banned,
            "scope": (menu.zone or "WORK") if menu is not None else "WORK",
        }


def _now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.get("/menus")
def access_menus(request: Request):
    user = require_login(request)
    result = MenuPermissionService().get_menus(user)
    return {"code": 0, "message": "success", "data": result["menus"]}


@router.get("/catalog")
def access_catalog(request: Request):
    """可申请目录：只返回 WORK 区 MENU 叶子节点且当前 level < 2。"""
    user = require_login(request)
    evaluator = get_access_evaluator()
    groups = query_groups(user.username)
    all_menus = select_all_menus()
    result = []
    for menu in all_menus:
        if not menu.is_active:
            continue
        if (menu.zone or "").upper() != "WORK":
            continue
        if (menu.menu_type or "").upper() != "MENU":
            continue
        # 叶子：没有任何子节点以它为父
        if any((m.parent_key or "").upper() == (menu.menu_key or "").upper() for m in all_menus):
            continue
        level = evaluator.level_of(user.username, groups, menu.menu_key)
        if level >= 2:
            continue
        result.append({
            "menuKey": menu.menu_key,
            "menuName": menu.menu_name,
            "zone": menu.zone or "WORK",
            "ownerGroup": menu.owner_group or "",
            "level": level,
        })
    return {"code": 0, "message": "success", "data": result}


@router.post("/requests")
def submit_request(request: Request, payload: AccessRequestPayload):
    user = require_login(request)
    menu_key = payload.menuKey.strip().upper()
    menu = find_menu_by_key(menu_key)
    if menu is None or not menu.is_active:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND, "菜单不存在或不可用")
    cooldown_days = get_settings().access_decision_cooldown_days
    if cooldown_days > 0 and repo.recent_decided(user.username, menu_key, cooldown_days):
        raise BusinessException(
            ErrorCode.BAD_REQUEST,
            f"同一权限 {cooldown_days} 天内已申请过，请勿重复提交",
        )
    # 去重下推到单条 INSERT，不再依赖"先查后插"（M2）
    request_id = repo.insert_request(
        user.username, menu_key, payload.reason.strip(), payload.expireDays
    )
    if request_id is None:
        raise BusinessException(ErrorCode.BAD_REQUEST, "该权限已有待审批的申请，请勿重复提交")
    get_audit_service().log_request(request, "ACCESS_REQUEST_SUBMIT",
                                    target=f"access#{menu_key}")
    return {"code": 0, "message": "success", "data": request_id}


@router.get("/requests/mine")
def my_requests(request: Request, status: str | None = None, page: int = 1, size: int = 10):
    user = require_login(request)
    page, size = paginate(page, size)
    total = repo.count_requests(user.username, status)
    rows = repo.page_requests(user.username, status, page, size)
    context = _RequestVoContext()
    return {
        "code": 0, "message": "success",
        "data": {
            "records": [context.describe(r) for r in rows],
            "total": total,
            "page": page,
            "size": size,
        },
    }


@router.post("/requests/{request_id}/cancel")
def cancel_request(request_id: int, request: Request):
    user = require_login(request)
    existing = repo.find_request(request_id)
    if existing is None:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    if existing.username.upper() != user.username.upper():
        raise BusinessException(ErrorCode.NO_PERMISSION)
    if existing.status != "PENDING":
        raise BusinessException(ErrorCode.BAD_REQUEST, "只有待审批的申请可以撤回")
    repo.cancel_request(request_id, user.username)
    get_audit_service().log_request(request, "ACCESS_REQUEST_CANCEL",
                                    target=f"access#{request_id}")
    return {"code": 0, "message": "success", "data": None}


@router.get("/requests/inbox")
def inbox(request: Request, page: int = 1, size: int = 10):
    user = require_login(request)
    page, size = paginate(page, size)
    total, rows = repo.page_pending_for_approver(user.username, page, size)
    context = _RequestVoContext()
    return {
        "code": 0, "message": "success",
        "data": {
            "records": [context.describe(r) for r in rows],
            "total": total,
            "page": page,
            "size": size,
        },
    }


@router.post("/requests/{request_id}/approve")
def approve_request(request_id: int, request: Request, payload: ApprovePayload):
    user = require_login(request)
    existing = repo.find_request(request_id)
    if existing is None:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    if existing.status != "PENDING":
        raise BusinessException(ErrorCode.BAD_REQUEST, "该申请已处理")
    if not repo.is_approver_for(user.username, existing.menu_key) \
            and not get_access_evaluator().is_admin(user.username):
        raise BusinessException(ErrorCode.NO_PERMISSION)

    menu = find_menu_by_key(existing.menu_key)
    if menu is None or not menu.is_active or menu.menu_type == "DIR":
        raise BusinessException(ErrorCode.NO_PERMISSION, "该菜单已不可申请，无法批准")
    zone = (menu.zone or "WORK").upper()
    mtype = (menu.menu_type or "MENU").upper()
    if zone != "WORK" or mtype != "MENU":
        raise BusinessException(ErrorCode.NO_PERMISSION, "该菜单已不可申请，无法批准")
    expire_at = None
    if existing.expire_days:
        expire_at = _now_naive() + timedelta(days=max(1, min(365, existing.expire_days)))

    try:
        _, grant_id = repo.approve_request_and_upsert_grant(
            request_id=request_id,
            subject_type="USER",
            subject_id=existing.username,
            menu_key=existing.menu_key,
            cap=_GRANT_CAP_USE,
            source=_GRANT_SOURCE_SELF,
            status=_GRANT_STATUS_ACTIVE,
            reason="审批批准: " + (payload.note or ""),
            requested_by=existing.username,
            approved_by=user.username,
            expire_at=expire_at,
            approver=user.username,
            note=payload.note,
        )
    except ValueError:
        raise BusinessException(ErrorCode.BAD_REQUEST, "该申请已处理")
    repo.notify_best_effort(
        existing.username, "权限申请已通过",
        f"你对 {existing.menu_key} 的权限申请已审批通过。", "ACCESS",
        link=f"/access/requests/mine?id={request_id}",
    )
    get_access_evaluator().evict_all()
    get_audit_service().log_request(request, "ACCESS_REQUEST_APPROVE",
                                    target=f"access#{request_id}")
    return {"code": 0, "message": "success", "data": None}


@router.post("/requests/{request_id}/reject")
def reject_request(request_id: int, request: Request, payload: RejectPayload):
    user = require_login(request)
    existing = repo.find_request(request_id)
    if existing is None:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    if existing.status != "PENDING":
        raise BusinessException(ErrorCode.BAD_REQUEST, "该申请已处理")
    if not repo.is_approver_for(user.username, existing.menu_key) \
            and not get_access_evaluator().is_admin(user.username):
        raise BusinessException(ErrorCode.NO_PERMISSION)
    updated = repo.decide_request(request_id, "REJECTED", user.username, payload.note, None)
    if not updated:
        raise BusinessException(ErrorCode.BAD_REQUEST, "该申请已处理")
    repo.notify_best_effort(
        existing.username, "权限申请被拒绝",
        f"你对 {existing.menu_key} 的权限申请已被拒绝：{payload.note}", "ACCESS",
        link=f"/access/requests/mine?id={request_id}",
    )
    get_audit_service().log_request(request, "ACCESS_REQUEST_REJECT",
                                    target=f"access#{request_id}")
    return {"code": 0, "message": "success", "data": None}