"""结构化日志：JSON 行字段齐全 + 请求上下文注入/清理。"""

import json
import logging

from app.core.logging_setup import (
    ContextFilter,
    JsonLineFormatter,
    bind_log_context,
    clear_log_context,
    setup_logging,
)


def _record(msg="hello"):
    return logging.LogRecord(
        name="app.test", level=logging.INFO, pathname=__file__, lineno=1,
        msg=msg, args=(), exc_info=None,
    )


def test_json_line_contains_context_fields():
    bind_log_context(traceId="T-1", username="alice", server="US400CND")
    try:
        record = _record()
        ContextFilter().filter(record)
        payload = json.loads(JsonLineFormatter().format(record))
    finally:
        clear_log_context()

    assert payload["traceId"] == "T-1"
    assert payload["username"] == "alice"
    assert payload["server"] == "US400CND"
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert payload["logger"] == "app.test"
    assert "T" in payload["ts"]  # ISO 时间戳


def test_clear_removes_context():
    bind_log_context(traceId="T-2", username="bob")
    clear_log_context()
    record = _record()
    ContextFilter().filter(record)
    payload = json.loads(JsonLineFormatter().format(record))
    assert payload["traceId"] == ""
    assert payload["username"] == ""


def test_empty_values_are_ignored():
    bind_log_context(traceId="T-3", username=None, server="")
    try:
        assert current_fields() == {"traceId": "T-3"}
    finally:
        clear_log_context()


def current_fields():
    from app.core.logging_setup import current_log_context

    return current_log_context()


def test_setup_logging_writes_json_lines(tmp_path):
    class _Settings:
        log_level = "info"
        log_file = str(tmp_path / "app.log")
        log_file_max_bytes = 1024 * 1024
        log_file_backup_count = 1

    setup_logging(_Settings())
    bind_log_context(traceId="T-4", username="carol", server="US400CND")
    try:
        logging.getLogger("app.file").info("落盘测试")
    finally:
        clear_log_context()
    for handler in logging.getLogger().handlers:
        handler.flush()

    lines = (tmp_path / "app.log").read_text(encoding="utf-8").splitlines()
    payload = json.loads(lines[-1])
    assert payload["message"] == "落盘测试"
    assert payload["traceId"] == "T-4"
    assert payload["username"] == "carol"
