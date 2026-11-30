from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.repositories.purchasing import PurchasingData, PurchasingItemData
from app.services.daily_demand import DailyDemandSchedule, calculate_daily_demand
from app.services.demand_forecast import DemandForecast, forecast_weekly_demand
from app.services.incoming_purchase_orders import (
    ArrivalBasis,
    IncomingPurchaseOrders,
    calculate_incoming_purchase_orders,
)
from app.services.new_order_arrival import NewOrderArrival, calculate_new_order_arrivals
from app.services.purchase_quantity import (
    PurchaseQuantityRecommendation,
    calculate_purchase_quantities,
)
from app.services.purchasing_urgency import UrgencyClassification, classify_purchasing_urgency
from app.services.safety_stock import SafetyBufferPolicy, SafetyStock, calculate_safety_stock
from app.services.sellable_inventory import SellableInventory, calculate_sellable_inventory
from app.services.stockout_projection import StockoutProjection, simulate_stockouts

PLANNING_DATE = date(2026, 11, 16)
HISTORY_START = date(2025, 11, 1)
MIN_PROJECTION_WEEKS = 13
DEFAULT_COVERAGE_DAYS = 7


@dataclass(frozen=True)
class OverduePoShortage:
    shortage_date: date
    shortage_quantity: Decimal
    overdue_quantity: Decimal


@dataclass(frozen=True)
class SkuRecommendation:
    source: PurchasingItemData
    inventory: SellableInventory
    forecast: DemandForecast
    demand: DailyDemandSchedule
    incoming: IncomingPurchaseOrders
    arrival: NewOrderArrival
    safety_stock: SafetyStock
    projection: StockoutProjection
    purchase: PurchaseQuantityRecommendation
    urgency: UrgencyClassification
    overdue_po_shortage: OverduePoShortage | None = None


def find_overdue_po_shortage(
    projection: StockoutProjection, incoming: IncomingPurchaseOrders
) -> OverduePoShortage | None:
    if projection.projected_stockout_date is None:
        return None
    day = next(day for day in projection.days if day.day == projection.projected_stockout_date)
    shortage = day.ending_backlog + (day.lost_sales or Decimal(0))
    overdue = sum(
        (receipt.normalized_quantity or Decimal(0) for receipt in incoming.receipts
         if receipt.arrival_basis in (ArrivalBasis.OVERDUE_UNCONFIRMED, ArrivalBasis.PAST_CONFIRMED_DATE)),
        Decimal(0),
    )
    if overdue >= shortage > 0:
        return OverduePoShortage(day.day, shortage, overdue)
    return None


def build_purchasing_plan(
    data: PurchasingData,
    *,
    coverage_days: int = DEFAULT_COVERAGE_DAYS,
    buffer_policy: SafetyBufferPolicy | None = None,
    confirmed_arrivals: Mapping[tuple[str, int], date] | None = None,
) -> dict[str, SkuRecommendation]:
    policy = buffer_policy if buffer_policy is not None else SafetyBufferPolicy()
    arrivals = calculate_new_order_arrivals(data)
    first_week = data.planning_date - timedelta(days=data.planning_date.weekday())
    horizon = first_week + timedelta(weeks=MIN_PROJECTION_WEEKS, days=-1)
    for sku, arrival in arrivals.items():
        if arrival.arrival_date is not None:
            buffer_days = policy.days_for(data.by_sku[sku].default_vendor)
            last_day = arrival.arrival_date + timedelta(days=max(coverage_days - 1, buffer_days))
            horizon = max(horizon, last_day)
    forecast_weeks = (horizon - first_week).days // 7 + 1

    inventory = calculate_sellable_inventory(data)
    forecast = forecast_weekly_demand(data, forecast_weeks=forecast_weeks)
    demand = calculate_daily_demand(data, forecast)
    incoming = calculate_incoming_purchase_orders(data, confirmed_arrivals=confirmed_arrivals)
    safety = calculate_safety_stock(data, arrivals, forecast, policy=policy)
    projection = simulate_stockouts(
        planning_date=data.planning_date,
        projection_end=horizon,
        sellable_inventory=inventory,
        daily_demand=demand,
        incoming_orders=incoming,
    )
    purchases = calculate_purchase_quantities(
        projection, arrivals, safety, coverage_days=coverage_days
    )
    eligibility_review_skus = {
        sku for sku, group in data.by_sku.items()
        if group.eligibility is not None and group.eligibility.requires_review
    }
    urgency = classify_purchasing_urgency(
        projection, arrivals, purchases, eligibility_review_skus=eligibility_review_skus
    )
    return {
        sku: SkuRecommendation(
            group, inventory[sku], forecast[sku], demand[sku], incoming[sku],
            arrivals[sku], safety[sku], projection[sku], purchases[sku], urgency[sku],
            find_overdue_po_shortage(projection[sku], incoming[sku]),
        )
        for sku, group in data.by_sku.items()
    }

