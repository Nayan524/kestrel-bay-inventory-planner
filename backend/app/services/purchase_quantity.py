from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from app.services.new_order_arrival import NewOrderArrival
from app.services.safety_stock import SafetyStock
from app.services.stockout_projection import ROUNDING_RESIDUE, StockoutProjection

ZERO = Decimal(0)


@dataclass(frozen=True)
class PreArrivalShortage:
    first_shortage_date: date
    known_lost_sales: Decimal
    known_backlog_at_arrival: Decimal


@dataclass(frozen=True)
class PurchaseQuantityRecommendation:
    selling_unit: str
    coverage_start: date | None
    coverage_end: date | None
    quantity: Decimal | None
    pre_arrival_shortage: PreArrivalShortage | None
    requires_review: bool
    peak_shortage: Decimal | None = None
    closing_requirement: Decimal | None = None


def _recommend_for_sku(
    projection: StockoutProjection,
    arrival_date: date | None,
    safety_stock: SafetyStock,
    coverage_days: int,
) -> PurchaseQuantityRecommendation:
    if arrival_date is None:
        return PurchaseQuantityRecommendation(
            projection.selling_unit, None, None, None, None, True
        )

    coverage_end = arrival_date + timedelta(days=coverage_days - 1)
    before_arrival = [day for day in projection.days if day.day < arrival_date]
    coverage = [
        day for day in projection.days if arrival_date <= day.day <= coverage_end
    ]

    pre_arrival_shortage = None
    first_shortage = projection.projected_stockout_date
    if first_shortage is not None and first_shortage < arrival_date:
        pre_arrival_shortage = PreArrivalShortage(
            first_shortage_date=first_shortage,
            known_lost_sales=sum((day.lost_sales or ZERO for day in before_arrival), ZERO),
            known_backlog_at_arrival=before_arrival[-1].ending_backlog,
        )

    if (
        safety_stock.quantity is None
        or len(coverage) != coverage_days
        or any(not day.demand_complete for day in before_arrival + coverage)
    ):
        return PurchaseQuantityRecommendation(
            projection.selling_unit,
            arrival_date,
            coverage_end,
            None,
            pre_arrival_shortage,
            True,
        )

    lost_sales = ZERO
    peak_shortage = ZERO
    for day in coverage:
        # An arrival-day receipt could have filled these losses and the current backlog.
        lost_sales += day.lost_sales or ZERO
        peak_shortage = max(peak_shortage, lost_sales + day.ending_backlog)

    last_day = coverage[-1]
    closing_requirement = (
        safety_stock.quantity + lost_sales + last_day.ending_backlog - last_day.ending_quantity
    )
    quantity = max(peak_shortage, closing_requirement)
    if projection.selling_unit == "CS":
        quantity = max(ZERO, quantity - ROUNDING_RESIDUE).to_integral_value(
            rounding=ROUND_CEILING
        )

    return PurchaseQuantityRecommendation(
        selling_unit=projection.selling_unit,
        coverage_start=arrival_date,
        coverage_end=coverage_end,
        quantity=quantity,
        pre_arrival_shortage=pre_arrival_shortage,
        requires_review=projection.requires_review,
        peak_shortage=peak_shortage,
        closing_requirement=closing_requirement,
    )


def calculate_purchase_quantities(
    projections: Mapping[str, StockoutProjection],
    arrivals: Mapping[str, NewOrderArrival],
    safety_stock: Mapping[str, SafetyStock],
    *,
    coverage_days: int = 7,
) -> dict[str, PurchaseQuantityRecommendation]:
    """Size an arrival-day receipt against projected demand and closing safety stock."""
    if coverage_days < 1:
        raise ValueError("coverage_days must be positive")

    recommendations = {}
    for sku, projection in projections.items():
        buffer = safety_stock[sku]
        if buffer.selling_unit != projection.selling_unit:
            raise ValueError(f"Safety stock selling unit does not match item {sku}")
        recommendations[sku] = _recommend_for_sku(
            projection, arrivals[sku].arrival_date, buffer, coverage_days
        )
    return recommendations

