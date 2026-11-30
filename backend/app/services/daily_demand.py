from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.models.sales_line import SalesLine
from app.repositories.purchasing import PurchasingData
from app.services.demand_forecast import DemandForecast
from app.services.sellable_inventory import case_weight_in_pounds, normalize_quantity

ZERO = Decimal(0)


@dataclass(frozen=True)
class DailyDemand:
    booked_quantity: Decimal
    unbooked_quantity: Decimal | None
    unresolved_commitments: tuple[SalesLine, ...] = ()

    @property
    def total_quantity(self) -> Decimal | None:
        if self.unbooked_quantity is None or self.unresolved_commitments:
            return None
        return self.booked_quantity + self.unbooked_quantity


@dataclass(frozen=True)
class BookedCommitment:
    line: SalesLine
    due_date: date
    normalized_quantity: Decimal | None


@dataclass(frozen=True)
class DailyDemandSchedule:
    selling_unit: str
    by_date: dict[date, DailyDemand]
    commitments: tuple[BookedCommitment, ...] = ()


def calculate_daily_demand(
    data: PurchasingData, forecasts: dict[str, DemandForecast]
) -> dict[str, DailyDemandSchedule]:
    """Combine dated commitments and the portion of weekly demand still unbooked."""
    schedules = {}
    for sku, group in data.by_sku.items():
        selling_unit = group.item.sell_uom
        case_weight = case_weight_in_pounds(group.item.pack_size)
        booked: dict[date, Decimal] = defaultdict(Decimal)
        unresolved: dict[date, list[SalesLine]] = defaultdict(list)
        seen_lines: set[tuple[str, int]] = set()
        commitments = []

        for record in group.open_commitments:
            line = record.line
            if line.status != "OPEN" or record.customer_type == "INTERNAL" or line.qty <= 0:
                continue
            key = (line.order_no, line.line_no)
            if key in seen_lines:
                continue
            seen_lines.add(key)
            due_date = max(line.ship_date, data.planning_date)
            quantity = normalize_quantity(line.qty, line.uom, selling_unit, case_weight)
            commitments.append(BookedCommitment(line, due_date, quantity))
            if quantity is None:
                unresolved[due_date].append(line)
            else:
                booked[due_date] += quantity

        by_date = {
            day: DailyDemand(booked.get(day, ZERO), None, tuple(unresolved.get(day, ())))
            for day in booked.keys() | unresolved.keys()
        }
        forecast = forecasts.get(sku)
        if forecast is not None:
            if forecast.selling_unit != selling_unit:
                raise ValueError(f"Forecast selling unit does not match item {sku}")
            for week in forecast.weeks:
                last_day = week.week_start + timedelta(days=6)
                first_day = max(week.week_start, data.planning_date)
                days = [
                    first_day + timedelta(days=offset)
                    for offset in range((last_day - first_day).days + 1)
                ]
                if not days:
                    continue

                unbooked: list[Decimal | None] = [None] * len(days)
                if week.quantity is not None and not any(day in unresolved for day in days):
                    weekly_booked = sum((booked.get(day, ZERO) for day in days), ZERO)
                    remainder = max(week.quantity - weekly_booked, ZERO)
                    share = remainder / len(days)
                    unbooked = [share] * (len(days) - 1)
                    unbooked.append(remainder - sum(unbooked, ZERO))

                for day, quantity in zip(days, unbooked, strict=True):
                    by_date[day] = DailyDemand(
                        booked.get(day, ZERO), quantity, tuple(unresolved.get(day, ()))
                    )

        schedules[sku] = DailyDemandSchedule(
            selling_unit, dict(sorted(by_date.items())), tuple(commitments)
        )
    return schedules

