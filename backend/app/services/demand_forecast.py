from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from statistics import median

from dateutil.easter import easter

from app.repositories.purchasing import PurchasingData, PurchasingItemData
from app.services.sellable_inventory import case_weight_in_pounds, normalize_quantity

WEEK = timedelta(weeks=1)
MIN_BASELINE_SALES_WEEKS = 4
BASELINE_HALF_LIFE_WEEKS = 8
SEASON_COMPARISON_WEEKS = 13
MIN_SEASON_WEEKS = 2
MIN_COMPARISON_WEEKS = 4
MIN_SEASON_SKUS = 2
HOLIDAY_CATEGORIES = frozenset({"shrimp", "crab", "lobster"})
LENT_CATEGORIES = frozenset({"groundfish", "pangasius", "tilapia"})


class Season(StrEnum):
    REGULAR = "regular"
    HOLIDAY = "holiday"
    LENT = "lent"
    SUMMER = "summer"


@dataclass(frozen=True)
class WeeklyDemand:
    week_start: date
    quantity: Decimal | None
    season: Season
    seasonal_factor: Decimal
    seasonal_factor_estimated: bool


@dataclass(frozen=True)
class HistoricalWeeklySales:
    week_start: date
    quantity: Decimal | None
    season: Season


@dataclass(frozen=True)
class SeasonalAdjustment:
    season: Season
    factor: Decimal
    estimated: bool


@dataclass(frozen=True)
class DemandForecast:
    selling_unit: str
    weekly_baseline: Decimal | None
    baseline_weeks: int
    baseline_sales_weeks: int
    unreliable_conversion_weeks: tuple[date, ...]
    weeks: tuple[WeeklyDemand, ...]
    historical_weeks: tuple[HistoricalWeeklySales, ...] = ()
    seasonal_adjustments: tuple[SeasonalAdjustment, ...] = ()


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _season(week: date, category: str) -> Season:
    thursday = week + timedelta(days=3)
    year = thursday.year
    if category in HOLIDAY_CATEGORIES and thursday >= date(year, 11, 15):
        return Season.HOLIDAY
    if category in LENT_CATEGORIES:
        easter_sunday = easter(year)
        if easter_sunday - timedelta(days=46) <= thursday <= easter_sunday:
            return Season.LENT
    if 6 <= thursday.month <= 8:
        return Season.SUMMER
    return Season.REGULAR


def _weekly_shipments(
    group: PurchasingItemData, history_weeks: tuple[date, ...]
) -> tuple[dict[date, Decimal], tuple[date, ...]]:
    quantities = dict.fromkeys(history_weeks, Decimal(0))
    unreliable = set()
    selling_unit = group.item.sell_uom
    pack_weight = case_weight_in_pounds(group.item.pack_size)
    for record in group.invoiced_sales:
        line = record.line
        week = _week_start(line.ship_date)
        if (
            week not in quantities
            or line.status != "INVOICED"
            or line.qty <= 0
            or line.ext_price <= 0
            or record.customer_type == "INTERNAL"
            or line.order_no == "SO-245503"
        ):
            continue
        quantity = normalize_quantity(line.qty, line.uom, selling_unit, pack_weight)
        if quantity is None:
            unreliable.add(week)
        else:
            quantities[week] += quantity
    for week in unreliable:
        del quantities[week]
    return quantities, tuple(sorted(unreliable))


def _seasonal_ratios(
    seasonal: dict[Season, list[tuple[date, Decimal]]],
    regular: dict[date, Decimal],
) -> dict[Season, Decimal]:
    ratios = {}
    for season, weeks in seasonal.items():
        comparisons = []
        for week, quantity in weeks:
            comparable = [
                amount
                for regular_week, amount in regular.items()
                if abs(regular_week - week) <= SEASON_COMPARISON_WEEKS * WEEK
            ]
            if len(comparable) >= MIN_COMPARISON_WEEKS and sum(comparable) > 0:
                comparisons.append(quantity / (sum(comparable) / len(comparable)))
        if len(comparisons) >= MIN_SEASON_WEEKS:
            ratios[season] = sum(comparisons) / len(comparisons)
    return ratios


def _weighted_baseline(regular: dict[date, Decimal], forecast_start: date) -> Decimal:
    weighted_quantity = Decimal(0)
    total_weight = Decimal(0)
    for week, quantity in regular.items():
        age_weeks = (forecast_start - week) // WEEK - 1
        weight = Decimal(2) ** (-Decimal(age_weeks) / BASELINE_HALF_LIFE_WEEKS)
        weighted_quantity += quantity * weight
        total_weight += weight
    return weighted_quantity / total_weight


def forecast_weekly_demand(
    data: PurchasingData, *, forecast_weeks: int
) -> dict[str, DemandForecast]:
    """Forecast shipment demand in selling units for Monday-to-Sunday weeks."""
    if forecast_weeks < 1:
        raise ValueError("forecast_weeks must be positive")

    forecast_start = _week_start(data.planning_date)
    history_start = _week_start(data.history_start)
    if history_start < data.history_start:
        history_start += WEEK
    history_weeks = tuple(
        history_start + index * WEEK
        for index in range((forecast_start - history_start) // WEEK)
    )

    seasonal_samples: dict[Season, list[Decimal]] = defaultdict(list)
    sku_history = {}
    for sku, group in data.by_sku.items():
        category = group.item.category.strip().lower()
        quantities, unreliable = _weekly_shipments(group, history_weeks)
        regular = {}
        seasonal = defaultdict(list)
        for week, quantity in quantities.items():
            season = _season(week, category)
            if season == Season.REGULAR:
                regular[week] = quantity
            else:
                seasonal[season].append((week, quantity))
        for season, ratio in _seasonal_ratios(seasonal, regular).items():
            seasonal_samples[season].append(ratio)
        history = tuple(
            HistoricalWeeklySales(week, quantities.get(week), _season(week, category))
            for week in history_weeks
        )
        sku_history[sku] = (category, regular, unreliable, history)

    factors = {
        season: median(samples)
        for season, samples in seasonal_samples.items()
        if len(samples) >= MIN_SEASON_SKUS
    }
    upcoming_weeks = tuple(forecast_start + index * WEEK for index in range(forecast_weeks))
    results = {}
    for sku, (category, regular, unreliable, history) in sku_history.items():
        sales_weeks = sum(quantity > 0 for quantity in regular.values())
        baseline = (
            _weighted_baseline(regular, forecast_start)
            if sales_weeks >= MIN_BASELINE_SALES_WEEKS
            else None
        )
        weeks = []
        for week in upcoming_weeks:
            season = _season(week, category)
            factor = factors.get(season, Decimal(1))
            weeks.append(
                WeeklyDemand(
                    week_start=week,
                    quantity=baseline * factor if baseline is not None else None,
                    season=season,
                    seasonal_factor=factor,
                    seasonal_factor_estimated=season in factors,
                )
            )
        applicable_seasons = [Season.SUMMER]
        if category in HOLIDAY_CATEGORIES:
            applicable_seasons.append(Season.HOLIDAY)
        if category in LENT_CATEGORIES:
            applicable_seasons.append(Season.LENT)
        results[sku] = DemandForecast(
            selling_unit=data.by_sku[sku].item.sell_uom,
            weekly_baseline=baseline,
            baseline_weeks=len(regular),
            baseline_sales_weeks=sales_weeks,
            unreliable_conversion_weeks=unreliable,
            weeks=tuple(weeks),
            historical_weeks=history,
            seasonal_adjustments=tuple(
                SeasonalAdjustment(season, factors.get(season, Decimal(1)), season in factors)
                for season in applicable_seasons
            ),
        )
    return results

