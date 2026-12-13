"""权限申请/授权/审批数据访问层（对齐 AccessRequestMapper / AccessGrantMapper / AccessApproverMapper）。

所有表都在当前 LPAR 业务库，复用 current_business_conn 路由。
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.core.timeutil import parse_display_datetime
from app.db.sql import text
from app.repo.business import current_business_conn

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_iso_datetime(value: str):
    """解析展示时区的 ISO-8601 时间，返回 naive UTC（A3）；非法格式抛 ValueError。"""
    return parse_display_datetime(value)


# ---------------------------------------------------------------- access_request

@dataclass
class AccessRequestRow:
    id: int
    username: str
    menu_key: str
    reason: str
    expire_days: Optional[int]
    status: str
    approver: Optional[str]
    approve_note: Optional[str]
    grant_id: Optional[int]
    create_time: Optional[datetime]
    decide_time: Optional[datetime]


def _to_request(row) -> AccessRequestRow:
    return AccessRequestRow(
        id=int(row[0]),
        username=row[1],
        menu_key=row[2],
        reason=row[3],
        expire_days=int(row[4]) if row[4] is not None else None,
        status=row[5],
        approver=row[6],
        approve_note=row[7],
        grant_id=int(row[8]) if row[8] is not None else None,
        create_time=row[9],
        decide_time=row[10],
    )


_REQ_COLS = ("ID, USERNAME, MENU_KEY, REASON, EXPIRE_DAYS, STATUS, APPROVER, "
             "APPROVE_NOTE, GRANT_ID, CREATE_TIME, DECIDE_TIME")


def _approver_match_sql(menu_key_expr: str) -> str:
    """审批人匹配（M3）：GROUP 优先，ZONE 次之，ALL 仅在没有更具体审批人时兜底。

    契约 §8 要求"兜底审批人不越位"，旧实现把 GROUP/ZONE/ALL 平铺成 OR，
    等于任何 ALL 审批人都能处理全部申请。这里用一个可复用的 SQL 片段同时供
    "收件箱列表"与"单条审批权限判定"使用，避免两处逻辑再次跑偏。
    """
    return (
        "EXISTS (SELECT 1 FROM access_approver a "
        "JOIN menu_permission m ON UPPER(m.MENU_KEY) = UPPER(" + menu_key_expr + ") "
        "WHERE a.ENABLED = 1 AND UPPER(a.USERNAME) = :user AND ("
        "  (a.SCOPE_TYPE = 'GROUP' AND UPPER(a.SCOPE_ID) = UPPER(m.OWNER_GROUP))"
        "  OR (a.SCOPE_TYPE = 'ZONE' AND UPPER(a.SCOPE_ID) = UPPER(m.ZONE_CODE) AND NOT EXISTS ("
        "      SELECT 1 FROM access_approver g WHERE g.ENABLED = 1 AND g.SCOPE_TYPE = 'GROUP'"
        "      AND UPPER(g.SCOPE_ID) = UPPER(m.OWNER_GROUP)))"
        "  OR (a.SCOPE_TYPE = 'ALL' AND NOT EXISTS ("
        "      SELECT 1 FROM access_approver g WHERE g.ENABLED = 1 AND g.SCOPE_TYPE = 'GROUP'"
        "      AND UPPER(g.SCOPE_ID) = UPPER(m.OWNER_GROUP)) AND NOT EXISTS ("
        "      SELECT 1 FROM access_approver z WHERE z.ENABLED = 1 AND z.SCOPE_TYPE = 'ZONE'"
        "      AND UPPER(z.SCOPE_ID) = UPPER(m.ZONE_CODE)))))"
    )


def is_approver_for(username: str, menu_key: str) -> bool:
    """当前用户是否为该菜单的合法审批人（含 GROUP→ZONE→ALL 兜底优先级）。"""
    if not username or not menu_key:
        return False
    sql = "SELECT 1 FROM SYSIBM.SYSDUMMY1 WHERE " + _approver_match_sql(":menu_key")
    with current_business_conn() as conn:
        row = conn.execute(
            text(sql), {"user": username.upper(), "menu_key": menu_key}
        ).fetchone()
    return row is not None


def find_request(request_id: int) -> Optional[AccessRequestRow]:
    if request_id <= 0:
        return None
    sql = f"SELECT {_REQ_COLS} FROM access_request WHERE ID = :id"
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), {"id": request_id}).fetchall()
    if not rows:
        return None
    return _to_request(rows[0])


def insert_request(username: str, menu_key: str, reason: str,
                   expire_days: Optional[int]) -> Optional[int]:
    """原子插入 PENDING 申请；已存在同 (user, menu) 的 PENDING 时返回 None（M2）。

    把「检查 + 插入」合并成一条 `INSERT ... SELECT ... WHERE NOT EXISTS`，
    消除 check-then-insert 在并发下产生多条待审批的问题。
    （彻底解法仍需在 (USERNAME, MENU_KEY, STATUS) 上补唯一约束，需 DDL 评审。）
    """
    user = (username or "").upper()
    sql = (
        "INSERT INTO access_request (USERNAME, MENU_KEY, REASON, EXPIRE_DAYS, STATUS, CREATE_TIME) "
        "SELECT :username, :menu_key, :reason, :expire_days, 'PENDING', :now "
        "FROM SYSIBM.SYSDUMMY1 "
        "WHERE NOT EXISTS (SELECT 1 FROM access_request WHERE UPPER(USERNAME) = :username "
        "AND MENU_KEY = :menu_key AND STATUS = 'PENDING')"
    )
    params = {
        "username": user,
        "menu_key": menu_key,
        "reason": reason or "",
        "expire_days": expire_days,
        "now": _now(),
    }
    with current_business_conn() as conn:
        result = conn.execute(text(sql), params)
        if (result.rowcount or 0) <= 0:
            return None
        request_id = int(result.lastrowid or 0)

    notify_best_effort(
        username, "权限申请已提交", f"你申请了 {menu_key} 的访问权限，等待审批。", "ACCESS",
        link=f"/access/requests/mine?id={request_id}",
    )
    return request_id


def notify_best_effort(username: str, title: str, content: str, notif_type: str,
                       link: Optional[str] = None) -> None:
    """通知写入失败不能影响主流程（H4：审批已提交却因通知失败返回 500）。"""
    from app.repo import business_data as bd

    try:
        bd.insert_notification(username, title, content, notif_type, link=link)
    except Exception as exc:  # pragma: no cover - 通知失败仅记日志
        logger.warning("通知写入失败 user=%s title=%s: %s", username, title, exc)


def recent_decided(username: str, menu_key: str, cooldown_days: int = 7) -> bool:
    """同一用户同一菜单在最近 N 天内有过决定（APPROVED/REJECTED）。"""
    user = (username or "").upper()
    since = _now() - timedelta(days=cooldown_days)
    sql = (
        "SELECT COUNT(*) FROM access_request WHERE UPPER(USERNAME) = :username "
        "AND MENU_KEY = :menu_key AND STATUS IN ('APPROVED', 'REJECTED') "
        "AND DECIDE_TIME >= :since"
    )
    with current_business_conn() as conn:
        count = int(conn.execute(
            text(sql), {"username": user, "menu_key": menu_key, "since": since}
        ).scalar() or 0)
    return count > 0


def cancel_request(request_id: int, username: str) -> bool:
    sql = (
        "UPDATE access_request SET STATUS = 'CANCELLED' WHERE ID = :id "
        "AND UPPER(USERNAME) = :username AND STATUS = 'PENDING'"
    )
    with current_business_conn() as conn:
        result = conn.execute(
            text(sql), {"id": request_id, "username": username.upper()}
        )
    return (result.rowcount or 0) > 0


def decide_request(request_id: int, status: str, approver: str,
                   note: Optional[str], grant_id: Optional[int]) -> bool:
    sql = (
        "UPDATE access_request SET STATUS = :status, APPROVER = :approver, "
        "APPROVE_NOTE = :note, GRANT_ID = :grant_id, DECIDE_TIME = :decided "
        "WHERE ID = :id AND STATUS = 'PENDING'"
    )
    with current_business_conn() as conn:
        result = conn.execute(text(sql), {
            "status": status, "approver": approver, "note": note or "",
            "grant_id": grant_id, "decided": _now(), "id": request_id,
        })
    return (result.rowcount or 0) > 0


def count_requests(username: Optional[str] = None, status: Optional[str] = None) -> int:
    where = []
    params: dict = {}
    if username:
        where.append("UPPER(USERNAME) = :username")
        params["username"] = username.upper()
    if status:
        where.append("STATUS = :status")
        params["status"] = status
    sql = "SELECT COUNT(*) FROM access_request"
    if where:
        sql += " WHERE " + " AND ".join(where)
    with current_business_conn() as conn:
        return int(conn.execute(text(sql), params).scalar() or 0)


def page_requests(username: Optional[str], status: Optional[str],
                  page: int, size: int) -> list[AccessRequestRow]:
    where = []
    params: dict = {"limit": size, "offset": (page - 1) * size}
    if username:
        where.append("UPPER(USERNAME) = :username")
        params["username"] = username.upper()
    if status:
        where.append("STATUS = :status")
        params["status"] = status
    sql = f"SELECT {_REQ_COLS} FROM access_request"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY CREATE_TIME DESC, ID DESC OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY"
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), params).fetchall()
    return [_to_request(r) for r in rows]


def page_pending_for_approver(approver: str, page: int, size: int) -> tuple[int, list[AccessRequestRow]]:
    """收件箱：PENDING 且当前用户是合法审批人（含兜底 ZONE/ALL 的 PENDING 请求）。"""
    user = approver.upper()
    params: dict = {"user": user, "limit": size, "offset": (page - 1) * size}
    base = (
        "SELECT {cols} FROM access_request r WHERE r.STATUS = 'PENDING' AND "
        + _approver_match_sql("r.MENU_KEY")
    )
    with current_business_conn() as conn:
        total = int(conn.execute(text(base.format(cols="COUNT(*)")), params).scalar() or 0)
        rows = conn.execute(
            text(base.format(cols=_REQ_COLS) + " ORDER BY r.CREATE_TIME DESC, r.ID DESC "
                 "OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY"),
            params,
        ).fetchall()
    return total, [_to_request(r) for r in rows]


# ---------------------------------------------------------------- access_grant

@dataclass
class AccessGrantRow:
    id: int
    subject_type: str
    subject_id: str
    menu_key: str
    cap: str
    source: str
    status: str
    reason: Optional[str]
    requested_by: Optional[str]
    approved_by: Optional[str]
    effective_from: Optional[datetime]
    expire_at: Optional[datetime]
    create_time: Optional[datetime]
    update_time: Optional[datetime]


def _to_grant(row) -> AccessGrantRow:
    return AccessGrantRow(
        id=int(row[0]),
        subject_type=row[1],
        subject_id=row[2],
        menu_key=row[3],
        cap=row[4],
        source=row[5],
        status=row[6],
        reason=row[7],
        requested_by=row[8],
        approved_by=row[9],
        effective_from=row[10],
        expire_at=row[11],
        create_time=row[12],
        update_time=row[13],
    )


_GRANT_COLS = ("ID, SUBJECT_TYPE, SUBJECT_ID, MENU_KEY, CAP, GRANT_SOURCE, STATUS, REASON, "
               "REQUESTED_BY, APPROVED_BY, EFFECTIVE_FROM, EXPIRE_AT, CREATE_TIME, UPDATE_TIME")

# 与 _GRANT_COLS 对应（不含 ID/UPDATE_TIME 由 SQL 固定），用于 INSERT
_GRANT_FIELDS = ("SUBJECT_TYPE, SUBJECT_ID, MENU_KEY, CAP, GRANT_SOURCE, STATUS, REASON, "
                 "REQUESTED_BY, APPROVED_BY, EFFECTIVE_FROM, EXPIRE_AT, CREATE_TIME, UPDATE_TIME")


def _grant_base(subject_type: str, subject_id: str, menu_key: str, cap: str,
                source: str, status: str, reason: Optional[str],
                requested_by: Optional[str], approved_by: Optional[str],
                expire_at: Optional[datetime], now: datetime) -> dict:
    """构造授权写入参数，键名与 _GRANT_FIELDS / UPDATE SQL 对齐。

    统一将 subject_id 大写归一，消除对数据库 collation 大小写行为的隐式依赖（L2）。
    """
    return {
        "subject_type": subject_type.upper(),
        "subject_id": (subject_id or "").strip().upper(),
        "menu_key": menu_key,
        "cap": cap.upper(),
        "source": source.upper(),
        "status": status.upper(),
        "reason": reason or "",
        "requested_by": requested_by.upper() if requested_by else None,
        "approved_by": approved_by.upper() if approved_by else None,
        "now": now,
        "expire_at": expire_at,
    }


def _find_grant_on_conn(conn, subject_type: str, subject_id: str, menu_key: str):
    """在给定连接上按唯一键查授权行，供事务内复用，避免二次开关连接。"""
    stype = subject_type.upper()
    sid = (subject_id or "").strip().upper()
    sql = (f"SELECT {_GRANT_COLS} FROM access_grant "
           "WHERE SUBJECT_TYPE = :st AND UPPER(SUBJECT_ID) = :sid AND MENU_KEY = :key "
           "FETCH FIRST 1 ROWS ONLY")
    rows = conn.execute(text(sql), {"st": stype, "sid": sid, "key": menu_key}).fetchall()
    if not rows:
        return None
    return _to_grant(rows[0])


def find_grant(subject_type: str, subject_id: str, menu_key: str):
    """按 (SUBJECT_TYPE, SUBJECT_ID, MENU_KEY) 唯一键查授权行（含 REVOKED）。"""
    with current_business_conn() as conn:
        return _find_grant_on_conn(conn, subject_type, subject_id, menu_key)


def _upsert_grant_on_conn(conn, base: dict, existing) -> tuple[str, int]:
    """在给定连接上执行授权 upsert：唯一键已存在则 UPDATE，相同则 UNCHANGED。

    返回 (action, grant_id)，action in {INSERTED, UPDATED, UNCHANGED}。
    """
    if existing is None:
        sql = (
            f"INSERT INTO access_grant ({_GRANT_FIELDS}) "
            "VALUES (:subject_type, :subject_id, :menu_key, :cap, :source, :status, :reason, "
            ":requested_by, :approved_by, :now, :expire_at, :now, :now)"
        )
        result = conn.execute(text(sql), base)
        return "INSERTED", int(result.lastrowid or 0)
    if (base["cap"] == existing.cap and base["source"] == existing.source
            and base["status"] == existing.status and base["expire_at"] == existing.expire_at):
        return "UNCHANGED", existing.id
    sql = (
        "UPDATE access_grant SET CAP = :cap, GRANT_SOURCE = :source, STATUS = :status, "
        "REASON = :reason, REQUESTED_BY = :requested_by, APPROVED_BY = :approved_by, "
        "EFFECTIVE_FROM = :now, EXPIRE_AT = :expire_at, UPDATE_TIME = :now "
        "WHERE ID = :id"
    )
    conn.execute(text(sql), dict(base, id=existing.id))
    return "UPDATED", existing.id


def upsert_grant(subject_type: str, subject_id: str, menu_key: str, cap: str,
                 source: str, status: str = "ACTIVE", reason: Optional[str] = None,
                 requested_by: Optional[str] = None, approved_by: Optional[str] = None,
                 expire_at: Optional[datetime] = None) -> tuple[str, int]:
    """对齐 Java AccessGrantService#upsert：唯一键已存在则 UPDATE，相同则 UNCHANGED。

    返回 (action, grant_id)，action in {INSERTED, UPDATED, UNCHANGED}。
    """
    base = _grant_base(subject_type, subject_id, menu_key, cap, source, status,
                       reason, requested_by, approved_by, expire_at, _now())
    with current_business_conn() as conn:
        existing = _find_grant_on_conn(conn, subject_type, subject_id, menu_key)
        return _upsert_grant_on_conn(conn, base, existing)


def approve_request_and_upsert_grant(request_id: int, *, subject_type: str, subject_id: str,
                                     menu_key: str, cap: str, source: str, status: str,
                                     reason: Optional[str], requested_by: Optional[str],
                                     approved_by: Optional[str],
                                     expire_at: Optional[datetime],
                                     approver: str, note: Optional[str]) -> tuple[str, int]:
    """审批通过（M2）：授权 upsert 与申请状态更新放入同一个事务，并发被处理时整体回滚。

    返回 (action, grant_id)；若申请已被并发处理，抛 ValueError 触发回滚。
    """
    now = _now()
    base = _grant_base(subject_type, subject_id, menu_key, cap, source, status,
                       reason, requested_by, approved_by, expire_at, now)
    with current_business_conn() as conn:
        existing = _find_grant_on_conn(conn, subject_type, subject_id, menu_key)
        action, grant_id = _upsert_grant_on_conn(conn, base, existing)
        result = conn.execute(text(
            "UPDATE access_request SET STATUS = 'APPROVED', APPROVER = :approver, "
            "APPROVE_NOTE = :note, GRANT_ID = :grant_id, DECIDE_TIME = :decided "
            "WHERE ID = :id AND STATUS = 'PENDING'"
        ), {
            "approver": approver.upper(),
            "note": note or "",
            "grant_id": grant_id,
            "decided": now,
            "id": request_id,
        })
        if (result.rowcount or 0) <= 0:
            raise ValueError("该申请已处理")
    return action, grant_id


def upsert_grants_bulk(items: list[dict]) -> int:
    """批量授权：单连接单事务，返回实际变更条数（M7）。

    旧实现每个 (主体 × 菜单) 组合都新开连接并独立提交，中途失败会留下部分写入，
    且不会触发缓存失效。这里调用方已完成全部校验，写入整体提交。
    """
    changed = 0
    with current_business_conn() as conn:
        for item in items:
            base = _grant_base(
                item["subject_type"], item["subject_id"], item["menu_key"], item["cap"],
                item["source"], item["status"], item.get("reason"),
                item.get("requested_by"), item.get("approved_by"), item.get("expire_at"), _now(),
            )
            existing = _find_grant_on_conn(
                conn, item["subject_type"], item["subject_id"], item["menu_key"]
            )
            action, _ = _upsert_grant_on_conn(conn, base, existing)
            if action != "UNCHANGED":
                changed += 1
    return changed


def revoke_grant(grant_id: int) -> bool:
    sql = (
        "UPDATE access_grant SET STATUS = 'REVOKED', UPDATE_TIME = :now "
        "WHERE ID = :id AND STATUS = 'ACTIVE'"
    )
    with current_business_conn() as conn:
        result = conn.execute(text(sql), {"id": grant_id, "now": _now()})
    return (result.rowcount or 0) > 0


def list_grants(subject_type: Optional[str] = None, subject_id: Optional[str] = None,
                menu_key: Optional[str] = None) -> list[AccessGrantRow]:
    where = []
    params: dict = {}
    if subject_type:
        where.append("SUBJECT_TYPE = :subject_type")
        params["subject_type"] = subject_type.upper()
    if subject_id:
        where.append("UPPER(SUBJECT_ID) = :subject_id")
        params["subject_id"] = subject_id.upper()
    if menu_key:
        where.append("MENU_KEY = :menu_key")
        params["menu_key"] = menu_key
    sql = f"SELECT {_GRANT_COLS} FROM access_grant"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY CREATE_TIME DESC, ID DESC"
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), params).fetchall()
    return [_to_grant(r) for r in rows]


def list_grants_by_menu(menu_key: str) -> list[AccessGrantRow]:
    sql = f"SELECT {_GRANT_COLS} FROM access_grant WHERE MENU_KEY = :menu_key " \
          "ORDER BY SUBJECT_TYPE, SUBJECT_ID, CREATE_TIME DESC"
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), {"menu_key": menu_key}).fetchall()
    return [_to_grant(r) for r in rows]


# ---------------------------------------------------------------- access_approver

@dataclass
class AccessApproverRow:
    id: int
    scope_type: str
    scope_id: Optional[str]
    username: str
    enabled: int
    remark: Optional[str]


def _to_approver(row) -> AccessApproverRow:
    return AccessApproverRow(
        id=int(row[0]),
        scope_type=row[1],
        scope_id=row[2],
        username=row[3],
        enabled=int(row[4] or 1),
        remark=row[5],
    )


_APPROVER_COLS = "ID, SCOPE_TYPE, SCOPE_ID, USERNAME, ENABLED, REMARK"


def list_approvers(scope_type: Optional[str] = None,
                   scope_id: Optional[str] = None) -> list[AccessApproverRow]:
    where = []
    params: dict = {}
    if scope_type:
        where.append("SCOPE_TYPE = :scope_type")
        params["scope_type"] = scope_type.upper()
    if scope_id:
        where.append("UPPER(SCOPE_ID) = :scope_id")
        params["scope_id"] = scope_id.upper()
    sql = f"SELECT {_APPROVER_COLS} FROM access_approver"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY SCOPE_TYPE, SCOPE_ID, ID DESC"
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), params).fetchall()
    return [_to_approver(r) for r in rows]


def insert_approver(scope_type: str, scope_id: Optional[str], username: str,
                    remark: Optional[str]) -> int:
    sql = (
        "INSERT INTO access_approver (SCOPE_TYPE, SCOPE_ID, USERNAME, ENABLED, REMARK) "
        "VALUES (:scope_type, :scope_id, :username, 1, :remark)"
    )
    params = {
        "scope_type": scope_type.upper(),
        "scope_id": scope_id.upper() if scope_id else None,
        "username": username.upper(),
        "remark": remark or "",
    }
    with current_business_conn() as conn:
        result = conn.execute(text(sql), params)
        # lastrowid 会在连接上再开游标，必须在事务内读取
        approver_id = int(result.lastrowid or 0)
    return approver_id


def delete_approver(approver_id: int) -> bool:
    sql = "DELETE FROM access_approver WHERE ID = :id"
    with current_business_conn() as conn:
        result = conn.execute(text(sql), {"id": approver_id})
    return (result.rowcount or 0) > 0


# ---------------------------------------------------------------- grant 过期清理

def revoke_expired_grants(now: Optional[datetime] = None) -> int:
    """把所有 LPAR 业务库中已过期的 ACTIVE 授权置为 REVOKED。

    expire_at 已在求值/查询侧做无效化，这里补充后台回收：
    避免授权表持续膨胀，也让管理端列表不再展示已过期授权。
    返回处理的授权行数；无超时批次时返回 0。
    """
    from app.db.as400_servers import get_as400_servers
    from app.db.engines import get_business_engine

    now = now or _now()
    sql = (
        "UPDATE access_grant SET STATUS = 'REVOKED', UPDATE_TIME = :now "
        "WHERE STATUS = 'ACTIVE' AND EXPIRE_AT IS NOT NULL AND EXPIRE_AT <= :now"
    )
    total = 0
    for server in get_as400_servers().servers():
        engine = get_business_engine(server)
        with engine.connect() as conn:
            result = conn.execute(text(sql), {"now": now})
            total += result.rowcount or 0
    return total