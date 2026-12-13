"""通知已读接口：只动当前 LPAR 自己的库。

会话与数据按 LPAR 隔离，一条通知只在接收人登录的那台存在，
因此标记已读不再需要跨库同步。
"""

from types import SimpleNamespace

import pytest

from app.repo.business_data import NotificationRow


class _Request:
    pass


def test_mark_read_updates_local_row(monkeypatch):
    import app.api.v1.notifications as mod

    calls = []
    monkeypatch.setattr(mod, "require_login", lambda request: SimpleNamespace(username="ALICE"))
    monkeypatch.setattr(mod.repo, "mark_notification_read",
                        lambda nid, username: calls.append((nid, username)) or True)

    assert mod.mark_read(5, _Request())["data"] is True
    assert calls == [(5, "ALICE")]


def test_mark_read_not_found_raises(monkeypatch):
    import app.api.v1.notifications as mod

    monkeypatch.setattr(mod, "require_login", lambda request: SimpleNamespace(username="ALICE"))
    monkeypatch.setattr(mod.repo, "mark_notification_read", lambda nid, username: False)

    with pytest.raises(Exception):
        mod.mark_read(404, _Request())


def test_read_all_marks_current_lpar(monkeypatch):
    import app.api.v1.notifications as mod

    calls = []
    monkeypatch.setattr(mod, "require_login", lambda request: SimpleNamespace(username="ALICE"))
    monkeypatch.setattr(mod.repo, "mark_all_notifications_read",
                        lambda username: calls.append(username) or 3)

    assert mod.read_all(_Request())["data"] == 3
    assert calls == ["ALICE"]


def test_list_does_not_expose_username(monkeypatch):
    import app.api.v1.notifications as mod

    row = NotificationRow(id=1, username="ALICE", title="t", content="c", type="ALERT",
                          read_flag=0, create_time=None, link="/monitor/system")
    monkeypatch.setattr(mod, "require_login", lambda request: SimpleNamespace(username="ALICE"))
    monkeypatch.setattr(mod.repo, "query_notifications", lambda username, page, size: [row])
    monkeypatch.setattr(mod.repo, "count_notifications", lambda username: 1)

    body = mod.list_notifications(_Request(), page=1, size=20)
    assert "username" not in body["data"]["records"][0]
