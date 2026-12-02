import logging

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
    allow_origins=[o.strip() for o in settings.cors_origins.replace(" ", "").split(",")] or "*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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