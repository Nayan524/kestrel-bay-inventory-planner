from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint(
            "btrim(po_no) <> ''", name="ck_purchase_orders_po_no_nonblank"
        ),
        CheckConstraint("line_no > 0", name="ck_purchase_orders_line_no_positive"),
        CheckConstraint(
            "expected_date >= order_date",
            name="ck_purchase_orders_expected_on_or_after_order",
        ),
        CheckConstraint(
            "confirmed_arrival_date >= order_date",
            name="ck_purchase_orders_confirmed_on_or_after_order",
        ),
        CheckConstraint(
            "qty_ordered > 0", name="ck_purchase_orders_qty_ordered_positive"
        ),
        CheckConstraint(
            "qty_received >= 0", name="ck_purchase_orders_qty_received_nonnegative"
        ),
        CheckConstraint("uom IN ('CS', 'LB')", name="ck_purchase_orders_uom_allowed"),
        CheckConstraint(
            "unit_cost >= 0", name="ck_purchase_orders_unit_cost_nonnegative"
        ),
        CheckConstraint(
            "status IN ('OPEN', 'RECEIVED', 'CLOSED', 'CANCELLED')",
            name="ck_purchase_orders_status_allowed",
        ),
        CheckConstraint(
            "btrim(incoterms) <> ''", name="ck_purchase_orders_incoterms_nonblank"
        ),
        CheckConstraint(
            "btrim(buyer) <> ''", name="ck_purchase_orders_buyer_nonblank"
        ),
    )

    po_no: Mapped[str] = mapped_column(String(32), primary_key=True)
    line_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    vendor_code: Mapped[str] = mapped_column(
        String(32),
        ForeignKey(
            "vendors.vendor_code",
            name="fk_purchase_orders_vendor_code",
            ondelete="RESTRICT",
        ),
    )
    item_code: Mapped[str] = mapped_column(
        String(32),
        ForeignKey(
            "items.item_code", name="fk_purchase_orders_item_code", ondelete="RESTRICT"
        ),
    )
    order_date: Mapped[date] = mapped_column(Date)
    expected_date: Mapped[date] = mapped_column(Date)
    qty_ordered: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    qty_received: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    uom: Mapped[str] = mapped_column(String(2))
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(16))
    incoterms: Mapped[str] = mapped_column(Text)
    container_no: Mapped[str | None] = mapped_column(Text)
    buyer: Mapped[str] = mapped_column(Text)
    confirmed_arrival_date: Mapped[date | None] = mapped_column(Date)
