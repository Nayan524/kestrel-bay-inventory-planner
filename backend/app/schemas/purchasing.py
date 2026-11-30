from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.services.demand_forecast import HistoricalWeeklySales, SeasonalAdjustment, WeeklyDemand
from app.services.incoming_purchase_orders import ArrivalBasis
from app.services.purchase_quantity import PreArrivalShortage
from app.services.purchasing_plan import OverduePoShortage
from app.services.purchasing_urgency import Urgency
from app.services.safety_stock import SafetyStock
from app.services.sellable_inventory import LotStatus
from app.services.sku_eligibility import SkuEligibility
from app.services.stockout_projection import ProjectedInventoryDay


class DatedQuantity(BaseModel):
    date: date
    quantity: Decimal


class RecommendationSummary(BaseModel):
    item_code: str
    description: str
    selling_unit: str
    vendor_code: str
    vendor_name: str
    effective_lead_time_days: int | None
    sellable_inventory: Decimal | None
    forecasted_weekly_demand: Decimal | None
    forecast_week_start: date
    next_customer_commitment: DatedQuantity | None
    next_scheduled_receipt: DatedQuantity | None
    scheduled_incoming_quantity: Decimal
    known_unscheduled_incoming_quantity: Decimal
    safety_stock_quantity: Decimal | None
    projected_stockout_date: date | None
    earliest_new_order_arrival_date: date | None
    recommended_purchase_quantity: Decimal | None
    urgency: Urgency
    requires_review: bool
    suggested_action: str | None
    eligibility: SkuEligibility | None = None
    overdue_po_shortage: OverduePoShortage | None = None
    manual_order_warnings: tuple[str, ...] = ()


class PlanningDates(BaseModel):
    planning_date: date
    inventory_snapshot_date: date | None


class RecommendationList(PlanningDates):
    recommendations: list[RecommendationSummary]


class InventoryLotDetail(BaseModel):
    lot_no: str
    location: str
    original_quantity: Decimal
    original_unit: str
    normalized_sellable_quantity: Decimal | None
    expiry_date: date | None
    status: LotStatus
    exclusion_reason: str | None


class OpenCustomerOrder(BaseModel):
    order_no: str
    line_no: int
    customer_code: str
    customer_name: str
    original_quantity: Decimal
    original_unit: str
    normalized_quantity: Decimal | None
    scheduled_ship_date: date
    planning_due_date: date


class DailyDemandDetail(BaseModel):
    date: date
    booked_quantity: Decimal
    unbooked_quantity: Decimal | None
    total_quantity: Decimal | None
    unresolved_commitment_count: int


class DemandDetail(BaseModel):
    history_start: date
    historical_weekly_sales: tuple[HistoricalWeeklySales, ...]
    weighted_weekly_baseline: Decimal | None
    baseline_weeks: int
    baseline_sales_weeks: int
    seasonal_adjustments: tuple[SeasonalAdjustment, ...]
    weekly_forecast: tuple[WeeklyDemand, ...]
    daily_demand: list[DailyDemandDetail]
    open_customer_orders: list[OpenCustomerOrder]


class OpenPurchaseOrder(BaseModel):
    po_no: str
    line_no: int | None
    source: str = "blue_tide"
    vendor_code: str
    vendor_name: str
    ordered_quantity: Decimal
    received_quantity: Decimal
    outstanding_quantity: Decimal
    original_unit: str
    normalized_outstanding_quantity: Decimal | None
    original_eta: date
    confirmed_arrival_date: date | None
    effective_arrival_date: date | None
    arrival_basis: ArrivalBasis
    included_in_dated_supply: bool


class OrderCalculation(BaseModel):
    projected_stockout_date: date | None
    earliest_new_order_arrival_date: date | None
    available_inventory_at_arrival: Decimal | None
    coverage_start: date | None
    coverage_end: date | None
    safety_stock: SafetyStock
    scheduled_incoming_during_coverage: list[DatedQuantity]
    pre_arrival_shortage: PreArrivalShortage | None
    peak_shortage: Decimal | None
    closing_requirement: Decimal | None
    recommended_purchase_quantity: Decimal | None
    explanation: str


class ItemDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category: str
    storage: str
    pack_size: str | None
    shelf_life_months: int | None
    upc: str | None
    default_bin: str | None


class RecommendationDetail(PlanningDates):
    summary: RecommendationSummary
    item_details: ItemDetails
    inventory_lots: list[InventoryLotDetail]
    demand: DemandDetail
    open_purchase_orders: list[OpenPurchaseOrder]
    projection_end: date
    daily_inventory_projection: tuple[ProjectedInventoryDay, ...]
    order_calculation: OrderCalculation
    data_quality_warnings: list[str]

