import uuid

from fastapi import APIRouter, Query

from app.modules.organizations.dependencies import ContextDep
from app.modules.restocking.dependencies import RestockingServiceDep
from app.modules.restocking.schemas import RestockReport

router = APIRouter(prefix="/restocking", tags=["restocking"])


@router.get("/recommendations", response_model=RestockReport)
async def recommendations(ctx: ContextDep, service: RestockingServiceDep, branch_id: uuid.UUID | None = None,
                          lookback_days: int | None = Query(None, ge=7, le=365),
                          cover_days: int | None = Query(None, ge=1, le=180),
                          safety_days: int | None = Query(None, ge=0, le=90), include_ok: bool = False,
                          limit: int | None = Query(None, ge=1, le=500)):
    return await service.recommendations(ctx, branch_id, lookback_days, cover_days, safety_days, include_ok, limit)
