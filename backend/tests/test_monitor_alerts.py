"""MonitorAlertService 告警评估语义测试。

repo 返回带字段名的字典（字段元组在 business_data 里定义），
通过 monkeypatch 替换业务库查询与通知写入，聚焦纯逻辑：
阈值判断、冷却去重、（server, 指标）状态隔离、无接收人时静默。
"""

import pytest

from app.services import monitor_alerts as ma


class _Settings:
    """与 Settings 同名字段的轻量测试替身。"""

    monitor_alert_receivers = "admin"
    monitor_alert_cooldown_seconds = 300
    monitor_cpu_threshold = 90
    monitor_mem_threshold = 90
    monitor_disk_threshold = 90
    monitor_queue_threshold = 100
    monitor_job_duration_minutes = 120


def _service(monkeypatch, sys_rows=None, perf_rows=None, msg_rows=None, job_rows=None):
    service = ma.MonitorAlertService(_Settings())
    captured = []

    def fake_insert(username, title, content, notif_type, link=None):
        captured.append((username, title, content, notif_type, link))

    monkeypatch.setattr(ma.bd, "insert_notification", fake_insert)
    monkeypatch.setattr(ma.bd, "query_monitor_system", lambda: sys_rows or [])
    monkeypatch.setattr(ma.bd, "query_monitor_performance", lambda: perf_rows or [])
    monkeypatch.setattr(ma.bd, "query_monitor_messages", lambda: msg_rows or [])
    monkeypatch.setattr(ma.bd, "query_monitor_jobs", lambda: job_rows or [])
    import app.db.as400_servers as server_mod

    class _FakeServers:
        def servers(self):
            return ["US400CND"]

    monkeypatch.setattr(server_mod, "get_as400_servers", lambda: _FakeServers())
    return service, captured


def test_no_rows_triggers_nothing(monkeypatch):
    service, captured = _service(monkeypatch)
    # 需要绕过 run_with 的 server 上下文：直接构造一个空上下文调用
    result = service._scan_server("US400CND")
    assert result == []
    assert captured == []


def test_disk_threshold_fires_once(monkeypatch):
    sys_rows = [
        {"diskUsedPercent": 95.0, "memUsedPercent": 50.0},  # DISK 95 >= 90
    ]
    service, captured = _service(monkeypatch, sys_rows=sys_rows)
    fired = service._scan_server("US400CND")
    assert sorted(fired) == ["磁盘使用率"]
    assert len(captured) == 1
    title, content = captured[0][1], captured[0][2]
    assert "磁盘" in title
    assert "95.0" in content


def test_mem_threshold_fires(monkeypatch):
    sys_rows = [
        {"diskUsedPercent": 30.0, "memUsedPercent": 92.0},
    ]
    service, captured = _service(monkeypatch, sys_rows=sys_rows)
    fired = service._scan_server("US400CND")
    assert "内存使用率" in fired
    assert any("内存使用率 92.0%" in c[2] for c in captured)


def test_cooldown_suppresses_repeat(monkeypatch):
    sys_rows = [{"diskUsedPercent": 95.0, "memUsedPercent": 50.0}]
    service, captured = _service(monkeypatch, sys_rows=sys_rows)
    first = service._scan_server("US400CND")
    second = service._scan_server("US400CND")  # 冷却期内不应重复
    assert len(first) == 1
    assert second == []
    assert len(captured) == 1


def test_cooldown_keyed_by_server(monkeypatch):
    """(server, 指标) 状态隔离：不同 LPAR 同阈值应各自触发。"""
    sys_rows = [{"diskUsedPercent": 95.0, "memUsedPercent": 50.0}]
    service, captured = _service(monkeypatch, sys_rows=sys_rows)
    fired_a = service._scan_server("US400CND")
    fired_b = service._scan_server("US400CNA")  # 另一台 LPAR 同样超阈值
    assert "磁盘使用率" in fired_a
    assert "磁盘使用率" in fired_b
    assert len(captured) == 2


def test_cpu_from_perf_fires(monkeypatch):
    perf_rows = [
        {"metricName": "CPU_PERCENT", "metricValue": 97.0},
    ]
    service, captured = _service(monkeypatch, perf_rows=perf_rows)
    fired = service._scan_server("US400CND")
    assert "CPU" in fired
    assert any("CPU 使用率异常" in c[1] for c in captured)


def test_perf_non_cpu_ignored(monkeypatch):
    perf_rows = [
        {"metricName": "IO_QUEUE", "metricValue": 97.0},
    ]
    service, captured = _service(monkeypatch, perf_rows=perf_rows)
    fired = service._scan_server("US400CND")
    assert fired == []
    assert captured == []


def test_queue_threshold_fires(monkeypatch):
    msg_rows = [{"queueName": "MSG.Q1", "msgCount": 5000}]
    service, captured = _service(monkeypatch, msg_rows=msg_rows)
    fired = service._scan_server("US400CND")
    assert "队列积压" in fired
    assert any("MSG.Q1" in c[2] for c in captured)


def test_job_duration_fires(monkeypatch):
    # ELAPSED_SECONDS = 121*60 = 7260 >= 120 分钟
    job_rows = [{"jobName": "JOB_X", "elapsedSeconds": 7260.0}]
    service, captured = _service(monkeypatch, job_rows=job_rows)
    fired = service._scan_server("US400CND")
    assert "作业超时" in fired
    assert any("JOB_X" in c[2] for c in captured)


def test_no_receivers_silent(monkeypatch):
    settings = _Settings()
    settings.monitor_alert_receivers = ""
    service = ma.MonitorAlertService(settings)
    captured = []

    def fake_insert(*args, **kwargs):
        captured.append(args)

    monkeypatch.setattr(ma.bd, "insert_notification", fake_insert)
    monkeypatch.setattr(ma.bd, "query_monitor_system",
                        lambda: [{"diskUsedPercent": 95.0, "memUsedPercent": 50.0}])
    monkeypatch.setattr(ma.bd, "query_monitor_performance", lambda: [])
    monkeypatch.setattr(ma.bd, "query_monitor_messages", lambda: [])
    monkeypatch.setattr(ma.bd, "query_monitor_jobs", lambda: [])
    service._bump("US400CND", "DISK", "t", "d")
    assert captured == []  # 无接收人不落库


def test_evaluate_once_calls_in_context(monkeypatch):
    """evaluate_once 应把 run_with 串联起来（结构上不抛错即可）。"""
    service, captured = _service(monkeypatch, sys_rows=[{"diskUsedPercent": 95.0, "memUsedPercent": 50.0}])
    fired = service.evaluate_once()
    assert len(fired) > 0