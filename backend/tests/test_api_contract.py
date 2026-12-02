"""只读接口的字段名与分页结构契约（M-3）。

前端按 `row[column.prop]` 取值、按 records/total/page/size 分页：字段名或结构一旦
漂移，页面是「空白表格」而不是报错，点检时最难发现。这里把每个只读接口的字段名
集合与分页形状固定成断言，改动必须是有意的。

不连数据库：只替换 repo 与权限守卫，验证的是接口层整形契约。
"""

from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.repo.business_data import (
    InventoryRow,
    LocationRow,
    NotificationRow,
    OrderRow,
)

PAGE_KEYS = {"records", "total", "page", "size"}
ENVELOPE_KEYS = {"code", "message", "data"}

ORDER_KEYS = {
    "orderId", "customerName", "amount", "status", "remarkHtml",
    "version", "createTime", "updateTime",
}
INVENTORY_KEYS = {
    "inventoryId", "itemNo", "itemName", "warehouse", "locationCode", "unit",
    "qty", "safetyQty", "status", "version", "createTime", "updateTime",
}
LOCATION_KEYS = {
    "locationId", "warehouse", "locationCode", "locationName", "capacity",
    "usedQty", "status", "version", "createTime", "updateTime",
}
NOTIFICATION_KEYS = {"id", "title", "content", "type", "link", "readFlag", "createTime"}

MONITOR_KEYS = {
    "jobs": {"id", "serverName", "jobName", "jobStatus", "elapsedSeconds", "cpuPercent", "createTime"},
    "performance": {"id", "serverName", "metricName", "metricValue", "unit", "sampleTime"},
    "messages": {"id", "serverName", "queueName", "msgCount", "oldestMsgMinutes", "status", "createTime"},
    "system": {"id", "serverName", "sysStatus", "activeJobs", "diskUsedPercent", "memUsedPercent", "collectTime"},
}


class _Request:
    class state:  # noqa: N801 - 模拟 Starlette request.state
        user = None

    headers = {}
    client = None


@pytest.fixture(autouse=True)
def _passthrough_guards(monkeypatch):
    import app.api.v1.inventory as inventory_mod
    import app.api.v1.monitor as monitor_mod
    import app.api.v1.notifications as notifications_mod
    import app.api.v1.orders as orders_mod

    for module in (orders_mod, inventory_mod, notifications_mod, monitor_mod):
        if hasattr(module, "require_can_use"):
            monkeypatch.setattr(module, "require_can_use", lambda request, key: None)
    monkeypatch.setattr(notifications_mod, "require_login",
                        lambda request: SimpleNamespace(username="ALICE"))


def _assert_page(body, keys):
    assert set(body) == ENVELOPE_KEYS
    assert body["code"] == 0
    assert set(body["data"]) == PAGE_KEYS
    assert isinstance(body["data"]["records"], list)
    assert set(body["data"]["records"][0]) == keys


def test_orders_list_contract(monkeypatch):
    import app.api.v1.orders as mod

    row = OrderRow(order_id=1, customer_name="ACME", amount=Decimal("12.50"),
                   status="PENDING", remark_html="<b>x</b>", version=1,
                   create_time=datetime(2026, 1, 2, 3, 4, 5), update_time=None)
    monkeypatch.setattr(mod.repo, "query_orders", lambda *a, **k: [row])
    monkeypatch.setattr(mod.repo, "count_orders", lambda *a, **k: 1)

    body = mod.list_orders(_Request(), page=1, size=10)

    _assert_page(body, ORDER_KEYS)
    assert body["data"]["total"] == 1
    assert body["data"]["records"][0]["amount"] == 12.5  # fmt_number: 数值，不补尾零


def test_inventory_list_contract(monkeypatch):
    import app.api.v1.inventory as mod

    row = InventoryRow(inventory_id=1, item_no="ITEM1", item_name="螺丝",
                       warehouse="WH1", location_code="A-1", qty=Decimal("3"),
                       unit="PCS", safety_qty=Decimal("1"), status="ACTIVE",
                       version=1, create_time=None, update_time=None)
    monkeypatch.setattr(mod.repo, "query_inventory", lambda *a, **k: [row])
    monkeypatch.setattr(mod.repo, "count_inventory", lambda *a, **k: 1)

    _assert_page(mod.list_inventory(_Request(), page=1, size=10), INVENTORY_KEYS)


def test_locations_list_contract(monkeypatch):
    import app.api.v1.inventory as mod

    row = LocationRow(location_id=1, warehouse="WH1", location_code="A-1",
                      location_name="一号位", capacity=Decimal("10"),
                      used_qty=Decimal("2"), status="ACTIVE", version=1,
                      create_time=None, update_time=None)
    monkeypatch.setattr(mod.repo, "query_locations", lambda *a, **k: [row])
    monkeypatch.setattr(mod.repo, "count_locations", lambda *a, **k: 1)

    _assert_page(mod.list_locations(_Request(), page=1, size=10), LOCATION_KEYS)


def test_notifications_list_contract(monkeypatch):
    import app.api.v1.notifications as mod

    row = NotificationRow(id=1, username="ALICE", title="告警", content="x",
                          type="ALERT", read_flag=0,
                          create_time=datetime(2026, 1, 2, 3, 4, 5), link="/monitor/system")
    monkeypatch.setattr(mod.repo, "query_notifications", lambda *a, **k: [row])
    monkeypatch.setattr(mod.repo, "count_notifications", lambda *a, **k: 1)

    _assert_page(mod.list_notifications(_Request(), page=1, size=20), NOTIFICATION_KEYS)


@pytest.mark.parametrize("kind", sorted(MONITOR_KEYS))
def test_monitor_endpoints_contract(monkeypatch, kind):
    import app.api.v1.monitor as monitor_mod

    fake_servers = SimpleNamespace(server_of=lambda name: {"iopsdeskdb": "US400CND"}.get(name))
    monkeypatch.setattr(monitor_mod, "get_as400_servers", lambda: fake_servers)

    row = {key: None for key in MONITOR_KEYS[kind]}
    row["id"] = 1
    row["serverName"] = "iopsdeskdb"
    monkeypatch.setattr(monitor_mod.repo, f"query_monitor_{kind}", lambda: [row])

    body = getattr(monitor_mod, f"monitor_{kind}")(_Request())

    assert set(body) == ENVELOPE_KEYS
    assert set(body["data"][0]) == MONITOR_KEYS[kind]
    assert body["data"][0]["serverName"] == "US400CND"
