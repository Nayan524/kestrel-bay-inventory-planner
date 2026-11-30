from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from app.models.manual_purchase_order import ManualPurchaseOrder
from app.repositories.purchasing import PurchasingItemData
from app.services.sellable_inventory import normalize_quantity

MANUAL_ORDER_VALIDITY_DAYS = 14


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
            if line.status != "CANCELLED"
            and line.vendor_code == order.vendor_code
            and order.order_date <= line.order_date <= planning_date
            and (line.order_date == order.order_date or line.expected_date == order.expected_date)
            and normalize_quantity(line.qty_ordered, line.uom, order.uom, case_weight) == order.qty_ordered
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
                    f"{ref} has ambiguous BlueTide matches. Verify and reconcile it before counting its quantity."
                )
        elif planning_date >= order.order_date + timedelta(days=MANUAL_ORDER_VALIDITY_DAYS):
            excluded.add(ref)
            warnings.append(
                f"{ref} is still unmatched after {MANUAL_ORDER_VALIDITY_DAYS} calendar days. Verify its status with the vendor."
            )
    return excluded, tuple(warnings)

