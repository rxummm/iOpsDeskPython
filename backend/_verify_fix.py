import app.core.htmlsanitizer as h
from app.repo.business_data import sum_orders_grouped
from app.repo import access_data as ad

# L4: style 白名单清理
cases = [
    ('<p style="color:red">hi</p>', "keep"),
    ('<p style="background:url(http://evil.com/x)">boo</p>', "drop"),
    ('<a href="javascript:alert(1)" style="color:red">x</a>', "href_drop"),
    ('<img src="/ok.png" style="width:10px">', "keep"),
    ('<div style="width:100%;background-image:url(//evil.cn/a.png)">y</div>', "drop"),
    ('<p style="@import url(test.css)">z</p>', "drop"),
]
for raw, expect in cases:
    out = h.sanitize_html(raw)
    if expect == "keep":
        assert 'style=' in out, f"expected style kept: {raw} -> {out}"
    elif expect == "drop":
        assert 'style=' not in out, f"expected style dropped: {raw} -> {out}"
    elif expect == "href_drop":
        assert 'href=' not in out and 'style=' in out, f"url dropped but style kept: {raw} -> {out}"
print("L4 htmlsanitizer: OK")

# L1: sum_orders_grouped 仅有 status 参数
import inspect
sig = inspect.signature(sum_orders_grouped)
assert list(sig.parameters) == ["status"], sig.parameters
assert sig.parameters["status"].default is None
print("L1 sum_orders_grouped signature: OK")

# M1/L2: repo 关键函数存在性
assert hasattr(ad, "has_pending_request")
assert hasattr(ad, "approve_request_and_upsert_grant")
assert hasattr(ad, "_grant_base")
print("M1/M2 repo functions: OK")

# L2: _grant_base 大写归一
base = ad._grant_base("USER", "  ao.li  ", "ORDER", "USE", "SELF", "ACTIVE", None, None, None, None, "2026-01-01")
assert base["subject_id"] == "AO.LI", base
print("L2 _grant_base upper normalize: OK")
print("ALL CHECKS PASSED")