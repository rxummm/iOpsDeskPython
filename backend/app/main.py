import logging
import sys
import threading
from contextlib import asynccontextmanager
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
from app.core.logging_setup import setup_logging
from app.core.security_headers import create_security_headers_middleware
from app.core.trace import TraceMiddleware
from app.middleware.auth import create_auth_middleware

settings = get_settings()


def _force_utf8_console() -> None:
    """把标准输出/错误切到 UTF-8。

    Windows 控制台默认 cp936/GBK：日志里的中文按 GBK 写出，而终端（Git Bash、
    Windows Terminal、IDE 输出面板）按 UTF-8 解码，排查故障时只剩一片乱码。
    这里在配置 logging 之前统一改掉，并让无法编码的字符转义而不是抛异常。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:  # 被重定向成非 TextIOWrapper 时跳过
            continue
        try:
            if (stream.encoding or "").lower().replace("-", "") != "utf8":
                reconfigure(encoding="utf-8", errors="backslashreplace")
        except (ValueError, OSError):  # pragma: no cover - 个别终端不支持重配置
            pass


_force_utf8_console()

# 日志统一在这里装配：控制台人读文本 + 可选 JSON 行文件（带 traceId/user/server）
setup_logging(settings)

logger = logging.getLogger(__name__)

# 后台线程停止信号：进程退出时统一 set，避免 shutdown 阶段线程仍在写库
_stop_events: list[threading.Event] = []


def _now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------- 启动自检

_REQUIRED_CONTROL_TABLES = (
    "LOGIN_ATTEMPT", "USER_TOKEN_VERSION", "REVOKED_TOKEN", "ERROR_CODE", "AUDIT_LOG",
)
_REQUIRED_BUSINESS_TABLES = (
    "MENU_PERMISSION", "ACCESS_GRANT", "ACCESS_APPROVER",
    "ORDERS", "INVENTORY", "STOCK_LOCATION", "NOTIFICATION",
)


def _table_names(engine) -> set[str]:
    """库里的表名（Db2 for i：QSYS2.SYSTABLES）。"""
    from app.db.sql import text

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT TABLE_NAME FROM QSYS2.SYSTABLES WHERE TABLE_SCHEMA = :schema"),
            {"schema": engine.library},
        ).fetchall()
    return {str(row[0]).upper() for row in rows}


def _log_dependency_status() -> None:
    """启动自检（A6）：数据库连通性与必需表存在性只记日志，不阻断启动。

    本地首次拉起时表可能还没建好，直接抛错会让开发者以为代码坏了；但完全沉默
    又会让上线后发现"配置指向了空库"。折中为：连通失败记 error，缺表记 warning/error。
    """
    from app.db.as400_servers import get_as400_servers
    from app.db.engines import get_business_engine, get_control_engine

    try:
        present = _table_names(get_control_engine())
    except Exception as exc:
        logger.error("启动自检：控制库不可用（%s）", exc)
        return
    missing = [name for name in _REQUIRED_CONTROL_TABLES if name not in present]
    if missing:
        logger.error("启动自检：控制库缺少必需表 %s", ", ".join(missing))
    else:
        logger.info("启动自检：控制库连通，必需表齐全")

    try:
        servers = get_as400_servers()
        server = servers.get_default_server()
        present = _table_names(get_business_engine(server))
    except Exception as exc:
        logger.error("启动自检：默认 LPAR 的业务库不可用（%s）", exc)
        return
    missing = [name for name in _REQUIRED_BUSINESS_TABLES if name not in present]
    if missing:
        logger.warning("启动自检：LPAR %s 的库 %s 缺少表 %s",
                       server, servers.library_of(server), ", ".join(missing))


def _log_db_config() -> None:
    """数据源自检：全部走 Db2 for i。缺库账号或主机名时立刻在日志里说清楚。"""
    from app.db.as400_servers import get_as400_servers

    servers = get_as400_servers()
    logger.info(
        "数据源：Db2 for i；LPAR=%s；业务库=%s；控制库=%s@%s",
        ",".join(servers.servers()), servers.library,
        servers.control_schema(), servers.control_server(),
    )
    if not (settings.ibmi_db_user or "").strip():
        logger.error("未配置 IBMI_DB_USER：所有数据访问都会失败")
    if servers.missing_hosts:
        logger.error("未配置 AS400_SERVER_HOSTS 的 LPAR：%s", ", ".join(servers.missing_hosts))


# ---------------------------------------------------------------- 后台任务

def _start_grant_expire_cleanup(stop: threading.Event) -> None:
    """定期把已过期授权置为 REVOKED（纯本地轮询，无外部依赖）。"""
    interval = settings.grant_expire_cleanup_seconds
    if not interval or interval <= 0:
        logger.info("权限过期清理未启用（GRANT_EXPIRE_CLEANUP_SECONDS=0）")
        return

    def loop():
        while not stop.wait(interval):
            try:
                from app.repo.access_data import revoke_expired_grants

                affected = revoke_expired_grants(_now_utc())
                if affected:
                    from app.services.access_evaluator import get_access_evaluator

                    get_access_evaluator().evict_all()
                    logger.info("权限过期清理：%d 条授权已置为 REVOKED", affected)
            except Exception as exc:  # pragma: no cover
                logger.warning("权限过期清理失败，下轮重试: %s", exc)

    threading.Thread(target=loop, name="grant-expire-cleanup", daemon=True).start()
    logger.info("权限过期后台清理已启动，周期=%ds", interval)


def _start_revoked_token_cleanup(stop: threading.Event) -> None:
    """清理过期的 refreshToken 吊销记录（M1）。

    此前 `cleanup_expired` 只有定义没有调用点，REVOKED_TOKEN 会随登录/登出无限增长。
    """
    interval = settings.revoked_token_cleanup_seconds
    if not interval or interval <= 0:
        logger.info("吊销记录清理未启用（REVOKED_TOKEN_CLEANUP_SECONDS=0）")
        return

    def loop():
        from app.services.token_revocation import get_token_revocation_service

        while not stop.wait(interval):
            try:
                get_token_revocation_service().cleanup_expired()
            except Exception as exc:  # pragma: no cover
                logger.warning("吊销记录清理失败，下轮重试: %s", exc)

    threading.Thread(target=loop, name="revoked-token-cleanup", daemon=True).start()
    logger.info("refreshToken 吊销记录清理已启动，周期=%ds", interval)


def _start_monitor_alert(stop: threading.Event) -> None:
    """定期评估监控采样并发送超阈值告警。"""
    interval = settings.monitor_alert_check_seconds
    if not interval or interval <= 0:
        logger.info("监控告警评估未启用（MONITOR_ALERT_CHECK_SECONDS=0）")
        return

    def loop():
        from app.services.monitor_alerts import run_alert_loop_forever

        run_alert_loop_forever(stop=stop.is_set)

    threading.Thread(target=loop, name="monitor-alert", daemon=True).start()
    logger.info("监控告警后台评估已启动，周期=%ds", interval)


# ---------------------------------------------------------------- 生命周期

def _on_startup() -> None:
    try:
        from app.core.errors import get_error_code_registry

        get_error_code_registry().reload()
    except Exception as exc:  # pragma: no cover
        logger.warning("错误码文案热加载失败，使用默认文案: %s", exc)

    _log_dependency_status()
    _log_db_config()

    stop = threading.Event()
    _stop_events.append(stop)
    _start_grant_expire_cleanup(stop)
    _start_revoked_token_cleanup(stop)
    _start_monitor_alert(stop)


def _on_shutdown() -> None:
    for stop in _stop_events:
        stop.set()
    _stop_events.clear()
    try:
        from app.db.engines import dispose_all

        dispose_all()
    except Exception as exc:  # pragma: no cover
        logger.warning("关闭连接池失败: %s", exc)
    try:
        from app.services.audit_service import shutdown_audit_executor

        shutdown_audit_executor()
    except Exception as exc:  # pragma: no cover
        logger.warning("关闭审计线程池失败: %s", exc)
    logger.info("iOpsDesk 后端已停止")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _on_startup()
    try:
        yield
    finally:
        _on_shutdown()


app = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)

# add_middleware 的"最后添加 = 最外层"，因此按内到外添加：
# routes -> 认证 -> CORS -> 安全响应头 -> Trace
app.add_middleware(create_auth_middleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list() or ["*"],
    allow_credentials=True,
    allow_methods=settings.cors_method_list(),
    allow_headers=settings.cors_header_list(),
    # 导出接口用响应头回传行数/截断标记，浏览器端需要能读到
    expose_headers=["X-Trace-Id", "X-Export-Rows", "X-Export-Limit", "X-Export-Truncated"],
)
app.add_middleware(create_security_headers_middleware)
app.add_middleware(TraceMiddleware)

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
