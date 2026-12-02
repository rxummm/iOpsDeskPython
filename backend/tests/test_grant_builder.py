"""授权写入绑定/归一化与过期求值逻辑测试（纯逻辑，不依赖数据库）。"""

from datetime import datetime, timedelta

from app.repo.access_data import _grant_base


def _now():
    return datetime(2026, 12, 2, 10, 0, 0)


class TestGrantBase:
    def test_subject_id_upper_normalized(self):
        base = _grant_base(
            subject_type="user", subject_id="  Alice ", menu_key="orders",
            cap="use", source="admin", status="active", reason=None,
            requested_by="bob", approved_by="carol", expire_at=None, now=_now(),
        )
        assert base["subject_type"] == "USER"
        assert base["subject_id"] == "ALICE"
        assert base["cap"] == "USE"
        assert base["source"] == "ADMIN"
        assert base["status"] == "ACTIVE"
        assert base["requested_by"] == "BOB"
        assert base["approved_by"] == "CAROL"

    def test_optional_names_nullable(self):
        base = _grant_base(
            subject_type="EVERYONE", subject_id="EVERYONE", menu_key="orders",
            cap="VIEW", source="ADMIN", status="ACTIVE", reason="r",
            requested_by=None, approved_by=None, expire_at=None, now=_now(),
        )
        assert base["requested_by"] is None
        assert base["approved_by"] is None
        assert base["reason"] == "r"

    def test_expire_at_preserved(self):
        expire = _now() + timedelta(days=7)
        base = _grant_base(
            subject_type="USER", subject_id="alice", menu_key="orders",
            cap="USE", source="ADMIN", status="ACTIVE", reason=None,
            requested_by=None, approved_by=None, expire_at=expire, now=_now(),
        )
        assert base["expire_at"] == expire