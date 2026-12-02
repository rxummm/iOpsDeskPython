"""通知已读状态的跨 LPAR 同步测试。

监控告警会在接收人所在的每台 LPAR 各写一份副本（notification 表按 LPAR 分库），
副本共用带 alert key 的 LINK。只读掉当前库那份的话，另一台还是未读、角标消不掉，
通知中心里同一条告警也仍像两条新的 —— 这里固定「一份读完，其它库副本一起已读」
以及「普通通知不做跨库查询」两条语义。
"""

from types import SimpleNamespace

import pytest

from app.services import notification_sync as ns


class _Request:
    class state:  # noqa: N801 - 模拟 Starlette request.state
        user = None

    headers = {}
    client = None


class _World:
    """模拟各 LPAR 的未读通知与批量已读结果。"""

    def __init__(self, servers=("US400CND", "US400CNA")):
        self.servers = list(servers)
        # server -> [(ID, LINK)]
        self.unread = {server: [] for server in self.servers}
        self.updated = []          # (server, [ids])
        self.fail_servers = set()

    def add(self, server, notification_id, link):
        self.unread[server].append((notification_id, link))

    def install(self, monkeypatch):
        import app.db.as400_servers as servers_mod
        import app.db.server_context as ctx

        world = self

        class _FakeServers:
            def servers(self):
                return list(world.servers)

        monkeypatch.setattr(servers_mod, "get_as400_servers", lambda: _FakeServers())

        def fake_query(username):
            current = ctx.get_server()
            if current in world.fail_servers:
                raise RuntimeError("db down")
            return list(world.unread.get(current, []))

        def fake_mark(username, ids):
            world.updated.append((ctx.get_server(), list(ids)))
            return len(ids)

        monkeypatch.setattr(ns.bd, "query_unread_notification_links", fake_query)
        monkeypatch.setattr(ns.bd, "mark_notifications_read_by_ids", fake_mark)


@pytest.fixture
def world(monkeypatch):
    from app.db import server_context as ctx

    fake = _World()
    fake.install(monkeypatch)
    ctx.set_server("US400CND")
    yield fake
    ctx.set_server(None)


# ----------------------------------------------------------- LINK 解析

def test_alert_link_is_parseable():
    link = ns.alert_link("/monitor/system", "US400CND-abc123")
    assert link == "/monitor/system?alert=US400CND-abc123"
    assert ns.alert_key_of(link) == "US400CND-abc123"


def test_alert_link_keeps_existing_query():
    assert ns.alert_link("/monitor/system?tab=cpu", "k") == "/monitor/system?tab=cpu&alert=k"


def test_plain_notification_has_no_alert_key():
    assert ns.alert_key_of("/monitor/system") is None
    assert ns.alert_key_of("") is None
    assert ns.alert_key_of(None) is None
    assert ns.alert_key_of("/monitor/system?alert=") is None


# ----------------------------------------------------------- 跨库同步

def test_sync_marks_copies_on_other_lpars(world):
    world.add("US400CND", 1, "/monitor/system?alert=K1")
    world.add("US400CNA", 7, "/monitor/system?alert=K1")
    world.add("US400CNA", 8, "/monitor/system")           # 普通通知，不是副本
    world.add("US400CNA", 9, "/monitor/system?alert=K2")  # 另一条告警

    assert ns.sync_alert_read("ALICE", ["/monitor/system?alert=K1"]) == 1
    # 只补其它 LPAR，当前库那份由调用方更新
    assert world.updated == [("US400CNA", [7])]


def test_sync_skips_plain_notifications(world):
    world.add("US400CNA", 7, "/monitor/system")
    assert ns.sync_alert_read("ALICE", ["/monitor/system"]) == 0
    assert world.updated == []


def test_sync_covers_every_other_lpar(world):
    world.servers = ["US400CND", "US400CNA", "US400HK"]
    world.unread = {server: [] for server in world.servers}
    world.add("US400CND", 1, "/monitor/system?alert=K1")
    world.add("US400CNA", 2, "/monitor/system?alert=K1")
    world.add("US400HK", 3, "/monitor/system?alert=K1")

    assert ns.sync_alert_read("ALICE", ["/monitor/system?alert=K1"]) == 2
    assert sorted(server for server, _ in world.updated) == ["US400CNA", "US400HK"]


def test_sync_deduplicates_repeated_links(world):
    world.add("US400CNA", 2, "/monitor/system?alert=K1")
    links = ["/monitor/system?alert=K1", "/monitor/system?alert=K1", None]
    assert ns.sync_alert_read("ALICE", links) == 1
    assert world.updated == [("US400CNA", [2])]


def test_sync_tolerates_unavailable_lpar(world):
    world.servers = ["US400CND", "US400CNA", "US400HK"]
    world.unread = {server: [] for server in world.servers}
    world.add("US400CNA", 2, "/monitor/system?alert=K1")
    world.add("US400HK", 3, "/monitor/system?alert=K1")
    world.fail_servers = {"US400CNA"}

    assert ns.sync_alert_read("ALICE", ["/monitor/system?alert=K1"]) == 1
    assert world.updated == [("US400HK", [3])]


# ----------------------------------------------------------- 接口接线

def test_mark_read_syncs_alert_copies(monkeypatch):
    import app.api.v1.notifications as mod
    from app.repo.business_data import NotificationRow

    row = NotificationRow(id=5, username="ALICE", title="告警", content="x",
                          type="ALERT", read_flag=0, create_time=None,
                          link="/monitor/system?alert=K1")
    synced = []
    monkeypatch.setattr(mod, "require_login", lambda request: SimpleNamespace(username="ALICE"))
    monkeypatch.setattr(mod.repo, "find_notification", lambda nid, username: row)
    monkeypatch.setattr(mod.repo, "mark_notification_read", lambda nid, username: True)
    monkeypatch.setattr(mod, "sync_alert_read",
                        lambda username, links: synced.append((username, list(links))))

    assert mod.mark_read(5, _Request())["data"] is True
    assert synced == [("ALICE", ["/monitor/system?alert=K1"])]


def test_mark_read_not_found_does_not_sync(monkeypatch):
    import app.api.v1.notifications as mod

    synced = []
    monkeypatch.setattr(mod, "require_login", lambda request: SimpleNamespace(username="ALICE"))
    monkeypatch.setattr(mod.repo, "find_notification", lambda nid, username: None)
    monkeypatch.setattr(mod.repo, "mark_notification_read", lambda nid, username: False)
    monkeypatch.setattr(mod, "sync_alert_read",
                        lambda username, links: synced.append((username, list(links))))

    with pytest.raises(Exception):
        mod.mark_read(404, _Request())
    assert synced == []


def test_read_all_syncs_every_unread_alert(monkeypatch):
    import app.api.v1.notifications as mod

    synced = []
    monkeypatch.setattr(mod, "require_login", lambda request: SimpleNamespace(username="ALICE"))
    monkeypatch.setattr(mod.repo, "query_unread_notification_links",
                        lambda username: [(1, "/monitor/system?alert=K1"),
                                          (2, "/monitor/system")])
    monkeypatch.setattr(mod.repo, "mark_all_notifications_read", lambda username: 2)
    monkeypatch.setattr(mod, "sync_alert_read",
                        lambda username, links: synced.append((username, list(links))))

    body = mod.read_all(_Request())
    assert body["data"] == 2
    assert synced == [("ALICE", ["/monitor/system?alert=K1", "/monitor/system"])]
