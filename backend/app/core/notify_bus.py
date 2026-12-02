"""进程内通知事件总线：SSE 连接 与 通知写入点之间的 pub/sub。

设计约束：
- 业务库通知在同一进程内写入（insert_notification 是唯一写入口），
  publish 在业务线程/事件循环线程被调用，用 call_soon_threadsafe 投递；
- 订阅键 = (username, server) 大小写归一，避免跨 LPAR 串台；
- 未提交前不发布（事务提交后由调用侧触发 publish），
  保证「先落库后推送」，SSE 端收到事件后主动查库取最新未读数。
"""

import asyncio
import logging
import threading
from typing import Callable

logger = logging.getLogger(__name__)


class NotificationBus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        # key: (username, server) -> set[(loop, queue)]
        self._subscribers: dict[tuple[str, str], set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}

    def subscribe(self, username: str, server: str) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        """当前 SSE 连接注册订阅，返回 (loop, queue)；离开时应调用 unsubscribe。"""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=16)
        key = (username.upper(), (server or "").upper())
        with self._lock:
            self._subscribers.setdefault(key, set()).add((loop, queue))
        return loop, queue

    def unsubscribe(self, username: str, server: str,
                    loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> None:
        key = (username.upper(), (server or "").upper())
        with self._lock:
            holders = self._subscribers.get(key)
            if not holders:
                return
            holders.discard((loop, queue))
            if not holders:
                self._subscribers.pop(key, None)

    def publish(self, username: str, server: str) -> None:
        """通知落库后调用：向该用户的在线 SSE 连接投递一次唤醒。"""
        key = (username.upper(), (server or "").upper())
        with self._lock:
            holders = list(self._subscribers.get(key, ()))
        for loop, queue in holders:
            try:
                loop.call_soon_threadsafe(_put_nowait, queue)
            except RuntimeError:
                # 事件循环已关闭或不在运行，跳过本次投递
                with self._lock:
                    subset = self._subscribers.get(key)
                    if subset:
                        subset.discard((loop, queue))
                        if not subset:
                            self._subscribers.pop(key, None)

    def subscriber_count(self) -> int:
        with self._lock:
            return sum(len(h) for h in self._subscribers.values())


def _put_nowait(queue: asyncio.Queue) -> None:
    if queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    queue.put_nowait(True)


_bus: NotificationBus | None = None
_bus_lock = threading.Lock()


def get_notification_bus() -> NotificationBus:
    global _bus
    if _bus is None:
        with _bus_lock:
            if _bus is None:
                _bus = NotificationBus()
    return _bus


def notify_created(username: str, server: str | None = None) -> None:
    """插入通知后触发推送；server 缺省时用当前上下文的有效服务器。"""
    from app.core.config import get_settings
    from app.db.server_context import get_server

    effective_server = get_server() or get_settings().as400_default_server.upper()
    try:
        get_notification_bus().publish(
            username, server if server is not None else effective_server
        )
    except Exception:  # pragma: no cover - 推送失败不应影响通知落库结果
        logger.exception("通知总线投递失败: username=%s server=%s", username, effective_server)