from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum

from app.services.new_order_arrival import NewOrderArrival
from app.services.purchase_quantity import PurchaseQuantityRecommendation
from app.services.stockout_projection import StockoutProjection


class Urgency(StrEnum):
    CRITICAL = "Critical"
    ORDER_THIS_CYCLE = "Order this cycle"
    NO_ACTION = "No action"
    NEEDS_REVIEW = "Needs review"


@dataclass(frozen=True)
class UrgencyClassification:
    status: Urgency
    requires_review: bool
    suggested_action: str | None = None


def _classify(
    projection: StockoutProjection,
    arrival: NewOrderArrival,
    recommendation: PurchaseQuantityRecommendation,
    eligibility_review: bool,
) -> UrgencyClassification:
    stockout_date = projection.projected_stockout_date
    arrival_date = arrival.arrival_date
    quantity = recommendation.quantity
    requires_review = (
        eligibility_review
        or projection.requires_review
        or arrival.requires_review
        or recommendation.requires_review
        or quantity is None
    )

    if stockout_date is not None and arrival_date is not None and stockout_date < arrival_date:
        return UrgencyClassification(
            Urgency.CRITICAL,
            requires_review,
            "Expedite or confirm existing incoming POs.",
        )
    if requires_review:
        return UrgencyClassification(Urgency.NEEDS_REVIEW, True)
    if quantity is not None and quantity > 0:
        return UrgencyClassification(Urgency.ORDER_THIS_CYCLE, False)
    return UrgencyClassification(Urgency.NO_ACTION, False)


def classify_purchasing_urgency(
    projections: Mapping[str, StockoutProjection],
    arrivals: Mapping[str, NewOrderArrival],
    recommendations: Mapping[str, PurchaseQuantityRecommendation],
    *,
    eligibility_review_skus: Collection[str] = (),
) -> dict[str, UrgencyClassification]:
    """Classify each SKU, keeping review flags visible even for critical shortages."""
    return {
        sku: _classify(projection, arrivals[sku], recommendations[sku], sku in eligibility_review_skus)
        for sku, projection in projections.items()
    }

