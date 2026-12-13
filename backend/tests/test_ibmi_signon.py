"""真实 IBM i 简名登录（口令校验）的契约测试。

不连接真实 IBM i：用假的 pyodbc 模块模拟「连接成功 / 口令错 / 主机不可达 /
驱动缺失」，确认口令只由 IBM i 判定，且失败一律拒绝。
"""

import sys
import types

import pytest

from app.db import ibmi_odbc


class _FakeError(Exception):
    """模拟 pyodbc.Error：args[0] 是 SQLSTATE。"""


class _FakeConnection:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class _FakePyodbc(types.ModuleType):
    Error = _FakeError

    def __init__(self, error=None):
        super().__init__("pyodbc")
        self.calls = []
        self.connections = []
        self._error = error

    def connect(self, **kwargs):
        self.calls.append((None, kwargs))
        if self._error is not None:
            raise self._error
        conn = _FakeConnection()
        self.connections.append(conn)
        return conn


class _Settings:
    ibmi_odbc_driver = "IBM i Access ODBC Driver"
    ibmi_odbc_timeout = 7


class _Servers:
    def host_of(self, server):
        return {"US400CND": "10.0.0.11", "US400CNA": "10.0.0.12"}.get(server, "localhost")

    def rdb_of(self, server):
        return {"US400CNA": "RDBCNA"}.get(server, "*LOCAL")


def _connect_args(server, username=None, password=None):
    servers = _Servers()
    return {
        "driver": "IBM i Access ODBC Driver",
        "server": servers.host_of(server),
        "database": servers.rdb_of(server),
        "uid": username,
        "pwd": password,
    }


def _install(monkeypatch, module):
    from app.db import db2

    monkeypatch.setattr(ibmi_odbc, "get_settings", lambda: _Settings())
    monkeypatch.setattr(db2, "connect_args", _connect_args)
    monkeypatch.setitem(sys.modules, "pyodbc", module)


def test_valid_password_connects_and_closes(monkeypatch):
    fake = _FakePyodbc()
    _install(monkeypatch, fake)

    assert ibmi_odbc.validate_password("US400CNA", "ALICE", "Secr3t!") is True
    _args, kwargs = fake.calls[0]
    assert kwargs["server"] == "10.0.0.12"
    assert kwargs["database"] == "RDBCNA"  # 每台 LPAR 的 RDB 覆盖生效
    assert kwargs["uid"] == "ALICE"
    assert kwargs["pwd"] == "Secr3t!"
    assert kwargs["timeout"] == 7
    assert fake.connections[0].closed is True


def test_invalid_password_is_rejected_without_noise(monkeypatch, caplog):
    fake = _FakePyodbc(error=_FakeError("28000", "[28000] password invalid"))
    _install(monkeypatch, fake)

    assert ibmi_odbc.validate_password("US400CND", "ALICE", "bad") is False
    assert not [r for r in caplog.records if r.levelno >= 30]


def test_unreachable_host_logs_warning(monkeypatch, caplog):
    fake = _FakePyodbc(error=_FakeError("08001", "[08001] host not found"))
    _install(monkeypatch, fake)

    assert ibmi_odbc.validate_password("US400CND", "ALICE", "Secr3t!") is False
    assert any(r.levelno >= 30 and "无法连接" in r.getMessage() for r in caplog.records)


def test_empty_password_never_connects(monkeypatch):
    fake = _FakePyodbc()
    _install(monkeypatch, fake)

    assert ibmi_odbc.validate_password("US400CND", "ALICE", "") is False
    assert fake.calls == []


def test_missing_pyodbc_raises_actionable_error(monkeypatch):
    from app.db import db2

    monkeypatch.setitem(sys.modules, "pyodbc", None)
    monkeypatch.setattr(ibmi_odbc, "get_settings", lambda: _Settings())
    monkeypatch.setattr(db2, "connect_args", _connect_args)

    with pytest.raises(RuntimeError, match="ibm-iaccess"):
        ibmi_odbc.validate_password("US400CND", "ALICE", "Secr3t!")


def test_auth_service_always_validates_against_ibmi(monkeypatch):
    """AuthService 没有表校验分支：口令只交给 IBM i。"""
    from app.services.auth_service import AuthService

    calls = []
    monkeypatch.setattr(
        ibmi_odbc, "validate_password",
        lambda server, user, password: calls.append((server, user, password)) or True,
    )
    service = AuthService.__new__(AuthService)

    assert service._validate_signon("ALICE", "Secr3t!", "US400CNA") is True
    assert calls == [("US400CNA", "ALICE", "Secr3t!")]
    assert service._validate_signon("ALICE", "", "US400CNA") is False
