"""NotificationBus 事件总线语义测试。

覆盖：订阅/退订、发布唤醒到达、全满队列丢弃旧事件、线程安全。
事件总线的 publish 需要活动事件循环，测试用 asyncio.run 包裹。
"""

import asyncio
import time
from threading import Thread

import pytest

from app.core.notify_bus import NotificationBus, _put_nowait


def test_subscribe_and_unsubscribe():
    bus = NotificationBus()
    username, server = "ADMIN", "US400CND"

    async def _run():
        holder = bus.subscribe(username, server)
        assert bus.subscriber_count() == 1
        bus.unsubscribe(username, server, *holder)
        assert bus.subscriber_count() == 0

    asyncio.run(_run())


def test_unsubscribe_unknown_key_no_error():
    bus = NotificationBus()
    assert bus.subscriber_count() == 0
    bus.unsubscribe("NOPE", "NOPE", asyncio.new_event_loop(), asyncio.Queue())
    assert bus.subscriber_count() == 0


def test_case_insensitive_matching():
    bus = NotificationBus()

    async def _run():
        holder = bus.subscribe("Admin", "us400cnd")
        assert bus.subscriber_count() == 1
        bus.publish("admin", "US400CND")  # 大小写不同的发布也应命中
        assert bus.subscriber_count() == 1
        bus.unsubscribe("Admin", "us400cnd", *holder)

    asyncio.run(_run())


def test_publish_delivers_event():
    """publish 应通过 call_soon_threadsafe 唤醒订阅队列。"""
    bus = NotificationBus()
    results = []

    async def _run():
        holder = bus.subscribe("ADMIN", "US400CND")
        loop, queue = holder

        def publish_from_worker():
            time.sleep(0.05)
            # 业务线程同样的大小写归一化发布
            bus.publish("admin", "US400cnd")

        t = Thread(target=publish_from_worker)
        t.start()
        results.append(await asyncio.wait_for(queue.get(), timeout=1))
        t.join()
        bus.unsubscribe("ADMIN", "US400CND", loop, queue)

    asyncio.run(_run())
    assert results == [True]


def test_put_nowait_drops_oldest_when_full():
    """队列已满时 _put_nowait 应先丢弃最旧事件再放入，避免阻塞。"""
    queue = asyncio.Queue(maxsize=1)

    async def fill():
        queue.put_nowait(True)

    asyncio.run(fill())
    assert queue.qsize() == 1

    async def evict_and_put():
        _put_nowait(queue)
        assert queue.qsize() == 1
        assert queue.get_nowait() is True

    asyncio.run(evict_and_put())


def test_publish_to_closed_loop_removes_holder():
    """目标事件循环已关闭时 publish 应移除陈旧订阅且不抛错。"""
    bus = NotificationBus()
    loop = asyncio.new_event_loop()
    queue = asyncio.Queue()
    holder = (loop, queue)
    with bus._lock:
        bus._subscribers.setdefault(("A", "S"), set()).add(holder)
    loop.close()
    bus.publish("a", "s")  # 不应抛异常
    assert bus.subscriber_count() == 0