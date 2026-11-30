from dataclasses import dataclass
from datetime import date, timedelta

from app.repositories.purchasing import PurchasingData
from app.services.incoming_purchase_orders import effective_vendor_lead_time_days


@dataclass(frozen=True)
class NewOrderArrival:
    vendor_code: str
    lead_time_days: int | None
    arrival_date: date | None

    @property
    def requires_review(self) -> bool:
        return self.arrival_date is None


def calculate_new_order_arrivals(data: PurchasingData) -> dict[str, NewOrderArrival]:
    """Estimate when a new order placed on the planning date could arrive."""
    arrivals = {}
    for sku, group in data.by_sku.items():
        vendor = group.default_vendor
        lead_time = effective_vendor_lead_time_days(vendor)
        arrival_date = (
            data.planning_date + timedelta(days=lead_time)
            if lead_time is not None
            else None
        )
        arrivals[sku] = NewOrderArrival(
            vendor_code=vendor.vendor_code,
            lead_time_days=lead_time,
            arrival_date=arrival_date,
        )
    return arrivals
