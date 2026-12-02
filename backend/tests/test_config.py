"""配置契约测试：CORS 通配展开、JWT 密钥池启动校验、时间解析归一。"""

from datetime import datetime

import pytest

from app.core.config import Settings
from app.repo.access_data import parse_iso_datetime


def _settings(overrides: dict | None = None) -> Settings:
    base = {
        "jwt_keys": "k1=b64:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=,k2=b64:BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=",
        "jwt_active_kid": "k1",
    }
    if overrides:
        base.update(overrides)
    return Settings(_env_file=None, **base)


class TestJwtSettings:
    def test_valid_keys_ok(self):
        settings = _settings()
        assert settings.jwt_active_kid == "k1"

    def test_empty_keys_rejected(self):
        with pytest.raises(ValueError):
            _settings({"jwt_keys": "", "jwt_active_kid": "k1"})

    def test_missing_active_kid_rejected(self):
        with pytest.raises(ValueError):
            _settings({"jwt_keys": "k1=...,k2=...", "jwt_active_kid": "k9"})


class TestCorsExpansion:
    def test_exact_origin_kept(self):
        settings = _settings({"cors_allowed_origins": "http://localhost:5173"})
        assert settings.cors_origin_list() == ["http://localhost:5173"]

    def test_port_wildcard_expanded(self):
        settings = _settings({"cors_allowed_origins": "http://localhost:[*]"})
        origins = settings.cors_origin_list()
        assert "http://localhost:5173" in origins
        assert "http://localhost:8080" in origins
        assert "[*]" not in "|".join(origins)

    def test_mixed_sources(self):
        settings = _settings({
            "cors_allowed_origins": "http://localhost:5173,http://127.0.0.1:[*]",
        })
        origins = settings.cors_origin_list()
        assert "http://localhost:5173" in origins
        assert "http://127.0.0.1:5173" in origins


class TestParseIsoDatetime:
    def test_full_datetime(self):
        assert parse_iso_datetime("2026-12-31T23:59:59") == datetime(2026, 12, 31, 23, 59, 59)

    def test_space_separated(self):
        assert parse_iso_datetime("2026-12-31 23:59:59") == datetime(2026, 12, 31, 23, 59, 59)

    def test_date_only(self):
        assert parse_iso_datetime("2026-12-31") == datetime(2026, 12, 31)

    def test_empty_returns_none(self):
        assert parse_iso_datetime("") is None
        assert parse_iso_datetime(None) is None

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            parse_iso_datetime("2026/12/31")