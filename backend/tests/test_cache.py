"""纯逻辑缓存语义测试：TTLCache 过期淘汰与 CountAtCache 滑动窗口。"""

import threading
import time

from app.core.cache import CountAtCache, TTLCache


class TestTTLCache:
    def test_get_without_loader_returns_none(self):
        cache = TTLCache(maxsize=8, ttl_seconds=60)
        assert cache.get("missing") is None

    def test_put_then_get(self):
        cache = TTLCache(maxsize=8, ttl_seconds=60)
        cache.put("k", 42)
        assert cache.get("k") == 42

    def test_expired_entry_is_dropped(self):
        cache = TTLCache(maxsize=8, ttl_seconds=0.05)
        cache.put("k", 42)
        time.sleep(0.1)
        assert cache.get("k") is None

    def test_eviction_drops_oldest(self):
        cache = TTLCache(maxsize=2, ttl_seconds=60)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.put("c", 3)
        assert cache.get("a") is None
        assert cache.get("b") == 2
        assert cache.get("c") == 3

    def test_delete(self):
        cache = TTLCache(maxsize=8, ttl_seconds=60)
        cache.put("k", 1)
        cache.delete("k")
        assert cache.get("k") is None

    def test_clear(self):
        cache = TTLCache(maxsize=8, ttl_seconds=60)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.clear()
        assert cache.get("a") is None
        assert cache.get("b") is None

    def test_loader_populates(self):
        cache = TTLCache(maxsize=8, ttl_seconds=60)
        calls = []

        def loader():
            calls.append(1)
            return "loaded"

        assert cache.get("k", loader=loader) == "loaded"
        assert cache.get("k", loader=loader) == "loaded"
        assert len(calls) == 1

    def test_thread_safety(self):
        cache = TTLCache(maxsize=64, ttl_seconds=60)
        errors = []

        def worker():
            try:
                for i in range(50):
                    cache.put(f"k{i % 10}", i)
                    cache.get(f"k{i % 10}")
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors


class TestCountAtCache:
    def test_sliding_window_accumulates_within_window(self):
        cache = CountAtCache(window_seconds=60)
        assert cache.increment("login:alice") == 1
        assert cache.increment("login:alice") == 2
        assert cache.increment("login:alice") == 3
        assert cache.get("login:alice") == 3

    def test_window_expiry_resets_counter(self):
        cache = CountAtCache(window_seconds=0.05)
        assert cache.increment("k") == 1
        time.sleep(0.1)
        assert cache.increment("k") == 1

    def test_missing_key_returns_none(self):
        cache = CountAtCache(window_seconds=60)
        assert cache.get("nobody") is None

    def test_keys_are_isolated(self):
        cache = CountAtCache(window_seconds=60)
        cache.increment("a")
        cache.increment("a")
        cache.increment("b")
        assert cache.get("a") == 2
        assert cache.get("b") == 1