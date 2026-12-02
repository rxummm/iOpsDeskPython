from fastapi import APIRouter

from app.core.response import ApiResponse

router = APIRouter()


@router.get("/actuator/health")
async def health():
    return ApiResponse.success({"status": "UP"})