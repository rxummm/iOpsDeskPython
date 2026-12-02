"""订单管理接口（对齐 OrderController + OrderServiceImpl）。

- 列表/详情/创建/更新/删除：canUse('ORDER')
- 创建/更新/删除：写操作、乐观锁版本冲突 1006
- 列表多条件 LIKE/等值下推；统计按 status 分组
- 导出（Excel/PDF）带当前筛选条件；导入全量预校验后批量插入
"""

import io
import re
from decimal import Decimal, InvalidOperation

import openpyxl
from fastapi import APIRouter, File, Request, Response, UploadFile
from pydantic import BaseModel, Field

from app.core.errors import BusinessException, ErrorCode
from app.core.htmlsanitizer import sanitize_html
from app.core.serde import fmt_datetime, fmt_number
from app.repo import business_data as repo
from app.services.audit_service import get_audit_service
from app.services.guard import require_can_use

router = APIRouter(prefix="/api/v1/orders", tags=["orders"])

_STATUS_VALUES = {"PENDING", "PAID", "SHIPPED", "COMPLETED", "CANCELLED"}

_EXPORT_HEADERS = [
    ("订单ID", "orderId"),
    ("客户名称", "customerName"),
    ("金额", "amount"),
    ("状态", "status"),
    ("备注", "remarkHtml"),
    ("版本", "version"),
    ("创建时间", "createTime"),
    ("更新时间", "updateTime"),
]


class OrderCreatePayload(BaseModel):
    customerName: str = Field(..., min_length=1, max_length=128)
    amount: float = Field(..., ge=0)
    status: str = Field(..., min_length=1)
    remarkHtml: str = Field(default="", max_length=4096)


class OrderUpdatePayload(OrderCreatePayload):
    version: int = Field(..., ge=1)


def _to_order_vo(row: repo.OrderRow) -> dict:
    return {
        "orderId": row.order_id,
        "customerName": row.customer_name,
        "amount": fmt_number(row.amount),
        "status": row.status,
        "remarkHtml": row.remark_html or "",
        "version": row.version,
        "createTime": fmt_datetime(row.create_time),
        "updateTime": fmt_datetime(row.update_time),
    }


def _validate_status(status: str) -> str:
    value = (status or "").strip().upper()
    if value not in _STATUS_VALUES:
        raise BusinessException(ErrorCode.BAD_REQUEST, "未知的订单状态: " + status)
    return value


def _pagination(page: int, size: int) -> tuple[int, int]:
    page = page if page and page > 0 else 1
    if size and (size < 1 or size > 1000):
        raise BusinessException(ErrorCode.BAD_REQUEST, "size 必须在 1..1000 之间")
    size = size if size and size > 0 else 10
    return page, size


@router.get("")
def list_orders(request: Request, page: int = 1, size: int = 10,
                customerName: str | None = None, status: str | None = None):
    require_can_use(request, "ORDER")
    page, size = _pagination(page, size)
    if status:
        status = _validate_status(status)
    records = repo.query_orders(page, size, customerName, status)
    total = repo.count_orders(customerName, status)
    return {
        "code": 0, "message": "success",
        "data": {
            "records": [_to_order_vo(r) for r in records],
            "total": total,
            "page": page,
            "size": size,
        },
    }


@router.get("/stats")
def order_stats(request: Request, status: str | None = None):
    require_can_use(request, "ORDER")
    if status:
        status = _validate_status(status)
    rows = repo.sum_orders_grouped(status=status)
    result = []
    for row in rows:
        result.append({
            "status": row[0],
            "count": int(row[1] or 0),
            "totalAmount": fmt_number(row[2]),
        })
    return {"code": 0, "message": "success", "data": result}


@router.get("/export/excel")
def export_excel(request: Request, customerName: str | None = None, status: str | None = None):
    require_can_use(request, "ORDER")
    if status:
        status = _validate_status(status)
    rows = repo.query_orders_for_export(customerName, status)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "orders"
    ws.append([header for header, _ in _EXPORT_HEADERS])
    for r in rows:
        ws.append([
            r.order_id,
            r.customer_name,
            float(r.amount or 0) if r.amount is not None else None,
            r.status,
            r.remark_html or "",
            r.version,
            fmt_datetime(r.create_time),
            fmt_datetime(r.update_time),
        ])
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    get_audit_service().log_request(request, "EXPORT_EXCEL", target="orders")
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="orders.xlsx"'},
    )


@router.get("/export/pdf")
def export_pdf(request: Request, customerName: str | None = None, status: str | None = None):
    require_can_use(request, "ORDER")
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    if status:
        status = _validate_status(status)
    rows = repo.query_orders_for_export(customerName, status)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4),
        leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40,
        title="orders",
    )
    styles = getSampleStyleSheet()
    story = [Paragraph("Orders", styles["Title"]), Spacer(1, 12)]
    data = [[header for header, _ in _EXPORT_HEADERS]]
    for r in rows:
        data.append([
            r.order_id,
            r.customer_name or "",
            f"{float(r.amount or 0):.2f}" if r.amount is not None else "",
            r.status or "",
            (r.remark_html or ""),
            r.version,
            fmt_datetime(r.create_time) or "",
            fmt_datetime(r.update_time) or "",
        ])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7E9EB")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    story.append(table)
    doc.build(story)
    buffer.seek(0)
    get_audit_service().log_request(request, "EXPORT_PDF", target="orders")
    return Response(
        content=buffer.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="orders.pdf"'},
    )


@router.post("/import/excel")
async def import_excel(request: Request, file: UploadFile = File(...)):
    require_can_use(request, "ORDER")
    try:
        content = await file.read()
        workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    except Exception:
        raise BusinessException(ErrorCode.BAD_REQUEST, "无法解析 Excel 文件，请使用系统导出的模板")

    ws = workbook.active
    if ws is None:
        raise BusinessException(ErrorCode.BAD_REQUEST, "Excel 文件为空")
    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        raise BusinessException(ErrorCode.BAD_REQUEST, "Excel 文件为空")

    errors: list[dict] = []
    valid_rows: list[dict] = []
    # 跳过表头；行号从 2 开始（对齐前端 rowNo 展示）
    for index, raw in enumerate(all_rows[1:], start=2):
        row = list(raw) if raw else []
        row = ["" if cell is None else cell for cell in row]
        while len(row) < 8:
            row.append("")
        customer_name = str(row[1]).strip()
        amount_raw = str(row[2]).strip()
        status_raw = str(row[3]).strip()
        remark = str(row[4]).strip()

        if not customer_name:
            errors.append({"row": index, "field": "customerName", "message": "客户名称不能为空"})
            continue
        try:
            amount_value = Decimal(amount_raw) if amount_raw else None
        except (InvalidOperation, ValueError):
            errors.append({"row": index, "field": "amount", "message": "金额格式不正确"})
            continue
        if amount_value is None or amount_value < 0:
            errors.append({"row": index, "field": "amount", "message": "金额必须大于等于 0"})
            continue
        status_value = _validate_status(status_raw)
        valid_rows.append({
            "customerName": customer_name,
            "amount": amount_value,
            "status": status_value,
            "remarkHtml": sanitize_html(remark),
        })

    if errors:
        raise BusinessException(
            ErrorCode.BAD_REQUEST,
            f"导入失败：{len(errors)} 行数据有误",
            {"total": len(all_rows) - 1, "success": 0, "errors": errors},
        )

    for payload in valid_rows:
        repo.insert_order(payload["customerName"], payload["amount"],
                          payload["status"], payload["remarkHtml"])
    get_audit_service().log_request(request, "IMPORT_EXCEL", target=f"orders({len(valid_rows)} 行)")
    return {
        "code": 0, "message": "success",
        "data": {"total": len(valid_rows), "success": len(valid_rows), "errors": []},
    }


@router.post("")
def create_order(request: Request, payload: OrderCreatePayload):
    require_can_use(request, "ORDER")
    status = _validate_status(payload.status)
    row = repo.insert_order(
        payload.customerName.strip(),
        Decimal(str(payload.amount)),
        status,
        sanitize_html(payload.remarkHtml or ""),
    )
    get_audit_service().log_request(request, "ORDER_CREATE", target=f"订单#{row.order_id}")
    return {"code": 0, "message": "success", "data": _to_order_vo(row)}


@router.put("/{order_id}")
def update_order(order_id: int, request: Request, payload: OrderUpdatePayload):
    require_can_use(request, "ORDER")
    if order_id <= 0 or repo.find_order(order_id) is None:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    status = _validate_status(payload.status)
    affected = repo.update_order(
        order_id,
        payload.customerName.strip(),
        Decimal(str(payload.amount)),
        status,
        sanitize_html(payload.remarkHtml or ""),
        payload.version,
    )
    if affected <= 0:
        raise BusinessException(ErrorCode.ORDER_VERSION_CONFLICT)
    row = repo.find_order(order_id)
    get_audit_service().log_request(request, "ORDER_UPDATE", target=f"订单#{order_id}")
    return {"code": 0, "message": "success", "data": _to_order_vo(row)}


@router.get("/{order_id}")
def get_order(order_id: int, request: Request):
    require_can_use(request, "ORDER")
    if order_id <= 0:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    row = repo.find_order(order_id)
    if row is None:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    return {"code": 0, "message": "success", "data": _to_order_vo(row)}


@router.delete("/{order_id}")
def delete_order(order_id: int, request: Request):
    require_can_use(request, "ORDER")
    if order_id <= 0 or not repo.delete_order(order_id):
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    get_audit_service().log_request(request, "ORDER_DELETE", target=f"订单#{order_id}")
    return {"code": 0, "message": "success", "data": None}