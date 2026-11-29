from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from app.models.sales_line import SalesLine

DANA_CONFIRMED_ACTIVE = frozenset({"LOB-MEAT", "PAN-PORT4"})
DANA_CONFIRMED_DISCONTINUED = frozenset({"SHR-6170"})
DEFAULT_INACTIVITY_DAYS = 90


class EligibilityStatus(StrEnum):
    CONFIRMED_ACTIVE = "confirmed_active"
    ACTIVE = "active"
    NEEDS_REVIEW = "needs_review"


@dataclass(frozen=True)
class SkuEligibility:
    status: EligibilityStatus
    last_qualifying_ship_date: date | None
    inactivity_cutoff: date
    warnings: tuple[str, ...] = ()

    @property
    def requires_review(self) -> bool:
        return self.status == EligibilityStatus.NEEDS_REVIEW


def is_qualifying_shipment(line: SalesLine, customer_type: str) -> bool:
    return (
        line.status == "INVOICED"
        and line.qty > 0
        and line.ext_price > 0
        and customer_type != "INTERNAL"
        and line.order_no != "SO-245503"
    )


def assess_sku_eligibility(
    item_code: str,
    master_status: str | None,
    last_ship_date: date | None,
    planning_date: date,
    *,
    inactivity_days: int,
) -> SkuEligibility:
    cutoff = planning_date - timedelta(days=inactivity_days)
    if item_code in DANA_CONFIRMED_ACTIVE:
        return SkuEligibility(EligibilityStatus.CONFIRMED_ACTIVE, last_ship_date, cutoff)

    warnings = []
    if last_ship_date is None or last_ship_date < cutoff:
        warnings.append(
            f"No qualifying shipments in the last {inactivity_days} days of available history. "
            "Confirm whether this SKU is still carried."
        )
    if master_status == "DISCONTINUED":
        warnings.append("The item master marks this SKU discontinued. Confirm its status with Dana.")
    status = EligibilityStatus.NEEDS_REVIEW if warnings else EligibilityStatus.ACTIVE
    return SkuEligibility(status, last_ship_date, cutoff, tuple(warnings))

