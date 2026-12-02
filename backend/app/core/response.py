from typing import Any

from fastapi.responses import JSONResponse


class ApiResponse:
    @staticmethod
    def success(data: Any = None, message: str = "success") -> JSONResponse:
        return JSONResponse(content={"code": 0, "message": message, "data": data})

    @staticmethod
    def failure(code: int, message: str, data: Any = None) -> JSONResponse:
        return JSONResponse(content={"code": code, "message": message, "data": data})