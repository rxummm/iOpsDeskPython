"""错误码枚举 + 业务异常 + 错误码文案热加载（对齐 ErrorCode / BusinessException / ErrorCodeRegistry）。"""

from enum import Enum

from fastapi import status

from app.core.config import get_settings
from app.db.engines import get_control_engine
from sqlalchemy import text as sa_text


class ErrorCode(str, Enum):
    SUCCESS = "SUCCESS"
    BAD_REQUEST = "BAD_REQUEST"
    UNAUTHORIZED = "UNAUTHORIZED"
    RECORD_NOT_FOUND = "RECORD_NOT_FOUND"
    LOGIN_FAILED = "LOGIN_FAILED"
    NO_PERMISSION = "NO_PERMISSION"
    ORDER_VERSION_CONFLICT = "ORDER_VERSION_CONFLICT"
    TOO_MANY_REQUESTS = "TOO_MANY_REQUESTS"
    INTERNAL_ERROR = "INTERNAL_ERROR"


# code -> ErrorCode
CODE_MAP: dict[int, ErrorCode] = {
    0: ErrorCode.SUCCESS,
    1001: ErrorCode.BAD_REQUEST,
    1002: ErrorCode.UNAUTHORIZED,
    2001: ErrorCode.RECORD_NOT_FOUND,
    2002: ErrorCode.LOGIN_FAILED,
    2003: ErrorCode.NO_PERMISSION,
    1006: ErrorCode.ORDER_VERSION_CONFLICT,
    429: ErrorCode.TOO_MANY_REQUESTS,
    500: ErrorCode.INTERNAL_ERROR,
}

DEFAULT_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.SUCCESS: "success",
    ErrorCode.BAD_REQUEST: "参数错误，请检查输入",
    ErrorCode.UNAUTHORIZED: "未登录或登录已过期，请重新登录",
    ErrorCode.RECORD_NOT_FOUND: "记录不存在或已被删除",
    ErrorCode.LOGIN_FAILED: "用户名或密码错误，或账户不可用",
    ErrorCode.NO_PERMISSION: "无权限访问该功能，请联系管理员",
    ErrorCode.ORDER_VERSION_CONFLICT: "数据已被他人修改，请刷新后重试",
    ErrorCode.TOO_MANY_REQUESTS: "登录尝试过于频繁，请稍后再试",
    ErrorCode.INTERNAL_ERROR: "系统繁忙，请稍后重试",
}

# code -> 协议级 HTTP 状态（对齐 GlobalExceptionHandler.httpStatusOf）
HTTP_STATUS_MAP: dict[ErrorCode, int] = {
    ErrorCode.UNAUTHORIZED: status.HTTP_401_UNAUTHORIZED,
    ErrorCode.NO_PERMISSION: status.HTTP_403_FORBIDDEN,
    ErrorCode.RECORD_NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorCode.ORDER_VERSION_CONFLICT: status.HTTP_409_CONFLICT,
    ErrorCode.TOO_MANY_REQUESTS: status.HTTP_429_TOO_MANY_REQUESTS,
    ErrorCode.INTERNAL_ERROR: status.HTTP_500_INTERNAL_SERVER_ERROR,
    # BAD_REQUEST / LOGIN_FAILED 统一 400
}


def code_of(name: ErrorCode) -> int:
    for code, error_code in CODE_MAP.items():
        if error_code == name:
            return code
    return 500


def error_code_of(code: int) -> ErrorCode:
    return CODE_MAP.get(code, ErrorCode.INTERNAL_ERROR)


def http_status_of(code: int) -> int:
    return HTTP_STATUS_MAP.get(error_code_of(code), status.HTTP_400_BAD_REQUEST)


class BusinessException(Exception):
    """业务异常：携带 code 与可选 message、data。"""

    def __init__(self, error_code: ErrorCode = ErrorCode.BAD_REQUEST,
                 message: str | None = None, data=None):
        self.code = code_of(error_code)
        self.error_code = error_code
        self.message = message
        self.data = data
        super().__init__(message or DEFAULT_MESSAGES.get(error_code, ""))


class ErrorCodeRegistry:
    """错误码文案热加载：枚举提供默认值，ERROR_CODE 表提供运行时文案。"""

    def __init__(self) -> None:
        self._messages: dict[int, str] = {}

    def reload(self) -> None:
        settings = get_settings()
        if settings.control_db_type != "mysql":
            return
        try:
            engine = get_control_engine()
            with engine.connect() as conn:
                rows = conn.execute(sa_text("SELECT CODE, MESSAGE FROM ERROR_CODE WHERE ENABLED = 1")).all()
            self._messages = {int(code): msg for code, msg in rows}
        except Exception:
            # 表未建好 / 数据库不可用时保持空表，退化为默认文案
            self._messages = {}

    def message(self, error_code: ErrorCode | int, default: str | None = None) -> str:
        code = error_code if isinstance(error_code, int) else code_of(error_code)
        hot = self._messages.get(code)
        if hot and hot.strip():
            return hot
        if default:
            return default
        return DEFAULT_MESSAGES.get(error_code_of(code), "系统繁忙，请稍后重试")


registry = ErrorCodeRegistry()


def get_error_code_registry() -> ErrorCodeRegistry:
    return registry