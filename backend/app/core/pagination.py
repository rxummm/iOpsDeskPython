"""统一分页参数校验与分页信封（L3）。

此前 orders / inventory / notifications / access / admin 各自实现一套，
规则不一致（`size=0` 有的回落默认值、有的报错）。这里统一为：
- page < 1 -> 1
- size 为空 / <= 0 -> 默认值
- size > 1000 -> 400
"""

from typing import Any

from app.core.errors import BusinessException, ErrorCode

MAX_SIZE = 1000


def paginate(page: int | None, size: int | None, default_size: int = 20) -> tuple[int, int]:
    page = page if page and page > 0 else 1
    if size is None or size <= 0:
        return page, default_size
    if size > MAX_SIZE:
        raise BusinessException(ErrorCode.BAD_REQUEST, f"size 必须在 1..{MAX_SIZE} 之间")
    return page, size


def page_result(records: list[Any], total: int, page: int, size: int) -> dict:
    return {
        "code": 0,
        "message": "success",
        "data": {"records": records, "total": total, "page": page, "size": size},
    }
