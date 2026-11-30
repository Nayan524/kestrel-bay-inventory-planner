from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.purchase_order import PurchaseOrder
from app.routers.dependencies import purchasing_session
from app.services.purchasing_plan import PLANNING_DATE

router = APIRouter(prefix="/api/purchasing/purchase-orders", tags=["Purchasing"])


class UpdatePurchaseOrderEta(BaseModel):
    confirmed_arrival_date: date | None


class PurchaseOrderEta(BaseModel):
    po_no: str
    line_no: int
    original_eta: date
    confirmed_arrival_date: date | None


@router.put("/{po_no}/lines/{line_no}/eta", response_model=PurchaseOrderEta)
def update_purchase_order_eta(
    po_no: str,
    line_no: int,
    update: UpdatePurchaseOrderEta,
    session: Annotated[Session, Depends(purchasing_session)],
) -> PurchaseOrderEta:
    confirmed = update.confirmed_arrival_date
    if confirmed is not None and confirmed < PLANNING_DATE:
        raise HTTPException(status_code=422, detail="Confirmed ETA must be on or after the planning date.")

    order = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.po_no == po_no.strip().upper(), PurchaseOrder.line_no == line_no)
        .with_for_update()
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order line not found.")
    if order.status != "OPEN" or order.qty_ordered <= order.qty_received:
        raise HTTPException(status_code=409, detail="Only open purchase order lines with an outstanding balance can be updated.")

    if confirmed is not None and confirmed < order.order_date:
        raise HTTPException(status_code=422, detail="Confirmed ETA cannot be before the order date.")

    result = PurchaseOrderEta(
        po_no=order.po_no,
        line_no=order.line_no,
        original_eta=order.expected_date,
        confirmed_arrival_date=confirmed,
    )
    order.confirmed_arrival_date = confirmed
    session.commit()
    return result

