from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.services.daily_demand import DailyDemandSchedule
from app.services.incoming_purchase_orders import IncomingPurchaseOrders
from app.services.sellable_inventory import SellableInventory
from app.services.stockout_projection import StockoutProjection, simulate_stockouts


class CoverageStatus(StrEnum):
    STOCKOUT = "stockout"
    COVERS_HORIZON = "covers_horizon"
    NO_DEMAND = "no_demand"
    INCOMPLETE_DEMAND = "incomplete_demand"
    INVENTORY_UNAVAILABLE = "inventory_unavailable"


@dataclass(frozen=True)
class InventoryCoverage:
    covered_days: int | None
    first_unmet_date: date | None
    projection_end: date
    status: CoverageStatus
    requires_review: bool

    @property
    def is_lower_bound(self) -> bool:
        return self.status in (CoverageStatus.COVERS_HORIZON, CoverageStatus.INCOMPLETE_DEMAND)


def summarize_inventory_coverage(
    projection: StockoutProjection, inventory: SellableInventory
) -> InventoryCoverage:
    horizon = projection.projection_end
    if inventory.quantity is None:
        return InventoryCoverage(None, None, horizon, CoverageStatus.INVENTORY_UNAVAILABLE, True)

    has_demand = False
    for covered_days, day in enumerate(projection.days):
        if not day.demand_complete:
            return InventoryCoverage(
                covered_days, None, horizon, CoverageStatus.INCOMPLETE_DEMAND, True
            )
        if day.day == projection.projected_stockout_date:
            return InventoryCoverage(
                covered_days, day.day, horizon, CoverageStatus.STOCKOUT, inventory.requires_review
            )
        if day.booked_quantity > 0 or (day.unbooked_quantity or 0) > 0:
            has_demand = True

    if not has_demand:
        return InventoryCoverage(None, None, horizon, CoverageStatus.NO_DEMAND, inventory.requires_review)
    return InventoryCoverage(
        len(projection.days), None, horizon, CoverageStatus.COVERS_HORIZON, inventory.requires_review
    )


def calculate_inventory_coverage(
    *,
    planning_date: date,
    projection_end: date,
    sellable_inventory: Mapping[str, SellableInventory],
    daily_demand: Mapping[str, DailyDemandSchedule],
) -> dict[str, InventoryCoverage]:
    """Measure how long opening sellable lots can meet demand without receipts."""
    projections = project_opening_inventory(
        planning_date=planning_date,
        projection_end=projection_end,
        sellable_inventory=sellable_inventory,
        daily_demand=daily_demand,
    )
    return {
        sku: summarize_inventory_coverage(projection, sellable_inventory[sku])
        for sku, projection in projections.items()
    }


def project_opening_inventory(
    *,
    planning_date: date,
    projection_end: date,
    sellable_inventory: Mapping[str, SellableInventory],
    daily_demand: Mapping[str, DailyDemandSchedule],
    lot_cutoff: date | None = None,
) -> dict[str, StockoutProjection]:
    return simulate_stockouts(
        planning_date=planning_date,
        projection_end=projection_end,
        sellable_inventory=sellable_inventory,
        daily_demand=daily_demand,
        incoming_orders={
            sku: IncomingPurchaseOrders(inventory.selling_unit, {}, (), Decimal(0))
            for sku, inventory in sellable_inventory.items()
        },
        lot_cutoff=lot_cutoff,
    )

