"""监控数据接口（对齐 MonitorController）。

jobs / performance / messages / system 四类数据，各返回最近 200 条。
权限分别要求 canUse 对应菜单键。

接口层做两件整形（repo 只负责取数）：

1. 时间列按 DISPLAY_TIMEZONE 换成 ISO 字符串（与审计/订单口径一致）；
2. SERVER_NAME 从库名换回 LPAR 名。模拟库里这一列存的是 MySQL 库名
   （iopsdeskdb），而界面列头是「服务器」，直接下发会让用户看到库名。
"""

from datetime import datetime

from fastapi import APIRouter, Request

from app.core.timeutil import to_display_naive
from app.db.as400_servers import get_as400_servers
from app.repo import business_data as repo
from app.repo.business_data import MONITOR_TIME_FIELDS
from app.services.guard import require_can_use

router = APIRouter(prefix="/api/v1/monitor", tags=["monitor"])


def lpar_of(value: str | None) -> str | None:
    """把库名换回 LPAR 名；已是 LPAR（真实 AS400）或无法识别时原样返回。"""
    if not value:
        return value
    return get_as400_servers().server_of(value) or value


def _format_records(records: list[dict]) -> list[dict]:
    formatted: list[dict] = []
    for record in records:
        item = dict(record)
        item["serverName"] = lpar_of(item.get("serverName"))
        for key in MONITOR_TIME_FIELDS:
            value = item.get(key)
            if isinstance(value, datetime):
                item[key] = to_display_naive(value).isoformat(timespec="seconds")
        formatted.append(item)
    return formatted


@router.get("/jobs")
def monitor_jobs(request: Request):
    require_can_use(request, "MONITOR_JOB")
    return {"code": 0, "message": "success", "data": _format_records(repo.query_monitor_jobs())}


@router.get("/performance")
def monitor_performance(request: Request):
    require_can_use(request, "MONITOR_PERF")
    return {"code": 0, "message": "success",
            "data": _format_records(repo.query_monitor_performance())}


@router.get("/messages")
def monitor_messages(request: Request):
    require_can_use(request, "MONITOR_MSG")
    return {"code": 0, "message": "success", "data": _format_records(repo.query_monitor_messages())}


@router.get("/system")
def monitor_system(request: Request):
    require_can_use(request, "MONITOR_SYS")
    return {"code": 0, "message": "success", "data": _format_records(repo.query_monitor_system())}
