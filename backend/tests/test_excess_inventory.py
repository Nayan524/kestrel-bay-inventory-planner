from datetime import date, timedelta
from decimal import Decimal
from unittest import TestCase

from app.main import app
from app.models.inventory_on_hand import InventoryOnHand
from app.models.item import Item
from app.models.sales_line import SalesLine
from app.models.vendor import Vendor
from app.repositories.purchasing import PurchasingData, PurchasingItemData, SalesRecord
from app.routers.inventory import get_excess_inventory
from app.services.excess_inventory import calculate_excess_inventory, first_unsellable_date
from app.services.inventory_coverage import CoverageStatus

PLANNING = date(2026, 11, 16)
SNAPSHOT = date(2026, 11, 15)
HISTORY_START = PLANNING - timedelta(weeks=6)


def lot(number, quantity, expiry, *, location="HCS", unit="CS"):
    return InventoryOnHand(
        lot_no=number, location=location, qty=Decimal(quantity), uom=unit,
        expiry_date=expiry, snapshot_date=SNAPSHOT,
    )


def source(*lots, forecast=True, snapshot=SNAPSHOT):
    history = [
        SalesRecord(
            SalesLine(
                order_no=f"SO-{offset}", line_no=1, status="INVOICED",
                qty=Decimal(7), uom="CS", ext_price=Decimal(70),
                ship_date=HISTORY_START + timedelta(weeks=offset),
            ),
            "RESTAURANT",
        )
        for offset in range(6)
    ] if forecast else []
    group = PurchasingItemData(
        Item(item_code="SAL-TEST", description="Salmon", category="Salmon",
             sell_uom="CS", pack_size="10x2lb", status="ACTIVE"),
        Vendor(vendor_code="AFS", country="Chile"),
        inventory_lots=list(lots),
        invoiced_sales=history,
    )
    return PurchasingData(PLANNING, HISTORY_START, snapshot, {"SAL-TEST": group})


class ExcessInventoryTests(TestCase):
    def test_fefo_excludes_expiry_risk_from_excess_and_reports_harbor_subset(self):
        data = source(
            lot("early", 10, date(2027, 5, 19)),
            lot("harbor-long", 70, date(2027, 9, 30)),
            lot("nb-long", 20, date(2027, 10, 31), location="NB"),
            lot("expired", 3, PLANNING),
            lot("short", 80, date(2027, 5, 15), unit="LB"),
            lot("hold", 9, date(2027, 7, 31), location="QA-HOLD"),
        )
        result = calculate_excess_inventory(data)
        item, = result.items
        self.assertEqual(result.coverage_end, date(2027, 1, 10))
        self.assertAlmostEqual(item.forecasted_weekly_demand, 7)
        self.assertEqual(item.total_physical_inventory, 107)
        self.assertEqual(item.sellable_inventory, 100)
        self.assertAlmostEqual(item.at_risk_quantity, 6)
        self.assertAlmostEqual(item.excess_quantity, 38)
        self.assertEqual(item.harbor.total_physical_inventory, 87)
        self.assertAlmostEqual(item.harbor.at_risk_quantity, 6)
        self.assertAlmostEqual(item.harbor.excess_quantity, 18)
        self.assertEqual(item.harbor.expired_quantity, 3)
        self.assertEqual(item.harbor.short_dated_quantity, 4)
        self.assertEqual(len(item.recommended_actions), 4)
        early = next(entry for entry in item.lots if entry.lot_no == "early")
        self.assertEqual(early.projected_unsellable_date, date(2026, 11, 20))
        self.assertEqual(early.excess_quantity, 0)
        self.assertEqual(item.inventory_coverage.covered_days, 94)
        self.assertEqual(item.inventory_coverage.status, CoverageStatus.STOCKOUT)

    def test_risk_after_cutoff_is_subtracted_from_the_same_lot(self):
        data = source(lot("harbor", 80, date(2027, 7, 17)))
        default = calculate_excess_inventory(data).items[0]
        wider = calculate_excess_inventory(data, coverage_weeks=9).items[0]
        self.assertEqual((default.excess_quantity, default.at_risk_quantity), (7, 17))
        self.assertEqual((wider.excess_quantity, wider.at_risk_quantity), (0, 17))
        self.assertEqual(default.lots[0].projected_unsellable_date, date(2027, 1, 18))

    def test_incomplete_forecast_keeps_static_counts_and_flags_unknown_results(self):
        data = source(
            lot("eligible", 10, date(2027, 7, 17)),
            lot("expired", 3, PLANNING),
            lot("unverified", 5, date(2027, 5, 15), unit="EA"),
            lot("adjustment", -2, None, location="NB"),
            forecast=False,
        )
        item = calculate_excess_inventory(data).items[0]
        self.assertEqual(item.expired_quantity, 3)
        self.assertIsNone(item.excess_quantity)
        self.assertIsNone(item.at_risk_quantity)
        self.assertEqual(item.inventory_coverage.status, CoverageStatus.INCOMPLETE_DEMAND)
        self.assertTrue(any("could not be converted" in warning for warning in item.data_quality_warnings))
        self.assertTrue(any("negative adjustment" in warning for warning in item.data_quality_warnings))

    def test_missing_snapshot_and_zero_sellable_stock_are_distinct(self):
        absent = calculate_excess_inventory(source(snapshot=None)).items[0]
        empty = calculate_excess_inventory(source(forecast=False)).items[0]
        self.assertIsNone(absent.total_physical_inventory)
        self.assertEqual(absent.inventory_coverage.status, CoverageStatus.INVENTORY_UNAVAILABLE)
        self.assertEqual(empty.total_physical_inventory, 0)
        self.assertEqual(empty.at_risk_quantity, 0)

    def test_excess_uses_seasonally_adjusted_weeks(self):
        data = source(lot("long", 120, date(2027, 10, 31)))
        first_week = date(2025, 11, 3)
        groups = {}
        for sku in ("SHR-A", "SHR-B"):
            group = source().by_sku["SAL-TEST"]
            group.item.item_code = sku
            group.item.category = "Shrimp"
            group.invoiced_sales = []
            for offset in range((PLANNING - first_week).days // 7):
                week = first_week + timedelta(weeks=offset)
                thursday = week + timedelta(days=3)
                cases = 14 if thursday >= date(thursday.year, 11, 15) else 7
                group.invoiced_sales.append(
                    SalesRecord(
                        SalesLine(
                            order_no=f"SO-{offset}", line_no=1, status="INVOICED",
                            qty=Decimal(cases), uom="CS", ext_price=Decimal(70), ship_date=week,
                        ),
                        "RESTAURANT",
                    )
                )
            groups[sku] = group
        groups["SHR-A"].inventory_lots = data.by_sku["SAL-TEST"].inventory_lots
        report = calculate_excess_inventory(PurchasingData(PLANNING, first_week, SNAPSHOT, groups))
        item = report.items[0]
        self.assertAlmostEqual(item.forecasted_weekly_demand, 14)
        self.assertAlmostEqual(item.excess_quantity, 15)
        self.assertEqual(item.at_risk_quantity, 0)

    def test_calendar_boundary_clamps_end_of_month(self):
        self.assertEqual(first_unsellable_date(date(2027, 2, 28)), date(2026, 9, 1))

    def test_backend_route_uses_configurable_coverage(self):
        path = app.openapi()["paths"]["/api/inventory/excess"]["get"]
        parameter = next(param for param in path["parameters"] if param["name"] == "coverage_weeks")
        self.assertEqual(parameter["schema"]["default"], 8)
        report = get_excess_inventory(source(), coverage_weeks=4)
        self.assertEqual(report.coverage_weeks, 4)
        self.assertEqual(report.planning_date, PLANNING)
        with self.assertRaises(ValueError):
            calculate_excess_inventory(source(), coverage_weeks=0)

