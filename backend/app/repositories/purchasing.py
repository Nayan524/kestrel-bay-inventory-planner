from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.inventory_on_hand import InventoryOnHand
from app.models.item import Item
from app.models.manual_purchase_order import ManualPurchaseOrder
from app.models.purchase_order import PurchaseOrder
from app.models.sales_line import SalesLine
from app.models.vendor import Vendor
from app.services.sku_eligibility import (
    DANA_CONFIRMED_DISCONTINUED,
    DEFAULT_INACTIVITY_DAYS,
    SkuEligibility,
    assess_sku_eligibility,
    is_qualifying_shipment,
)


@dataclass(frozen=True)
class SalesRecord:
    line: SalesLine
    customer_type: str


@dataclass(frozen=True)
class IncomingPurchaseOrder:
    line: PurchaseOrder | ManualPurchaseOrder
    vendor: Vendor

    @property
    def manual(self) -> bool:
        return isinstance(self.line, ManualPurchaseOrder)

    @property
    def po_no(self) -> str:
        if isinstance(self.line, ManualPurchaseOrder):
            return f"PHONE-{self.line.id}"
        return self.line.po_no

    @property
    def line_no(self) -> int | None:
        if isinstance(self.line, ManualPurchaseOrder):
            return None
        return self.line.line_no

    @property
    def qty_received(self) -> Decimal:
        if isinstance(self.line, ManualPurchaseOrder):
            return Decimal(0)
        return self.line.qty_received


@dataclass
class PurchasingItemData:
    item: Item
    default_vendor: Vendor
    inventory_lots: list[InventoryOnHand] = field(default_factory=list)
    invoiced_sales: list[SalesRecord] = field(default_factory=list)
    open_commitments: list[SalesRecord] = field(default_factory=list)
    open_purchase_orders: list[IncomingPurchaseOrder] = field(default_factory=list)
    eligibility: SkuEligibility | None = None
    blue_tide_match_candidates: list[PurchaseOrder] = field(default_factory=list)


@dataclass(frozen=True)
class PurchasingData:
    planning_date: date
    history_start: date
    inventory_snapshot_date: date | None
    by_sku: dict[str, PurchasingItemData]


def unclaimed_blue_tide_lines(
    session: Session, item_codes: Collection[str], *, earliest_order_date: date, planning_date: date
) -> list[PurchaseOrder]:
    claimed = (
        select(ManualPurchaseOrder.id)
        .where(
            ManualPurchaseOrder.blue_tide_po_no == PurchaseOrder.po_no,
            ManualPurchaseOrder.blue_tide_line_no == PurchaseOrder.line_no,
        )
        .exists()
    )
    candidates = (
        select(PurchaseOrder)
        .where(
            PurchaseOrder.item_code.in_(item_codes),
            PurchaseOrder.order_date.between(earliest_order_date, planning_date),
            PurchaseOrder.status != "CANCELLED",
            ~claimed,
        )
        .order_by(PurchaseOrder.order_date, PurchaseOrder.po_no, PurchaseOrder.line_no)
    )
    return list(session.scalars(candidates))


def load_purchasing_data(
    session: Session, *, planning_date: date, history_start: date,
    inactivity_days: int = DEFAULT_INACTIVITY_DAYS,
) -> PurchasingData:
    """Load source records for purchasing without aggregating their quantities."""
    if history_start > planning_date:
        raise ValueError("history_start must be on or before planning_date")

    if inactivity_days < 1:
        raise ValueError("inactivity_days must be positive")
    item_query = (
        select(Item, Vendor)
        .join(Vendor, Item.vendor_code == Vendor.vendor_code)
        .where(
            Item.storage == "FROZEN",
            Item.item_code.not_in(DANA_CONFIRMED_DISCONTINUED),
            ~Item.item_code.startswith("ZZ"),
        )
        .order_by(Item.item_code)
    )
    by_sku = {
        item.item_code: PurchasingItemData(item=item, default_vendor=vendor)
        for item, vendor in session.execute(item_query)
    }
    snapshot_date = session.scalar(
        select(func.max(InventoryOnHand.snapshot_date)).where(
            InventoryOnHand.snapshot_date <= planning_date
        )
    )
    data = PurchasingData(
        planning_date=planning_date,
        history_start=history_start,
        inventory_snapshot_date=snapshot_date,
        by_sku=by_sku,
    )
    if not by_sku:
        return data

    item_codes = list(by_sku)
    if snapshot_date is not None:
        inventory_query = (
            select(InventoryOnHand)
            .where(
                InventoryOnHand.snapshot_date == snapshot_date,
                InventoryOnHand.item_code.in_(item_codes),
            )
            .order_by(InventoryOnHand.item_code, InventoryOnHand.location, InventoryOnHand.lot_no)
        )
        for lot in session.scalars(inventory_query):
            by_sku[lot.item_code].inventory_lots.append(lot)

    sales_query = (
        select(SalesLine, Customer.customer_type)
        .join(Customer, SalesLine.customer_code == Customer.customer_code)
        .where(
            SalesLine.item_code.in_(item_codes),
            SalesLine.order_date <= planning_date,
            or_(
                SalesLine.status == "OPEN",
                and_(
                    SalesLine.status == "INVOICED",
                    SalesLine.ship_date.between(history_start, planning_date),
                ),
            ),
        )
        .order_by(SalesLine.item_code, SalesLine.ship_date, SalesLine.order_no, SalesLine.line_no)
    )
    for line, customer_type in session.execute(sales_query):
        group = by_sku[line.item_code]
        record = SalesRecord(line=line, customer_type=customer_type)
        if line.status == "OPEN":
            group.open_commitments.append(record)
        else:
            group.invoiced_sales.append(record)

    for sku, group in by_sku.items():
        last_ship_date = max(
            (record.line.ship_date for record in group.invoiced_sales
             if is_qualifying_shipment(record.line, record.customer_type)),
            default=None,
        )
        group.eligibility = assess_sku_eligibility(
            sku, group.item.status, last_ship_date, planning_date,
            inactivity_days=inactivity_days,
        )

    purchase_order_query = (
        select(PurchaseOrder, Vendor)
        .join(Vendor, PurchaseOrder.vendor_code == Vendor.vendor_code)
        .where(
            PurchaseOrder.item_code.in_(item_codes),
            PurchaseOrder.status == "OPEN",
            PurchaseOrder.order_date <= planning_date,
            PurchaseOrder.qty_ordered > PurchaseOrder.qty_received,
        )
        .order_by(
            PurchaseOrder.item_code,
            PurchaseOrder.expected_date,
            PurchaseOrder.po_no,
            PurchaseOrder.line_no,
        )
    )
    for line, vendor in session.execute(purchase_order_query):
        by_sku[line.item_code].open_purchase_orders.append(
            IncomingPurchaseOrder(line=line, vendor=vendor)
        )

    manual_orders = (
        select(ManualPurchaseOrder, Vendor)
        .join(Vendor, ManualPurchaseOrder.vendor_code == Vendor.vendor_code)
        .where(
            ManualPurchaseOrder.item_code.in_(item_codes),
            ManualPurchaseOrder.status == "OPEN",
            ManualPurchaseOrder.order_date <= planning_date,
        )
        .order_by(ManualPurchaseOrder.item_code, ManualPurchaseOrder.expected_date, ManualPurchaseOrder.id)
    )
    phone_orders = list(session.execute(manual_orders))
    for order, vendor in phone_orders:
        by_sku[order.item_code].open_purchase_orders.append(IncomingPurchaseOrder(order, vendor))

    if phone_orders:
        for line in unclaimed_blue_tide_lines(
            session,
            {order.item_code for order, _ in phone_orders},
            earliest_order_date=min(order.order_date for order, _ in phone_orders),
            planning_date=planning_date,
        ):
            by_sku[line.item_code].blue_tide_match_candidates.append(line)

    return data
