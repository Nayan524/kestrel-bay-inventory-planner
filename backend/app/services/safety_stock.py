from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from app.models.vendor import Vendor
from app.repositories.purchasing import PurchasingData
from app.services.demand_forecast import DemandForecast
from app.services.new_order_arrival import NewOrderArrival

ALASKA_AND_MAINE_VENDORS = frozenset({"ASP", "DLC"})


@dataclass(frozen=True)
class SafetyBufferPolicy:
    domestic_days: int = 0
    canada_days: int = 7
    overseas_days: int = 14
    vendor_overrides: Mapping[str, int] = field(default_factory=dict)
    alaska_maine_days: int = 7

    def days_for(self, vendor: Vendor) -> int:
        country = vendor.country.strip().upper()
        default = {
            "USA": self.domestic_days,
            "CANADA": self.canada_days,
        }.get(country, self.overseas_days)
        if vendor.vendor_code in ALASKA_AND_MAINE_VENDORS:
            default = self.alaska_maine_days
        days = self.vendor_overrides.get(vendor.vendor_code, default)
        if days < 0:
            raise ValueError(f"Safety buffer days cannot be negative for {vendor.vendor_code}")
        return days


@dataclass(frozen=True)
class SafetyStock:
    selling_unit: str
    buffer_days: int
    window_start: date | None
    window_end: date | None
    quantity: Decimal | None
    missing_forecast_weeks: tuple[date, ...] = ()

    @property
    def requires_review(self) -> bool:
        return self.quantity is None


def _calculate_buffer(
    selling_unit: str,
    buffer_days: int,
    arrival_date: date | None,
    forecast: DemandForecast | None,
) -> SafetyStock:
    if buffer_days == 0 or arrival_date is None:
        quantity = Decimal(0) if buffer_days == 0 else None
        return SafetyStock(selling_unit, buffer_days, None, None, quantity)

    window_start = arrival_date + timedelta(days=1)
    window_end = arrival_date + timedelta(days=buffer_days)
    covered_days: Counter[date] = Counter()
    for offset in range(buffer_days):
        day = window_start + timedelta(days=offset)
        covered_days[day - timedelta(days=day.weekday())] += 1

    if forecast is not None and forecast.selling_unit != selling_unit:
        raise ValueError("Safety stock forecast must use the SKU's selling unit")
    weekly_quantities = (
        {week.week_start: week.quantity for week in forecast.weeks}
        if forecast is not None
        else {}
    )
    missing_weeks = []
    quantity = Decimal(0)
    for week, days in covered_days.items():
        forecast_quantity = weekly_quantities.get(week)
        if forecast_quantity is None:
            missing_weeks.append(week)
        else:
            quantity += forecast_quantity * days / 7

    return SafetyStock(
        selling_unit=selling_unit,
        buffer_days=buffer_days,
        window_start=window_start,
        window_end=window_end,
        quantity=None if missing_weeks else quantity,
        missing_forecast_weeks=tuple(missing_weeks),
    )


def calculate_safety_stock(
    data: PurchasingData,
    arrivals: Mapping[str, NewOrderArrival],
    forecasts: Mapping[str, DemandForecast],
    *,
    policy: SafetyBufferPolicy | None = None,
) -> dict[str, SafetyStock]:
    """Size the buffer from the forecast immediately after the new-order arrival."""
    policy = policy if policy is not None else SafetyBufferPolicy()
    return {
        sku: _calculate_buffer(
            selling_unit=group.item.sell_uom,
            buffer_days=policy.days_for(group.default_vendor),
            arrival_date=arrivals[sku].arrival_date,
            forecast=forecasts.get(sku),
        )
        for sku, group in data.by_sku.items()
    }

