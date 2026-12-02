"""订单管理接口（对齐 OrderController + OrderServiceImpl）。

- 列表/详情/创建/更新/删除：canUse('ORDER')
- 创建/更新/删除：写操作、乐观锁版本冲突 1006
- 列表多条件 LIKE/等值下推；统计按 status 分组
- 导出（Excel/PDF）带当前筛选条件；导入全量预校验后批量插入
"""

import io
import re
from decimal import Decimal, InvalidOperation
from html import unescape

import openpyxl
from fastapi import APIRouter, File, Request, Response, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.errors import BusinessException, ErrorCode
from app.core.htmlsanitizer import sanitize_html
from app.core.pagination import paginate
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
    # 金额用 Decimal 接收（M11）：先转 float 再转 Decimal 会在解析/舍入时丢精度
    amount: Decimal = Field(..., ge=0)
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


def _plain_text(value: str | None) -> str:
    """富文本 -> 纯文本：PDF 单元格里不能直接放 HTML（H1）。"""
    if not value:
        return ""
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def _export_meta_headers(exported: int, total: int, limit: int) -> dict:
    """导出带上限，超限是截断而非报错：把行数与是否截断放进响应头。

    用户看到 20000 行的文件无法判断是不是全量，前端据此提示「已导出前 N 行」。
    """
    return {
        "X-Export-Rows": str(exported),
        "X-Export-Limit": str(limit),
        "X-Export-Truncated": "true" if total > exported else "false",
    }


@router.get("")
def list_orders(request: Request, page: int = 1, size: int = 10,
                customerName: str | None = None, status: str | None = None):
    require_can_use(request, "ORDER")
    page, size = paginate(page, size, default_size=10)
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
    limit = get_settings().order_export_max_rows
    rows = repo.query_orders_for_export(customerName, status, limit=limit)
    total = repo.count_orders(customerName, status)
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
        headers={
            "Content-Disposition": 'attachment; filename="orders.xlsx"',
            **_export_meta_headers(len(rows), total, limit),
        },
    )


_CJK_FONT = "STSong-Light"


def _ensure_cjk_font() -> str:
    """注册 reportlab 自带的 CJK CID 字体，否则中文会渲染成空白（H1）。"""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont

    try:
        pdfmetrics.getFont(_CJK_FONT)
    except Exception:
        pdfmetrics.registerFont(UnicodeCIDFont(_CJK_FONT))
    return _CJK_FONT


@router.get("/export/pdf")
def export_pdf(request: Request, customerName: str | None = None, status: str | None = None):
    require_can_use(request, "ORDER")
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    if status:
        status = _validate_status(status)
    limit = get_settings().order_export_max_rows
    rows = repo.query_orders_for_export(customerName, status, limit=limit)
    total = repo.count_orders(customerName, status)
    font = _ensure_cjk_font()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4),
        leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40,
        title="orders",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("CJKTitle", parent=styles["Title"], fontName=font)
    story = [Paragraph("Orders", title_style), Spacer(1, 12)]
    data = [[header for header, _ in _EXPORT_HEADERS]]
    for r in rows:
        data.append([
            r.order_id,
            r.customer_name or "",
            f"{r.amount:.2f}" if r.amount is not None else "",
            r.status or "",
            _plain_text(r.remark_html),
            r.version,
            fmt_datetime(r.create_time) or "",
            fmt_datetime(r.update_time) or "",
        ])
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7E9EB")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    story.append(table)
    doc.build(story)
    buffer.seek(0)
    get_audit_service().log_request(request, "EXPORT_PDF", target="orders")
    return Response(
        content=buffer.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="orders.pdf"',
            **_export_meta_headers(len(rows), total, limit),
        },
    )


def _import_workbook(content: bytes) -> int:
    """在工作线程中解析并写入导入数据（H6）。

    此函数里全部是同步阻塞操作（openpyxl 解析 + 逐行 INSERT），必须在锚点线程池
    里运行；放在 `async def` 路由中会阻塞整个事件循环。
    """
    settings = get_settings()
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    except Exception:
        raise BusinessException(ErrorCode.BAD_REQUEST, "无法解析 Excel 文件，请使用系统导出的模板")

    ws = workbook.active
    if ws is None:
        raise BusinessException(ErrorCode.BAD_REQUEST, "Excel 文件为空")
    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        raise BusinessException(ErrorCode.BAD_REQUEST, "Excel 文件为空")
    data_rows = len(all_rows) - 1
    if data_rows > settings.order_import_max_rows:
        raise BusinessException(
            ErrorCode.BAD_REQUEST,
            f"导入行数超限（{data_rows} > {settings.order_import_max_rows}）",
        )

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
        try:
            status_value = _validate_status(status_raw)
        except BusinessException as exc:
            # 单行状态非法不能中断整个导入（M4）：收集到错误清单，最后统一返回
            errors.append({
                "row": index, "field": "status",
                "message": exc.message or f"未知的订单状态: {status_raw}",
            })
            continue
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
            {"total": data_rows, "success": 0, "errors": errors},
        )

    for payload in valid_rows:
        repo.insert_order(payload["customerName"], payload["amount"],
                          payload["status"], payload["remarkHtml"])
    return len(valid_rows)


@router.post("/import/excel")
async def import_excel(request: Request, file: UploadFile = File(...)):
    require_can_use(request, "ORDER")
    content = await file.read()
    max_bytes = get_settings().order_import_max_bytes
    if len(content) > max_bytes:
        raise BusinessException(
            ErrorCode.BAD_REQUEST, f"文件过大（上限 {max_bytes // (1024 * 1024)} MB）"
        )
    if not content:
        raise BusinessException(ErrorCode.BAD_REQUEST, "Excel 文件为空")
    imported = await run_in_threadpool(_import_workbook, content)
    get_audit_service().log_request(request, "IMPORT_EXCEL", target=f"orders({imported} 行)")
    return {
        "code": 0, "message": "success",
        "data": {"total": imported, "success": imported, "errors": []},
    }


@router.post("")
def create_order(request: Request, payload: OrderCreatePayload):
    require_can_use(request, "ORDER")
    status = _validate_status(payload.status)
    row = repo.insert_order(
        payload.customerName.strip(),
        payload.amount,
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
        payload.amount,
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