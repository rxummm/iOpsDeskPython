import logging
import threading
import time
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import (
    access,
    admin,
    auth,
    health,
    inventory,
    menus,
    monitor,
    notifications,
    orders,
    servers,
)
from app.core.config import get_settings
from app.core.handler import register_exception_handlers
from app.core.trace import TraceMiddleware
from app.middleware.auth import create_auth_middleware

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = FastAPI(title=settings.app_name, debug=settings.debug)

# 顺序：Trace 在最外层 -> CORS -> 认证/路由
app.add_middleware(TraceMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list() or ["*"],
    allow_credentials=True,
    allow_methods=settings.cors_method_list(),
    allow_headers=settings.cors_header_list(),
)
app.add_middleware(create_auth_middleware)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(servers.router)
app.include_router(menus.router)
app.include_router(access.router)
app.include_router(admin.router)
app.include_router(orders.router)
app.include_router(inventory.router)
app.include_router(monitor.router)
app.include_router(notifications.router)

register_exception_handlers(app)


@app.on_event("startup")
def on_startup():
    try:
        from app.core.errors import get_error_code_registry

        get_error_code_registry().reload()
    except Exception as exc:  # pragma: no cover
        logging.getLogger(__name__).warning("错误码文案热加载失败，使用默认文案: %s", exc)
    _start_grant_expire_cleanup()
    _start_monitor_alert()


def _now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _start_grant_expire_cleanup():
    """后台线程定期把已过期授权置为 REVOKED（纯本地轮询，无外部依赖）。

    不依赖 APScheduler：用 daemon 线程 + sleep 即可满足低频清理场景，
    线程退出不阻塞进程关闭。清理周期由 GRANT_EXPIRE_CLEANUP_SECONDS 控制。
    """
    interval = settings.grant_expire_cleanup_seconds
    if not interval or interval <= 0:
        logging.getLogger(__name__).info("权限过期清理未启用（GRANT_EXPIRE_CLEANUP_SECONDS=0）")
        return

    def loop():
        logger = logging.getLogger(__name__)
        while True:
            time.sleep(interval)
            try:
                from app.repo.access_data import revoke_expired_grants

                affected = revoke_expired_grants(_now_utc())
                if affected:
                    from app.services.access_evaluator import get_access_evaluator

                    get_access_evaluator().evict_all()
                    logger.info("权限过期清理：%d 条授权已置为 REVOKED", affected)
            except Exception as exc:  # pragma: no cover
                logger.warning("权限过期清理失败，下轮重试: %s", exc)

    thread = threading.Thread(target=loop, name="grant-expire-cleanup", daemon=True)
    thread.start()
    logging.getLogger(__name__).info("权限过期后台清理已启动，周期=%ds", interval)


def _start_monitor_alert():
    """后台线程定期评估监控采样并发送超阈值告警。

    周期由 MONITOR_ALERT_CHECK_SECONDS 控制；0 表示不启用。
    """
    interval = settings.monitor_alert_check_seconds
    if not interval or interval <= 0:
        logging.getLogger(__name__).info("监控告警评估未启用（MONITOR_ALERT_CHECK_SECONDS=0）")
        return

    def loop():
        from app.services.monitor_alerts import run_alert_loop_forever

        run_alert_loop_forever()

    thread = threading.Thread(target=loop, name="monitor-alert", daemon=True)
    thread.start()
    logging.getLogger(__name__).info("监控告警后台评估已启动，周期=%ds", interval)