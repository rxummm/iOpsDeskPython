"""日志装配：控制台人读文本 + 可选 JSON 行文件（带请求上下文）。

排查一次请求的问题时，光有「时间 + 级别 + 文案」不够：同一请求的多条日志散落在
不同 logger 里，只能靠时间戳人工对齐。这里用 contextvar 把 traceId / username /
server 绑定到请求作用域，每条日志自动带上；落盘文件按「一行一个 JSON 对象」输出，
后续接 Loki / ELK / 云日志采集时不需要再改应用代码。

控制台保持人读格式（并沿用 main 里的 UTF-8 重配），字段非空时附在行尾。
"""

import json
import logging
import logging.handlers
import os
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

_context: ContextVar[dict] = ContextVar("log_context", default={})

# 与 JSON 字段同名，方便采集端做统一索引
_EXTRA_FIELDS = ("traceId", "username", "server")

_TEXT_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def bind_log_context(**fields) -> None:
    """把字段合并进当前请求上下文（空值忽略，避免写成 user="" 的噪音）。"""
    current = dict(_context.get())
    for key, value in fields.items():
        if value:
            current[key] = value
    _context.set(current)


def clear_log_context() -> None:
    """请求结束时清空，防止线程/任务复用时把上一个用户的身份带进下一条日志。"""
    _context.set({})


def current_log_context() -> dict:
    return dict(_context.get())


class ContextFilter(logging.Filter):
    """把上下文变量贴到 LogRecord 上；显式传入的 extra 优先。"""

    def filter(self, record: logging.LogRecord) -> bool:
        for key in _EXTRA_FIELDS:
            if not hasattr(record, key):
                setattr(record, key, _context.get().get(key) or "")
        return True


class TextFormatter(logging.Formatter):
    """控制台格式：字段非空时追加 [traceId=... user=... server=...]。"""

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        suffix = " ".join(
            f"{key}={getattr(record, key)}"
            for key in _EXTRA_FIELDS
            if getattr(record, key, "")
        )
        return f"{line} [{suffix}]" if suffix else line


class JsonLineFormatter(logging.Formatter):
    """一行一个 JSON 对象，字段固定，便于采集端直接索引。"""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "traceId": getattr(record, "traceId", "") or "",
            "username": getattr(record, "username", "") or "",
            "server": getattr(record, "server", "") or "",
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(settings) -> None:
    """替换 root handlers：控制台文本 +（配置了 LOG_FILE 时）JSON 行文件。"""
    level = getattr(logging, str(settings.log_level).upper(), logging.INFO)
    root = logging.getLogger()
    root.setLevel(level)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    context_filter = ContextFilter()

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(TextFormatter(_TEXT_FORMAT))
    console.addFilter(context_filter)
    root.addHandler(console)

    path = (getattr(settings, "log_file", "") or "").strip()
    if not path:
        return
    absolute = os.path.abspath(path)
    directory = os.path.dirname(absolute)
    if directory:
        os.makedirs(directory, exist_ok=True)
    file_handler = logging.handlers.RotatingFileHandler(
        absolute,
        maxBytes=int(getattr(settings, "log_file_max_bytes", 10 * 1024 * 1024)),
        backupCount=int(getattr(settings, "log_file_backup_count", 5)),
        encoding="utf-8",
    )
    file_handler.setFormatter(JsonLineFormatter())
    file_handler.addFilter(context_filter)
    root.addHandler(file_handler)
    logging.getLogger(__name__).info("JSON 行日志已启用: %s", absolute)
