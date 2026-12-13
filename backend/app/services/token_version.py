"""用户令牌版本（对齐 TokenVersionService / JdbcTokenVersionStore）。

强制下线只递增控制库版本，access 每次请求都要比对，因此本地缓存几秒；
缓存只存版本号，不含任何身份信息。Db2 用 MERGE 实现原子递增。
"""

import logging
from typing import Optional

from app.core.config import get_settings
from app.core.text import upper_or_empty
from app.db.engines import get_control_engine
from app.db.sql import text

logger = logging.getLogger(__name__)


def _control_engine():
    return get_control_engine()


def current_version(username: str) -> int:
    user = upper_or_empty(username)
    if not user:
        return 0
    with _control_engine().connect() as conn:
        rows = conn.execute(
            text("SELECT TOKEN_VERSION FROM USER_TOKEN_VERSION WHERE USERNAME = :username"),
            {"username": user},
        ).fetchall()
    if not rows or rows[0][0] is None:
        return 0
    return int(rows[0][0])


def bump_version(username: str) -> int:
    user = upper_or_empty(username)
    settings = get_settings()
    # Db2 的 MERGE：SET 里目标列不能带别名，源列用别名区分
    sql = (
        "MERGE INTO USER_TOKEN_VERSION "
        "USING (VALUES (:username, 1)) S (S_USERNAME, S_VERSION) "
        "ON USERNAME = S.S_USERNAME "
        "WHEN MATCHED THEN UPDATE SET TOKEN_VERSION = TOKEN_VERSION + 1 "
        "WHEN NOT MATCHED THEN INSERT (USERNAME, TOKEN_VERSION) "
        "    VALUES (S.S_USERNAME, S.S_VERSION)"
    )
    with _control_engine().begin() as conn:
        conn.execute(text(sql), {"username": user})
    return current_version(user)


class TokenVersionService:
    """带本地缓存的版本比对服务。"""

    def __init__(self) -> None:
        self.cache_seconds = max(1, get_settings().auth_token_version_cache_seconds)
        self._cache: dict[str, int] = {}
        self._cache_ts: dict[str, float] = {}
        import time

        self._now = time.monotonic

    def current(self, username: str) -> int:
        user = upper_or_empty(username)
        if not user:
            return 0
        now = self._now()
        cached = self._cache.get(user)
        if cached is not None and now - self._cache_ts.get(user, 0) < self.cache_seconds:
            return cached
        version = current_version(user)
        self._cache[user] = version
        self._cache_ts[user] = now
        return version

    def matches(self, username: str, token_version: int) -> bool:
        return self.current(username) == token_version

    def bump(self, username: str) -> int:
        user = upper_or_empty(username)
        version = bump_version(user)
        self._cache[user] = version
        self._cache_ts[user] = self._now()
        logger.info("已强制下线 username=%s，令牌版本 -> %s", user, version)
        return version


_token_version_service: TokenVersionService | None = None


def get_token_version_service() -> TokenVersionService:
    global _token_version_service
    if _token_version_service is None:
        _token_version_service = TokenVersionService()
    return _token_version_service