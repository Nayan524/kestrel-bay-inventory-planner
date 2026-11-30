import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.models.inventory_on_hand import InventoryOnHand
from app.repositories.purchasing import PurchasingData

SELLABLE_LOCATIONS = frozenset({"NB", "PVD", "HCS"})
CASE_PACK = re.compile(
    r"(?:(?P<count>[1-9]\d*)\s*(?P<separator>x|/)\s*)?"
    r"(?P<weight>\d+(?:\.\d+)?)\s*(?P<unit>lbs?|kg|#)"
    r"(?:\s*(?:cs|case))?",
    re.IGNORECASE,
)
KILOGRAMS_PER_POUND = Decimal("0.45359237")


class LotStatus(StrEnum):
    SELLABLE = "sellable"
    NEGATIVE_ADJUSTMENT = "negative_adjustment"
    ZERO_QUANTITY = "zero_quantity"
    QA_HOLD = "qa_hold"
    DAMAGED = "damaged"
    UNKNOWN_LOCATION = "unknown_location"
    MISSING_EXPIRY = "missing_expiry"
    EXPIRED = "expired"
    INSUFFICIENT_SHELF_LIFE = "insufficient_shelf_life"
    UNRELIABLE_CONVERSION = "unreliable_conversion"


REVIEW_STATUSES = frozenset({
    LotStatus.NEGATIVE_ADJUSTMENT,
    LotStatus.UNKNOWN_LOCATION,
    LotStatus.MISSING_EXPIRY,
    LotStatus.UNRELIABLE_CONVERSION,
})


@dataclass(frozen=True)
class InventoryLotResult:
    lot: InventoryOnHand
    status: LotStatus
    sellable_quantity: Decimal | None


@dataclass(frozen=True)
class SellableInventory:
    selling_unit: str
    quantity: Decimal | None
    lots: tuple[InventoryLotResult, ...]
    requires_review: bool


def minimum_sellable_expiry(on_date: date) -> date:
    """Return the earliest eligible expiry, clamping to the target month's last day."""
    year_offset, month_index = divmod(on_date.month - 1 + 6, 12)
    year, month = on_date.year + year_offset, month_index + 1
    return date(year, month, min(on_date.day, monthrange(year, month)[1]))


def case_weight_in_pounds(pack_size: str | None) -> Decimal | None:
    match = CASE_PACK.fullmatch((pack_size or "").strip())
    if match is None:
        return None

    unit = match["unit"].lower()
    if match["separator"] == "/" and unit != "#":
        return None

    weight = Decimal(match["weight"]) * int(match["count"] or 1)
    if weight <= 0:
        return None
    if unit == "kg":
        return weight / KILOGRAMS_PER_POUND
    return weight


def normalize_quantity(
    quantity: Decimal, source_unit: str, target_unit: str, case_weight: Decimal | None
) -> Decimal | None:
    if source_unit == target_unit:
        return quantity
    if case_weight is None or {source_unit, target_unit} != {"CS", "LB"}:
        return None
    return quantity / case_weight if source_unit == "LB" else quantity * case_weight


def _evaluate_lot(
    lot: InventoryOnHand,
    selling_unit: str,
    case_weight: Decimal | None,
    planning_date: date,
    minimum_expiry: date,
) -> InventoryLotResult:
    location = lot.location.strip().upper()
    if lot.qty < 0:
        status = LotStatus.NEGATIVE_ADJUSTMENT
    elif lot.qty == 0:
        status = LotStatus.ZERO_QUANTITY
    elif location == "QA-HOLD":
        status = LotStatus.QA_HOLD
    elif location == "DAMAGED":
        status = LotStatus.DAMAGED
    elif location not in SELLABLE_LOCATIONS:
        status = LotStatus.UNKNOWN_LOCATION
    elif lot.expiry_date is None:
        status = LotStatus.MISSING_EXPIRY
    elif lot.expiry_date <= planning_date:
        status = LotStatus.EXPIRED
    elif lot.expiry_date < minimum_expiry:
        status = LotStatus.INSUFFICIENT_SHELF_LIFE
    else:
        quantity = normalize_quantity(lot.qty, lot.uom, selling_unit, case_weight)
        if quantity is not None:
            return InventoryLotResult(lot, LotStatus.SELLABLE, quantity)
        status = LotStatus.UNRELIABLE_CONVERSION

    return InventoryLotResult(lot, status, None)


def calculate_sellable_inventory(data: PurchasingData) -> dict[str, SellableInventory]:
    """Evaluate repository lots and total their eligible quantities in each SKU's unit."""
    results = {}
    minimum_expiry = minimum_sellable_expiry(data.planning_date)
    for sku, group in data.by_sku.items():
        selling_unit = group.item.sell_uom
        if data.inventory_snapshot_date is None:
            results[sku] = SellableInventory(selling_unit, None, (), True)
            continue

        case_weight = case_weight_in_pounds(group.item.pack_size)
        lots = tuple(
            _evaluate_lot(lot, selling_unit, case_weight, data.planning_date, minimum_expiry)
            for lot in group.inventory_lots
        )
        quantity = sum(
            (entry.sellable_quantity for entry in lots if entry.sellable_quantity is not None),
            Decimal(0),
        )
        results[sku] = SellableInventory(
            selling_unit=selling_unit,
            quantity=quantity,
            lots=lots,
            requires_review=any(entry.status in REVIEW_STATUSES for entry in lots),
        )
    return results

