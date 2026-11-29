from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.services.daily_demand import DailyDemandSchedule
from app.services.incoming_purchase_orders import IncomingPurchaseOrders
from app.services.sellable_inventory import SellableInventory, minimum_sellable_expiry

ZERO = Decimal(0)
ROUNDING_RESIDUE = Decimal("1e-18")


@dataclass(frozen=True)
class ProjectedInventoryDay:
    day: date
    incoming_quantity: Decimal
    aged_out_quantity: Decimal
    booked_quantity: Decimal
    unbooked_quantity: Decimal | None
    ending_quantity: Decimal
    ending_backlog: Decimal
    lost_sales: Decimal | None
    demand_complete: bool
    opening_quantity: Decimal = ZERO

    @property
    def available_before_demand(self) -> Decimal:
        return self.opening_quantity + self.incoming_quantity - self.aged_out_quantity


@dataclass(frozen=True)
class ProjectedLotQuantity:
    lot_no: str
    location: str
    day: date
    quantity: Decimal


@dataclass(frozen=True)
class StockoutProjection:
    selling_unit: str
    projection_end: date
    projected_stockout_date: date | None
    days: tuple[ProjectedInventoryDay, ...]
    requires_review: bool
    aged_out_lots: tuple[ProjectedLotQuantity, ...] = ()
    lots_at_cutoff: tuple[ProjectedLotQuantity, ...] = ()


@dataclass
class _AvailableLot:
    expiry_date: date | None
    quantity: Decimal
    lot_no: str | None = None
    location: str | None = None

    def record(self, day: date) -> ProjectedLotQuantity | None:
        if self.lot_no is None or self.location is None:
            return None
        return ProjectedLotQuantity(self.lot_no, self.location, day, self.quantity)


def _fulfill(lots: deque[_AvailableLot], demand: Decimal) -> Decimal:
    """Consume the earliest eligible lots and return the unfilled quantity."""
    while demand > ZERO and lots:
        lot = lots[0]
        filled = min(demand, lot.quantity)
        demand -= filled
        lot.quantity -= filled
        if lot.quantity == ZERO:
            lots.popleft()
    # Weekly demand shares can leave tiny Decimal division residues.
    return demand if demand > ROUNDING_RESIDUE else ZERO


def _simulate_sku(
    *,
    planning_date: date,
    projection_end: date,
    inventory: SellableInventory,
    demand: DailyDemandSchedule,
    incoming: IncomingPurchaseOrders,
    lot_cutoff: date | None,
) -> StockoutProjection:
    if inventory.quantity is None:
        return StockoutProjection(inventory.selling_unit, projection_end, None, (), True)

    known_lots = []
    for entry in inventory.lots:
        if entry.sellable_quantity is not None and entry.sellable_quantity > ZERO:
            expiry = entry.lot.expiry_date
            if expiry is None:
                raise ValueError("Opening sellable lots must have an expiry date")
            known_lots.append(
                _AvailableLot(expiry, entry.sellable_quantity, entry.lot.lot_no, entry.lot.location)
            )
    lots = deque(sorted(known_lots, key=lambda lot: (lot.expiry_date, lot.quantity)))
    aged_out_lots = []
    lots_at_cutoff = ()
    backlog = ZERO
    first_shortage = None
    requires_review = inventory.requires_review or any(
        not receipt.is_scheduled for receipt in incoming.receipts
    )
    days = []
    opening_quantity = inventory.quantity
    for offset in range((projection_end - planning_date).days + 1):
        day = planning_date + timedelta(days=offset)
        arrivals = incoming.by_arrival_date.get(day, ZERO)
        if arrivals > ZERO:
            lots.append(_AvailableLot(None, arrivals))

        cutoff = minimum_sellable_expiry(day)
        aged_out = ZERO
        while lots:
            expiry = lots[0].expiry_date
            if expiry is None or expiry >= cutoff:
                break
            expired_lot = lots.popleft()
            aged_out += expired_lot.quantity
            if lot_cutoff is not None and (event := expired_lot.record(day)) is not None:
                aged_out_lots.append(event)

        daily = demand.by_date.get(day)
        booked = daily.booked_quantity if daily is not None else ZERO
        unbooked = daily.unbooked_quantity if daily is not None else None
        demand_complete = daily is not None and daily.total_quantity is not None
        requires_review |= not demand_complete

        backlog = _fulfill(lots, backlog + booked)
        lost_sales = _fulfill(lots, unbooked) if unbooked is not None else None
        if first_shortage is None and (backlog > ZERO or (lost_sales or ZERO) > ZERO):
            first_shortage = day

        days.append(
            ProjectedInventoryDay(
                day=day,
                incoming_quantity=arrivals,
                aged_out_quantity=aged_out,
                booked_quantity=booked,
                unbooked_quantity=unbooked,
                ending_quantity=sum((lot.quantity for lot in lots), ZERO),
                ending_backlog=backlog,
                lost_sales=lost_sales,
                demand_complete=demand_complete,
                opening_quantity=opening_quantity,
            )
        )

        opening_quantity = days[-1].ending_quantity
        if day == lot_cutoff:
            lots_at_cutoff = tuple(event for lot in lots if (event := lot.record(day)) is not None)

    return StockoutProjection(
        selling_unit=inventory.selling_unit,
        projection_end=projection_end,
        projected_stockout_date=first_shortage,
        days=tuple(days),
        requires_review=requires_review,
        aged_out_lots=tuple(aged_out_lots),
        lots_at_cutoff=lots_at_cutoff,
    )


def simulate_stockouts(
    *,
    planning_date: date,
    projection_end: date,
    sellable_inventory: Mapping[str, SellableInventory],
    daily_demand: Mapping[str, DailyDemandSchedule],
    incoming_orders: Mapping[str, IncomingPurchaseOrders],
    lot_cutoff: date | None = None,
) -> dict[str, StockoutProjection]:
    """Project the first day known demand exceeds eligible stock for each SKU."""
    if projection_end < planning_date:
        raise ValueError("projection_end must be on or after planning_date")
    results = {}
    for sku, inventory in sellable_inventory.items():
        demand = daily_demand[sku]
        incoming = incoming_orders[sku]
        if (
            inventory.selling_unit != demand.selling_unit
            or inventory.selling_unit != incoming.selling_unit
        ):
            raise ValueError(f"Projection selling units do not match for item {sku}")
        results[sku] = _simulate_sku(
            planning_date=planning_date,
            projection_end=projection_end,
            inventory=inventory,
            demand=demand,
            incoming=incoming,
            lot_cutoff=lot_cutoff,
        )
    return results

