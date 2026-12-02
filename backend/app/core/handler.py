"""全局异常处理器（对齐 Java 原版 GlobalExceptionHandler）。

- BusinessException -> 对应 HTTP 状态 + {code, message, data}
- RequestValidationError -> 400 BAD_REQUEST
- 兜底 500 INTERNAL_ERROR
"""

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import (
    BusinessException,
    DEFAULT_MESSAGES,
    ErrorCode,
    get_error_code_registry,
    http_status_of,
)

logger = logging.getLogger(__name__)


def _trace_id_of(request: Request) -> str:
    return str(getattr(request.state, "trace_id", "") or "-")


def register_exception_handlers(app: FastAPI) -> None:
    registry = get_error_code_registry()

    @app.exception_handler(BusinessException)
    async def business_exception_handler(request: Request, exc: BusinessException):
        return JSONResponse(
            status_code=http_status_of(exc.code),
            content={
                "code": exc.code,
                "message": exc.message or registry.message(exc.code),
                "data": exc.data,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        # Pydantic v2 的 errors() 里 ctx 可能含异常对象，直接塞 JSONResponse 会序列化
        # 失败并退化成 500（M12），所以统一走 jsonable_encoder。
        try:
            detail = jsonable_encoder(getattr(exc, "errors", lambda: [])())
        except Exception:
            detail = [{"type": "validation_error", "msg": str(exc)}]
        return JSONResponse(
            status_code=400,
            content={
                "code": 1001,
                "message": registry.message(1001, DEFAULT_MESSAGES[ErrorCode.BAD_REQUEST]),
                "data": detail,
            },
        )

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
        logger.error("数据库异常 trace_id=%s: %s", _trace_id_of(request), exc, exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "code": 500,
                "message": registry.message(500, DEFAULT_MESSAGES[ErrorCode.INTERNAL_ERROR]),
                "data": None,
            },
        )

    @app.exception_handler(Exception)
    async def unknown_exception_handler(request: Request, exc: Exception):
        logger.error("未捕获异常 trace_id=%s: %s", _trace_id_of(request), exc, exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "code": 500,
                "message": registry.message(500, DEFAULT_MESSAGES[ErrorCode.INTERNAL_ERROR]),
                "data": None,
            },
        )