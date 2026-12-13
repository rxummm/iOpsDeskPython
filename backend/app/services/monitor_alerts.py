"""监控超阈值告警：跨 LPAR 定周期评估监控采样，超阈值发站内通知。

设计：
- 每轮遍历 4 台 LPAR 的库，取各类型最新采样行（SQL 按时间倒序 FETCH FIRST 1）；
- 按阈值规则评估，超阈值且冷却已过的 (server, 指标) 生成一条通知；
- 通知表按 LPAR 分库（query_notifications 只查当前 server 上下文），所以告警
  投递到「接收人账号存在的每台 LPAR」，而不是只写触发告警的那台库——否则接收人
  换一台 LPAR 登录就永远看不到这条告警；
- 未配置接收人（MONITOR_ALERT_RECEIVERS 为空）时兜底投给各 LPAR 的管理员账号，
  不再只打一条 warning 就当作已处理；确实无人可投时打 error 且不占用冷却位，
  下轮继续尝试，避免告警被静默吞掉；
- 冷却状态与恢复检测都在进程内，重启后重新进入冷却计时（可接受）。
"""

import logging
import threading
import time
import uuid
from typing import Callable

from app.core.config import get_settings
from app.db.server_context import run_with
from app.repo import business_data as bd
from app.services.notification_sync import alert_link

logger = logging.getLogger(__name__)

# 同一类提示的最小间隔（秒）：评估周期默认 60s，避免每轮重复刷同一条日志
_LOG_INTERVAL = 300


class MonitorAlertService:
    """告警状态机：记录各 (server, 指标) 上次成功投递时间，做冷却去重。"""

    # 兜底管理员名单的缓存时长（秒），避免每轮都全量查账号与授权
    _FALLBACK_TTL = 300

    def __init__(self, settings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        # key: (server, metric_key) -> 上次告警成功投递时间戳（epoch 秒）
        self._last_alert_at: dict[tuple[str, str], float] = {}
        # server -> (取数时间, 管理员名单)
        self._fallback_cache: dict[str, tuple[float, list[str]]] = {}
        # 日志去重：key -> 上次打印时间
        self._log_at: dict[str, float] = {}

    def _log_throttled(self, key: str, level: int, msg: str, *args) -> None:
        """同类提示按 _LOG_INTERVAL 去重，避免评估周期短时刷屏。"""
        now = time.time()
        with self._lock:
            last = self._log_at.get(key)
            if last is not None and (now - last) < _LOG_INTERVAL:
                return
            self._log_at[key] = now
        logger.log(level, msg, *args)

    # ------------------------------------------------------------- 冷却

    def _in_cooldown(self, server: str, metric: str) -> bool:
        key = (server.upper(), metric)
        cooldown = self._settings.monitor_alert_cooldown_seconds
        with self._lock:
            last = self._last_alert_at.get(key)
        return last is not None and (time.time() - last) < cooldown

    def _mark_delivered(self, server: str, metric: str) -> None:
        """只在真正投递成功后才开始冷却计时。"""
        with self._lock:
            self._last_alert_at[(server.upper(), metric)] = time.time()

    # ------------------------------------------------------------- 接收人

    def _receivers(self) -> list[str]:
        raw = self._settings.monitor_alert_receivers or ""
        names: list[str] = []
        for part in raw.split(","):
            name = part.strip().upper()
            if name and name not in names:  # 配置里重复写同一账号时别落两条一样的
                names.append(name)
        return names

    def _admin_receivers(self, server: str) -> list[str]:
        """未配置接收人时的兜底：当前 LPAR 上拥有管理员授权的启用账号。

        必须在 run_with(server, ...) 内调用（账号与授权都按 LPAR 分库）。
        空结果不缓存：刚配好管理员账号时下一轮就能收到告警。
        """
        now = time.time()
        cached = self._fallback_cache.get(server)
        if cached is not None and (now - cached[0]) < self._FALLBACK_TTL:
            return cached[1]
        from app.services.access_evaluator import get_access_evaluator

        evaluator = get_access_evaluator()
        try:
            admins = [u for u in bd.enabled_usernames() if evaluator.is_admin(u)]
        except Exception as exc:  # 单台库不可用不阻断其它 LPAR 的投递
            self._log_throttled("fallback:" + server, logging.WARNING,
                                "[monitor-alert] server=%s 查询兜底管理员失败: %s", server, exc)
            return []
        if admins:
            self._fallback_cache[server] = (now, admins)
        return admins

    # ------------------------------------------------------------- 投递

    def _deliver(self, server: str, title: str, content: str) -> list[tuple[str, str]]:
        """把告警写到每台「接收人存在」的 LPAR，返回已投递的 (server, username)。

        接收人账号可能只存在于某几台 LPAR 的业务库（登录校验按 LPAR 分库），
        这里逐台核对账号是否存在再落通知，避免出现永远无人可见的孤儿通知。
        """
        from app.db.as400_servers import get_as400_servers

        configured = self._receivers()
        delivered: list[tuple[str, str]] = []
        found: set[str] = set()
        # 各 LPAR 的副本共用一个带 alert key 的 link，已读状态才能跨库同步
        link = alert_link("/monitor/system", f"{server.upper()}-{uuid.uuid4().hex[:12]}")

        for target in get_as400_servers().servers():
            def _push() -> None:
                names = configured or self._admin_receivers(target)
                for name in names:
                    try:
                        if not bd.user_enabled(name):
                            continue
                    except Exception as exc:
                        self._log_throttled(f"exists:{target}:{name}", logging.WARNING,
                                            "[monitor-alert] server=%s 校验账号 %s 失败: %s",
                                            target, name, exc)
                        continue
                    found.add(name.upper())
                    try:
                        bd.insert_notification(name, title, content, "ALERT",
                                               link=link, server=target)
                        delivered.append((target, name.upper()))
                    except Exception as exc:
                        self._log_throttled(f"insert:{target}:{name}", logging.WARNING,
                                            "[monitor-alert] 通知写入失败 user=%s server=%s: %s",
                                            name, target, exc)

            try:
                run_with(target, _push)
            except Exception as exc:  # pragma: no cover - 上下文/连接层异常
                self._log_throttled("server:" + target, logging.WARNING,
                                    "[monitor-alert] server=%s 告警投递失败: %s", target, exc)

        if not delivered:
            if configured:
                missing = [r for r in configured if r not in found]
                if missing:
                    self._log_throttled("missing:" + ",".join(missing), logging.ERROR,
                                        "[monitor-alert] 接收人账号在所有 LPAR 都不存在或未启用: "
                                        "%s（告警未投递: %s）", ",".join(missing), title)
            self._log_throttled("nodest:" + server.upper(), logging.ERROR,
                                "[monitor-alert] %s 的告警未投递（无可用接收人，或写入失败见上方日志），"
                                "保留冷却位下轮重试: %s", server, title)
        return delivered

    def _bump(self, server: str, metric: str, title: str, detail: str) -> bool:
        """冷却通过且至少投递成功一处返回 True；冷却中或无人可投返回 False。"""
        if self._in_cooldown(server, metric):
            return False
        if not self._deliver(server, title, detail):
            # 不占用冷却位：接收人配置好之后下一轮仍会告警，避免告警被静默吞掉
            return False
        self._mark_delivered(server, metric)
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
            disk = _to_float(row["diskUsedPercent"])
            mem = _to_float(row["memUsedPercent"])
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
                name = str(row["metricName"] or "").upper()
                if "CPU" not in name:
                    continue
                cpu = _to_float(row["metricValue"])
                if cpu is not None and cpu >= s.monitor_cpu_threshold:
                    if self._bump(server, "CPU", f"[告警] {server} CPU 使用率异常",
                                  f"指标 {name} 值 {cpu:.1f} >= 阈值 {s.monitor_cpu_threshold}"):
                        fired.append("CPU")
                break

        # 消息队列积压
        msg_rows = bd.query_monitor_messages()
        if msg_rows:
            row = msg_rows[0]
            count = _to_int(row["msgCount"])
            queue_name = row["queueName"]
            if count is not None and count >= s.monitor_queue_threshold:
                if self._bump(server, "QUEUE", f"[告警] {server} 消息队列积压",
                              f"队列 {queue_name} 积压 {count} 条 >= 阈值 {s.monitor_queue_threshold}"):
                    fired.append("队列积压")

        # 作业长时间未完成
        job_rows = bd.query_monitor_jobs()
        if job_rows:
            for row in job_rows:
                elapsed = _to_float(row["elapsedSeconds"])
                if elapsed is None:
                    continue
                duration_minutes = elapsed / 60.0
                if duration_minutes >= s.monitor_job_duration_minutes:
                    if self._bump(server, "JOB", f"[告警] {server} 作业执行超时",
                                  f"作业 {row['jobName']} 已执行 {duration_minutes:.0f} 分钟 >= 阈值 {s.monitor_job_duration_minutes}"):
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
