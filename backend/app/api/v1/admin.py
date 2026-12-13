"""管理端接口（对齐 AdminController + AccessAdminController + SecurityAdminController）。

所有接口需要 canUse(SYSTEM)：
- 权限配置：菜单 CRUD / 路由同步 / 缓存重载 / 错误码重载
- 授权管理：批量授权 / 撤销 / 审批人管理
- 安全管理：会话吊销 / 登录解锁
- 审计日志查询（只读）与 Excel 导出
"""

import io
from typing import Annotated

import openpyxl
from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field

from app.core.errors import BusinessException, ErrorCode, get_error_code_registry
from app.core.namespace import EFFECTIVE_ACCESS_CACHE, MENUS_CACHE, USER_GROUPS_CACHE
from app.core.pagination import paginate
from app.core.serde import fmt_datetime
from app.repo import access_data as repo
from app.repo import tables as table_repo
from app.services.access_evaluator import get_access_evaluator
from app.services.audit_service import get_audit_service
from app.services.guard import require_can_use
from app.services import login_attempt_store
from app.services.token_version import get_token_version_service

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

_SYSTEM_KEY = "SYSTEM"


class MenuPayload(BaseModel):
    menuKey: str = Field(..., max_length=64)
    menuName: str = Field(..., max_length=128)
    parentKey: str | None = Field(default=None, max_length=64)
    menuType: str | None = Field(default="MENU", max_length=16)
    zone: str | None = Field(default="WORK", max_length=16)
    ownerGroup: str | None = Field(default=None, max_length=64)
    routeName: str | None = Field(default=None, max_length=128)
    path: str | None = Field(default=None, max_length=255)
    component: str | None = Field(default=None, max_length=255)
    icon: str | None = Field(default=None, max_length=64)
    sortOrder: int = 0
    enabled: int = 1
    visible: int = 1


class RouteSyncItem(BaseModel):
    menuKey: str = Field(..., max_length=64)
    menuName: str = Field(..., max_length=128)
    routeName: str | None = Field(default=None, max_length=128)
    path: str | None = Field(default=None, max_length=255)
    component: str | None = Field(default=None, max_length=255)
    zone: str | None = Field(default="WORK", max_length=16)
    ownerGroup: str | None = Field(default=None, max_length=64)
    parentKey: str | None = Field(default=None, max_length=64)


class BatchGrantPayload(BaseModel):
    subjectType: str = Field(..., max_length=16)
    subjectIds: list[str] = Field(..., max_length=200)
    menuKeys: list[str] = Field(..., max_length=500)
    cap: str = Field(..., max_length=8)
    reason: str | None = Field(default=None, max_length=500)
    expireAt: str | None = Field(default=None, max_length=32)


class ApproverPayload(BaseModel):
    scopeType: str = Field(..., max_length=16)
    scopeId: str | None = Field(default=None, max_length=64)
    username: str = Field(..., max_length=64)
    remark: str | None = Field(default=None, max_length=300)


# ---------------------------------------------------------------- 配置

def _invalidate_menu_caches() -> None:
    """菜单结构变化后必须清理求值缓存（H5）。

    此前只有 `/permissions/reload` 会清，菜单增删改后求值器最多 5 分钟仍用旧快照：
    删掉的菜单仍能通过 require_can_use，新增菜单对所有人不可见。
    """
    MENUS_CACHE.clear()
    EFFECTIVE_ACCESS_CACHE.clear()
    USER_GROUPS_CACHE.clear()


@router.post("/permissions/reload")
def reload_permissions(request: Request):
    require_can_use(request, _SYSTEM_KEY)
    _invalidate_menu_caches()
    return {"code": 0, "message": "success", "data": None}


@router.post("/error-codes/reload")
def reload_error_codes(request: Request):
    require_can_use(request, _SYSTEM_KEY)
    get_error_code_registry().reload()
    return {"code": 0, "message": "success", "data": None}


@router.get("/menus")
def admin_menus(request: Request):
    require_can_use(request, _SYSTEM_KEY)
    return {"code": 0, "message": "success", "data": table_repo.list_menu_admin()}


def _validate_menu_payload(payload: MenuPayload, check_parent: bool = True) -> None:
    key = (payload.menuKey or "").strip().upper()
    zone = (payload.zone or "WORK").strip().upper()
    menu_type = (payload.menuType or "MENU").strip().upper()
    if not key:
        raise BusinessException(ErrorCode.BAD_REQUEST, "menuKey 不能为空")
    if key in {"ROOT_PUBLIC", "ROOT_WORK", "ROOT_OPS"}:
        raise BusinessException(ErrorCode.BAD_REQUEST, "固定根节点不允许被修改或删除")
    if zone not in {"PUBLIC", "WORK", "OPS"}:
        raise BusinessException(ErrorCode.BAD_REQUEST, "zone 必须是 PUBLIC/WORK/OPS")
    if menu_type not in {"DIR", "MENU"}:
        raise BusinessException(ErrorCode.BAD_REQUEST, "menuType 必须是 DIR/MENU")
    if zone == "PUBLIC" and menu_type != "DIR":
        raise BusinessException(ErrorCode.BAD_REQUEST, "PUBLIC 区只允许创建目录节点")
    if zone == "OPS" and payload.ownerGroup:
        raise BusinessException(ErrorCode.BAD_REQUEST, "OPS 区不允许设置归属组")
    if check_parent and payload.parentKey:
        parent_key = payload.parentKey.strip().upper()
        existing = table_repo.list_menu_admin()
        if parent_key not in {m["menuKey"] for m in existing}:
            raise BusinessException(ErrorCode.BAD_REQUEST, f"父节点 {payload.parentKey} 不存在")
    if check_parent and not payload.parentKey:
        raise BusinessException(ErrorCode.BAD_REQUEST, "必须选择父节点（固定根不允许作为新建对象）")


@router.post("/menus")
def create_menu(request: Request, payload: MenuPayload):
    require_can_use(request, _SYSTEM_KEY)
    _validate_menu_payload(payload)
    existing_keys = [m["menuKey"] for m in table_repo.list_menu_admin()]
    if payload.menuKey.strip().upper() in existing_keys:
        raise BusinessException(ErrorCode.BAD_REQUEST, "menuKey 已存在")
    try:
        table_repo.insert_menu(payload.model_dump(), existing_keys)
    except ValueError as exc:
        raise BusinessException(ErrorCode.BAD_REQUEST, str(exc))
    _invalidate_menu_caches()
    return {"code": 0, "message": "success", "data": None}


@router.put("/menus/{menu_key}")
def update_menu(menu_key: str, request: Request, payload: MenuPayload):
    require_can_use(request, _SYSTEM_KEY)
    payload.menuKey = menu_key
    _validate_menu_payload(payload, check_parent=False)
    updated = table_repo.update_menu(menu_key, payload.model_dump())
    if not updated:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND, "菜单不存在")
    _invalidate_menu_caches()
    return {"code": 0, "message": "success", "data": None}


@router.delete("/menus/{menu_key}")
def delete_menu(menu_key: str, request: Request):
    require_can_use(request, _SYSTEM_KEY)
    key = menu_key.strip().upper()
    if key in {"ROOT_PUBLIC", "ROOT_WORK", "ROOT_OPS"}:
        raise BusinessException(ErrorCode.BAD_REQUEST, "固定根节点不允许被删除")
    if table_repo.count_menu_children(key) > 0:
        raise BusinessException(ErrorCode.BAD_REQUEST, "存在子节点，请先删除子节点")
    # 菜单与授权同一事务删除（M8），随后失效求值缓存（H5）
    count = table_repo.delete_menu_cascade(key)
    if count <= 0:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND, "菜单不存在")
    _invalidate_menu_caches()
    return {"code": 0, "message": "success", "data": None}


@router.post("/routes/sync")
def sync_routes(request: Request, payload: list[RouteSyncItem]):
    require_can_use(request, _SYSTEM_KEY)
    existing = table_repo.list_menu_admin()
    existing_keys = {m["menuKey"] for m in existing}
    created = 0
    for item in payload:
        key = (item.menuKey or "").strip().upper()
        if not key or key in existing_keys:
            continue
        if key in {"ROOT_PUBLIC", "ROOT_WORK", "ROOT_OPS"}:
            continue
        zone = (item.zone or "WORK").strip().upper()
        if zone not in {"PUBLIC", "WORK", "OPS"}:
            continue
        parent = (item.parentKey or "").strip().upper() or _default_parent(zone)
        if parent not in existing_keys:
            continue
        menu = {
            "menuKey": key,
            "menuName": (item.menuName or item.routeName or key).strip(),
            "sortOrder": 50,
            "parentKey": parent,
            "menuType": "DIR" if zone == "PUBLIC" else "MENU",
            "routeName": (item.routeName or "").strip() or None,
            "icon": "",
            "enabled": 1,
            "visible": 1,
            "path": (item.path or "").strip() or None,
            "component": (item.component or "").strip() or None,
            "zone": zone,
            "ownerGroup": (item.ownerGroup or "").strip() or None,
        }
        table_repo.insert_menu(menu, list(existing_keys) + [key])
        existing_keys.add(key)
        created += 1
    if created:
        _invalidate_menu_caches()
    return {"code": 0, "message": "success", "data": created}


def _default_parent(zone: str) -> str:
    if zone == "PUBLIC":
        return "ROOT_PUBLIC"
    if zone == "OPS":
        return "ROOT_OPS"
    return "ROOT_WORK"


# ---------------------------------------------------------------- 授权管理

_ALLOWED_CAP = {
    "USER": {"USE", "VIEW", "NONE"},
    "GROUP": {"USE", "VIEW"},
    "EVERYONE": {"VIEW"},
}
_ALLOWED_SUBJECT = {"USER", "GROUP", "EVERYONE"}


def _to_grant_vo(row: repo.AccessGrantRow) -> dict:
    return {
        "id": row.id,
        "subjectType": row.subject_type,
        "subjectId": row.subject_id,
        "menuKey": row.menu_key,
        "cap": row.cap,
        "source": row.source,
        "status": row.status,
        "reason": row.reason or "",
        "requestedBy": row.requested_by or "",
        "approvedBy": row.approved_by or "",
        "effectiveFrom": fmt_datetime(row.effective_from),
        "expireAt": fmt_datetime(row.expire_at),
        "createTime": fmt_datetime(row.create_time),
        "updateTime": fmt_datetime(row.update_time),
    }


def _to_approver_vo(row: repo.AccessApproverRow) -> dict:
    return {
        "id": row.id,
        "scopeType": row.scope_type,
        "scopeId": row.scope_id or "",
        "username": row.username,
        "enabled": row.enabled,
        "remark": row.remark or "",
    }


def _validate_grant(subject_type: str, subject_id: str, menu_key: str, cap: str, menu=None) -> None:
    stype = (subject_type or "").strip().upper()
    key = (menu_key or "").strip().upper()
    capability = (cap or "").strip().upper()
    sid = (subject_id or "").strip()
    if stype not in _ALLOWED_SUBJECT:
        raise BusinessException(ErrorCode.BAD_REQUEST, "subjectType 必须是 USER/GROUP/EVERYONE")
    if not sid:
        raise BusinessException(ErrorCode.BAD_REQUEST, "subjectId 不能为空")
    if capability not in _ALLOWED_CAP[stype]:
        raise BusinessException(ErrorCode.BAD_REQUEST, f"{stype} 不允许赋权 {capability}")
    if menu is None:
        menu = table_repo.find_menu_by_key(key)
    if menu is None or not menu.is_active:
        raise BusinessException(ErrorCode.BAD_REQUEST, f"菜单 {menu_key} 不存在或不可用")
    if (menu.menu_type or "").strip().upper() == "DIR":
        raise BusinessException(ErrorCode.BAD_REQUEST, f"目录节点 {menu_key} 不允许直接授权")
    if (menu.zone or "").strip().upper() == "OPS" and stype != "USER":
        raise BusinessException(ErrorCode.BAD_REQUEST, "OPS 区只允许对具体用户授权")


@router.get("/access/grants")
def list_grants(request: Request, subjectType: str | None = None,
                subjectId: str | None = None, menuKey: str | None = None):
    require_can_use(request, _SYSTEM_KEY)
    rows = repo.list_grants(subjectType, subjectId, menuKey)
    return {"code": 0, "message": "success", "data": [_to_grant_vo(r) for r in rows]}


@router.get("/access/grants/by-menu/{menu_key}")
def grants_by_menu(menu_key: str, request: Request):
    require_can_use(request, _SYSTEM_KEY)
    rows = repo.list_grants_by_menu(menu_key)
    return {"code": 0, "message": "success", "data": [_to_grant_vo(r) for r in rows]}


@router.post("/access/grants/batch")
def batch_grants(request: Request, payload: BatchGrantPayload):
    user = require_can_use(request, _SYSTEM_KEY)
    stype = payload.subjectType.strip().upper()
    if stype not in _ALLOWED_SUBJECT:
        raise BusinessException(ErrorCode.BAD_REQUEST, "subjectType 必须是 USER/GROUP/EVERYONE")
    subject_ids = list(dict.fromkeys(s.strip() for s in payload.subjectIds if s and s.strip()))
    menu_keys = list(dict.fromkeys(m.strip().upper() for m in payload.menuKeys if m and m.strip()))
    if stype == "EVERYONE":
        subject_ids = ["*"]
    if not subject_ids or not menu_keys:
        raise BusinessException(ErrorCode.BAD_REQUEST, "subjectIds/menuKeys 不能为空")
    if len(subject_ids) * len(menu_keys) > 500:
        raise BusinessException(ErrorCode.BAD_REQUEST, "单次批量授权不能超过 500 个（主体×菜单）组合")
    capability = payload.cap.strip().upper()
    try:
        expire_at = repo.parse_iso_datetime(payload.expireAt) if payload.expireAt else None
    except ValueError as exc:
        raise BusinessException(ErrorCode.BAD_REQUEST, str(exc))
    # 先全量校验（菜单只查一次），再单事务写入（M7）
    menus = {str(m.menu_key).upper(): m for m in table_repo.select_all_menus()}
    items = []
    for sid in subject_ids:
        for key in menu_keys:
            _validate_grant(stype, sid, key, capability, menus.get(key.upper()))
            items.append({
                "subject_type": stype, "subject_id": sid, "menu_key": key, "cap": capability,
                "source": "ADMIN", "status": "ACTIVE", "reason": payload.reason or "",
                "requested_by": user.username, "approved_by": user.username,
                "expire_at": expire_at,
            })
    try:
        changed = repo.upsert_grants_bulk(items)
    finally:
        # 成功或失败都要让求值缓存失效，避免"库里有、内存里没"
        get_access_evaluator().evict_all()
    return {"code": 0, "message": "success", "data": changed}


@router.post("/access/grants/{grant_id}/revoke")
def revoke_grant(grant_id: int, request: Request):
    require_can_use(request, _SYSTEM_KEY)
    if not repo.revoke_grant(grant_id):
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND, "授权不存在或已撤销")
    get_access_evaluator().evict_all()
    return {"code": 0, "message": "success", "data": None}


@router.get("/access/approvers")
def list_approvers(request: Request, scopeType: str | None = None, scopeId: str | None = None):
    require_can_use(request, _SYSTEM_KEY)
    rows = repo.list_approvers(scopeType, scopeId)
    return {"code": 0, "message": "success", "data": [_to_approver_vo(r) for r in rows]}


@router.post("/access/approvers")
def add_approver(request: Request, payload: ApproverPayload):
    require_can_use(request, _SYSTEM_KEY)
    stype = payload.scopeType.strip().upper()
    sid = (payload.scopeId or "").strip().upper()
    username = payload.username.strip().upper()
    if stype not in {"GROUP", "ZONE", "ALL"}:
        raise BusinessException(ErrorCode.BAD_REQUEST, "scopeType 必须是 GROUP/ZONE/ALL")
    if stype != "ALL" and not sid:
        raise BusinessException(ErrorCode.BAD_REQUEST, "scopeId 不能为空（ALL 除外）")
    if not username:
        raise BusinessException(ErrorCode.BAD_REQUEST, "审批人用户名不能为空")
    approver_id = repo.insert_approver(stype, sid or None, username, payload.remark or "")
    return {"code": 0, "message": "success", "data": approver_id}


@router.delete("/access/approvers/{approver_id}")
def remove_approver(approver_id: int, request: Request):
    require_can_use(request, _SYSTEM_KEY)
    if not repo.delete_approver(approver_id):
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND, "审批人不存在")
    return {"code": 0, "message": "success", "data": None}


# ---------------------------------------------------------------- 安全管理

@router.post("/sessions/{username}/revoke")
def revoke_sessions(username: str, request: Request):
    require_can_use(request, _SYSTEM_KEY)
    if not username.strip():
        raise BusinessException(ErrorCode.BAD_REQUEST, "用户名不能为空")
    version = get_token_version_service().bump(username.strip())
    return {"code": 0, "message": "success", "data": version}


@router.get("/login-attempts")
def list_login_attempts(request: Request):
    require_can_use(request, _SYSTEM_KEY)
    rows = login_attempt_store.list_all()
    data = []
    for row in rows:
        data.append({
            "id": row.id,
            "server": row.server,
            "username": row.username,
            "failCount": row.fail_count,
            "lockedUntil": fmt_datetime(row.locked_until),
            "updateTime": fmt_datetime(row.update_time),
        })
    return {"code": 0, "message": "success", "data": data}


@router.post("/login-attempts/{username}/unlock")
def unlock_login(username: str, request: Request, server: str | None = None):
    require_can_use(request, _SYSTEM_KEY)
    if not username.strip():
        raise BusinessException(ErrorCode.BAD_REQUEST, "用户名不能为空")
    # 不传 server 时清掉该账号在所有 LPAR 的失败计数
    result = login_attempt_store.unlock(username.strip(), server)
    return {"code": 0, "message": "success", "data": result}


# ---------------------------------------------------------------- 审计日志

@router.get("/audit-logs")
def list_audit_logs(request: Request, username: str | None = None, action: str | None = None,
                    server: str | None = None, traceId: str | None = None,
                    from_: Annotated[str | None, Query(alias="from")] = None,
                    to: str | None = None,
                    page: int = 1, size: int = 20):
    require_can_use(request, _SYSTEM_KEY)
    page, size = paginate(page, size)
    result = get_audit_service().query(
        username=username, action=action, server=server, trace_id=traceId,
        from_time=from_, to_time=to, page=page, size=size,
    )
    return {"code": 0, "message": "success", "data": result}


@router.get("/audit-logs/export/excel")
def export_audit_logs(request: Request, username: str | None = None, action: str | None = None,
                      server: str | None = None, traceId: str | None = None,
                      from_: Annotated[str | None, Query(alias="from")] = None,
                      to: str | None = None):
    """审计日志 Excel 导出：复用与列表一致的过滤条件，忽略分页。

    上限 1 万行；写操作审计由 audit_service 自动落库（目标 action 记 EXPORT_AUDIT）。
    """
    require_can_use(request, _SYSTEM_KEY)
    rows = get_audit_service().query_for_export(
        username=username, action=action, server=server, trace_id=traceId,
        from_time=from_, to_time=to,
    )
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "audit_logs"
    headers = ["ID", "TRACE_ID", "USERNAME", "ACTION", "TARGET", "SERVER", "IP", "RESULT", "DETAIL", "CREATE_TIME"]
    ws.append(headers)
    for row in rows:
        ws.append([
            row.get("id"),
            row.get("trace_id") or "",
            row.get("username") or "",
            row.get("audit_action") or "",
            row.get("target") or "",
            row.get("server") or "",
            row.get("ip") or "",
            row.get("audit_result") or "",
            row.get("detail") or "",
            fmt_datetime(row.get("create_time")) or "",
        ])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    get_audit_service().log_request(request, "EXPORT_AUDIT", target="audit_logs")
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="audit_logs.xlsx"'},
    )