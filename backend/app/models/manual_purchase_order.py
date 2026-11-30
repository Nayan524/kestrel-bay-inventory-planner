from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, ForeignKeyConstraint, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ManualPurchaseOrder(Base):
    __tablename__ = "manual_purchase_orders"
    __table_args__ = (
        CheckConstraint("qty_ordered > 0", name="ck_manual_po_qty_positive"),
        CheckConstraint("uom IN ('CS', 'LB')", name="ck_manual_po_uom_allowed"),
        CheckConstraint("expected_date >= order_date", name="ck_manual_po_eta_after_order"),
        CheckConstraint(
            "status IN ('OPEN', 'CANCELLED', 'RECONCILED')", name="ck_manual_po_status_allowed"
        ),
        CheckConstraint(
            "(status = 'RECONCILED' AND blue_tide_po_no IS NOT NULL AND blue_tide_line_no IS NOT NULL) "
            "OR (status <> 'RECONCILED' AND blue_tide_po_no IS NULL AND blue_tide_line_no IS NULL)",
            name="ck_manual_po_reconciliation_fields",
        ),
        ForeignKeyConstraint(
            ("blue_tide_po_no", "blue_tide_line_no"),
            ("purchase_orders.po_no", "purchase_orders.line_no"),
            name="fk_manual_po_blue_tide_line",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("blue_tide_po_no", "blue_tide_line_no", name="uq_manual_po_blue_tide_line"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_code: Mapped[str] = mapped_column(
        String(32), ForeignKey("items.item_code", name="fk_manual_po_item_code", ondelete="RESTRICT")
    )
    vendor_code: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("vendors.vendor_code", name="fk_manual_po_vendor_code", ondelete="RESTRICT"),
    )
    qty_ordered: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    uom: Mapped[str] = mapped_column(String(2))
    order_date: Mapped[date] = mapped_column(Date)
    expected_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="OPEN", server_default="OPEN")
    blue_tide_po_no: Mapped[str | None] = mapped_column(String(32))
    blue_tide_line_no: Mapped[int | None] = mapped_column(Integer)

