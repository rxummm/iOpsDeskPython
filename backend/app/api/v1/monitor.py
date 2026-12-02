"""监控数据接口（对齐 MonitorController）。

jobs / performance / messages / system 四类数据，各返回最近 200 条。
权限分别要求 canUse 对应菜单键。
"""

from fastapi import APIRouter, Request

from app.repo import business_data as repo
from app.services.guard import require_can_use

router = APIRouter(prefix="/api/v1/monitor", tags=["monitor"])


@router.get("/jobs")
def monitor_jobs(request: Request):
    require_can_use(request, "MONITOR_JOB")
    return {"code": 0, "message": "success", "data": repo.query_monitor_jobs()}


@router.get("/performance")
def monitor_performance(request: Request):
    require_can_use(request, "MONITOR_PERF")
    return {"code": 0, "message": "success", "data": repo.query_monitor_performance()}


@router.get("/messages")
def monitor_messages(request: Request):
    require_can_use(request, "MONITOR_MSG")
    return {"code": 0, "message": "success", "data": repo.query_monitor_messages()}


@router.get("/system")
def monitor_system(request: Request):
    require_can_use(request, "MONITOR_SYS")
    return {"code": 0, "message": "success", "data": repo.query_monitor_system()}