"""审计日志 Excel 导出语义测试。

导出端点依赖控制库引擎，测试用 monkeypatch 替换审计服务与权限守卫，
聚焦纯逻辑：过滤参数透传、Excel 序列化（表头/行/空结果）、响应头、导出动作审计。
"""

import io

import openpyxl
import pytest


class _FakeAuditService:
    def __init__(self):
        self.query_kwargs = None
        self.logged = []

    def query_for_export(self, **kwargs):
        self.query_kwargs = kwargs
        return [
            {"id": 1, "trace_id": "TRACE-1", "username": "alice", "audit_action": "LOGIN",
             "target": "auth", "server": "US400CND", "ip": "10.0.0.1",
             "audit_result": "SUCCESS", "detail": None, "create_time": "2026-12-02 10:00:00"},
            {"id": 2, "trace_id": "", "username": "bob", "audit_action": "ORDER_CREATE",
             "target": "orders", "server": "", "ip": "",
             "audit_result": "FAILED", "detail": "金额非法", "create_time": "2026-12-02 11:30:00"},
        ]

    def log_request(self, request, action, **kwargs):
        self.logged.append((action, kwargs))


class _FakeGuard:
    def __call__(self, request, key):
        assert key == "SYSTEM"


class _FakeClient:
    host = "127.0.0.1"


class _FakeState:
    user = None


class _FakeRequest:
    """log_request 依赖 headers / client / state，提供最小可读结构。"""

    headers = {}
    client = _FakeClient()
    state = _FakeState()


def _export(monkeypatch, **params):
    import app.api.v1.admin as admin_mod

    fake_service = _FakeAuditService()
    fake_guard = _FakeGuard()
    monkeypatch.setattr(admin_mod, "get_audit_service", lambda: fake_service)
    monkeypatch.setattr(admin_mod, "require_can_use", fake_guard)
    response = admin_mod.export_audit_logs(_FakeRequest(), **params)
    return fake_service, response


def _read_rows(content: bytes) -> list[list]:
    return list(openpyxl.load_workbook(io.BytesIO(content)).active.iter_rows(values_only=True))


class TestAuditExport:
    def test_table_headers_and_rows(self, monkeypatch):
        service, response = _export(monkeypatch)
        assert response.status_code == 200
        assert "spreadsheetml" in response.media_type
        assert "audit_logs.xlsx" in response.headers["content-disposition"]

        rows = _read_rows(response.body)
        assert len(rows) == 3  # 表头 + 2 行
        headers = [r for r in rows[0] if r]
        assert "USERNAME" in headers
        assert "ACTION" in headers
        assert "CREATE_TIME" in headers
        # 数据行内容对齐
        assert any(r[2] == "alice" for r in rows[1:])
        assert any(r[3] == "ORDER_CREATE" for r in rows[1:])

    def test_filter_params_passed_through(self, monkeypatch):
        service, _ = _export(
            monkeypatch,
            username="ALICE", action="login", server="us400cnd",
            traceId="TRACE", from_="2026-01-01", to="2026-12-31",
        )
        assert service.query_kwargs["username"] == "ALICE"
        assert service.query_kwargs["action"] == "login"
        assert service.query_kwargs["server"] == "us400cnd"
        assert service.query_kwargs["trace_id"] == "TRACE"
        assert service.query_kwargs["from_time"] == "2026-01-01"
        assert service.query_kwargs["to_time"] == "2026-12-31"

    def test_empty_result_still_headers(self, monkeypatch):
        import app.api.v1.admin as admin_mod

        fake_service = _FakeAuditService()
        fake_service.query_for_export = lambda **kw: []
        monkeypatch.setattr(admin_mod, "get_audit_service", lambda: fake_service)
        monkeypatch.setattr(admin_mod, "require_can_use", _FakeGuard())
        response = admin_mod.export_audit_logs(_FakeRequest())
        assert response.status_code == 200
        rows = _read_rows(response.body)
        assert len(rows) == 1  # 仅表头
        assert rows[0][0] == "ID"

    def test_export_action_logged(self, monkeypatch):
        service, _ = _export(monkeypatch)
        assert service.logged[0][0] == "EXPORT_AUDIT"
        assert service.logged[0][1].get("target") == "audit_logs"

    def test_requires_system_permission(self, monkeypatch):
        import app.api.v1.admin as admin_mod

        called = {}

        def guard(request, key):
            called["key"] = key

        service = _FakeAuditService()
        service.query_for_export = lambda **kw: []
        monkeypatch.setattr(admin_mod, "get_audit_service", lambda: service)
        monkeypatch.setattr(admin_mod, "require_can_use", guard)
        admin_mod.export_audit_logs(_FakeRequest())
        assert called["key"] == "SYSTEM"