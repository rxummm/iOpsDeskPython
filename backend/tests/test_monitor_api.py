"""监控接口的整形契约：字段名、时间格式、库名 -> LPAR。

repo 返回 {字段名: 值} 字典（列元组在 business_data 里定义，告警共用），
接口层只负责时间转 ISO 与 SERVER_NAME 归一。这两件事坏了都不会报错，
只会让页面显示空列或库名，所以用断言固定住。
"""

from datetime import datetime
from types import SimpleNamespace

from app.api.v1.monitor import _format_records, lpar_of
from app.repo.business_data import (
    MONITOR_JOB_FIELDS,
    MONITOR_PERF_FIELDS,
    MONITOR_MSG_FIELDS,
    MONITOR_SYS_FIELDS,
    MONITOR_TIME_FIELDS,
)


def test_performance_record_keeps_field_names():
    record = {
        "id": 1,
        "serverName": "US400CND",
        "metricName": "CPU Utilization",
        "metricValue": 34.5,
        "unit": "%",
        "sampleTime": datetime(2026, 11, 28, 18, 14, 30),
    }

    result = _format_records([record])[0]

    assert result["metricName"] == "CPU Utilization"
    assert result["metricValue"] == 34.5
    # 时间转成 ISO 字符串（19 位，不含 T 之外的时区后缀）
    assert isinstance(result["sampleTime"], str)
    assert len(result["sampleTime"]) == 19


def test_none_time_is_preserved_as_none():
    record = {"id": 7, "serverName": "US400CND", "jobName": "JOB1",
              "jobStatus": "ACTIVE", "elapsedSeconds": 30, "cpuPercent": 1.5,
              "createTime": None}

    result = _format_records([record])[0]

    assert result["createTime"] is None
    assert result["jobName"] == "JOB1"


def test_database_name_is_mapped_back_to_lpar(monkeypatch):
    import app.api.v1.monitor as monitor_mod

    fake = SimpleNamespace(server_of=lambda name: {"iopsdeskdb": "US400CND"}.get(name))
    monkeypatch.setattr(monitor_mod, "get_as400_servers", lambda: fake)

    assert lpar_of("iopsdeskdb") == "US400CND"
    # 真实模式/无法识别时原样保留，不能把值抹成空
    assert lpar_of("QEOLIB") == "QEOLIB"
    assert lpar_of(None) is None


def test_lpar_normalisation_applies_to_every_type(monkeypatch):
    import app.api.v1.monitor as monitor_mod

    fake = SimpleNamespace(server_of=lambda name: {"iopsdeskdb": "US400CND"}.get(name))
    monkeypatch.setattr(monitor_mod, "get_as400_servers", lambda: fake)

    record = {"id": 1, "serverName": "iopsdeskdb", "sysStatus": "UP"}
    assert _format_records([record])[0]["serverName"] == "US400CND"


def test_field_tuples_cover_every_key():
    """字段元组是单一真相：时间列必须属于某个类型的字段集合。"""
    for fields in (MONITOR_JOB_FIELDS, MONITOR_PERF_FIELDS, MONITOR_MSG_FIELDS, MONITOR_SYS_FIELDS):
        assert "id" in fields
        assert "serverName" in fields
    for fields in (MONITOR_JOB_FIELDS, MONITOR_MSG_FIELDS, MONITOR_SYS_FIELDS, MONITOR_PERF_FIELDS):
        assert set(MONITOR_TIME_FIELDS) & set(fields)
