from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint(
            "item_code <> '' AND item_code = upper(btrim(item_code))",
            name="ck_items_item_code_normalized",
        ),
        CheckConstraint(
            "btrim(description) <> ''", name="ck_items_description_nonblank"
        ),
        CheckConstraint(
            "btrim(category) <> ''", name="ck_items_category_nonblank"
        ),
        CheckConstraint(
            "storage IN ('FROZEN', 'FRESH')", name="ck_items_storage_allowed"
        ),
        CheckConstraint(
            "sell_uom IN ('CS', 'LB')", name="ck_items_sell_uom_allowed"
        ),
        CheckConstraint(
            "shelf_life_months > 0", name="ck_items_shelf_life_months_positive"
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'DISCONTINUED')", name="ck_items_status_allowed"
        ),
    )

    item_code: Mapped[str] = mapped_column(String(32), primary_key=True)
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    storage: Mapped[str] = mapped_column(String(16))
    pack_size: Mapped[str | None] = mapped_column(Text)
    sell_uom: Mapped[str] = mapped_column(String(2))
    vendor_code: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("vendors.vendor_code", name="fk_items_vendor_code", ondelete="RESTRICT"),
    )
    shelf_life_months: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str | None] = mapped_column(String(16))
    upc: Mapped[str | None] = mapped_column(Text)
    default_bin: Mapped[str | None] = mapped_column(Text)
    created_date: Mapped[date] = mapped_column(Date)
