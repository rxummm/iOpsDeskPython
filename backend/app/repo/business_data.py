"""业务库数据访问：订单 / 库存 / 库位 / 监控 / 通知（对齐各低层 Mapper）。

所有查询都基于「当前 ServerContextHolder 路由的业务数据源」。
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import bindparam, text

from app.repo.business import current_business_conn


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------- orders

@dataclass
class OrderRow:
    order_id: int
    customer_name: str
    amount: object
    status: str
    remark_html: Optional[str]
    version: int
    create_time: Optional[datetime]
    update_time: Optional[datetime]


def _to_order(row) -> OrderRow:
    return OrderRow(
        order_id=int(row[0]),
        customer_name=row[1],
        amount=row[2],
        status=row[3],
        remark_html=row[4],
        version=int(row[5] or 0),
        create_time=row[6],
        update_time=row[7],
    )


_ORDER_COLS = "ORDER_ID, CUSTOMER_NAME, AMOUNT, STATUS, REMARK_HTML, VERSION, CREATE_TIME, UPDATE_TIME"


def count_orders(customer_name: Optional[str] = None, status: Optional[str] = None) -> int:
    where, params = _order_where(customer_name, status)
    sql = f"SELECT COUNT(*) FROM orders {where}"
    with current_business_conn() as conn:
        return int(conn.execute(text(sql), params).scalar() or 0)


def query_orders(page: int, size: int, customer_name: Optional[str] = None,
                 status: Optional[str] = None) -> list[OrderRow]:
    where, params = _order_where(customer_name, status)
    params["limit"] = size
    params["offset"] = (page - 1) * size
    sql = (
        f"SELECT {_ORDER_COLS} FROM orders {where} "
        "ORDER BY ORDER_ID DESC LIMIT :limit OFFSET :offset"
    )
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), params).fetchall()
    return [_to_order(r) for r in rows]


def query_orders_for_export(customer_name: Optional[str] = None,
                            status: Optional[str] = None,
                            limit: Optional[int] = None) -> list[OrderRow]:
    where, params = _order_where(customer_name, status)
    sql = f"SELECT {_ORDER_COLS} FROM orders {where} ORDER BY ORDER_ID DESC"
    if limit:
        # 导出必须有上限（M5）：否则全表入内存，数据量一大就会打满进程
        params["limit"] = int(limit)
        sql += " LIMIT :limit"
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), params).fetchall()
    return [_to_order(r) for r in rows]


def _order_where(customer_name: Optional[str], status: Optional[str]):
    clauses = []
    params: dict = {}
    if customer_name and customer_name.strip():
        clauses.append("CUSTOMER_NAME LIKE :cn")
        params["cn"] = f"%{customer_name.strip()}%"
    if status and status.strip():
        clauses.append("STATUS = :status")
        params["status"] = status.strip().upper()
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def find_order(order_id: int) -> Optional[OrderRow]:
    if order_id <= 0:
        return None
    sql = f"SELECT {_ORDER_COLS} FROM orders WHERE ORDER_ID = :id"
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), {"id": order_id}).fetchall()
    if not rows:
        return None
    return _to_order(rows[0])


def insert_order(customer_name: str, amount, status: str, remark_html: Optional[str]) -> OrderRow:
    now = _now()
    sql = (
        "INSERT INTO orders (CUSTOMER_NAME, AMOUNT, STATUS, REMARK_HTML, VERSION, CREATE_TIME, UPDATE_TIME) "
        "VALUES (:cn, :amount, :status, :remark, 1, :now, :now)"
    )
    with current_business_conn() as conn:
        result = conn.execute(
            text(sql),
            {"cn": customer_name, "amount": amount, "status": status, "remark": remark_html, "now": now},
        )
        order_id = result.lastrowid
    row = find_order(int(order_id))
    if row is None:  # pragma: no cover
        raise RuntimeError("订单插入后读取失败")
    return row


def update_order(order_id: int, customer_name: str, amount, status: str,
                 remark_html: Optional[str], version: int) -> int:
    """乐观锁更新：WHERE 带 VERSION，返回受影响行数（0 = 版本冲突或记录不存在）。"""
    now = _now()
    sql = (
        "UPDATE orders SET CUSTOMER_NAME = :cn, AMOUNT = :amount, STATUS = :status, "
        "REMARK_HTML = :remark, VERSION = VERSION + 1, UPDATE_TIME = :now "
        "WHERE ORDER_ID = :id AND VERSION = :version"
    )
    with current_business_conn() as conn:
        result = conn.execute(
            text(sql),
            {
                "cn": customer_name,
                "amount": amount,
                "status": status,
                "remark": remark_html,
                "now": now,
                "id": order_id,
                "version": version,
            },
        )
    return result.rowcount or 0


def delete_order(order_id: int) -> bool:
    with current_business_conn() as conn:
        result = conn.execute(text("DELETE FROM orders WHERE ORDER_ID = :id"), {"id": order_id})
    return (result.rowcount or 0) > 0


def sum_orders_grouped(status: str | None = None):
    """统计：status 可选过滤；无过滤时按 STATUS 分组返回全部。"""
    sql = (
        "SELECT STATUS, COUNT(*) AS C, COALESCE(SUM(AMOUNT), 0) AS A "
        "FROM orders"
    )
    params: dict = {}
    if status:
        status = status.strip().upper()
        sql += " WHERE UPPER(STATUS) = :status"
        params["status"] = status
    sql += " GROUP BY STATUS ORDER BY STATUS"
    with current_business_conn() as conn:
        return conn.execute(text(sql), params).fetchall()


# ---------------------------------------------------------------- inventory

@dataclass
class InventoryRow:
    inventory_id: int
    item_no: str
    item_name: str
    warehouse: str
    location_code: Optional[str]
    qty: object
    unit: Optional[str]
    safety_qty: object
    status: str
    version: int
    create_time: Optional[datetime]
    update_time: Optional[datetime]


def _to_inventory(row) -> InventoryRow:
    return InventoryRow(
        inventory_id=int(row[0]),
        item_no=row[1],
        item_name=row[2],
        warehouse=row[3],
        location_code=row[4],
        qty=row[5],
        unit=row[6],
        safety_qty=row[7],
        status=row[8],
        version=int(row[9] or 0),
        create_time=row[10],
        update_time=row[11],
    )


_INV_COLS = (
    "INVENTORY_ID, ITEM_NO, ITEM_NAME, WAREHOUSE, LOCATION_CODE, QTY, UNIT, "
    "SAFETY_QTY, STATUS, VERSION, CREATE_TIME, UPDATE_TIME"
)


def _inventory_where(item_no, warehouse, status):
    clauses = []
    params: dict = {}
    if item_no and item_no.strip():
        clauses.append("ITEM_NO LIKE :item_no")
        params["item_no"] = f"%{item_no.strip()}%"
    if warehouse and warehouse.strip():
        clauses.append("WAREHOUSE = :warehouse")
        params["warehouse"] = warehouse.strip().upper()
    if status and status.strip():
        clauses.append("STATUS = :status")
        params["status"] = status.strip().upper()
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def count_inventory(item_no=None, warehouse=None, status=None) -> int:
    where, params = _inventory_where(item_no, warehouse, status)
    with current_business_conn() as conn:
        return int(conn.execute(text(f"SELECT COUNT(*) FROM inventory {where}"), params).scalar() or 0)


def query_inventory(page, size, item_no=None, warehouse=None, status=None) -> list[InventoryRow]:
    where, params = _inventory_where(item_no, warehouse, status)
    params["limit"] = size
    params["offset"] = (page - 1) * size
    sql = (
        f"SELECT {_INV_COLS} FROM inventory {where} "
        "ORDER BY INVENTORY_ID DESC LIMIT :limit OFFSET :offset"
    )
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), params).fetchall()
    return [_to_inventory(r) for r in rows]


def find_inventory(inventory_id: int) -> Optional[InventoryRow]:
    if inventory_id <= 0:
        return None
    sql = f"SELECT {_INV_COLS} FROM inventory WHERE INVENTORY_ID = :id"
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), {"id": inventory_id}).fetchall()
    if not rows:
        return None
    return _to_inventory(rows[0])


def insert_inventory(item_no: str, item_name: str, warehouse: str, location_code: Optional[str],
                     qty, unit: Optional[str], safety_qty, status: str) -> InventoryRow:
    now = _now()
    sql = (
        "INSERT INTO inventory (ITEM_NO, ITEM_NAME, WAREHOUSE, LOCATION_CODE, QTY, UNIT, "
        "SAFETY_QTY, STATUS, VERSION, CREATE_TIME, UPDATE_TIME) "
        "VALUES (:item_no, :item_name, :warehouse, :location_code, :qty, :unit, :safety_qty, "
        ":status, 1, :now, :now)"
    )
    with current_business_conn() as conn:
        result = conn.execute(
            text(sql),
            {
                "item_no": item_no.strip().upper(),
                "item_name": item_name,
                "warehouse": warehouse.strip().upper(),
                "location_code": location_code,
                "qty": qty,
                "unit": unit,
                "safety_qty": safety_qty,
                "status": status.strip().upper(),
                "now": now,
            },
        )
        inventory_id = result.lastrowid
    row = find_inventory(int(inventory_id))
    if row is None:  # pragma: no cover
        raise RuntimeError("库存插入后读取失败")
    return row


def update_inventory(inventory_id: int, item_no: str, item_name: str, warehouse: str,
                     location_code: Optional[str], qty, unit: Optional[str], safety_qty,
                     status: str, version: int) -> int:
    now = _now()
    sql = (
        "UPDATE inventory SET ITEM_NO = :item_no, ITEM_NAME = :item_name, WAREHOUSE = :warehouse, "
        "LOCATION_CODE = :location_code, QTY = :qty, UNIT = :unit, SAFETY_QTY = :safety_qty, "
        "STATUS = :status, VERSION = VERSION + 1, UPDATE_TIME = :now "
        "WHERE INVENTORY_ID = :id AND VERSION = :version"
    )
    with current_business_conn() as conn:
        result = conn.execute(
            text(sql),
            {
                "item_no": item_no.strip().upper(),
                "item_name": item_name,
                "warehouse": warehouse.strip().upper(),
                "location_code": location_code,
                "qty": qty,
                "unit": unit,
                "safety_qty": safety_qty,
                "status": status.strip().upper(),
                "now": now,
                "id": inventory_id,
                "version": version,
            },
        )
    return result.rowcount or 0


def delete_inventory(inventory_id: int) -> bool:
    with current_business_conn() as conn:
        result = conn.execute(text("DELETE FROM inventory WHERE INVENTORY_ID = :id"), {"id": inventory_id})
    return (result.rowcount or 0) > 0


# ---------------------------------------------------------------- stock_location

@dataclass
class LocationRow:
    location_id: int
    warehouse: str
    location_code: str
    location_name: Optional[str]
    capacity: object
    used_qty: object
    status: str
    version: int
    create_time: Optional[datetime]
    update_time: Optional[datetime]


def _to_location(row) -> LocationRow:
    return LocationRow(
        location_id=int(row[0]),
        warehouse=row[1],
        location_code=row[2],
        location_name=row[3],
        capacity=row[4],
        used_qty=row[5],
        status=row[6],
        version=int(row[7] or 0),
        create_time=row[8],
        update_time=row[9],
    )


_LOC_COLS = "LOCATION_ID, WAREHOUSE, LOCATION_CODE, LOCATION_NAME, CAPACITY, USED_QTY, STATUS, VERSION, CREATE_TIME, UPDATE_TIME"


def _location_where(warehouse, status):
    clauses = []
    params: dict = {}
    if warehouse and warehouse.strip():
        clauses.append("WAREHOUSE = :warehouse")
        params["warehouse"] = warehouse.strip().upper()
    if status and status.strip():
        clauses.append("STATUS = :status")
        params["status"] = status.strip().upper()
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def count_locations(warehouse=None, status=None) -> int:
    where, params = _location_where(warehouse, status)
    with current_business_conn() as conn:
        return int(conn.execute(text(f"SELECT COUNT(*) FROM stock_location {where}"), params).scalar() or 0)


def query_locations(page, size, warehouse=None, status=None) -> list[LocationRow]:
    where, params = _location_where(warehouse, status)
    params["limit"] = size
    params["offset"] = (page - 1) * size
    sql = (
        f"SELECT {_LOC_COLS} FROM stock_location {where} "
        "ORDER BY LOCATION_ID DESC LIMIT :limit OFFSET :offset"
    )
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), params).fetchall()
    return [_to_location(r) for r in rows]


def find_location(location_id: int) -> Optional[LocationRow]:
    if location_id <= 0:
        return None
    sql = f"SELECT {_LOC_COLS} FROM stock_location WHERE LOCATION_ID = :id"
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), {"id": location_id}).fetchall()
    if not rows:
        return None
    return _to_location(rows[0])


def insert_location(warehouse: str, location_code: str, location_name: Optional[str],
                    capacity, used_qty, status: str) -> LocationRow:
    now = _now()
    sql = (
        "INSERT INTO stock_location (WAREHOUSE, LOCATION_CODE, LOCATION_NAME, CAPACITY, "
        "USED_QTY, STATUS, VERSION, CREATE_TIME, UPDATE_TIME) "
        "VALUES (:warehouse, :location_code, :location_name, :capacity, :used_qty, :status, 1, :now, :now)"
    )
    with current_business_conn() as conn:
        result = conn.execute(
            text(sql),
            {
                "warehouse": warehouse.strip().upper(),
                "location_code": location_code.strip().upper(),
                "location_name": location_name,
                "capacity": capacity,
                "used_qty": used_qty,
                "status": status.strip().upper(),
                "now": now,
            },
        )
        location_id = result.lastrowid
    row = find_location(int(location_id))
    if row is None:  # pragma: no cover
        raise RuntimeError("库位插入后读取失败")
    return row


def update_location(location_id: int, warehouse: str, location_code: str, location_name: Optional[str],
                    capacity, used_qty, status: str, version: int) -> int:
    now = _now()
    sql = (
        "UPDATE stock_location SET WAREHOUSE = :warehouse, LOCATION_CODE = :location_code, "
        "LOCATION_NAME = :location_name, CAPACITY = :capacity, USED_QTY = :used_qty, "
        "STATUS = :status, VERSION = VERSION + 1, UPDATE_TIME = :now "
        "WHERE LOCATION_ID = :id AND VERSION = :version"
    )
    with current_business_conn() as conn:
        result = conn.execute(
            text(sql),
            {
                "warehouse": warehouse.strip().upper(),
                "location_code": location_code.strip().upper(),
                "location_name": location_name,
                "capacity": capacity,
                "used_qty": used_qty,
                "status": status.strip().upper(),
                "now": now,
                "id": location_id,
                "version": version,
            },
        )
    return result.rowcount or 0


def delete_location(location_id: int) -> bool:
    with current_business_conn() as conn:
        result = conn.execute(text("DELETE FROM stock_location WHERE LOCATION_ID = :id"), {"id": location_id})
    return (result.rowcount or 0) > 0


# ---------------------------------------------------------------- monitor（最近 200 条）

# 列顺序的单一真相：SELECT、对外字段名、后台告警都从这里取。
# 此前三处各自写死（SQL 列顺序 / 接口字段元组 / 告警按下标取值），
# 任意一处增删列都会让另外两处静默错位。
MONITOR_JOB_FIELDS = ("id", "serverName", "jobName", "jobStatus", "elapsedSeconds", "cpuPercent", "createTime")
MONITOR_PERF_FIELDS = ("id", "serverName", "metricName", "metricValue", "unit", "sampleTime")
MONITOR_MSG_FIELDS = ("id", "serverName", "queueName", "msgCount", "oldestMsgMinutes", "status", "createTime")
MONITOR_SYS_FIELDS = ("id", "serverName", "sysStatus", "activeJobs", "diskUsedPercent", "memUsedPercent", "collectTime")

# 展示时需要按时区换算的列
MONITOR_TIME_FIELDS = ("createTime", "sampleTime", "collectTime")


def _monitor_records(sql: str, fields: tuple[str, ...]) -> list[dict]:
    with current_business_conn() as conn:
        rows = conn.execute(text(sql)).fetchall()
    return [dict(zip(fields, row)) for row in rows]


def query_monitor_jobs() -> list[dict]:
    sql = (
        "SELECT JOB_ID, SERVER_NAME, JOB_NAME, JOB_STATUS, ELAPSED_SECONDS, CPU_PERCENT, CREATE_TIME "
        "FROM monitor_job ORDER BY CREATE_TIME DESC, JOB_ID DESC LIMIT 200"
    )
    return _monitor_records(sql, MONITOR_JOB_FIELDS)


def query_monitor_performance() -> list[dict]:
    sql = (
        "SELECT PERF_ID, SERVER_NAME, METRIC_NAME, METRIC_VALUE, UNIT, SAMPLE_TIME "
        "FROM monitor_perf ORDER BY SAMPLE_TIME DESC, PERF_ID DESC LIMIT 200"
    )
    return _monitor_records(sql, MONITOR_PERF_FIELDS)


def query_monitor_messages() -> list[dict]:
    sql = (
        "SELECT MSG_ID, SERVER_NAME, QUEUE_NAME, MSG_COUNT, OLDEST_MSG_MINUTES, STATUS, CREATE_TIME "
        "FROM monitor_msg ORDER BY CREATE_TIME DESC, MSG_ID DESC LIMIT 200"
    )
    return _monitor_records(sql, MONITOR_MSG_FIELDS)


def query_monitor_system() -> list[dict]:
    sql = (
        "SELECT SYS_ID, SERVER_NAME, SYS_STATUS, ACTIVE_JOBS, DISK_USED_PERCENT, MEM_USED_PERCENT, COLLECT_TIME "
        "FROM monitor_sys ORDER BY COLLECT_TIME DESC, SYS_ID DESC LIMIT 200"
    )
    return _monitor_records(sql, MONITOR_SYS_FIELDS)


# ---------------------------------------------------------------- notification（按用户名，业务库）

@dataclass
class NotificationRow:
    id: int
    username: str
    title: str
    content: Optional[str]
    type: str
    read_flag: int
    create_time: Optional[datetime]
    link: Optional[str]


def _to_notification(row) -> NotificationRow:
    return NotificationRow(
        id=int(row[0]),
        username=row[1],
        title=row[2],
        content=row[3],
        type=row[4],
        read_flag=int(row[5] or 0),
        create_time=row[6],
        link=row[7],
    )


_NTF_COLS = "ID, USERNAME, TITLE, CONTENT, TYPE, READ_FLAG, CREATE_TIME, LINK"


def count_notifications(username: str, unread_only: bool = False) -> int:
    sql = "SELECT COUNT(*) FROM notification WHERE UPPER(USERNAME) = :username"
    if unread_only:
        sql += " AND READ_FLAG = 0"
    with current_business_conn() as conn:
        return int(conn.execute(text(sql), {"username": username.upper()}).scalar() or 0)


def query_notifications(username: str, page: int, size: int) -> list[NotificationRow]:
    sql = (
        f"SELECT {_NTF_COLS} FROM notification WHERE UPPER(USERNAME) = :username "
        "ORDER BY CREATE_TIME DESC, ID DESC LIMIT :limit OFFSET :offset"
    )
    with current_business_conn() as conn:
        rows = conn.execute(
            text(sql),
            {"username": username.upper(), "limit": size, "offset": (page - 1) * size},
        ).fetchall()
    return [_to_notification(r) for r in rows]


def find_notification(notification_id: int, username: str) -> Optional[NotificationRow]:
    if notification_id <= 0:
        return None
    sql = f"SELECT {_NTF_COLS} FROM notification WHERE ID = :id AND UPPER(USERNAME) = :username"
    with current_business_conn() as conn:
        rows = conn.execute(
            text(sql), {"id": notification_id, "username": username.upper()}
        ).fetchall()
    if not rows:
        return None
    return _to_notification(rows[0])


def mark_notification_read(notification_id: int, username: str) -> bool:
    sql = "UPDATE notification SET READ_FLAG = 1 WHERE ID = :id AND UPPER(USERNAME) = :username"
    with current_business_conn() as conn:
        result = conn.execute(
            text(sql), {"id": notification_id, "username": username.upper()}
        )
    return (result.rowcount or 0) > 0


def mark_all_notifications_read(username: str) -> int:
    sql = "UPDATE notification SET READ_FLAG = 1 WHERE UPPER(USERNAME) = :username AND READ_FLAG = 0"
    with current_business_conn() as conn:
        result = conn.execute(text(sql), {"username": username.upper()})
    return result.rowcount or 0


def query_unread_notification_links(username: str) -> list[tuple[int, Optional[str]]]:
    """当前 LPAR 未读通知的 (ID, LINK)：跨库同步告警副本已读时用。"""
    sql = "SELECT ID, LINK FROM notification WHERE UPPER(USERNAME) = :username AND READ_FLAG = 0"
    with current_business_conn() as conn:
        rows = conn.execute(
            text(sql), {"username": (username or "").upper()}
        ).fetchall()
    return [(int(r[0]), r[1]) for r in rows]


def mark_notifications_read_by_ids(username: str, ids: list[int]) -> int:
    """按 ID 批量标已读（跨库副本同步用，只动当前 LPAR 的库）。"""
    if not ids:
        return 0
    sql = text(
        "UPDATE notification SET READ_FLAG = 1 "
        "WHERE UPPER(USERNAME) = :username AND READ_FLAG = 0 AND ID IN :ids"
    ).bindparams(bindparam("ids", expanding=True))
    with current_business_conn() as conn:
        result = conn.execute(sql, {"username": (username or "").upper(), "ids": ids})
    return result.rowcount or 0


def user_enabled(username: str) -> bool:
    """当前 LPAR 业务库中该账号是否存在且启用（与登录校验同源）。

    告警投递前用它判断「接收人是否在这台 LPAR 有账号」，避免写进没人能看到的库。
    """
    name = (username or "").strip().upper()
    if not name:
        return False
    if _fake_mode():
        sql = "SELECT COUNT(*) FROM FAKE_USER WHERE UPPER(USERNAME) = :username AND ENABLED = 1"
    else:
        sql = ("SELECT COUNT(*) FROM QSYS2.USER_INFO "
               "WHERE UPPER(AUTHORIZATION_NAME) = :username AND STATUS = '*ENABLED'")
    with current_business_conn() as conn:
        return int(conn.execute(text(sql), {"username": name}).scalar() or 0) > 0


def enabled_usernames() -> list[str]:
    """当前 LPAR 业务库的全部启用账号（告警兜底接收人用）。"""
    if _fake_mode():
        sql = "SELECT USERNAME FROM FAKE_USER WHERE ENABLED = 1 ORDER BY USERNAME"
    else:
        sql = ("SELECT AUTHORIZATION_NAME FROM QSYS2.USER_INFO "
               "WHERE STATUS = '*ENABLED' ORDER BY AUTHORIZATION_NAME")
    with current_business_conn() as conn:
        rows = conn.execute(text(sql)).fetchall()
    return [str(r[0]).strip().upper() for r in rows if r[0] and str(r[0]).strip()]


def _fake_mode() -> bool:
    from app.core.config import get_settings

    return bool(get_settings().fake_mode)


def insert_notification(username: str, title: str, content: Optional[str],
                        notif_type: str, link: Optional[str] = None,
                        server: Optional[str] = None) -> int:
    """业务库插入一条通知（对齐 NotificationMapper.insert）。

    server 只影响 SSE 唤醒的订阅键：跨 LPAR 投递时必须传目标 LPAR，
    否则会去唤醒当前上下文那台库的订阅，目标 LPAR 的在线用户收不到即时提醒。
    """
    sql = (
        "INSERT INTO notification (USERNAME, TITLE, CONTENT, TYPE, READ_FLAG, CREATE_TIME, LINK) "
        "VALUES (:username, :title, :content, :type, 0, :now, :link)"
    )
    params = {
        "username": username.upper(),
        "title": title or "",
        "content": content or "",
        "type": notif_type or "INFO",
        "now": _now(),
        "link": link or "",
    }
    with current_business_conn() as conn:
        result = conn.execute(text(sql), params)
        notification_id = int(result.lastrowid or 0)
    # 落库成功后唤醒该用户在线 SSE 连接（通知总线；失败不影响结果）
    from app.core.notify_bus import notify_created

    notify_created(username, server)
    return notification_id