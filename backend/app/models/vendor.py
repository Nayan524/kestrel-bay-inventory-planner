from sqlalchemy import CheckConstraint, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Vendor(Base):
    __tablename__ = "vendors"
    __table_args__ = (
        CheckConstraint(
            "vendor_code <> '' AND vendor_code = upper(btrim(vendor_code))",
            name="ck_vendors_vendor_code_normalized",
        ),
        CheckConstraint(
            "btrim(vendor_name) <> ''", name="ck_vendors_vendor_name_nonblank"
        ),
        CheckConstraint(
            "btrim(country) <> ''", name="ck_vendors_country_nonblank"
        ),
        CheckConstraint(
            "planning_lead_time_days > 0",
            name="ck_vendors_planning_lead_time_positive",
        ),
        CheckConstraint(
            "currency ~ '^[A-Z]{3}$'", name="ck_vendors_currency_format"
        ),
    )

    vendor_code: Mapped[str] = mapped_column(String(32), primary_key=True)
    vendor_name: Mapped[str] = mapped_column(Text)
    country: Mapped[str] = mapped_column(Text)
    lead_time_raw: Mapped[str | None] = mapped_column(Text)
    planning_lead_time_days: Mapped[int | None] = mapped_column(Integer)
    payment_terms: Mapped[str | None] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3))
    contact_email: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
