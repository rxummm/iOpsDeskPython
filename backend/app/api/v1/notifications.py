"""通知中心接口（对齐 NotificationController）。

列表分页、未读数、标记已读、全部已读。只要求已登录（不校验菜单权限，
因为通知直接关联用户；不暴露 username 字段）。
SSE 流（/stream）：对齐前端 EventSource 契约（connected / unread 事件）。
"""

import asyncio
import json

from fastapi import APIRouter, Request
from starlette.responses import StreamingResponse

from app.core.errors import BusinessException, ErrorCode
from app.core.serde import fmt_datetime
from app.repo import business_data as repo
from app.services.guard import require_login

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


def _to_notification_vo(row: repo.NotificationRow) -> dict:
    return {
        "id": row.id,
        "title": row.title,
        "content": row.content or "",
        "type": row.type,
        "link": row.link or "",
        "readFlag": bool(row.read_flag),
        "createTime": fmt_datetime(row.create_time),
    }


def _pagination(page: int, size: int) -> tuple[int, int]:
    page = page if page and page > 0 else 1
    if size and (size < 1 or size > 1000):
        raise BusinessException(ErrorCode.BAD_REQUEST, "size 必须在 1..1000 之间")
    size = size if size and size > 0 else 20
    return page, size


@router.get("")
def list_notifications(request: Request, page: int = 1, size: int = 20):
    user = require_login(request)
    page, size = _pagination(page, size)
    records = repo.query_notifications(user.username, page, size)
    total = repo.count_notifications(user.username)
    return {
        "code": 0, "message": "success",
        "data": {
            "records": [_to_notification_vo(r) for r in records],
            "total": total,
            "page": page,
            "size": size,
        },
    }


@router.get("/unread-count")
def unread_count(request: Request):
    user = require_login(request)
    return {
        "code": 0, "message": "success",
        "data": repo.count_notifications(user.username, unread_only=True),
    }


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, request: Request):
    user = require_login(request)
    ok = repo.mark_notification_read(notification_id, user.username)
    if not ok:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    return {"code": 0, "message": "success", "data": True}


@router.post("/read-all")
def read_all(request: Request):
    user = require_login(request)
    count = repo.mark_all_notifications_read(user.username)
    return {"code": 0, "message": "success", "data": count}

@router.get("/stream")
async def notification_stream(request: Request):
    """SSE 未读通知流（对齐前端 EventSource 契约）。

    事件：connected（建立连接确认）/ unread（携带 {"unread": N}）。
    BaseHTTPMiddleware 的认证逻辑不会拦截 StreamingResponse，未登录请求
    在 require_login 处直接 401，EventSource 收到错误后前端回落轮询。
    """
    user = require_login(request)

    async def event_generator():
        await asyncio.sleep(0)
        yield "event: connected\ndata: {}\n\n"
        counter = 0
        while True:
            try:
                unread = repo.count_notifications(user.username, unread_only=True)
                yield "event: unread\ndata: %s\n\n" % json.dumps({"unread": unread}, ensure_ascii=False)
                counter += 1
            except Exception:
                # 推送型通道，查询失败时静默跳过本次心跳
                counter += 1
            # 心跳间隔与下一条 unread 推送合并，避免空连接被代理切断
            await asyncio.sleep(15)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

