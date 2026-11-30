# kestrel-bay-inventory-planner
A purchasing intelligence system for Kestrel Bay Seafood that forecasts demand, predicts stockouts, identifies excess inventory, and provides explainable purchasing recommendations.


## Assumptions

- Use Monday, November 16, 2026 as the business date for every MVP calculation. Use the latest whole inventory snapshot on or before that date, November 15 in the supplied data. Display the snapshot date separately from the business date.
- The purchasing and excess APIs share frozen SKU eligibility. Exclude legacy `ZZ*` items and Dana's confirmed discontinued item `SHR-6170`. Include her confirmed active items `LOB-MEAT` and `PAN-PORT4`. For other frozen SKUs, flag a discontinued master status or no qualifying shipments in the last 90 calendar days for review while keeping the SKU visible. A qualifying shipment uses the same invoiced sales rules as forecasting. The repository accepts a configurable inactivity period. Keep the canonical item record for each normalized item code, and flag conflicting master records during import.
- Pool New Bedford, Providence, and Harbor for buying decisions. Exclude QA-HOLD, DAMAGED, and expired lots from available supply. Treat negative on-hand rows as reconciliation exceptions and flag affected recommendations as provisional. Exclude positive lots with missing expiry until verified. For standard sales, a lot is eligible while it has at least six calendar months remaining. Flag the six-month boundary and shorter-dated stock for review, and model lots aging out of standard availability during the projection. Treat near-date stock as a disposition opportunity. Report Harbor exposure by lot and quantity pending pallet counts and the storage rate.
- Use the item's selling unit for planning and show original units in the drill-down. Convert between cases and pounds only when net case weight is known. Interpret `#` as pounds and `10/2#` as ten two-pound packs, pending Dana's confirmation. Convert kilograms to pounds and flag any unknown pack or catch-weight conversion that affects planning. Preserve fractional quantities until order presentation and round case recommendations up to whole cases. Vendor minimums and multiples need confirmation.
- Treat positive, paid, external invoiced shipments as historical demand, keyed by ship date through the business date. Parse ISO dates and explicit US month/day/year dates. Exclude credits, samples, transfers and cancellations, and record an auditable exclusion for cruise order `SO-245503`. Keep open orders as commitments by scheduled ship date, treating overdue commitments as due immediately. Use booked quantities to cover forecast demand in the same weekly bucket and add only the unbooked forecast remainder. Show commitments and forecast separately.
- For future receipts, use deduplicated open PO lines with a positive ordered-minus-received balance. Use a confirmed ETA when available, otherwise provisionally use the later of the export ETA and order date plus effective lead time for future-dated lines. Show overdue lines as unscheduled inbound until Dana confirms an ETA on or after the planning date. Save confirmed dates separately by PO line and retain the original vendor ETA. Flag a SKU when the known overdue balance could cover the first projected shortage if received in time. Preserve original dates and show the planning date and its basis. Count each exact duplicate line once and flag conflicting duplicates for review.
- Use 84 days for Bien Xanh and show the 70–84 day range. Use 42 days for Austral Frío, 14 days for Maritime Northern Pack, and 21 days for the Maine vendor's two-to-three-week range. Use valid source lead times for other purchasing vendors and flag missing values. Use Dana's confirmed safety stock buffers of 14 days for overseas imports and seven for suppliers from Canada, Alaska, and Maine. The vendor master has no state field, so use vendor codes `ASP` (Aleutian Shore Products, Alaska) and `DLC` (Downeast Lobster Co., Maine) for those two US suppliers. Other domestic suppliers retain a zero-day default. A vendor-specific buffer can override these defaults. Sum the season-adjusted forecast starting the calendar day after the estimated new-order arrival, using one-seventh of the weekly forecast for each covered day. A positive buffer requires forecast coverage for the whole window. Use a configurable order coverage period starting on the estimated arrival date, with seven days as the default. Size the order to avoid shortages throughout that period and leave the calculated safety stock at its end. Report pre-arrival shortages separately. Include outstanding booked backlog in the order calculation and leave pre-arrival lost sales out of it. Keep lead times and buffers editable with a recorded reason.
- Forecast weekly from completed shipment weeks. Use all usable nonseasonal history for the baseline, weighted with an eight-week half-life. Require at least four nonseasonal weeks with eligible sales. A genuine zero-sales week contributes zero, and an unresolved conversion excludes the affected week. Classify each week by its Thursday. Holiday demand covers shrimp, crab, and lobster from November 15 through December 31. Lent covers groundfish, pangasius, and tilapia from Ash Wednesday through Easter. Summer covers all frozen products from June through August. Estimate seasonal factors across eligible SKUs by comparing seasonal weeks with regular weeks within 13 weeks and taking the median of SKU-level ratios. Require two usable seasonal weeks per SKU, four comparison weeks for each seasonal week, and two contributing SKUs. Use a neutral factor of 1 when the evidence is insufficient. The export covers about one annual cycle, so review the factors with Dana.
- Define excess as standard-sale supply above forecast need through the lead time, review cycle, and safety-stock period, after accounting for commitments and lot eligibility. Report near-date and expired inventory separately to avoid counting it twice. Show excess and shortage quantities in the item's selling unit. A handled action records Dana's note and status while preserving visible stockout risk. Record phone orders in the SKU's selling unit, using the vendor-provided ETA. Count open phone orders from their order date up to, but excluding, the date 14 calendar days later. Use the business planning date to determine validity. Unmatched phone orders outside that window remain in the database and prompt Dana to verify them. A unique, unclaimed BlueTide line with the same SKU and ordered quantity in the SKU's selling unit supersedes a phone order in projections. Consider non-cancelled BlueTide lines dated from phone placement through the planning date. Vendor and ETA are review context. Ambiguous matches are withheld pending review. An overdue but still valid phone order stays unscheduled until its ETA is updated. Cancel the phone order if it will not ship, or reconcile it to the matching BlueTide line once recorded there. List candidate lines at `GET /api/purchasing/manual-orders/{order_id}/matches`. Confirmation uses the same matching rules and records a unique link to the BlueTide PO and line number. Once linked, only the BlueTide line can contribute inbound supply.


- The daily stockout projection adds scheduled receipts before same-day demand. Opening stock is consumed by earliest expiry first and falls out of availability below six calendar months remaining. Incoming PO balances have no lot expiry, so the projection uses them after stock with known expiry and keeps them eligible through the projection horizon. Unfilled bookings carry forward as backlog. Unfilled unbooked forecast is lost demand.

- The purchasing API reads sales history from November 1, 2025 and uses a shared horizon of at least 13 forecast weeks. Extend it to cover each estimated arrival, order coverage window, and safety buffer.

- Inventory coverage counts complete calendar days from the planning date before opening sellable stock first fails to meet daily seasonal demand, including booked orders counted once. Use the shared FEFO and shelf-life rules with no incoming receipts. When stock covers the full horizon, report the number of days as a lower bound. When demand data is incomplete, report only the complete days before the first gap. A complete horizon with zero demand has no finite coverage estimate.

- The excess inventory API uses an eight-week coverage window by default. Set `coverage_weeks` to a whole number from 1 through 104 to change it. Project opening stock through at least the window end and the latest date a sellable lot can age out. Calculate excess from opening lots still on hand after the coverage window, subtracting the quantity projected to age out later from each of those lots. Use the season-adjusted daily demand schedule and no incoming POs. Expired, already short-dated, future at-risk and sellable excess quantities are separate categories. Harbor figures are part of the SKU totals. Physical inventory sums positive warehouse balances with verified conversions, including expired and short-dated stock. Hold and damaged lots remain visible but do not contribute to the warehouse totals. Missing conversions make the affected totals partial. If incomplete demand could change the projected lot outcomes, leave excess and at-risk quantities unknown. Harbor storage costs are unavailable without pallet counts and rates.

## Local development

Run these commands from the repository root in PowerShell. Python 3.11 and Node.js 24 were used for setup.

### Backend and PostgreSQL

```powershell
Set-Location backend
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Create an empty PostgreSQL database in pgAdmin. Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` in `backend/.env` to match your local instance. For a password containing spaces or a literal `#`, enclose the value in quotes. Git ignores the local `.env`. Keep `.env.example` free of secrets.

From `backend`, start FastAPI:

```powershell
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open [FastAPI docs](http://127.0.0.1:8000/docs) or call `/api/health` to check the app. Call `/api/health/db` to verify PostgreSQL with a read-only query. It returns HTTP 503 if the connection or query fails.

Alembic uses the same database settings as FastAPI. From `backend`, run `& .\.venv\Scripts\python.exe -m alembic heads` to check the migration directory or `& .\.venv\Scripts\python.exe -m alembic current` to check the connected database's revision. The migration directory starts empty and will receive its first revision when data models are added.

### Frontend

In a second terminal, from the repository root:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open [the React app](http://localhost:5173). In development, Vite forwards `/api` requests to FastAPI on port 8000.
