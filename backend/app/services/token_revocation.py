"""refreshToken 的 jti 黑名单（对齐 TokenRevocationService / JdbcRevokedTokenStore）。

名单存在控制库，多实例部署时登出/轮换立即在所有节点生效；
条目按令牌自身过期时间清理，避免无界增长。只有 refresh 路径查询，不缓存。
"""

import logging
import time as time_mod
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.db.engines import get_control_engine
from app.db.sql import text

logger = logging.getLogger(__name__)

MAX_RETENTION_MS = 30 * 24 * 60 * 60 * 1000


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def revoke(jti: Optional[str], expiration: Optional[datetime]) -> None:
    if not jti or not jti.strip():
        return
    now_ms = int(time_mod.time() * 1000)
    until_ms = now_ms + MAX_RETENTION_MS if expiration is None else int(expiration.timestamp() * 1000)
    if until_ms <= now_ms:
        return
    until_ms = min(until_ms, now_ms + MAX_RETENTION_MS)
    until_dt = datetime.fromtimestamp(until_ms / 1000, tz=timezone.utc).replace(tzinfo=None)
    # Db2 的 MERGE：SET 里目标列不能带别名，源列用别名区分
    sql = (
        "MERGE INTO REVOKED_TOKEN "
        "USING (VALUES (:jti, :expires)) S (S_JTI, S_EXPIRES_AT) "
        "ON JTI = S.S_JTI "
        "WHEN MATCHED THEN UPDATE SET EXPIRES_AT = CASE "
        "    WHEN S.S_EXPIRES_AT > EXPIRES_AT THEN S.S_EXPIRES_AT ELSE EXPIRES_AT END "
        "WHEN NOT MATCHED THEN INSERT (JTI, EXPIRES_AT) "
        "    VALUES (S.S_JTI, S.S_EXPIRES_AT)"
    )
    with get_control_engine().begin() as conn:
        conn.execute(text(sql), {"jti": jti, "expires": until_dt})


def is_revoked(jti: Optional[str]) -> bool:
    if not jti or not jti.strip():
        return False
    sql = "SELECT COUNT(*) FROM REVOKED_TOKEN WHERE JTI = :jti AND EXPIRES_AT > :now"
    with get_control_engine().connect() as conn:
        count = conn.execute(text(sql), {"jti": jti, "now": _now_utc_naive()}).scalar()
    return bool(count and count > 0)


def delete_expired() -> int:
    with get_control_engine().begin() as conn:
        result = conn.execute(text("DELETE FROM REVOKED_TOKEN WHERE EXPIRES_AT <= :now"),
                              {"now": _now_utc_naive()})
    return result.rowcount or 0


class TokenRevocationService:
    def revoke_refresh(self, jti: Optional[str], expiration: Optional[datetime]) -> None:
        revoke(jti, expiration)

    def is_revoked(self, jti: Optional[str]) -> bool:
        return is_revoked(jti)

    def cleanup_expired(self) -> None:
        try:
            removed = delete_expired()
            if removed > 0:
                logger.info("清理过期吊销记录 %s 条", removed)
        except Exception as exc:
            logger.warning("清理过期吊销记录失败（控制库表可能尚未建好）: %s", exc)


_token_revocation_service: TokenRevocationService | None = None


def get_token_revocation_service() -> TokenRevocationService:
    global _token_revocation_service
    if _token_revocation_service is None:
        _token_revocation_service = TokenRevocationService()
    return _token_revocation_service