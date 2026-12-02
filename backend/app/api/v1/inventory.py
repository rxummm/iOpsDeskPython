"""库存与库位管理接口（对齐 InventoryController + LocationController）。

- 库存：VIEW: INVENTORY_QUERY 只读，USE: INVENTORY_MANAGE 写
- 库位：USE: LOCATION 通行
- 乐观锁版本冲突 1006 + HTTP 409
"""

from decimal import Decimal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.core.errors import BusinessException, ErrorCode
from app.core.serde import fmt_datetime, fmt_number
from app.repo import business_data as repo
from app.services.audit_service import get_audit_service
from app.services.guard import require_can_use

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])

_STATUS_VALUES = {"ACTIVE", "INACTIVE"}


class InventoryPayload(BaseModel):
    itemNo: str = Field(..., min_length=1, max_length=64)
    itemName: str = Field(..., min_length=1, max_length=128)
    warehouse: str = Field(..., min_length=1, max_length=64)
    locationCode: str | None = Field(default="", max_length=64)
    unit: str | None = Field(default="", max_length=32)
    qty: float = Field(default=0, ge=0)
    safetyQty: float = Field(default=0, ge=0)
    status: str = Field(default="ACTIVE", min_length=1)


class InventoryUpdatePayload(InventoryPayload):
    version: int = Field(..., ge=1)


class LocationPayload(BaseModel):
    warehouse: str = Field(..., min_length=1, max_length=64)
    locationCode: str = Field(..., min_length=1, max_length=64)
    locationName: str | None = Field(default="", max_length=128)
    capacity: float = Field(default=0, ge=0)
    usedQty: float = Field(default=0, ge=0)
    status: str = Field(default="ACTIVE", min_length=1)


class LocationUpdatePayload(LocationPayload):
    version: int = Field(..., ge=1)


def _to_inventory_vo(row: repo.InventoryRow) -> dict:
    return {
        "inventoryId": row.inventory_id,
        "itemNo": row.item_no,
        "itemName": row.item_name,
        "warehouse": row.warehouse,
        "locationCode": row.location_code or "",
        "unit": row.unit or "",
        "qty": fmt_number(row.qty),
        "safetyQty": fmt_number(row.safety_qty),
        "status": row.status,
        "version": row.version,
        "createTime": fmt_datetime(row.create_time),
        "updateTime": fmt_datetime(row.update_time),
    }


def _to_location_vo(row: repo.LocationRow) -> dict:
    return {
        "locationId": row.location_id,
        "warehouse": row.warehouse,
        "locationCode": row.location_code,
        "locationName": row.location_name or "",
        "capacity": fmt_number(row.capacity),
        "usedQty": fmt_number(row.used_qty),
        "status": row.status,
        "version": row.version,
        "createTime": fmt_datetime(row.create_time),
        "updateTime": fmt_datetime(row.update_time),
    }


def _validate_status(status: str) -> str:
    value = (status or "").strip().upper()
    if value not in _STATUS_VALUES:
        raise BusinessException(ErrorCode.BAD_REQUEST, "未知的状态: " + status)
    return value


def _pagination(page: int, size: int) -> tuple[int, int]:
    page = page if page and page > 0 else 1
    if size and (size < 1 or size > 1000):
        raise BusinessException(ErrorCode.BAD_REQUEST, "size 必须在 1..1000 之间")
    size = size if size and size > 0 else 10
    return page, size


def _page_result(records, total: int, page: int, size: int) -> dict:
    return {
        "code": 0, "message": "success",
        "data": {"records": records, "total": total, "page": page, "size": size},
    }


# ---------- 库存 ----------

@router.get("")
def list_inventory(request: Request, page: int = 1, size: int = 10,
                   itemNo: str | None = None, warehouse: str | None = None,
                   status: str | None = None):
    require_can_use(request, "INVENTORY_QUERY")
    page, size = _pagination(page, size)
    records = repo.query_inventory(page, size, itemNo, warehouse, status)
    total = repo.count_inventory(itemNo, warehouse, status)
    return _page_result(
        [_to_inventory_vo(r) for r in records], total, page, size
    )


@router.get("/locations")
def list_locations(request: Request, page: int = 1, size: int = 10,
                   warehouse: str | None = None, status: str | None = None):
    require_can_use(request, "LOCATION")
    page, size = _pagination(page, size)
    records = repo.query_locations(page, size, warehouse, status)
    total = repo.count_locations(warehouse, status)
    return _page_result(
        [_to_location_vo(r) for r in records], total, page, size
    )


@router.post("")
def create_inventory(request: Request, payload: InventoryPayload):
    require_can_use(request, "INVENTORY_MANAGE")
    status = _validate_status(payload.status)
    row = repo.insert_inventory(
        payload.itemNo.strip(), payload.itemName.strip(), payload.warehouse.strip(),
        payload.locationCode or "", payload.unit or "",
        Decimal(str(payload.qty)), Decimal(str(payload.safetyQty)), status,
    )
    get_audit_service().log_request(request, "INVENTORY_CREATE",
                                    target=f"库存#{row.inventory_id}")
    return {"code": 0, "message": "success", "data": _to_inventory_vo(row)}


@router.put("/{inventory_id}")
def update_inventory(inventory_id: int, request: Request, payload: InventoryUpdatePayload):
    require_can_use(request, "INVENTORY_MANAGE")
    if inventory_id <= 0 or repo.find_inventory(inventory_id) is None:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    status = _validate_status(payload.status)
    affected = repo.update_inventory(
        inventory_id,
        payload.itemNo.strip(), payload.itemName.strip(), payload.warehouse.strip(),
        payload.locationCode or "", payload.unit or "",
        Decimal(str(payload.qty)), Decimal(str(payload.safetyQty)), status, payload.version,
    )
    if affected <= 0:
        raise BusinessException(ErrorCode.ORDER_VERSION_CONFLICT)
    row = repo.find_inventory(inventory_id)
    get_audit_service().log_request(request, "INVENTORY_UPDATE", target=f"库存#{inventory_id}")
    return {"code": 0, "message": "success", "data": _to_inventory_vo(row)}


@router.get("/{inventory_id}")
def get_inventory(inventory_id: int, request: Request):
    require_can_use(request, "INVENTORY_QUERY")
    if inventory_id <= 0:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    row = repo.find_inventory(inventory_id)
    if row is None:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    return {"code": 0, "message": "success", "data": _to_inventory_vo(row)}


@router.delete("/{inventory_id}")
def delete_inventory(inventory_id: int, request: Request):
    require_can_use(request, "INVENTORY_MANAGE")
    if inventory_id <= 0 or not repo.delete_inventory(inventory_id):
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    get_audit_service().log_request(request, "INVENTORY_DELETE", target=f"库存#{inventory_id}")
    return {"code": 0, "message": "success", "data": None}


# ---------- 库位 ----------

@router.get("/locations/{location_id}")
def get_location(location_id: int, request: Request):
    require_can_use(request, "LOCATION")
    if location_id <= 0:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    row = repo.find_location(location_id)
    if row is None:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    return {"code": 0, "message": "success", "data": _to_location_vo(row)}


@router.post("/locations")
def create_location(request: Request, payload: LocationPayload):
    require_can_use(request, "LOCATION")
    status = _validate_status(payload.status)
    row = repo.insert_location(
        payload.warehouse.strip(), payload.locationCode.strip(),
        payload.locationName or "", Decimal(str(payload.capacity)),
        Decimal(str(payload.usedQty)), status,
    )
    get_audit_service().log_request(request, "LOCATION_CREATE", target=f"库位#{row.location_id}")
    return {"code": 0, "message": "success", "data": _to_location_vo(row)}


@router.put("/locations/{location_id}")
def update_location(location_id: int, request: Request, payload: LocationUpdatePayload):
    require_can_use(request, "LOCATION")
    if location_id <= 0 or repo.find_location(location_id) is None:
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    status = _validate_status(payload.status)
    affected = repo.update_location(
        location_id,
        payload.warehouse.strip(), payload.locationCode.strip(),
        payload.locationName or "", Decimal(str(payload.capacity)),
        Decimal(str(payload.usedQty)), status, payload.version,
    )
    if affected <= 0:
        raise BusinessException(ErrorCode.ORDER_VERSION_CONFLICT)
    row = repo.find_location(location_id)
    get_audit_service().log_request(request, "LOCATION_UPDATE", target=f"库位#{location_id}")
    return {"code": 0, "message": "success", "data": _to_location_vo(row)}


@router.delete("/locations/{location_id}")
def delete_location(location_id: int, request: Request):
    require_can_use(request, "LOCATION")
    if location_id <= 0 or not repo.delete_location(location_id):
        raise BusinessException(ErrorCode.RECORD_NOT_FOUND)
    get_audit_service().log_request(request, "LOCATION_DELETE", target=f"库位#{location_id}")
    return {"code": 0, "message": "success", "data": None}