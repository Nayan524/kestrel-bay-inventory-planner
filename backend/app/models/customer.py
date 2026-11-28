from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(
            "customer_code <> '' AND customer_code = upper(btrim(customer_code))",
            name="ck_customers_customer_code_normalized",
        ),
        CheckConstraint(
            "btrim(customer_name) <> ''", name="ck_customers_customer_name_nonblank"
        ),
        CheckConstraint(
            "customer_type IN ('RESTAURANT', 'GROCERY', 'CRUISE', 'INTERNAL')",
            name="ck_customers_customer_type_allowed",
        ),
        CheckConstraint("btrim(city) <> ''", name="ck_customers_city_nonblank"),
        CheckConstraint("state ~ '^[A-Z]{2}$'", name="ck_customers_state_format"),
        CheckConstraint(
            "credit_limit >= 0", name="ck_customers_credit_limit_nonnegative"
        ),
        CheckConstraint(
            "btrim(delivery_route) <> ''", name="ck_customers_delivery_route_nonblank"
        ),
    )

    customer_code: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_name: Mapped[str] = mapped_column(Text)
    customer_type: Mapped[str] = mapped_column(String(16))
    salesperson: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(2))
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    payment_terms: Mapped[str | None] = mapped_column(Text)
    delivery_route: Mapped[str] = mapped_column(Text)
    tax_id: Mapped[str] = mapped_column(Text)
    created_date: Mapped[date] = mapped_column(Date)
