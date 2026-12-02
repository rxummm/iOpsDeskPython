"""轻量本地缓存（对齐 Caffeine 缓存语义）。"""

import threading
import time
from typing import Any, Callable, Optional


class TTLCache:
    """线程安全的带过期时间缓存。

    对齐 Caffeine 的 expireAfterWrite 语义；容量超限时按插入顺序淘汰最旧条目。
    """

    def __init__(self, maxsize: int = 10_000, ttl_seconds: float = 60) -> None:
        self._maxsize = maxsize
        self._ttl = ttl_seconds
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str, loader: Optional[Callable[[], Any]] = None) -> Any:
        with self._lock:
            now = time.monotonic()
            entry = self._data.get(key)
            if entry is not None:
                _, value = entry
                if now < entry[0]:
                    return value
                del self._data[key]
            if loader is None:
                return None
        # 加载动作放到锁外，避免慢查询把其他线程卡住
        value = loader()
        with self._lock:
            now = time.monotonic()
            self._data[key] = (now + self._ttl, value)
            self._evict_locked()
        return value

    def put(self, key: str, value: Any) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + self._ttl, value)
            self._evict_locked()

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def _evict_locked(self) -> None:
        if len(self._data) <= self._maxsize:
            return
        over = len(self._data) - self._maxsize
        for key in list(self._data.keys())[:over]:
            del self._data[key]


class CountAtCache:
    """刷新式滑动窗口内的原子计数（对齐 LoginRateLimiter 的 AtomicInteger 缓存）。

    每次命中都会把窗口起点刷新为当前时刻，即"最近 N 秒内有请求发生"的语义：
    只要距离上次请求不足一个窗口，计数持续累积，用于登录失败/请求数限流。
    """

    def __init__(self, window_seconds: float = 60) -> None:
        self._window = window_seconds
        self._counts: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def increment(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            entry = self._counts.get(key)
            if entry is None or now >= entry[0] + self._window:
                count = 1
            else:
                count = entry[1] + 1
            self._counts[key] = (now, count)
            return count

    def get(self, key: str) -> Optional[int]:
        now = time.monotonic()
        with self._lock:
            entry = self._counts.get(key)
            if entry is None or now >= entry[0] + self._window:
                return None
            return entry[1]