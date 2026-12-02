"""通知中心接口（对齐 NotificationController）。

列表分页、未读数、标记已读、全部已读。只要求已登录（不校验菜单权限，
因为通知直接关联用户；不暴露 username 字段）。
SSE 流（/stream）：对齐前端 EventSource 契约（connected / unread 事件）。
"""

import asyncio
import json

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from app.core.errors import BusinessException, ErrorCode
from app.core.pagination import paginate
from app.core.serde import fmt_datetime
from app.repo import business_data as repo
from app.services.guard import require_login
from app.services.notification_sync import sync_alert_read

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


@router.get("")
def list_notifications(request: Request, page: int = 1, size: int = 20):
    user = require_login(request)
    page, size = paginate(page, size)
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
    row = repo.find_notification(notification_id, user.username)
    ok = repo.mark_notification_read(notification_id, user.username)
    if not ok:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    # 监控告警在接收人所在的每台 LPAR 各有一份副本：当前库读完，其它库的同一条也要标已读
    sync_alert_read(user.username, [row.link] if row is not None else [])
    return {"code": 0, "message": "success", "data": True}


@router.post("/read-all")
def read_all(request: Request):
    user = require_login(request)
    # 先取未读的 LINK，才能把告警在各 LPAR 的副本一并标已读
    unread = repo.query_unread_notification_links(user.username)
    count = repo.mark_all_notifications_read(user.username)
    sync_alert_read(user.username, [link for _, link in unread])
    return {"code": 0, "message": "success", "data": count}

@router.get("/stream")
async def notification_stream(request: Request):
    """SSE 未读通知流（对齐前端 EventSource 契约）。

    事件：connected（建立连接确认）/ unread（携带 {"unread": N}）。
    事件驱动：通知写入（insert_notification）后经通知总线立即唤醒本连接；
    空闲时按心跳间隔补充推送，避免空连接被代理/网关切断。
    BaseHTTPMiddleware 的认证逻辑不会拦截 StreamingResponse，未登录请求
    在 require_login 处直接 401，EventSource 收到错误后前端回落轮询。
    """
    user = require_login(request)
    from app.core.notify_bus import get_notification_bus
    from app.db.server_context import get_server
    from app.core.config import get_settings

    server = get_server() or get_settings().as400_default_server.upper()
    loop, queue = get_notification_bus().subscribe(user.username, server)

    async def event_generator():
        await asyncio.sleep(0)
        yield "event: connected\ndata: {}\n\n"
        try:
            while True:
                try:
                    # 优先取总线唤醒事件；事件驱动的即时推送（默认 0.5s）
                    await asyncio.wait_for(queue.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    # 同步 DB 查询必须挪到线程池，否则会阻塞整个事件循环（H6）
                    unread = await run_in_threadpool(_count_unread_safe, user.username)
                    yield "event: unread\ndata: %s\n\n" % json.dumps(
                        {"unread": unread}, ensure_ascii=False)
                    await asyncio.sleep(15)
                    continue
                # 有入库事件：主动查最新未读数并立即推送
                unread = await run_in_threadpool(_count_unread_safe, user.username)
                yield "event: unread\ndata: %s\n\n" % json.dumps(
                    {"unread": unread}, ensure_ascii=False)
        finally:
            get_notification_bus().unsubscribe(user.username, server, loop, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _count_unread_safe(username: str) -> int:
    """未读数查询失败返回 0，避免告一段落时 SSE 断开。"""
    try:
        return repo.count_notifications(username, unread_only=True)
    except Exception:
        return 0