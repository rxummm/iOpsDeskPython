"""Db2 连接层与 SQL 占位符的纯逻辑测试。

不连数据库：覆盖 `:name` → ODBC `?` 的转换、IN 展开、LPAR 连接参数解析。
"""

from types import SimpleNamespace

import pytest

from app.db import as400_servers as servers_mod
from app.db.sql import bindparam, compile_sql, text


def test_named_params_become_positional():
    sql = text("SELECT * FROM orders WHERE STATUS = :status AND ORDER_ID = :id")
    statement, values = compile_sql(sql, {"status": "NEW", "id": 7})

    assert statement == "SELECT * FROM orders WHERE STATUS = ? AND ORDER_ID = ?"
    assert values == ("NEW", 7)


def test_repeated_param_repeats_value():
    statement, values = compile_sql(
        text("UPDATE t SET A = :now, B = :now WHERE ID = :id"),
        {"now": "2026-01-01", "id": 1},
    )

    assert statement == "UPDATE t SET A = ?, B = ? WHERE ID = ?"
    assert values == ("2026-01-01", "2026-01-01", 1)


def test_expanding_param_builds_in_list():
    sql = text("SELECT * FROM notification WHERE ID IN :ids").bindparams(
        bindparam("ids", expanding=True)
    )
    statement, values = compile_sql(sql, {"ids": [1, 2, 3]})

    assert statement == "SELECT * FROM notification WHERE ID IN ?, ?, ?"
    assert values == (1, 2, 3)


def test_expanding_empty_list_is_rejected():
    sql = text("SELECT * FROM notification WHERE ID IN :ids").bindparams(
        bindparam("ids", expanding=True)
    )
    with pytest.raises(ValueError):
        compile_sql(sql, {"ids": []})


def test_paging_numbers_are_inlined():
    """Db2 的 FETCH/OFFSET 不用参数标记：整数直接写进 SQL，其余参数照常绑定。"""
    statement, values = compile_sql(
        text("SELECT * FROM orders WHERE STATUS = :status "
             "OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY"),
        {"status": "NEW", "offset": 20, "limit": 10},
    )

    assert statement == (
        "SELECT * FROM orders WHERE STATUS = ? OFFSET 20 ROWS FETCH NEXT 10 ROWS ONLY"
    )
    assert values == ("NEW",)


def test_paging_rejects_non_numeric():
    with pytest.raises((ValueError, TypeError)):
        compile_sql(
            text("SELECT * FROM orders FETCH FIRST :limit ROWS ONLY"),
            {"limit": "10; DROP TABLE orders"},
        )


def test_missing_param_raises():
    with pytest.raises(KeyError):
        compile_sql(text("SELECT * FROM t WHERE A = :a"), {})


def _fake_settings(**overrides):
    base = dict(
        as400_default_server="US400CND",
        as400_servers="US400CND,US400CNA",
        as400_server_hosts="US400CND=10.0.0.11,US400CNA=10.0.0.12",
        as400_server_rdb="US400CNA=RDBCNA",
        as400_host="localhost",
        ibmi_library="IOPSDESK",
        control_library="",
        ibmi_odbc_database="*LOCAL",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _install(monkeypatch, **overrides):
    monkeypatch.setattr(servers_mod, "get_settings", lambda: _fake_settings(**overrides))
    return servers_mod.As400Servers()


def test_servers_read_hosts_rdb_and_library(monkeypatch):
    servers = _install(monkeypatch)

    assert servers.servers() == ["US400CNA", "US400CND"]
    assert servers.host_of("US400CNA") == "10.0.0.12"
    assert servers.rdb_of("US400CNA") == "RDBCNA"
    assert servers.rdb_of("US400CND") == "*LOCAL"  # 未单独配置时用 IBMI_ODBC_DATABASE
    assert servers.library_of("US400CND") == "IOPSDESK"
    assert servers.control_schema() == "IOPSDESK"
    assert servers.control_server() == "US400CND"


def test_control_library_can_differ(monkeypatch):
    servers = _install(monkeypatch, control_library="CTLLIB")
    assert servers.control_schema() == "CTLLIB"


def test_invalid_library_name_is_rejected(monkeypatch):
    with pytest.raises(ValueError, match="库名"):
        _install(monkeypatch, ibmi_library="IOPSDESK; DROP TABLE X")


def test_connect_args_carry_credentials(monkeypatch):
    from app.db import db2

    settings = SimpleNamespace(
        ibmi_odbc_driver="IBM i Access ODBC Driver",
        ibmi_db_user="IOPSDESK",
        ibmi_db_password="p;w{d",
    )
    servers = SimpleNamespace(host_of=lambda s: "10.0.0.12", rdb_of=lambda s: "RDBCNA")
    monkeypatch.setattr(db2, "get_settings", lambda: settings)
    monkeypatch.setattr(db2, "get_as400_servers", lambda: servers)

    args = db2.connect_args("US400CNA")
    assert args == {
        "driver": "IBM i Access ODBC Driver",
        "server": "10.0.0.12",
        "database": "RDBCNA",
        "uid": "IOPSDESK",
        "pwd": "p;w{d",
    }


def test_missing_hosts_are_reported_not_fatal(monkeypatch):
    servers = _install(monkeypatch, as400_server_hosts="US400CND=10.0.0.11")
    assert servers.missing_hosts == ["US400CNA"]
    # 未配置的 LPAR 回落到 AS400_HOST，连库失败会出现在日志与就绪检查里
    assert servers.host_of("US400CNA") == "localhost"
