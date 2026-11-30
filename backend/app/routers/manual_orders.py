from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.item import Item
from app.models.manual_purchase_order import ManualPurchaseOrder
from app.models.purchase_order import PurchaseOrder
from app.models.vendor import Vendor
from app.repositories.purchasing import unclaimed_blue_tide_lines
from app.routers.dependencies import purchasing_session
from app.services.manual_order_validity import matches_blue_tide_line
from app.services.purchasing_plan import PLANNING_DATE
from app.services.sellable_inventory import case_weight_in_pounds
from app.services.sku_eligibility import DANA_CONFIRMED_DISCONTINUED

router = APIRouter(prefix="/api/purchasing/manual-orders", tags=["Purchasing"])
Database = Annotated[Session, Depends(purchasing_session)]
OrderStatus = Literal["OPEN", "CANCELLED", "RECONCILED"]


class ManualOrderInput(BaseModel):
    item_code: str = Field(min_length=1, max_length=32)
    vendor_code: str = Field(min_length=1, max_length=32)
    qty_ordered: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    order_date: date = PLANNING_DATE
    expected_date: date

    @model_validator(mode="after")
    def validate_dates(self) -> "ManualOrderInput":
        if self.expected_date < self.order_date:
            raise ValueError("Expected arrival must be on or after the order date.")
        return self


class ManualOrderResponse(ManualOrderInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    uom: str
    status: OrderStatus
    blue_tide_po_no: str | None
    blue_tide_line_no: int | None


class BlueTideLine(BaseModel):
    po_no: str = Field(min_length=1, max_length=32)
    line_no: int = Field(gt=0)


def _order(session: Session, order_id: int, *, lock: bool = False) -> ManualPurchaseOrder:
    statement = select(ManualPurchaseOrder).where(ManualPurchaseOrder.id == order_id)
    if lock:
        statement = statement.with_for_update()
    order = session.scalar(statement)
    if order is None:
        raise HTTPException(status_code=404, detail="Phone order not found.")
    return order


def _require_open(order: ManualPurchaseOrder) -> None:
    if order.status != "OPEN":
        raise HTTPException(status_code=409, detail="Only open phone orders can be changed.")


def _apply_order_data(
    session: Session, order: ManualPurchaseOrder, payload: ManualOrderInput
) -> None:
    item_code = payload.item_code.strip().upper()
    vendor_code = payload.vendor_code.strip().upper()
    item = session.get(Item, item_code)
    if item is None:
        raise HTTPException(status_code=404, detail="SKU not found.")
    if item.storage != "FROZEN" or item_code.startswith("ZZ") or item_code in DANA_CONFIRMED_DISCONTINUED:
        raise HTTPException(status_code=422, detail="The SKU is outside the frozen purchasing plan.")
    if session.get(Vendor, vendor_code) is None:
        raise HTTPException(status_code=404, detail="Vendor not found.")

    order.item_code = item_code
    order.vendor_code = vendor_code
    order.qty_ordered = payload.qty_ordered
    order.uom = item.sell_uom
    order.order_date = payload.order_date
    order.expected_date = payload.expected_date


def _save(session: Session, order: ManualPurchaseOrder) -> ManualOrderResponse:
    session.add(order)
    session.flush()
    response = ManualOrderResponse.model_validate(order)
    session.commit()
    return response


@router.post("", response_model=ManualOrderResponse, status_code=201)
def create_manual_order(payload: ManualOrderInput, session: Database) -> ManualOrderResponse:
    order = ManualPurchaseOrder(status="OPEN")
    _apply_order_data(session, order, payload)
    return _save(session, order)


@router.get("", response_model=list[ManualOrderResponse])
def list_manual_orders(
    session: Database,
    item_code: Annotated[str | None, Query(max_length=32)] = None,
    status: OrderStatus | None = None,
) -> list[ManualOrderResponse]:
    query = select(ManualPurchaseOrder).order_by(
        ManualPurchaseOrder.order_date.desc(), ManualPurchaseOrder.id.desc()
    )
    if item_code is not None:
        query = query.where(ManualPurchaseOrder.item_code == item_code.strip().upper())
    if status is not None:
        query = query.where(ManualPurchaseOrder.status == status)
    return [ManualOrderResponse.model_validate(order) for order in session.scalars(query)]


@router.get("/{order_id}", response_model=ManualOrderResponse)
def get_manual_order(order_id: int, session: Database) -> ManualOrderResponse:
    return ManualOrderResponse.model_validate(_order(session, order_id))


@router.put("/{order_id}", response_model=ManualOrderResponse)
def update_manual_order(
    order_id: int, payload: ManualOrderInput, session: Database
) -> ManualOrderResponse:
    order = _order(session, order_id, lock=True)
    _require_open(order)
    _apply_order_data(session, order, payload)
    return _save(session, order)


@router.post("/{order_id}/cancel", response_model=ManualOrderResponse)
def cancel_manual_order(order_id: int, session: Database) -> ManualOrderResponse:
    order = _order(session, order_id, lock=True)
    if order.status == "CANCELLED":
        return ManualOrderResponse.model_validate(order)
    _require_open(order)
    order.status = "CANCELLED"
    return _save(session, order)


class ReconciliationCandidate(BlueTideLine):
    model_config = ConfigDict(from_attributes=True)

    vendor_code: str
    qty_ordered: Decimal
    uom: str
    order_date: date
    expected_date: date
    status: str


@router.get("/{order_id}/matches", response_model=list[ReconciliationCandidate])
def list_reconciliation_candidates(order_id: int, session: Database) -> list[ReconciliationCandidate]:
    order = _order(session, order_id)
    if order.status != "OPEN":
        return []
    item = session.get(Item, order.item_code)
    case_weight = case_weight_in_pounds(item.pack_size)
    candidates = unclaimed_blue_tide_lines(
        session, {order.item_code}, earliest_order_date=order.order_date,
        planning_date=PLANNING_DATE,
    )
    return [
        ReconciliationCandidate.model_validate(line)
        for line in candidates
        if matches_blue_tide_line(
            order, line, selling_unit=item.sell_uom, case_weight=case_weight,
            planning_date=PLANNING_DATE,
        )
    ]


@router.post("/{order_id}/reconcile", response_model=ManualOrderResponse)
def reconcile_manual_order(
    order_id: int, payload: BlueTideLine, session: Database
) -> ManualOrderResponse:
    order = _order(session, order_id, lock=True)
    po_no = payload.po_no.strip().upper()
    if order.status == "RECONCILED" and (order.blue_tide_po_no, order.blue_tide_line_no) == (
        po_no, payload.line_no
    ):
        return ManualOrderResponse.model_validate(order)
    _require_open(order)
    po = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.po_no == po_no, PurchaseOrder.line_no == payload.line_no)
        .with_for_update()
    )
    if po is None:
        raise HTTPException(status_code=404, detail="BlueTide purchase order line not found.")
    item = session.get(Item, order.item_code)
    if not matches_blue_tide_line(
        order, po, selling_unit=item.sell_uom, case_weight=case_weight_in_pounds(item.pack_size),
        planning_date=PLANNING_DATE,
    ):
        raise HTTPException(
            status_code=409,
            detail="The BlueTide line is not eligible or its SKU and ordered quantity do not match.",
        )
    claim = session.scalar(
        select(ManualPurchaseOrder.id).where(
            ManualPurchaseOrder.blue_tide_po_no == po_no,
            ManualPurchaseOrder.blue_tide_line_no == payload.line_no,
        )
    )
    if claim is not None:
        raise HTTPException(status_code=409, detail="That BlueTide line is already linked to a phone order.")

    order.status = "RECONCILED"
    order.blue_tide_po_no = po_no
    order.blue_tide_line_no = payload.line_no
    return _save(session, order)

