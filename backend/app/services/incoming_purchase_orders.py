from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from app.models.vendor import Vendor
from app.services.manual_order_validity import assess_manual_orders
from app.repositories.purchasing import IncomingPurchaseOrder, PurchasingData
from app.services.sellable_inventory import case_weight_in_pounds, normalize_quantity

DEFAULT_LEAD_TIME_DAYS = {"BXE": 84, "AFS": 42, "MNP": 14, "DLC": 21}


class ArrivalBasis(StrEnum):
    CONFIRMED = "confirmed"
    RECORDED_ETA = "recorded_eta"
    MANUAL_VENDOR_ETA = "manual_vendor_eta"
    VENDOR_LEAD_TIME = "vendor_lead_time"
    OVERDUE_UNCONFIRMED = "overdue_unconfirmed"
    PAST_CONFIRMED_DATE = "past_confirmed_date"
    MISSING_LEAD_TIME = "missing_lead_time"


@dataclass(frozen=True)
class PurchaseOrderReceipt:
    order: IncomingPurchaseOrder
    outstanding_quantity: Decimal
    normalized_quantity: Decimal | None
    confirmed_arrival_date: date | None
    effective_arrival_date: date | None
    arrival_basis: ArrivalBasis

    @property
    def is_scheduled(self) -> bool:
        return self.effective_arrival_date is not None and self.normalized_quantity is not None


@dataclass(frozen=True)
class IncomingPurchaseOrders:
    selling_unit: str
    by_arrival_date: dict[date, Decimal]
    receipts: tuple[PurchaseOrderReceipt, ...]
    known_unscheduled_quantity: Decimal
    manual_order_warnings: tuple[str, ...] = ()


def effective_vendor_lead_time_days(vendor: Vendor) -> int | None:
    if vendor.planning_lead_time_days is not None:
        return vendor.planning_lead_time_days
    if vendor.vendor_code in DEFAULT_LEAD_TIME_DAYS:
        return DEFAULT_LEAD_TIME_DAYS[vendor.vendor_code]

    raw = (vendor.lead_time_raw or "").strip()
    if raw.isascii() and raw.isdecimal():
        days = int(raw)
        if days > 0:
            return days
    return None


def _effective_arrival(
    order: IncomingPurchaseOrder, planning_date: date, confirmed_date: date | None
) -> tuple[date | None, ArrivalBasis]:
    if confirmed_date is not None:
        if confirmed_date < planning_date:
            return None, ArrivalBasis.PAST_CONFIRMED_DATE
        return confirmed_date, ArrivalBasis.CONFIRMED
    if order.line.expected_date < planning_date:
        return None, ArrivalBasis.OVERDUE_UNCONFIRMED

    if order.manual:
        return order.line.expected_date, ArrivalBasis.MANUAL_VENDOR_ETA

    lead_time = effective_vendor_lead_time_days(order.vendor)
    if lead_time is None:
        return None, ArrivalBasis.MISSING_LEAD_TIME
    lead_time_arrival = order.line.order_date + timedelta(days=lead_time)
    if lead_time_arrival > order.line.expected_date:
        return lead_time_arrival, ArrivalBasis.VENDOR_LEAD_TIME
    return order.line.expected_date, ArrivalBasis.RECORDED_ETA


def calculate_incoming_purchase_orders(
    data: PurchasingData,
    *,
    confirmed_arrivals: Mapping[tuple[str, int], date] | None = None,
) -> dict[str, IncomingPurchaseOrders]:
    """Return dated receipts and unresolved PO lines, grouped by SKU."""
    confirmed_arrivals = confirmed_arrivals or {}
    results = {}
    for sku, group in data.by_sku.items():
        selling_unit = group.item.sell_uom
        case_weight = case_weight_in_pounds(group.item.pack_size)
        excluded_manual, manual_warnings = assess_manual_orders(group, data.planning_date, case_weight)
        by_date: dict[date, Decimal] = defaultdict(Decimal)
        known_unscheduled = Decimal(0)
        receipts = []
        seen: set[tuple[bool, str, int | None]] = set()

        for order in group.open_purchase_orders:
            line = order.line
            if line.status != "OPEN" or (order.manual and order.po_no in excluded_manual):
                continue
            key = (order.manual, order.po_no, order.line_no)
            if key in seen:
                continue
            seen.add(key)
            outstanding = line.qty_ordered - order.qty_received
            if outstanding <= 0:
                continue

            quantity = normalize_quantity(outstanding, line.uom, selling_unit, case_weight)
            confirmed_date = (
                None if order.manual else confirmed_arrivals.get(
                    (order.po_no, order.line_no), line.confirmed_arrival_date
                )
            )
            arrival_date, basis = _effective_arrival(order, data.planning_date, confirmed_date)
            receipts.append(
                PurchaseOrderReceipt(
                    order=order,
                    outstanding_quantity=outstanding,
                    normalized_quantity=quantity,
                    confirmed_arrival_date=confirmed_date,
                    effective_arrival_date=arrival_date,
                    arrival_basis=basis,
                )
            )
            if quantity is not None:
                if arrival_date is None:
                    known_unscheduled += quantity
                else:
                    by_date[arrival_date] += quantity

        results[sku] = IncomingPurchaseOrders(
            selling_unit=selling_unit,
            by_arrival_date=dict(sorted(by_date.items())),
            receipts=tuple(receipts),
            known_unscheduled_quantity=known_unscheduled,
            manual_order_warnings=manual_warnings,
        )
    return results

