from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.repositories.purchasing import PurchasingData
from app.routers.dependencies import load_planning_data
from app.services.excess_inventory import (
    DEFAULT_COVERAGE_WEEKS,
    MAX_COVERAGE_WEEKS,
    ExcessInventoryReport,
    calculate_excess_inventory,
)

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


@router.get("/excess", response_model=ExcessInventoryReport)
def get_excess_inventory(
    data: Annotated[PurchasingData, Depends(load_planning_data)],
    coverage_weeks: Annotated[int, Query(ge=1, le=MAX_COVERAGE_WEEKS)] = DEFAULT_COVERAGE_WEEKS,
) -> ExcessInventoryReport:
    return calculate_excess_inventory(data, coverage_weeks=coverage_weeks)

