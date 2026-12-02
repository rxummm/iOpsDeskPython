"""用户组查询（对齐 GroupQueryService）。

查「当前 LPAR」的业务数据源（4 台 LPAR 用户目录各自独立），Caffeine 缓存。
缓存键必须带 server 前缀，否则切换 LPAR 后会读到上一台机器的组。
"""

import logging
from typing import Optional

from sqlalchemy import text

from app.core.config import get_settings
from app.core.namespace import USER_GROUPS_CACHE
from app.core.text import upper, upper_or_empty
from app.db.server_context import cache_key as server_cache_key
from app.repo.business import current_business_conn

logger = logging.getLogger(__name__)


def query_groups(username: str) -> list:
    """用户所属全部组名（大写、去重）。未登录/空名为空列表。"""
    key = upper_or_empty(username)
    if not key:
        return []
    cache_key = server_cache_key(key)
    cached = USER_GROUPS_CACHE.get(cache_key)
    if cached is not None:
        return list(cached)

    fake_mode = get_settings().fake_mode
    sql = (
        "SELECT GROUP_PROFILE_NAME FROM FAKE_USER_GROUP WHERE UPPER(USER_PROFILE_NAME) = :username"
        if fake_mode
        else "SELECT GROUP_PROFILE_NAME FROM QSYS2.GROUP_PROFILE_ENTRIES WHERE UPPER(USER_PROFILE_NAME) = :username"
    )
    groups = []
    with current_business_conn() as conn:
        rows = conn.execute(text(sql), {"username": key}).fetchall()
    for row in rows:
        value = row[0]
        if value is None:
            continue
        normalized = upper(str(value))
        if normalized and normalized not in groups:
            groups.append(normalized)
    USER_GROUPS_CACHE.put(cache_key, list(groups))
    return groups


def all_groups() -> list:
    """全部已知组名，用于启动巡检。"""
    fake_mode = get_settings().fake_mode
    sql = (
        "SELECT DISTINCT GROUP_PROFILE_NAME FROM FAKE_USER_GROUP"
        if fake_mode
        else "SELECT DISTINCT GROUP_PROFILE_NAME FROM QSYS2.GROUP_PROFILE_ENTRIES"
    )
    try:
        with current_business_conn() as conn:
            rows = conn.execute(text(sql)).fetchall()
        result = []
        for row in rows:
            normalized = upper(str(row[0]))
            if normalized and normalized not in result:
                result.append(normalized)
        return result
    except Exception as exc:
        logger.warning("查询全部用户组失败: %s", exc)
        return []


def clear_cache() -> None:
    USER_GROUPS_CACHE.clear()