from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SalesLine(Base):
    __tablename__ = "sales_lines"
    __table_args__ = (
        CheckConstraint("btrim(order_no) <> ''", name="ck_sales_lines_order_no_nonblank"),
        CheckConstraint("line_no > 0", name="ck_sales_lines_line_no_positive"),
        CheckConstraint(
            "ship_date >= order_date", name="ck_sales_lines_ship_on_or_after_order"
        ),
        CheckConstraint(
            "btrim(customer_name) <> ''", name="ck_sales_lines_customer_name_nonblank"
        ),
        CheckConstraint(
            "btrim(item_description) <> ''",
            name="ck_sales_lines_item_description_nonblank",
        ),
        CheckConstraint("uom IN ('CS', 'LB')", name="ck_sales_lines_uom_allowed"),
        CheckConstraint("unit_price >= 0", name="ck_sales_lines_unit_price_nonnegative"),
        CheckConstraint(
            "status IN ('INVOICED', 'OPEN', 'CANCELLED')",
            name="ck_sales_lines_status_allowed",
        ),
    )

    order_no: Mapped[str] = mapped_column(String(32), primary_key=True)
    line_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_date: Mapped[date] = mapped_column(Date)
    ship_date: Mapped[date] = mapped_column(Date)
    customer_code: Mapped[str] = mapped_column(
        String(32),
        ForeignKey(
            "customers.customer_code", name="fk_sales_lines_customer_code", ondelete="RESTRICT"
        ),
    )
    customer_name: Mapped[str] = mapped_column(Text)
    item_code: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("items.item_code", name="fk_sales_lines_item_code", ondelete="RESTRICT"),
    )
    item_description: Mapped[str] = mapped_column(Text)
    qty: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    uom: Mapped[str] = mapped_column(String(2))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    ext_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(16))
    salesperson: Mapped[str | None] = mapped_column(Text)
