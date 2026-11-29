from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from dateutil.relativedelta import relativedelta

from app.repositories.purchasing import PurchasingData, PurchasingItemData
from app.services.daily_demand import calculate_daily_demand
from app.services.demand_forecast import DemandForecast, Season, forecast_weekly_demand
from app.services.inventory_coverage import (
    InventoryCoverage,
    project_opening_inventory,
    summarize_inventory_coverage,
)
from app.services.sellable_inventory import (
    REVIEW_STATUSES,
    SELLABLE_LOCATIONS,
    LotStatus,
    SellableInventory,
    calculate_sellable_inventory,
    case_weight_in_pounds,
    minimum_sellable_expiry,
    normalize_quantity,
)
from app.services.sku_eligibility import SkuEligibility
from app.services.stockout_projection import ROUNDING_RESIDUE, StockoutProjection

DEFAULT_COVERAGE_WEEKS = 8
MAX_COVERAGE_WEEKS = 104
ZERO = Decimal(0)


@dataclass(frozen=True)
class ExcessInventoryLot:
    lot_no: str
    location: str
    expiry_date: date | None
    original_quantity: Decimal
    original_unit: str
    physical_quantity: Decimal | None
    sellable_quantity: Decimal | None
    status: LotStatus
    excess_quantity: Decimal | None
    at_risk_quantity: Decimal | None
    projected_unsellable_date: date | None


@dataclass(frozen=True)
class InventoryQuantities:
    total_physical_inventory: Decimal | None
    sellable_inventory: Decimal | None
    excess_quantity: Decimal | None
    expired_quantity: Decimal | None
    short_dated_quantity: Decimal | None
    at_risk_quantity: Decimal | None


@dataclass(frozen=True)
class ExcessInventoryItem(InventoryQuantities):
    item_code: str
    description: str
    selling_unit: str
    forecasted_weekly_demand: Decimal | None
    inventory_coverage: InventoryCoverage
    harbor: InventoryQuantities
    lots: tuple[ExcessInventoryLot, ...]
    recommended_actions: tuple[str, ...]
    data_quality_warnings: tuple[str, ...]
    eligibility: SkuEligibility | None = None


@dataclass(frozen=True)
class ExcessInventoryReport:
    planning_date: date
    inventory_snapshot_date: date | None
    coverage_weeks: int
    coverage_end: date
    projection_end: date
    items: tuple[ExcessInventoryItem, ...]


def first_unsellable_date(expiry_date: date) -> date:
    day = expiry_date - relativedelta(months=6)
    while minimum_sellable_expiry(day) <= expiry_date:
        day += timedelta(days=1)
    return day


def _totals(
    lots: tuple[ExcessInventoryLot, ...], snapshot_available: bool, projected: bool
) -> InventoryQuantities:
    if not snapshot_available:
        return InventoryQuantities(None, None, None, None, None, None)
    return InventoryQuantities(
        total_physical_inventory=sum((lot.physical_quantity or ZERO for lot in lots), ZERO),
        sellable_inventory=sum((lot.sellable_quantity or ZERO for lot in lots), ZERO),
        excess_quantity=sum((lot.excess_quantity or ZERO for lot in lots), ZERO) if projected else None,
        expired_quantity=sum(
            (lot.physical_quantity or ZERO for lot in lots if lot.status == LotStatus.EXPIRED), ZERO
        ),
        short_dated_quantity=sum(
            (lot.physical_quantity or ZERO for lot in lots
             if lot.status == LotStatus.INSUFFICIENT_SHELF_LIFE), ZERO
        ),
        at_risk_quantity=sum((lot.at_risk_quantity or ZERO for lot in lots), ZERO) if projected else None,
    )


def _actions(total: InventoryQuantities, harbor: InventoryQuantities) -> tuple[str, ...]:
    actions = []
    if total.excess_quantity:
        actions.append("Review future purchases for this SKU.")
    if total.short_dated_quantity or total.at_risk_quantity:
        actions.append("Prioritize clearance of short-dated or at-risk lots.")
    if total.expired_quantity:
        actions.append("Review disposition of expired inventory.")
    if any((harbor.excess_quantity, harbor.expired_quantity,
            harbor.short_dated_quantity, harbor.at_risk_quantity)):
        actions.append("Review the affected lots stored at Harbor Cold Storage.")
    return tuple(actions)


def _build_item(
    group: PurchasingItemData,
    inventory: SellableInventory,
    forecast: DemandForecast,
    projection: StockoutProjection,
) -> ExcessInventoryItem:
    item = group.item
    snapshot_available = inventory.quantity is not None
    incomplete = any(
        not day.demand_complete and day.available_before_demand > ROUNDING_RESIDUE
        for day in projection.days
    )
    projected = snapshot_available and not incomplete
    leftovers = {(lot.location, lot.lot_no): lot.quantity for lot in projection.lots_at_cutoff}
    aged_out = {(lot.location, lot.lot_no): lot for lot in projection.aged_out_lots}
    pack_weight = case_weight_in_pounds(item.pack_size)
    warnings = []
    if group.eligibility is not None:
        warnings.extend(group.eligibility.warnings)
    if not snapshot_available:
        warnings.append("No inventory snapshot is available.")
    if forecast.weekly_baseline is None:
        warnings.append("There is insufficient sales history for a demand baseline.")
    if forecast.unreliable_conversion_weeks:
        warnings.append("Some historical sales weeks were omitted due to unreliable unit conversions.")
    if any(week.season != Season.REGULAR and not week.seasonal_factor_estimated
           for week in forecast.weeks):
        warnings.append("Some seasonal forecast weeks use a neutral factor due to insufficient evidence.")
    if incomplete:
        warnings.append("Incomplete daily demand prevents a reliable excess and expiry-risk projection.")

    lots = []
    for entry in inventory.lots:
        lot = entry.lot
        location = lot.location.strip().upper()
        physical = None
        if location in SELLABLE_LOCATIONS and lot.qty > 0:
            physical = entry.sellable_quantity
            if physical is None:
                physical = normalize_quantity(lot.qty, lot.uom, item.sell_uom, pack_weight)
            if physical is None:
                warnings.append(f"Lot {lot.lot_no} at {location} could not be converted to {item.sell_uom}.")
        if entry.status in REVIEW_STATUSES and entry.status != LotStatus.UNRELIABLE_CONVERSION:
            reason = entry.status.value.replace("_", " ")
            warnings.append(f"Lot {lot.lot_no} at {location} requires review: {reason}.")

        key = (lot.location, lot.lot_no)
        aged = aged_out.get(key)
        at_risk = aged.quantity if aged and aged.quantity > ROUNDING_RESIDUE else ZERO
        excess = max(leftovers.get(key, ZERO) - at_risk, ZERO)
        if excess <= ROUNDING_RESIDUE:
            excess = ZERO
        lots.append(
            ExcessInventoryLot(
                lot_no=lot.lot_no,
                location=location,
                expiry_date=lot.expiry_date,
                original_quantity=lot.qty,
                original_unit=lot.uom,
                physical_quantity=physical,
                sellable_quantity=entry.sellable_quantity,
                status=entry.status,
                excess_quantity=excess if projected else None,
                at_risk_quantity=at_risk if projected else None,
                projected_unsellable_date=aged.day if projected and aged and at_risk else None,
            )
        )

    lot_details = tuple(lots)
    total = _totals(lot_details, snapshot_available, projected)
    harbor = _totals(
        tuple(lot for lot in lots if lot.location == "HCS"), snapshot_available, projected
    )
    return ExcessInventoryItem(
        total_physical_inventory=total.total_physical_inventory,
        sellable_inventory=total.sellable_inventory,
        excess_quantity=total.excess_quantity,
        expired_quantity=total.expired_quantity,
        short_dated_quantity=total.short_dated_quantity,
        at_risk_quantity=total.at_risk_quantity,
        item_code=item.item_code,
        description=item.description,
        selling_unit=item.sell_uom,
        forecasted_weekly_demand=forecast.weeks[0].quantity,
        inventory_coverage=summarize_inventory_coverage(projection, inventory),
        harbor=harbor,
        lots=lot_details,
        recommended_actions=_actions(total, harbor),
        data_quality_warnings=tuple(warnings),
        eligibility=group.eligibility,
    )


def calculate_excess_inventory(
    data: PurchasingData, *, coverage_weeks: int = DEFAULT_COVERAGE_WEEKS
) -> ExcessInventoryReport:
    if not 1 <= coverage_weeks <= MAX_COVERAGE_WEEKS:
        raise ValueError(f"coverage_weeks must be between 1 and {MAX_COVERAGE_WEEKS}")

    coverage_end = data.planning_date + timedelta(weeks=coverage_weeks, days=-1)
    inventory = calculate_sellable_inventory(data)
    threshold_dates = (
        first_unsellable_date(entry.lot.expiry_date)
        for sku_inventory in inventory.values()
        for entry in sku_inventory.lots
        if entry.status == LotStatus.SELLABLE and entry.lot.expiry_date is not None
    )
    projection_end = max(coverage_end, max(threshold_dates, default=coverage_end))
    first_week = data.planning_date - timedelta(days=data.planning_date.weekday())
    forecast = forecast_weekly_demand(
        data, forecast_weeks=(projection_end - first_week).days // 7 + 1
    )
    daily = calculate_daily_demand(data, forecast)
    projections = project_opening_inventory(
        planning_date=data.planning_date,
        projection_end=projection_end,
        sellable_inventory=inventory,
        daily_demand=daily,
        lot_cutoff=coverage_end,
    )
    return ExcessInventoryReport(
        planning_date=data.planning_date,
        inventory_snapshot_date=data.inventory_snapshot_date,
        coverage_weeks=coverage_weeks,
        coverage_end=coverage_end,
        projection_end=projection_end,
        items=tuple(
            _build_item(group, inventory[sku], forecast[sku], projections[sku])
            for sku, group in data.by_sku.items()
        ),
    )

