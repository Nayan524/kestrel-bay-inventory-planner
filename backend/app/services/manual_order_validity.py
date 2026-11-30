from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from app.models.manual_purchase_order import ManualPurchaseOrder
from app.models.purchase_order import PurchaseOrder
from app.repositories.purchasing import PurchasingItemData
from app.services.sellable_inventory import normalize_quantity

MANUAL_ORDER_VALIDITY_DAYS = 14


def matches_blue_tide_line(
    order: ManualPurchaseOrder,
    line: PurchaseOrder,
    *,
    selling_unit: str,
    case_weight: Decimal | None,
    planning_date: date,
) -> bool:
    if (
        line.item_code != order.item_code
        or line.status == "CANCELLED"
        or not order.order_date <= line.order_date <= planning_date
    ):
        return False
    ordered_quantity = normalize_quantity(order.qty_ordered, order.uom, selling_unit, case_weight)
    imported_quantity = normalize_quantity(line.qty_ordered, line.uom, selling_unit, case_weight)
    return ordered_quantity is not None and ordered_quantity == imported_quantity


def assess_manual_orders(
    group: PurchasingItemData, planning_date: date, case_weight: Decimal | None
) -> tuple[set[str], tuple[str, ...]]:
    """Identify phone orders to exclude from both scheduled and unscheduled supply."""
    phone_orders = {
        entry.po_no: entry.line
        for entry in group.open_purchase_orders
        if isinstance(entry.line, ManualPurchaseOrder)
        and entry.line.status == "OPEN"
        and entry.line.order_date <= planning_date
    }
    excluded = {
        entry.po_no
        for entry in group.open_purchase_orders
        if entry.manual and entry.po_no not in phone_orders
    }
    matches = {
        ref: {
            (line.po_no, line.line_no)
            for line in group.blue_tide_match_candidates
            if matches_blue_tide_line(
                order, line, selling_unit=group.item.sell_uom,
                case_weight=case_weight, planning_date=planning_date,
            )
        }
        for ref, order in phone_orders.items()
    }
    claims = Counter(key for candidates in matches.values() for key in candidates)
    warnings = []
    for ref, order in phone_orders.items():
        candidates = matches[ref]
        if candidates:
            excluded.add(ref)
            if len(candidates) != 1 or any(claims[key] > 1 for key in candidates):
                warnings.append(
                    f"{ref} has ambiguous BlueTide matches. Review the candidates and confirm the correct PO line."
                )
        elif planning_date >= order.order_date + timedelta(days=MANUAL_ORDER_VALIDITY_DAYS):
            excluded.add(ref)
            warnings.append(
                f"{ref} is still unmatched after {MANUAL_ORDER_VALIDITY_DAYS} calendar days. Verify its status with the vendor."
            )
    return excluded, tuple(warnings)

