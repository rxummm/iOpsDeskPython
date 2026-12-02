"""DB-backed 验证：M1 待审批去重 + M2 事务化审批 + L2 大写归一。
写操作使用业务连接自提交，验证完成后显式 DELETE 清理测试数据。
"""
import uuid

from app.repo import access_data as ad
from sqlalchemy import text

from app.repo.business import current_business_conn

suffix = uuid.uuid4().hex[:8].upper()
username = f"VERIFY_{suffix}"
menu_key = f"VERIFY_{suffix}_M"

print("开始验证, username=%s menu_key=%s" % (username, menu_key))

# 1) M1 首次提交
assert not ad.has_pending_request(username, menu_key), "首次提交不应有 pending"
rid = ad.insert_request(username, menu_key, "verify", None)
assert rid and rid > 0
assert ad.has_pending_request(username, menu_key), "提交后应有 pending"
print("M1 首次提交判定: OK rid=%s" % rid)

# 2) M2 事务化审批 + L2 大写归一（故意小写传入）
action, gid = ad.approve_request_and_upsert_grant(
    request_id=rid,
    subject_type="USER", subject_id=username.lower(),  # 故意小写
    menu_key=menu_key, cap="USE", source="SELF", status="ACTIVE",
    reason="verify", requested_by=username, approved_by="ADMIN",
    expire_at=None, approver="ADMIN", note=None,
)
assert action in ("INSERTED", "UPDATED"), action
grant = ad.find_grant("USER", username, menu_key)
assert grant is not None and grant.subject_id == username.upper(), "subject_id 应被大写归一"
assert grant.status == "ACTIVE"
print("M2 首次审批 + L2 大写归一: OK gid=%s action=%s" % (gid, action))

# 3) 重复审批（并发模拟, 第二次 UPDATE still pending -> rowcount 0 -> ValueError 回滚）
try:
    ad.approve_request_and_upsert_grant(
        request_id=rid,
        subject_type="USER", subject_id=username,
        menu_key=menu_key, cap="USE", source="SELF", status="ACTIVE",
        reason="verify2", requested_by=username, approved_by="ADMIN2",
        expire_at=None, approver="ADMIN2", note="dup",
    )
    raise AssertionError("重复审批应抛 ValueError")
except ValueError:
    pass
# 授权保持原样，未被 ADMIN2 覆盖（回滚）
grant = ad.find_grant("USER", username, menu_key)
assert grant.approved_by == "ADMIN", f"回滚后授权 approver 应保持 ADMIN, got {grant.approved_by}"
assert grant.requested_by == username
print("M2 重复审批回滚: OK（授权 approver 仍为 ADMIN）")

# 4) 审批后 pending 已清
assert not ad.has_pending_request(username, menu_key), "已批准后不应再有 pending"
print("M1 审批后 pending 清理: OK")

# 5) 清理测试数据
with current_business_conn() as conn:
    conn.execute(text(
        "DELETE FROM access_request WHERE USERNAME = :u AND MENU_KEY = :m"
    ), {"u": username, "m": menu_key})
    conn.execute(text(
        "DELETE FROM access_grant WHERE SUBJECT_ID = :u AND MENU_KEY = :m"
    ), {"u": username, "m": menu_key})
print("清理完成")
print("ALL DB CHECKS PASSED")