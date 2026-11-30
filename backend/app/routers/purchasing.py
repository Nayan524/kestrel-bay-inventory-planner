from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.repositories.purchasing import PurchasingData
from app.routers.dependencies import load_planning_data
from app.schemas.purchasing import (
    DailyDemandDetail,
    DatedQuantity,
    DemandDetail,
    InventoryLotDetail,
    ItemDetails,
    OpenCustomerOrder,
    OpenPurchaseOrder,
    OrderCalculation,
    RecommendationDetail,
    RecommendationList,
    RecommendationSummary,
)
from app.services.demand_forecast import Season
from app.services.purchasing_plan import SkuRecommendation, build_purchasing_plan
from app.services.purchasing_urgency import Urgency
from app.services.sellable_inventory import REVIEW_STATUSES, LotStatus

router = APIRouter(prefix="/api/purchasing/recommendations", tags=["Purchasing"])

LOT_EXCLUSIONS = {
    LotStatus.NEGATIVE_ADJUSTMENT: "Negative inventory adjustment requires reconciliation.",
    LotStatus.ZERO_QUANTITY: "No inventory remains on this lot.",
    LotStatus.QA_HOLD: "The lot is on QA hold.",
    LotStatus.DAMAGED: "The lot is recorded as damaged.",
    LotStatus.UNKNOWN_LOCATION: "The warehouse location is unrecognized.",
    LotStatus.MISSING_EXPIRY: "The lot has no recorded expiry date.",
    LotStatus.EXPIRED: "The lot has expired.",
    LotStatus.INSUFFICIENT_SHELF_LIFE: "The lot has less than six calendar months remaining.",
    LotStatus.UNRELIABLE_CONVERSION: "The quantity cannot be reliably converted to the selling unit.",
}
URGENCY_ORDER = {
    Urgency.CRITICAL: 0, Urgency.ORDER_THIS_CYCLE: 1, Urgency.NEEDS_REVIEW: 2, Urgency.NO_ACTION: 3,
}


def _summary(result: SkuRecommendation) -> RecommendationSummary:
    item = result.source.item
    first_week = result.forecast.weeks[0]
    next_booked = next(
        (DatedQuantity(date=day, quantity=demand.booked_quantity)
         for day, demand in result.demand.by_date.items() if demand.booked_quantity > 0),
        None,
    )
    receipts = result.incoming.by_arrival_date
    next_receipt = next(
        (DatedQuantity(date=day, quantity=quantity) for day, quantity in receipts.items()),
        None,
    )
    return RecommendationSummary(
        item_code=item.item_code,
        description=item.description,
        selling_unit=item.sell_uom,
        vendor_code=result.arrival.vendor_code,
        vendor_name=result.source.default_vendor.vendor_name,
        effective_lead_time_days=result.arrival.lead_time_days,
        sellable_inventory=result.inventory.quantity,
        forecasted_weekly_demand=first_week.quantity,
        forecast_week_start=first_week.week_start,
        next_customer_commitment=next_booked,
        next_scheduled_receipt=next_receipt,
        scheduled_incoming_quantity=sum(receipts.values(), Decimal(0)),
        known_unscheduled_incoming_quantity=result.incoming.known_unscheduled_quantity,
        safety_stock_quantity=result.safety_stock.quantity,
        projected_stockout_date=result.projection.projected_stockout_date,
        earliest_new_order_arrival_date=result.arrival.arrival_date,
        recommended_purchase_quantity=result.purchase.quantity,
        urgency=result.urgency.status,
        requires_review=result.urgency.requires_review,
        suggested_action=result.urgency.suggested_action,
        eligibility=result.source.eligibility,
        overdue_po_shortage=result.overdue_po_shortage,
        manual_order_warnings=result.incoming.manual_order_warnings,
    )


def _warnings(result: SkuRecommendation) -> list[str]:
    warnings = list(result.incoming.manual_order_warnings)
    if result.source.eligibility is not None:
        warnings.extend(result.source.eligibility.warnings)
    if result.inventory.quantity is None:
        warnings.append("No inventory snapshot is available on or before the planning date.")
    for entry in result.inventory.lots:
        if entry.status in REVIEW_STATUSES:
            warnings.append(f"Lot {entry.lot.lot_no} at {entry.lot.location}: {LOT_EXCLUSIONS[entry.status]}")
    if result.forecast.weekly_baseline is None:
        warnings.append("Too few eligible nonseasonal sales weeks for a demand baseline.")
    for week in result.forecast.unreliable_conversion_weeks:
        warnings.append(f"Historical sales week {week} was excluded due to an unverified unit conversion.")
    neutral_seasons = {
        week.season.value for week in result.forecast.weeks
        if week.season != Season.REGULAR and not week.seasonal_factor_estimated
    }
    for season in sorted(neutral_seasons):
        warnings.append(f"The {season} forecast uses a neutral factor because evidence was insufficient.")
    for commitment in result.demand.commitments:
        if commitment.normalized_quantity is None:
            warnings.append(f"Order {commitment.line.order_no} line {commitment.line.line_no} has an unverified unit conversion.")
    for receipt in result.incoming.receipts:
        order = receipt.order
        reference = order.po_no if order.manual else f"{order.po_no} line {order.line_no}"
        if receipt.effective_arrival_date is None:
            reason = receipt.arrival_basis.value.replace("_", " ")
            warnings.append(f"PO {reference} is unscheduled ({reason}).")
        if receipt.normalized_quantity is None:
            warnings.append(f"PO {reference} has an unverified unit conversion.")
    if result.arrival.requires_review:
        warnings.append("No usable lead time is available for the default vendor.")
    for week in result.safety_stock.missing_forecast_weeks:
        warnings.append(f"Safety stock is missing forecast coverage for week {week}.")
    return warnings


def _order_calculation(result: SkuRecommendation) -> OrderCalculation:
    purchase = result.purchase
    arrival = result.arrival.arrival_date
    arrival_day = next((day for day in result.projection.days if day.day == arrival), None)
    coverage_receipts = []
    if purchase.coverage_start is not None and purchase.coverage_end is not None:
        coverage_receipts = [
            DatedQuantity(date=day, quantity=quantity)
            for day, quantity in result.incoming.by_arrival_date.items()
            if purchase.coverage_start <= day <= purchase.coverage_end
        ]

    if purchase.quantity is None:
        explanation = "The available inputs do not support an order quantity. Review the warnings."
    elif purchase.quantity == 0:
        explanation = "Projected sellable stock and scheduled receipts cover demand and safety stock through the order coverage period."
    else:
        explanation = "Order enough to cover the largest shortage during the coverage period and leave the safety stock target at the end."
    if purchase.pre_arrival_shortage is not None:
        explanation += " A new order cannot cover demand that falls short before it arrives."
    if result.overdue_po_shortage is not None:
        explanation += " Overdue PO quantities could cover the first shortage if the stock arrives in time."
    if result.urgency.suggested_action:
        explanation += f" {result.urgency.suggested_action}"

    return OrderCalculation(
        projected_stockout_date=result.projection.projected_stockout_date,
        earliest_new_order_arrival_date=arrival,
        available_inventory_at_arrival=arrival_day.available_before_demand if arrival_day else None,
        coverage_start=purchase.coverage_start,
        coverage_end=purchase.coverage_end,
        safety_stock=result.safety_stock,
        scheduled_incoming_during_coverage=coverage_receipts,
        pre_arrival_shortage=purchase.pre_arrival_shortage,
        peak_shortage=purchase.peak_shortage,
        closing_requirement=purchase.closing_requirement,
        recommended_purchase_quantity=purchase.quantity,
        explanation=explanation,
    )


@router.get("", response_model=RecommendationList)
def list_recommendations(data: Annotated[PurchasingData, Depends(load_planning_data)]) -> RecommendationList:
    summaries = [_summary(result) for result in build_purchasing_plan(data).values()]
    summaries.sort(key=lambda item: (
        URGENCY_ORDER[item.urgency], item.projected_stockout_date or date.max, item.item_code
    ))
    return RecommendationList(
        planning_date=data.planning_date,
        inventory_snapshot_date=data.inventory_snapshot_date,
        recommendations=summaries,
    )


@router.get("/{item_code}", response_model=RecommendationDetail)
def get_recommendation(
    item_code: str, data: Annotated[PurchasingData, Depends(load_planning_data)]
) -> RecommendationDetail:
    sku = item_code.strip().upper()
    if sku not in data.by_sku:
        raise HTTPException(status_code=404, detail="SKU not found in purchasing recommendations")
    result = build_purchasing_plan(data)[sku]

    return RecommendationDetail(
        planning_date=data.planning_date,
        inventory_snapshot_date=data.inventory_snapshot_date,
        summary=_summary(result),
        item_details=ItemDetails.model_validate(result.source.item),
        inventory_lots=[
            InventoryLotDetail(
                lot_no=entry.lot.lot_no,
                location=entry.lot.location,
                original_quantity=entry.lot.qty,
                original_unit=entry.lot.uom,
                normalized_sellable_quantity=entry.sellable_quantity,
                expiry_date=entry.lot.expiry_date,
                status=entry.status,
                exclusion_reason=LOT_EXCLUSIONS.get(entry.status),
            )
            for entry in result.inventory.lots
        ],
        demand=DemandDetail(
            history_start=data.history_start,
            historical_weekly_sales=result.forecast.historical_weeks,
            weighted_weekly_baseline=result.forecast.weekly_baseline,
            baseline_weeks=result.forecast.baseline_weeks,
            baseline_sales_weeks=result.forecast.baseline_sales_weeks,
            seasonal_adjustments=result.forecast.seasonal_adjustments,
            weekly_forecast=result.forecast.weeks,
            daily_demand=[
                DailyDemandDetail(
                    date=day,
                    booked_quantity=demand.booked_quantity,
                    unbooked_quantity=demand.unbooked_quantity,
                    total_quantity=demand.total_quantity,
                    unresolved_commitment_count=len(demand.unresolved_commitments),
                )
                for day, demand in result.demand.by_date.items()
            ],
            open_customer_orders=[
                OpenCustomerOrder(
                    order_no=entry.line.order_no,
                    line_no=entry.line.line_no,
                    customer_code=entry.line.customer_code,
                    customer_name=entry.line.customer_name,
                    original_quantity=entry.line.qty,
                    original_unit=entry.line.uom,
                    normalized_quantity=entry.normalized_quantity,
                    scheduled_ship_date=entry.line.ship_date,
                    planning_due_date=entry.due_date,
                )
                for entry in result.demand.commitments
            ],
        ),
        open_purchase_orders=[
            OpenPurchaseOrder(
                po_no=receipt.order.po_no,
                line_no=receipt.order.line_no,
                source="manual" if receipt.order.manual else "blue_tide",
                vendor_code=receipt.order.vendor.vendor_code,
                vendor_name=receipt.order.vendor.vendor_name,
                ordered_quantity=receipt.order.line.qty_ordered,
                received_quantity=receipt.order.qty_received,
                outstanding_quantity=receipt.outstanding_quantity,
                original_unit=receipt.order.line.uom,
                normalized_outstanding_quantity=receipt.normalized_quantity,
                original_eta=receipt.order.line.expected_date,
                confirmed_arrival_date=receipt.confirmed_arrival_date,
                effective_arrival_date=receipt.effective_arrival_date,
                arrival_basis=receipt.arrival_basis,
                included_in_dated_supply=receipt.is_scheduled,
            )
            for receipt in result.incoming.receipts
        ],
        projection_end=result.projection.projection_end,
        daily_inventory_projection=result.projection.days,
        order_calculation=_order_calculation(result),
        data_quality_warnings=_warnings(result),
    )

