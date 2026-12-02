"""MonitorAlertService 告警评估与投递语义测试。

重点覆盖两条曾经会静默丢告警的路径：
1. MONITOR_ALERT_RECEIVERS 未配置时只打一条 warning 就作罢 —— 现在兜底投给
   各 LPAR 的管理员账号，且确实无人可投时不占用冷却位，下轮还会重试；
2. 通知只写进触发告警那台 LPAR 的业务库 —— 接收人换一台 LPAR 登录就永远看不到；
   现在按「接收人账号存在的每台 LPAR」逐库投递。

repo 层用 _World 模拟多台 LPAR 的账号/管理员/通知库（账号与授权都按 LPAR 分库），
聚焦服务层逻辑：阈值判断、冷却去重、跨库投递与兜底接收人。
"""

import logging

import pytest

from app.services import monitor_alerts as ma


class _Settings:
    """与 Settings 同名字段的轻量测试替身（实例属性，便于单个用例改写）。"""

    def __init__(self, receivers="ADMIN"):
        self.monitor_alert_receivers = receivers
        self.monitor_alert_cooldown_seconds = 300
        self.monitor_cpu_threshold = 90
        self.monitor_mem_threshold = 90
        self.monitor_disk_threshold = 90
        self.monitor_queue_threshold = 100
        self.monitor_job_duration_minutes = 120


class _World:
    """模拟多台 LPAR：账号、管理员授权、监控采样、通知落库。"""

    def __init__(self, servers=("US400CND", "US400CNA"), users=None,
                 admins=None, fail_servers=()):
        self.servers_list = list(servers)
        # server -> 启用账号
        self.users = {s.upper(): [u.upper() for u in names]
                      for s, names in (users or {}).items()}
        # server -> 拥有管理员授权的账号
        self.admins = {s.upper(): [u.upper() for u in names]
                       for s, names in (admins or {}).items()}
        self.fail_servers = {s.upper() for s in fail_servers}
        self.notifications = []   # 落库记录
        self.exists_checks = []   # (当前上下文 server, 被校验账号)
        self.fallback_queries = 0  # 无接收人时查管理员名单的次数
        self.sys_rows = []
        self.perf_rows = []
        self.msg_rows = []
        self.job_rows = []

    def install(self, monkeypatch):
        import app.db.as400_servers as servers_mod
        import app.db.server_context as ctx
        import app.services.access_evaluator as evaluator_mod

        world = self

        class _FakeServers:
            def servers(self):
                return list(world.servers_list)

        monkeypatch.setattr(servers_mod, "get_as400_servers", lambda: _FakeServers())

        def fake_user_enabled(username):
            current = ctx.get_server()
            world.exists_checks.append((current, str(username).upper()))
            return str(username).upper() in world.users.get(current, [])

        def fake_enabled_usernames():
            world.fallback_queries += 1
            return list(world.users.get(ctx.get_server(), []))

        class _FakeEvaluator:
            def is_admin(self, username):
                return str(username).upper() in world.admins.get(ctx.get_server(), [])

        monkeypatch.setattr(ma.bd, "user_enabled", fake_user_enabled)
        monkeypatch.setattr(ma.bd, "enabled_usernames", fake_enabled_usernames)
        monkeypatch.setattr(evaluator_mod, "get_access_evaluator", lambda: _FakeEvaluator())

        def fake_insert(username, title, content, notif_type, link=None, server=None):
            target = (server or ctx.get_server() or "").upper()
            if target in world.fail_servers:
                raise RuntimeError("db down")
            world.notifications.append({
                "server": target,
                "username": str(username).upper(),
                "title": title,
                "content": content,
                "type": notif_type,
                "link": link,
            })
            return len(world.notifications)

        monkeypatch.setattr(ma.bd, "insert_notification", fake_insert)
        monkeypatch.setattr(ma.bd, "query_monitor_system", lambda: world.sys_rows)
        monkeypatch.setattr(ma.bd, "query_monitor_performance", lambda: world.perf_rows)
        monkeypatch.setattr(ma.bd, "query_monitor_messages", lambda: world.msg_rows)
        monkeypatch.setattr(ma.bd, "query_monitor_jobs", lambda: world.job_rows)
        return world

    # 便捷断言
    def delivered_servers(self):
        return sorted(n["server"] for n in self.notifications)

    def delivered_to(self, server):
        return [n for n in self.notifications if n["server"] == server]


def _disk_alarm(world):
    world.sys_rows = [{"diskUsedPercent": 95.0, "memUsedPercent": 10.0}]
    return world


def _setup(monkeypatch, world=None, receivers="ADMIN"):
    world = world or _World(users={"US400CND": ["ADMIN"]})
    world.install(monkeypatch)
    return ma.MonitorAlertService(_Settings(receivers)), world


# ----------------------------------------------------------- 阈值判断

def test_no_rows_triggers_nothing(monkeypatch):
    service, world = _setup(monkeypatch)
    assert service._scan_server("US400CND") == []
    assert world.notifications == []


def test_disk_threshold_fires_once_with_detail(monkeypatch):
    service, world = _setup(monkeypatch)
    _disk_alarm(world)
    assert service._scan_server("US400CND") == ["磁盘使用率"]
    assert len(world.notifications) == 1
    alert = world.notifications[0]
    assert "磁盘" in alert["title"]
    assert "95.0" in alert["content"]
    assert alert["type"] == "ALERT"


def test_mem_threshold_fires(monkeypatch):
    service, world = _setup(monkeypatch)
    world.sys_rows = [{"diskUsedPercent": 30.0, "memUsedPercent": 92.0}]
    assert "内存使用率" in service._scan_server("US400CND")
    assert any("内存使用率 92.0%" in n["content"] for n in world.notifications)


def test_cpu_from_perf_fires(monkeypatch):
    service, world = _setup(monkeypatch)
    world.perf_rows = [{"metricName": "CPU_PERCENT", "metricValue": 97.0}]
    assert "CPU" in service._scan_server("US400CND")
    assert any("CPU 使用率异常" in n["title"] for n in world.notifications)


def test_perf_non_cpu_ignored(monkeypatch):
    service, world = _setup(monkeypatch)
    world.perf_rows = [{"metricName": "IO_QUEUE", "metricValue": 97.0}]
    assert service._scan_server("US400CND") == []
    assert world.notifications == []


def test_queue_threshold_fires(monkeypatch):
    service, world = _setup(monkeypatch)
    world.msg_rows = [{"queueName": "MSG.Q1", "msgCount": 5000}]
    assert "队列积压" in service._scan_server("US400CND")
    assert any("MSG.Q1" in n["content"] for n in world.notifications)


def test_job_duration_fires(monkeypatch):
    service, world = _setup(monkeypatch)
    # ELAPSED_SECONDS = 121*60 = 7260 >= 120 分钟
    world.job_rows = [{"jobName": "JOB_X", "elapsedSeconds": 7260.0}]
    assert "作业超时" in service._scan_server("US400CND")
    assert any("JOB_X" in n["content"] for n in world.notifications)


# ----------------------------------------------------------- 跨 LPAR 投递

def test_alert_only_written_where_receiver_exists(monkeypatch):
    world = _World(users={"US400CND": ["ADMIN"], "US400CNA": ["BOB"]})
    service, world = _setup(monkeypatch, world)
    _disk_alarm(world)
    service._scan_server("US400CND")
    assert world.delivered_servers() == ["US400CND"]
    assert world.notifications[0]["username"] == "ADMIN"


def test_receiver_logged_on_other_lpar_still_gets_alert(monkeypatch):
    """接收人账号只在另一台 LPAR：告警必须写进那台库，否则永远看不到。"""
    world = _World(users={"US400CND": ["BOB"], "US400CNA": ["ADMIN"]})
    service, world = _setup(monkeypatch, world)
    _disk_alarm(world)
    fired = service._scan_server("US400CND")
    assert fired == ["磁盘使用率"]
    assert world.delivered_servers() == ["US400CNA"]
    assert world.delivered_to("US400CNA")[0]["username"] == "ADMIN"


def test_alert_fans_out_to_every_lpar_with_account(monkeypatch):
    world = _World(users={"US400CND": ["ADMIN"], "US400CNA": ["ADMIN"]})
    service, world = _setup(monkeypatch, world)
    _disk_alarm(world)
    service._scan_server("US400CND")
    assert world.delivered_servers() == ["US400CNA", "US400CND"]
    assert {n["username"] for n in world.notifications} == {"ADMIN"}


def test_alert_copies_share_one_alert_link(monkeypatch):
    """同一条告警在各 LPAR 的副本必须共用带 alert key 的 link，否则已读无法跨库同步。"""
    from app.services.notification_sync import alert_key_of

    world = _World(users={"US400CND": ["ADMIN"], "US400CNA": ["ADMIN"]})
    service, world = _setup(monkeypatch, world)
    _disk_alarm(world)
    service._scan_server("US400CND")

    links = {n["link"] for n in world.notifications}
    assert len(links) == 1
    link = links.pop()
    assert link.startswith("/monitor/system?alert=")
    assert alert_key_of(link)


def test_insert_failure_on_one_lpar_does_not_block_other(monkeypatch):
    world = _World(users={"US400CND": ["ADMIN"], "US400CNA": ["ADMIN"]},
                   fail_servers=("US400CND",))
    service, world = _setup(monkeypatch, world)
    _disk_alarm(world)
    assert service._scan_server("US400CND") == ["磁盘使用率"]
    assert world.delivered_servers() == ["US400CNA"]


# ----------------------------------------------------------- 兜底与不丢告警

def test_empty_receivers_falls_back_to_lpar_admins(monkeypatch):
    world = _World(users={"US400CND": ["OPS1", "BOB"], "US400CNA": ["OPS1"]},
                   admins={"US400CND": ["OPS1"], "US400CNA": []})
    service, world = _setup(monkeypatch, world, receivers="")
    _disk_alarm(world)
    fired = service._scan_server("US400CND")
    assert fired == ["磁盘使用率"]
    # 只在「该账号是管理员」的 LPAR 落库，普通账号（BOB）不被刷告警
    assert world.delivered_servers() == ["US400CND"]
    assert [n["username"] for n in world.notifications] == ["OPS1"]


def test_no_receiver_anywhere_is_loud_and_retries(monkeypatch, caplog):
    """无接收人时不能静默：ERROR 日志 + 不占用冷却位，配上接收人下一轮就能收到。"""
    world = _World(users={"US400CND": ["BOB"], "US400CNA": []})
    service, world = _setup(monkeypatch, world, receivers="")
    _disk_alarm(world)
    caplog.set_level(logging.DEBUG, logger="app.services.monitor_alerts")

    assert service._scan_server("US400CND") == []
    assert world.notifications == []
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert any("未投递" in r.getMessage() for r in errors)

    # 冷却位没有被占用：第二轮仍会重新找接收人（兜底名单查询次数增加）
    attempts = world.fallback_queries
    assert attempts > 0
    assert service._scan_server("US400CND") == []
    assert world.fallback_queries > attempts

    # 配好管理员后，下一轮就能收到
    world.admins = {"US400CND": ["BOB"], "US400CNA": []}
    assert service._scan_server("US400CND") == ["磁盘使用率"]
    assert [n["username"] for n in world.notifications] == ["BOB"]


def test_configured_receiver_missing_everywhere_logs_error(monkeypatch, caplog):
    world = _World(users={"US400CND": ["BOB"], "US400CNA": ["BOB"]})
    service, world = _setup(monkeypatch, world, receivers="GHOST")
    _disk_alarm(world)
    caplog.set_level(logging.DEBUG, logger="app.services.monitor_alerts")

    assert service._scan_server("US400CND") == []
    assert world.notifications == []
    assert any("不存在或未启用" in r.getMessage() for r in caplog.records
               if r.levelno >= logging.ERROR)


def test_duplicate_receiver_config_delivers_once(monkeypatch):
    """配置里重复写同一账号（大小写不同）时不能在同一台库落两条一样的通知。"""
    world = _World(users={"US400CND": ["ADMIN"]})
    service, world = _setup(monkeypatch, world, receivers="ADMIN, admin ")
    _disk_alarm(world)
    service._scan_server("US400CND")
    assert len(world.notifications) == 1


def test_multiple_receivers_split_across_lpars(monkeypatch):
    world = _World(users={"US400CND": ["OPS1"], "US400CNA": ["OPS2"]})
    service, world = _setup(monkeypatch, world, receivers="OPS1, OPS2")
    _disk_alarm(world)
    service._scan_server("US400CND")
    pairs = sorted((n["server"], n["username"]) for n in world.notifications)
    assert pairs == [("US400CNA", "OPS2"), ("US400CND", "OPS1")]


# ----------------------------------------------------------- 冷却

def test_cooldown_after_delivery_suppresses_repeat(monkeypatch):
    service, world = _setup(monkeypatch)
    _disk_alarm(world)
    assert service._scan_server("US400CND") == ["磁盘使用率"]
    assert service._scan_server("US400CND") == []  # 冷却期内不重复
    assert len(world.notifications) == 1


def test_cooldown_keyed_by_server(monkeypatch):
    """(server, 指标) 状态隔离：不同 LPAR 同阈值应各自触发。"""
    world = _World(users={"US400CND": ["ADMIN"], "US400CNA": ["ADMIN"]})
    service, world = _setup(monkeypatch, world)
    _disk_alarm(world)
    assert "磁盘使用率" in service._scan_server("US400CND")
    assert "磁盘使用率" in service._scan_server("US400CNA")
    # 每台各收到一条（触发库 + 对方库各一次投递）
    assert len(world.notifications) == 4


def test_evaluate_once_calls_in_context(monkeypatch):
    service, world = _setup(monkeypatch)
    _disk_alarm(world)
    fired = service.evaluate_once()
    assert fired
    assert world.notifications


# ----------------------------------------------------------- repo 契约

def test_insert_notification_wakes_sse_on_target_lpar(monkeypatch):
    """insert_notification 必须用写入的目标 LPAR 唤醒 SSE，而不是当前上下文。"""
    from app.repo import business_data as bd
    from app.core import notify_bus

    woken = []
    monkeypatch.setattr(notify_bus, "notify_created",
                        lambda username, server=None: woken.append((username, server)))

    class _Result:
        lastrowid = 7

    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql, params=None):
            return _Result()

    monkeypatch.setattr(bd, "current_business_conn", lambda: _Conn())
    assert bd.insert_notification("alice", "t", "c", "ALERT", server="US400CNA") == 7
    assert woken == [("alice", "US400CNA")]
