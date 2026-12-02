"""通知已读状态的跨 LPAR 同步。

监控告警会写进接收人所在的每台 LPAR（notification 表按 LPAR 分库），同一条告警
的各份副本共用带 alert key 的 LINK。只把当前库那份标已读的话，接收人换一台
LPAR 登录时另一份还是未读、角标消不掉，通知中心里同一条告警也仍像两条新的；
所以单条已读 / 全部已读都要把同 key 的副本一起标掉。
"""

import logging
from typing import Iterable, Optional
from urllib.parse import parse_qs, urlsplit

from app.db.server_context import get_server, run_with
from app.repo import business_data as bd

logger = logging.getLogger(__name__)

ALERT_KEY_PARAM = "alert"


def alert_link(route: str, key: str) -> str:
    """给通知路由挂上告警分组键：同一条告警在各 LPAR 的副本用它对齐。"""
    separator = "&" if "?" in route else "?"
    return f"{route}{separator}{ALERT_KEY_PARAM}={key}"


def alert_key_of(link: Optional[str]) -> Optional[str]:
    """从通知 LINK 取告警分组键；普通通知（没有该参数）返回 None。"""
    if not link or ALERT_KEY_PARAM + "=" not in link:
        return None
    try:
        values = parse_qs(urlsplit(link).query).get(ALERT_KEY_PARAM) or []
    except ValueError:
        return None
    if not values:
        return None
    key = (values[0] or "").strip()
    return key or None


def sync_alert_read(username: str, links: Iterable[Optional[str]]) -> int:
    """把同一告警在其它 LPAR 的副本标为已读，返回额外同步的行数。

    当前 LPAR 那份由调用方（单条已读 / 全部已读）先更新，这里只补其它 LPAR；
    没有 alert key 的普通通知直接跳过，不会为它多跑跨库查询。
    """
    keys = {key for key in (alert_key_of(link) for link in links) if key}
    if not keys:
        return 0
    from app.db.as400_servers import get_as400_servers

    current = (get_server() or "").upper()
    synced = 0
    for target in get_as400_servers().servers():
        if target.upper() == current:
            continue

        def _sync() -> None:
            nonlocal synced
            rows = bd.query_unread_notification_links(username)
            ids = [nid for nid, link in rows if alert_key_of(link) in keys]
            synced += bd.mark_notifications_read_by_ids(username, ids)

        try:
            run_with(target, _sync)
        except Exception as exc:
            # 单台库不可用不应影响当前库的已读结果，下轮打开面板时再同步
            logger.warning("[notification] 同步已读失败 username=%s server=%s: %s",
                           username, target, exc)
    return synced
