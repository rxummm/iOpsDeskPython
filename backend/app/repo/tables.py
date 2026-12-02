"""业务库表访问：MENU_PERMISSION / ACCESS_GRANT / FAKE_USER（对齐低层 Mapper）。

所有查询都基于「当前 ServerContextHolder 路由的业务数据源」。
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text

from app.core.config import get_settings
from app.core.text import upper, upper_list
from app.repo.business import current_business_conn


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

# ---------------------------------------------------------------- MenuPermission


@dataclass


class MenuPermission:
    menu_key: str
    menu_name: str
    zone: str
    parent_key: Optional[str]
    menu_type: str
    route_name: Optional[str]
    path: Optional[str]
    icon: Optional[str]
    sort_order: Optional[int]
    enabled: Optional[int] = 1
    visible: Optional[int] = 1
    owner_group: Optional[str] = None

    @property
    def is_active(self) -> bool:
        return self.enabled != 0 and self.visible != 0


def select_all_menus() -> list[MenuPermission]:
    """全量菜单，按 sort_order 升序。结果带 server 前缀缓存。"""
    sql = (
        "SELECT MENU_KEY, MENU_NAME, ZONE, PARENT_KEY, MENU_TYPE, ROUTE_NAME, PATH, ICON, "
        "SORT_ORDER, ENABLED, VISIBLE, OWNER_GROUP FROM MENU_PERMISSION ORDER BY SORT_ORDER ASC"
    )
    with current_business_conn() as conn:
        rows = conn.execute(text(sql)).fetchall()
    menus = []
    order = 0
    for row in rows:
        menus.append(
            MenuPermission(
                menu_key=row[0],
                menu_name=row[1],
                zone=upper(row[2]) or "WORK",
                parent_key=row[3],
                menu_type=upper(row[4]) or "MENU",
                route_name=row[5],
                path=row[6],
                icon=row[7],
                sort_order=row[8] if row[8] is not None else order,
                enabled=row[9] if row[9] is not None else 1,
                visible=row[10] if row[10] is not None else 1,
                owner_group=upper(row[11]) if len(row) > 11 and row[11] else None,
            )
        )
        order += 1
    return menus


def find_menu_by_key(menu_key: str) -> Optional[MenuPermission]:
    key = upper(menu_key)
    if not key:
        return None
    sql = (
        "SELECT MENU_KEY, MENU_NAME, ZONE, PARENT_KEY, MENU_TYPE, ROUTE_NAME, PATH, ICON, "
        "SORT_ORDER, ENABLED, VISIBLE, OWNER_GROUP FROM MENU_PERMISSION WHERE UPPER(MENU_KEY) = :key"
    )
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), {"key": key}).fetchall()
    if not rows:
        return None
    row = rows[0]
    return MenuPermission(
        menu_key=row[0],
        menu_name=row[1],
        zone=upper(row[2]) or "WORK",
        parent_key=row[3],
        menu_type=upper(row[4]) or "MENU",
        route_name=row[5],
        path=row[6],
        icon=row[7],
        sort_order=row[8],
        enabled=row[9],
        visible=row[10],
        owner_group=upper(row[11]) if len(row) > 11 and row[11] else None,
    )


def list_menu_admin() -> list[dict]:
    """管理端菜单全量：对齐 MenuAdminVO 字段（含 OWNER_GROUP / COMPONENT）。"""
    sql = (
        "SELECT MENU_KEY, MENU_NAME, SORT_ORDER, PARENT_KEY, MENU_TYPE, ROUTE_NAME, ICON, "
        "ENABLED, VISIBLE, PATH, COMPONENT, ZONE, OWNER_GROUP FROM MENU_PERMISSION "
        "ORDER BY SORT_ORDER ASC"
    )
    with current_business_conn() as conn:
        rows = conn.execute(text(sql)).fetchall()
    result = []
    for row in rows:
        result.append({
            "menuKey": row[0],
            "menuName": row[1],
            "sortOrder": row[2] if row[2] is not None else 0,
            "parentKey": row[3],
            "menuType": upper(row[4]) or "MENU",
            "routeName": row[5],
            "icon": row[6],
            "enabled": (row[7] if row[7] is not None else 1) != 0,
            "visible": (row[8] if row[8] is not None else 1) != 0,
            "path": row[9],
            "component": row[10],
            "zone": upper(row[11]) or "WORK",
            "ownerGroup": row[12],
        })
    return result


def insert_menu(menu: dict, conflist: list[str]) -> None:
    """创建菜单；conflist 是已存在菜单的 key 列表（父节点存在性校验）。"""
    key = upper(menu.get("menuKey") or "")
    if not key:
        raise ValueError("menuKey 不能为空")
    parent = menu.get("parentKey")
    if parent is not None and upper(parent) not in {upper(v) for v in conflist}:
        raise ValueError(f"父菜单 {parent} 不存在")
    sql = (
        "INSERT INTO MENU_PERMISSION (MENU_KEY, MENU_NAME, SORT_ORDER, PARENT_KEY, MENU_TYPE, "
        "ROUTE_NAME, ICON, ENABLED, VISIBLE, PATH, COMPONENT, ZONE, OWNER_GROUP) "
        "VALUES (:menu_key, :menu_name, :sort_order, :parent_key, :menu_type, :route_name, "
        ":icon, :enabled, :visible, :path, :component, :zone, :owner_group)"
    )
    params = {
        "menu_key": key,
        "menu_name": (menu.get("menuName") or "").strip(),
        "sort_order": int(menu.get("sortOrder") or 0),
        "parent_key": upper(menu.get("parentKey")) if menu.get("parentKey") else None,
        "menu_type": upper(menu.get("menuType") or "MENU"),
        "route_name": menu.get("routeName") or "",
        "icon": menu.get("icon") or "",
        "enabled": 1 if menu.get("enabled", 1) == 1 else 0,
        "visible": 1 if menu.get("visible", 1) == 1 else 0,
        "path": menu.get("path") or "",
        "component": menu.get("component") or "",
        "zone": upper(menu.get("zone") or "WORK"),
        "owner_group": upper(menu.get("ownerGroup")) if menu.get("ownerGroup") else None,
    }
    with current_business_conn() as conn:
        conn.execute(text(sql), params)


def update_menu(menu_key: str, menu: dict) -> bool:
    sql = (
        "UPDATE MENU_PERMISSION SET MENU_NAME = :menu_name, SORT_ORDER = :sort_order, "
        "PARENT_KEY = :parent_key, MENU_TYPE = :menu_type, ROUTE_NAME = :route_name, "
        "ICON = :icon, ENABLED = :enabled, VISIBLE = :visible, PATH = :path, "
        "COMPONENT = :component, ZONE = :zone, OWNER_GROUP = :owner_group "
        "WHERE UPPER(MENU_KEY) = :menu_key"
    )
    params = {
        "menu_key": upper(menu_key) or "",
        "menu_name": (menu.get("menuName") or "").strip(),
        "sort_order": int(menu.get("sortOrder") if menu.get("sortOrder") is not None else 0),
        "parent_key": upper(menu.get("parentKey")) if menu.get("parentKey") else None,
        "menu_type": upper(menu.get("menuType") or "MENU"),
        "route_name": menu.get("routeName") or "",
        "icon": menu.get("icon") or "",
        "enabled": 1 if menu.get("enabled", 1) == 1 else 0,
        "visible": 1 if menu.get("visible", 1) == 1 else 0,
        "path": menu.get("path") or "",
        "component": menu.get("component") or "",
        "zone": upper(menu.get("zone") or "WORK"),
        "owner_group": upper(menu.get("ownerGroup")) if menu.get("ownerGroup") else None,
    }
    with current_business_conn() as conn:
        result = conn.execute(text(sql), params)
    return (result.rowcount or 0) > 0


def delete_menu(menu_key: str) -> int:
    """删除菜单；返回受影响行数（0 表示不存在/不可删）。"""
    sql = ("DELETE FROM MENU_PERMISSION WHERE UPPER(MENU_KEY) = :menu_key "
           "AND MENU_KEY NOT IN ('ROOT_PUBLIC', 'ROOT_WORK', 'ROOT_OPS')")
    with current_business_conn() as conn:
        result = conn.execute(text(sql), {"menu_key": upper(menu_key) or ""})
    return result.rowcount or 0


def count_menu_children(menu_key: str) -> int:
    sql = "SELECT COUNT(*) FROM MENU_PERMISSION WHERE UPPER(PARENT_KEY) = :key"
    with current_business_conn() as conn:
        return int(conn.execute(text(sql), {"key": upper(menu_key) or ""}).scalar() or 0)


def grant_related_to_menu(menu_key: str) -> int:
    """菜单删除级联：删除该菜单的全部授权记录。返回受影响行数。"""
    sql = "DELETE FROM ACCESS_GRANT WHERE UPPER(MENU_KEY) = :key"
    with current_business_conn() as conn:
        result = conn.execute(text(sql), {"key": upper(menu_key) or ""})
    return result.rowcount or 0

# ---------------------------------------------------------------- AccessGrant


@dataclass


class AccessGrant:
    id: int
    subject_type: str
    subject_id: str
    menu_key: str
    cap: str
    source: str
    status: str
    effective_from: Optional[datetime]
    expire_at: Optional[datetime]


def _to_grant(row) -> AccessGrant:
    return AccessGrant(
        id=int(row[0]),
        subject_type=upper(row[1]) or "",
        subject_id=row[2],
        menu_key=row[3],
        cap=upper(row[4]) or "NONE",
        source=upper(row[5]) or "",
        status=upper(row[6]) or "ACTIVE",
        effective_from=row[7],
        expire_at=row[8],
    )


def _active_filter_clause(now: datetime) -> str:
    """按 (STATUS, EXPIRE_AT) 索引过滤；EFFECTIVE_FROM 留给 Python 侧判断。"""
    return "STATUS = 'ACTIVE' AND (EXPIRE_AT IS NULL OR EXPIRE_AT > :now)"


def active_grants_for_user(username: str, groups: list[str]) -> list[AccessGrant]:
    """只把「与本人相关」的三类主体下推到 SQL：EVERYONE / 本人在的 GROUP / 本人 USER。"""
    user = upper(username) or ""
    normalized_groups = upper_list(groups)
    now = _now_utc_naive()
    params: dict = {"username": user, "now": now}

    condition = "(SUBJECT_TYPE = 'EVERYONE' OR (SUBJECT_TYPE = 'USER' AND UPPER(SUBJECT_ID) = :username))"
    if normalized_groups:
        grouped = ", ".join(f":g{i}" for i in range(len(normalized_groups)))
        for i, group in enumerate(normalized_groups):
            params[f"g{i}"] = group
        condition += f" OR (SUBJECT_TYPE = 'GROUP' AND UPPER(SUBJECT_ID) IN ({grouped}))"

    sql = (
        "SELECT ID, SUBJECT_TYPE, SUBJECT_ID, MENU_KEY, CAP, SOURCE, STATUS, "
        "EFFECTIVE_FROM, EXPIRE_AT FROM ACCESS_GRANT "
        f"WHERE ({condition}) AND {_active_filter_clause(now)}"
    )
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), params).fetchall()

    result = []
    for row in rows:
        grant = _to_grant(row)
        # 与 Java 侧一致：EFFECTIVE_FROM 未来生效的授权视为无效
        if grant.effective_from is not None and grant.effective_from > now:
            continue
        if grant.expire_at is not None and grant.expire_at <= now:
            continue
        result.append(grant)
    return result


def active_admin_grants(username: str) -> list[AccessGrant]:
    """管理员判定：按 (主体, 菜单, 来源) 下推到 SQL，避免全表扫描。"""
    user = upper(username) or ""
    now = _now_utc_naive()
    sql = (
        "SELECT ID, SUBJECT_TYPE, SUBJECT_ID, MENU_KEY, CAP, SOURCE, STATUS, "
        "EFFECTIVE_FROM, EXPIRE_AT FROM ACCESS_GRANT "
        "WHERE SUBJECT_TYPE = 'USER' AND UPPER(SUBJECT_ID) = :username AND MENU_KEY = '*' "
        "AND UPPER(SOURCE) = 'ADMIN' AND "
        f"{_active_filter_clause(now)}"
    )
    params = {"username": user, "now": now}
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), params).fetchall()
    result = []
    for row in rows:
        grant = _to_grant(row)
        if grant.status != "ACTIVE":
            continue
        if grant.effective_from is not None and grant.effective_from > now:
            continue
        if grant.expire_at is not None and grant.expire_at <= now:
            continue
        if grant.subject_type == "USER" and upper(grant.subject_id) == user \
                and grant.menu_key == "*" and grant.source == "ADMIN":
            result.append(grant)
    return result


def is_cap_use(cap: str) -> bool:
    return (cap or "").strip().upper() == "USE"


def is_cap_view(cap: str) -> bool:
    return (cap or "").strip().upper() == "VIEW"


def cap_of(cap: Optional[str]) -> int:
    """USE=2, VIEW=1, 其余=0。"""
    if cap is None:
        return 0
    value = cap.strip().upper()
    if value == "USE":
        return 2
    if value == "VIEW":
        return 1
    return 0
