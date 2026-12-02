"""监控超阈值告警：跨 LPAR 定周期评估监控采样，超阈值发站内通知。

设计：
- 每轮遍历 4 台 LPAR 业务库，取各类型最新采样行（SQL 按时间倒序 LIMIT 1）；
- 按阈值规则评估，超阈值且冷却已过的 (server, 指标) 生成一条通知；
- 通知调用 insert_notification 落业务库，SSE 总线会即时唤醒在线用户；
- 冷却状态与恢复检测都在进程内，重启后重新进入冷却计时（可接受）。
"""

import logging
import threading
import time
from typing import Callable

from app.core.config import get_settings
from app.db.server_context import run_with
from app.repo import business_data as bd

logger = logging.getLogger(__name__)


class MonitorAlertService:
    """告警状态机：记录各 (server, 指标) 上次触发时间，做冷却去重。"""

    def __init__(self, settings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        # key: (server, metric_key) -> 上次告警时间戳（epoch 秒）
        self._last_alert_at: dict[tuple[str, str], float] = {}

    def _should_alert(self, server: str, metric: str) -> bool:
        key = (server.upper(), metric)
        cooldown = self._settings.monitor_alert_cooldown_seconds
        now = time.time()
        with self._lock:
            last = self._last_alert_at.get(key)
            if last is not None and (now - last) < cooldown:
                return False
            self._last_alert_at[key] = now
            return True

    def _notify(self, server: str, title: str, content: str) -> None:
        """向配置的接收人落库告警通知。

        通知与采样同源：写进触发告警的 LPAR 业务库。
        接收人登录并保持该 server 上下文时即可在通知中心看到。
        """
        receivers = [u.strip() for u in (self._settings.monitor_alert_receivers or "").split(",") if u.strip()]
        if not receivers:
            logger.warning("[monitor-alert] %s 触发但未配置告警接收人: %s", server, title)
            return

        def _push() -> None:
            for receiver in receivers:
                try:
                    bd.insert_notification(receiver, title, content, "ALERT",
                                           link="/monitor/system")
                except Exception as exc:  # pragma: no cover
                    logger.warning("[monitor-alert] 通知写入失败 user=%s server=%s: %s",
                                   receiver, server, exc)

        run_with(server, _push)

    def _bump(self, server: str, metric: str, title: str, detail: str) -> bool:
        """冷却通过则发通知并返回 True；冷却期内静默返回 False。"""
        if not self._should_alert(server, metric):
            return False
        self._notify(server, title, detail)
        return True

    def evaluate_once(self) -> list[str]:
        """评估一轮；返回本轮产生的告警标题列表（主要用于日志/测试）。"""
        from app.db.as400_servers import get_as400_servers

        fired: list[str] = []
        for server in get_as400_servers().servers():
            def _scan() -> None:
                fired.extend(self._scan_server(server))

            try:
                run_with(server, _scan)
            except Exception as exc:  # pragma: no cover
                logger.warning("[monitor-alert] server=%s 采样失败，跳过本轮: %s", server, exc)
        return fired

    def _scan_server(self, server: str) -> list[str]:
        s = self._settings
        fired: list[str] = []
        # 系统级：磁盘/内存
        sys_rows = bd.query_monitor_system()
        if sys_rows:
            row = sys_rows[0]
            # row 结构: SYS_ID, SERVER_NAME, SYS_STATUS, ACTIVE_JOBS, DISK_USED_PERCENT, MEM_USED_PERCENT, COLLECT_TIME
            disk = _to_float(row[4])
            mem = _to_float(row[5])
            if disk is not None and disk >= s.monitor_disk_threshold:
                if self._bump(server, "DISK", f"[告警] {server} 磁盘使用率异常",
                              f"磁盘使用率 {disk:.1f}% >= 阈值 {s.monitor_disk_threshold}%"):
                    fired.append("磁盘使用率")
            if mem is not None and mem >= s.monitor_mem_threshold:
                if self._bump(server, "MEM", f"[告警] {server} 内存使用率异常",
                              f"内存使用率 {mem:.1f}% >= 阈值 {s.monitor_mem_threshold}%"):
                    fired.append("内存使用率")

        # 性能指标：CPU 采样（METRIC_NAME 含 CPU 的最新行）
        perf_rows = bd.query_monitor_performance()
        if perf_rows:
            for row in perf_rows:
                name = str(row[2] or "").upper()
                if "CPU" not in name:
                    continue
                cpu = _to_float(row[3])
                if cpu is not None and cpu >= s.monitor_cpu_threshold:
                    if self._bump(server, "CPU", f"[告警] {server} CPU 使用率异常",
                                  f"指标 {name} 值 {cpu:.1f} >= 阈值 {s.monitor_cpu_threshold}"):
                        fired.append("CPU")
                break

        # 消息队列积压
        msg_rows = bd.query_monitor_messages()
        if msg_rows:
            row = msg_rows[0]
            # row 结构: MSG_ID, SERVER_NAME, QUEUE_NAME, MSG_COUNT, OLDEST_MSG_MINUTES, STATUS, CREATE_TIME
            count = _to_int(row[3])
            queue_name = row[2]
            if count is not None and count >= s.monitor_queue_threshold:
                if self._bump(server, "QUEUE", f"[告警] {server} 消息队列积压",
                              f"队列 {queue_name} 积压 {count} 条 >= 阈值 {s.monitor_queue_threshold}"):
                    fired.append("队列积压")

        # 作业长时间未完成
        job_rows = bd.query_monitor_jobs()
        if job_rows:
            for row in job_rows:
                # row 结构: JOB_ID, SERVER_NAME, JOB_NAME, JOB_STATUS, ELAPSED_SECONDS, CPU_PERCENT, CREATE_TIME
                elapsed = _to_float(row[4])
                if elapsed is None:
                    continue
                duration_minutes = elapsed / 60.0
                if duration_minutes >= s.monitor_job_duration_minutes:
                    if self._bump(server, "JOB", f"[告警] {server} 作业执行超时",
                                  f"作业 {row[2]} 已执行 {duration_minutes:.0f} 分钟 >= 阈值 {s.monitor_job_duration_minutes}"):
                        fired.append("作业超时")
                break
        return fired


def _to_float(value) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


_instance: MonitorAlertService | None = None
_lock = threading.Lock()


def get_monitor_alert_service() -> MonitorAlertService:
    global _instance
    if _instance is None:
        with _lock:
            if _instance is None:
                _instance = MonitorAlertService(get_settings())
    return _instance


def run_alert_loop_forever(stop: Callable[[], bool] | None = None) -> None:
    """后台线程主体：周期性评估，配合 daemon 线程使用。"""
    service = get_monitor_alert_service()
    interval = max(1, service._settings.monitor_alert_check_seconds)
    logger.info("[monitor-alert] 后台告警评估已启动，周期=%ds", interval)
    while True:
        if stop is not None and stop():
            break
        time.sleep(interval)
        try:
            fired = service.evaluate_once()
            if fired:
                logger.info("[monitor-alert] 本轮触发告警指标: %s", ", ".join(fired))
        except Exception as exc:  # pragma: no cover
            logger.warning("[monitor-alert] 评估异常，下轮重试: %s", exc)