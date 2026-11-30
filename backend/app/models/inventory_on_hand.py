from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InventoryOnHand(Base):
    __tablename__ = "inventory_on_hand"
    __table_args__ = (
        CheckConstraint(
            "btrim(description) <> ''", name="ck_inventory_on_hand_description_nonblank"
        ),
        CheckConstraint(
            "btrim(location) <> ''", name="ck_inventory_on_hand_location_nonblank"
        ),
        CheckConstraint(
            "btrim(lot_no) <> ''", name="ck_inventory_on_hand_lot_no_nonblank"
        ),
        CheckConstraint(
            "uom IN ('CS', 'LB')", name="ck_inventory_on_hand_uom_allowed"
        ),
        CheckConstraint(
            "expiry_date >= pack_date", name="ck_inventory_on_hand_expiry_after_pack"
        ),
        CheckConstraint(
            "received_date <= snapshot_date",
            name="ck_inventory_on_hand_received_by_snapshot",
        ),
        CheckConstraint(
            "unit_cost >= 0", name="ck_inventory_on_hand_unit_cost_nonnegative"
        ),
    )

    snapshot_date: Mapped[date] = mapped_column(Date, primary_key=True)
    item_code: Mapped[str] = mapped_column(
        String(32),
        ForeignKey(
            "items.item_code", name="fk_inventory_on_hand_item_code", ondelete="RESTRICT"
        ),
        primary_key=True,
    )
    description: Mapped[str] = mapped_column(Text)
    location: Mapped[str] = mapped_column(Text, primary_key=True)
    lot_no: Mapped[str] = mapped_column(Text, primary_key=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    uom: Mapped[str] = mapped_column(String(2))
    pack_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    received_date: Mapped[date | None] = mapped_column(Date)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    vendor_lot_ref: Mapped[str | None] = mapped_column(Text)
