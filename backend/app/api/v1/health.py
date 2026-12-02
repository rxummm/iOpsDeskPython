"""健康检查。

- `/actuator/health`：存活探针，不查外部依赖（数据库抖动不应导致容器被反复重启）
- `/actuator/health/readiness`：就绪探针，实际 ping 控制库与默认业务库，失败返回 503

此前只有前者且恒为 UP，数据库不可用时负载均衡仍会把流量打进来（B3）。
"""

import logging

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app.core.response import ApiResponse

router = APIRouter()
logger = logging.getLogger(__name__)


def _check_dependencies() -> tuple[bool, dict]:
    from sqlalchemy import text

    from app.db.as400_servers import get_as400_servers
    from app.db.engines import get_business_engine, get_control_engine

    ok = True
    detail: dict[str, str] = {}

    try:
        with get_control_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        detail["control"] = "UP"
    except Exception as exc:
        ok = False
        detail["control"] = "DOWN"
        logger.warning("就绪检查：控制库不可用: %s", exc)

    try:
        servers = get_as400_servers()
        database = servers.database_of(servers.get_default_server())
        with get_business_engine(database).connect() as conn:
            conn.execute(text("SELECT 1"))
        detail["business"] = "UP"
    except Exception as exc:
        ok = False
        detail["business"] = "DOWN"
        logger.warning("就绪检查：默认业务库不可用: %s", exc)

    return ok, detail


@router.get("/actuator/health")
async def health():
    return ApiResponse.success({"status": "UP"})


@router.get("/actuator/health/readiness")
async def readiness():
    ok, detail = await run_in_threadpool(_check_dependencies)
    payload = {"status": "UP" if ok else "DOWN", "dependencies": detail}
    if ok:
        return ApiResponse.success(payload)
    return JSONResponse(
        status_code=503,
        content={"code": 500, "message": "依赖不可用", "data": payload},
    )
