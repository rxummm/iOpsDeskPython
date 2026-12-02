"""登录失败计数与锁定（对齐 LoginAttempt / LoginAttemptMapper）。

失败计数原子递增：一条 UPDATE 内完成「读旧值 → 加一 → 判定是否锁定」，
避免先查后写导致并发失败次数丢失。表在控制库（LOGIN_ATTEMPT）。
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import text

from app.core.text import upper_or_empty
from app.db.engines import get_control_engine

MAX_FAILURES = 5
LOCK_MINUTES = 15


@dataclass
class LoginAttempt:
    id: Optional[int]
    username: str
    fail_count: int
    locked_until: Optional[datetime]
    update_time: Optional[datetime]


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def find_one(username: str) -> Optional[LoginAttempt]:
    user = upper_or_empty(username)
    if not user:
        return None
    sql = (
        "SELECT ID, USERNAME, FAIL_COUNT, LOCKED_UNTIL, UPDATE_TIME "
        "FROM LOGIN_ATTEMPT WHERE USERNAME = :username"
    )
    with get_control_engine().connect() as conn:
        rows = conn.execute(text(sql), {"username": user}).fetchall()
    if not rows:
        return None
    row = rows[0]
    return LoginAttempt(
        id=int(row[0]) if row[0] is not None else None,
        username=row[1],
        fail_count=int(row[2]) if row[2] is not None else 0,
        locked_until=row[3],
        update_time=row[4],
    )


def is_locked(attempt: Optional[LoginAttempt], now: Optional[datetime] = None) -> bool:
    return attempt is not None and attempt.locked_until is not None \
        and attempt.locked_until > (now or _now_utc_naive())


def delete_by_id(attempt_id: int) -> None:
    with get_control_engine().begin() as conn:
        conn.execute(text("DELETE FROM LOGIN_ATTEMPT WHERE ID = :id"), {"id": attempt_id})


def _increment_failure(username: str, now: datetime, max_failures: int, lock_until: datetime) -> int:
    sql = text(
        "UPDATE LOGIN_ATTEMPT SET "
        "FAIL_COUNT = CASE WHEN LOCKED_UNTIL IS NOT NULL AND LOCKED_UNTIL <= :now THEN 1 "
        "    ELSE FAIL_COUNT + 1 END, "
        "LOCKED_UNTIL = CASE WHEN "
        "    (CASE WHEN LOCKED_UNTIL IS NOT NULL AND LOCKED_UNTIL <= :now THEN 1 ELSE FAIL_COUNT + 1 END) "
        "    >= :max_failures THEN :lock_until ELSE NULL END, "
        "UPDATE_TIME = :now WHERE USERNAME = :username"
    )
    params = {
        "username": username,
        "now": now,
        "max_failures": max_failures,
        "lock_until": lock_until,
    }
    with get_control_engine().begin() as conn:
        result = conn.execute(sql, params)
    return result.rowcount or 0


def record_failure(username: str) -> None:
    """失败计数原子递增；无记录则插入，并发冲突退回原子递增。"""
    user = upper_or_empty(username)
    if not user:
        return
    now = _now_utc_naive()
    lock_until = now + timedelta(minutes=LOCK_MINUTES)
    try:
        if _increment_failure(user, now, MAX_FAILURES, lock_until) > 0:
            return
    except Exception:
        # 单条 UPDATE 不太会抛唯一键冲突；若异常也继续走插入兜底
        pass
    sql = text(
        "INSERT INTO LOGIN_ATTEMPT (USERNAME, FAIL_COUNT, LOCKED_UNTIL, UPDATE_TIME) "
        "VALUES (:username, 1, NULL, :now)"
    )
    try:
        with get_control_engine().begin() as conn:
            conn.execute(sql, {"username": user, "now": now})
    except Exception:
        # 并发下别的请求刚插入同一用户名：退回原子递增，不能让这次失败丢掉
        _increment_failure(user, now, MAX_FAILURES, lock_until)


def list_all() -> list[LoginAttempt]:
    """管理端：列出全部登录尝试（控制库全局表）。按更新时间倒序。"""
    sql = (
        "SELECT ID, USERNAME, FAIL_COUNT, LOCKED_UNTIL, UPDATE_TIME "
        "FROM LOGIN_ATTEMPT ORDER BY UPDATE_TIME DESC, ID DESC"
    )
    with get_control_engine().connect() as conn:
        rows = conn.execute(text(sql)).fetchall()
    result = []
    for row in rows:
        result.append(LoginAttempt(
            id=int(row[0]) if row[0] is not None else None,
            username=row[1],
            fail_count=int(row[2]) if row[2] is not None else 0,
            locked_until=row[3],
            update_time=row[4],
        ))
    return result


def unlock(username: str) -> bool:
    """人工解锁：清空失败计数并解除锁定。返回是否有已存在的记录。"""
    user = upper_or_empty(username)
    if not user:
        return False
    sql = "UPDATE LOGIN_ATTEMPT SET FAIL_COUNT = 0, LOCKED_UNTIL = NULL WHERE UPPER(USERNAME) = :username"
    with get_control_engine().begin() as conn:
        result = conn.execute(text(sql), {"username": user})
    return (result.rowcount or 0) > 0