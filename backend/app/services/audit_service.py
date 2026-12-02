"""审计日志落库（对齐 AuditLogServiceImpl 的异步写 + 统一信封）。

审计表集中在控制库，写接口不暴露，路由层显式调用 log(...)。
为避免同步写审计拖慢主流程，这里使用线程池异步落库；失败只记日志不阻断业务。
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text

from app.db.engines import get_control_engine

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="audit")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuditService:
    """审计日志写入服务。所有字段来自请求上下文，写入控制库 audit_log。"""

    def log(self, *, trace_id: Optional[str] = None, username: Optional[str] = None,
            action: str, target: Optional[str] = None, server: Optional[str] = None,
            ip: Optional[str] = None, result: str = "SUCCESS", detail: Optional[str] = None) -> None:
        """异步落库。参数为空也没关系，全部列都可空（除 action/create_time）。"""
        _executor.submit(
            self._insert,
            trace_id or "",
            username or "",
            action or "",
            target or "",
            server or "",
            ip or "",
            result or "SUCCESS",
            detail,
            _now(),
        )

    def log_request(self, request, action: str, *, target: Optional[str] = None,
                    result: str = "SUCCESS", detail: Optional[str] = None,
                    username: Optional[str] = None) -> None:
        """从 FastAPI Request 提取标准上下文后落库。"""
        server = None
        try:
            from app.db.server_context import get_server

            server = get_server()
        except Exception:
            server = None
        user = username
        if not user:
            try:
                if hasattr(request.state, "user") and request.state.user is not None:
                    user = request.state.user.username
            except Exception:
                user = None
        trace_id = request.headers.get("X-Trace-Id") if request.headers else None
        ip = request.client.host if request.client else None
        self.log(
            trace_id=trace_id,
            username=user,
            action=action,
            target=target,
            server=str(server) if server else None,
            ip=ip,
            result=result,
            detail=detail,
        )

    def _insert(self, trace_id: str, username: str, action: str, target: str,
                server: str, ip: str, result: str, detail: Optional[str],
                create_time: datetime) -> None:
        try:
            with get_control_engine().begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO audit_log "
                        "(TRACE_ID, USERNAME, ACTION, TARGET, SERVER, IP, RESULT, DETAIL, CREATE_TIME) "
                        "VALUES (:trace_id, :username, :action, :target, :server, :ip, :result, :detail, :create_time)"
                    ),
                    {
                        "trace_id": trace_id or None,
                        "username": username or None,
                        "action": action,
                        "target": target or None,
                        "server": server or None,
                        "ip": ip or None,
                        "result": result,
                        "detail": detail or None,
                        "create_time": create_time,
                    },
                )
        except Exception as exc:  # pragma: no cover - 审计失败不影响主流程
            logger.warning("审计落库失败 action=%s target=%s: %s", action, target, exc)

    def query(self, *, username: Optional[str] = None, action: Optional[str] = None,
              server: Optional[str] = None, trace_id: Optional[str] = None,
              from_time: Optional[str] = None, to_time: Optional[str] = None,
              page: int = 1, size: int = 20) -> dict:
        """管理端只读查询（控制库全局表），默认按创建时间倒序。"""
        where = []
        params: dict = {"limit": size, "offset": (page - 1) * size}
        if username:
            where.append("UPPER(USERNAME) = :username")
            params["username"] = username.upper()
        if action:
            where.append("ACTION = :action")
            params["action"] = action.upper()
        if server:
            where.append("UPPER(SERVER) = :server")
            params["server"] = server.upper()
        if trace_id:
            where.append("TRACE_ID LIKE :trace_id")
            params["trace_id"] = f"%{trace_id.strip()}%"
        if from_time:
            where.append("CREATE_TIME >= :from_time")
            params["from_time"] = from_time
        if to_time:
            where.append("CREATE_TIME <= :to_time")
            params["to_time"] = to_time
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        count_sql = f"SELECT COUNT(*) FROM audit_log {clause}"
        data_sql = (
            f"SELECT ID, TRACE_ID, USERNAME, ACTION, TARGET, SERVER, IP, RESULT, DETAIL, CREATE_TIME "
            f"FROM audit_log {clause} ORDER BY CREATE_TIME DESC, ID DESC "
            "LIMIT :limit OFFSET :offset"
        )
        engine = get_control_engine()
        with engine.connect() as conn:
            total = int(conn.execute(text(count_sql), params).scalar() or 0)
            rows = conn.execute(text(data_sql), params).fetchall()
        records = []
        for row in rows:
            records.append({
                "id": int(row[0]),
                "traceId": row[1] or "",
                "username": row[2] or "",
                "action": row[3] or "",
                "target": row[4] or "",
                "server": row[5] or "",
                "ip": row[6] or "",
                "result": row[7] or "",
                "detail": row[8] or "",
                "createTime": self._fmt(row[9]),
            })
        return {"records": records, "total": total, "page": page, "size": size}

    def query_for_export(self, *, username: Optional[str] = None, action: Optional[str] = None,
                         server: Optional[str] = None, trace_id: Optional[str] = None,
                         from_time: Optional[str] = None, to_time: Optional[str] = None,
                         limit: int = 10000) -> list[dict]:
        """审计导出：与 query 相同的过滤条件，但忽略分页（上限保护）。

        返回整型/字符串原始行，统一由调用方序列化导出，避免超大结果集入内存。
        """
        where = []
        params: dict = {"limit": max(1, min(limit, 100000))}
        if username:
            where.append("UPPER(USERNAME) = :username")
            params["username"] = username.upper()
        if action:
            where.append("ACTION = :action")
            params["action"] = action.upper()
        if server:
            where.append("UPPER(SERVER) = :server")
            params["server"] = server.upper()
        if trace_id:
            where.append("TRACE_ID LIKE :trace_id")
            params["trace_id"] = f"%{trace_id.strip()}%"
        if from_time:
            where.append("CREATE_TIME >= :from_time")
            params["from_time"] = from_time
        if to_time:
            where.append("CREATE_TIME <= :to_time")
            params["to_time"] = to_time
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        data_sql = (
            f"SELECT ID, TRACE_ID, USERNAME, ACTION, TARGET, SERVER, IP, RESULT, DETAIL, CREATE_TIME "
            f"FROM audit_log {clause} ORDER BY CREATE_TIME DESC, ID DESC LIMIT :limit"
        )
        engine = get_control_engine()
        with engine.connect() as conn:
            rows = conn.execute(text(data_sql), params).fetchall()
        return [dict(row._mapping) for row in rows]

    @staticmethod
    def _fmt(value) -> str:
        if value is None:
            return ""
        return str(value).replace(" ", "T")[:19]


_audit_service: AuditService | None = None


def get_audit_service() -> AuditService:
    global _audit_service
    if _audit_service is None:
        _audit_service = AuditService()
    return _audit_service