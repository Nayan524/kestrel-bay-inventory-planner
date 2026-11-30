# Kestrel Bay Inventory Planner

Dana, Kestrel Bay Seafood’s VP of Purchasing, spent half her Monday reconciling BlueTide exports in Excel. She needed to know which frozen products could run out before a new order arrived and which stock should be moved, discounted, or cleared. This app puts those decisions and the records behind them in one place.

## What I built

- **Purchasing recommendations.** A React dashboard shows projected stockouts, new-order arrival dates, and suggested quantities by SKU. The detail view shows the inventory projection, sales history, forecasts, customer commitments, and incoming POs.
- **Excess inventory.** The dashboard shows inventory coverage, sellable excess, expired and short-dated stock, and stock at risk of aging out. The SKU detail shows affected lots and the Harbor Cold Storage breakdown.
- **Inbound order tracking.** Dana can confirm a PO’s arrival date from the dashboard while preserving the original vendor ETA. Phone-order creation, updates, cancellation, and BlueTide reconciliation are available through the API.
- **Backend and data.** FastAPI serves the dashboard. SQLAlchemy and PostgreSQL store the imported BlueTide records, and Alembic manages the schema. The app uses password-protected accounts and revocable sessions.

## Assumptions

- The planning date is **November 16, 2026**. Use the latest full inventory snapshot on or before that date, **November 15** in the supplied data.
- Plan for frozen, nonlegacy SKUs. Dana confirmed `LOB-MEAT` and `PAN-PORT4` are active and `SHR-6170` is discontinued. Other frozen SKUs with uncertain status or no qualifying shipments in 90 days stay visible for review.
- Pool sellable inventory across New Bedford, Providence, and Harbor. Exclude holds, damage, and lots with less than six calendar months remaining from standard-sale stock. Consume eligible lots by earliest expiry first.
- Use the SKU’s selling unit. Convert cases and pounds only when a reliable case weight is available. Round recommended case purchases up to whole cases.
- Forecast from qualifying invoiced shipments using a recency-weighted baseline and seasonal adjustments. Exclude samples, credits, internal transfers, and the one-off cruise order. Count booked customer orders once and treat overdue bookings as due on the planning date.
- Use Dana’s vendor lead-time overrides and safety buffers of **14 days overseas** and **seven days for Canada, Alaska, and Maine**. The default purchase coverage period is seven days from arrival, and the default excess window is eight weeks. Excess excludes stock already assigned to expiry risk.
- Keep overdue POs out of the dated projection until an ETA is confirmed. Count phone orders for up to 14 days or until a matching BlueTide line appears. Match on SKU and equivalent ordered quantity, and flag ambiguous matches for review.

## Out of scope

- Fresh seafood purchasing and sales workflows such as quotes, customer pricing, and surcharges.
- Automated PO placement, BlueTide synchronization, and warehouse transfers. The app uses an initial load of the supplied CSV exports.
- Harbor storage cost estimates. The exports contain neither pallet counts nor storage rates.

## What I’d do next

- Run Dana’s Monday review with the dashboard and use her feedback to tune coverage settings, seasonal factors, and recommendations.
- Add a repeatable BlueTide import with validation, reconciliation, and a history of refreshes.
- Add dashboard controls for phone-order management and reconciliation, then verify the full Monday workflow in a browser.

## How I used AI

I used **OpenAI Codex** to review the kickoff transcript and profile the CSV exports, draft and implement the backend and React dashboard, and help verify the import, planning calculations, and frontend build. I used the kickoff and Dana’s later clarifications to guide business rules such as SKU eligibility, supplier buffers, and overdue PO handling.

## Local development

The project was set up with Python 3.11 and Node.js 24. Run the commands below in PowerShell.

### Backend and PostgreSQL

From the repository root:

```powershell
Set-Location backend
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` in `backend/.env` to match your PostgreSQL instance. Git ignores that file. On a fresh database, apply the migrations and create a dashboard account:

```powershell
& .\.venv\Scripts\python.exe -m alembic upgrade head
& .\.venv\Scripts\python.exe -m app.create_user dana
```

The account command prompts for a password without displaying it. A fresh database also needs the six modeled BlueTide CSVs loaded before the dashboard can show results. The price list is outside the current schema.

Start FastAPI from `backend`:

```powershell
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Check [database health](http://127.0.0.1:8000/api/health/db) or open the [FastAPI docs](http://127.0.0.1:8000/docs). In the API docs, sign in with `POST /api/auth/login`. For sign-in and other write requests, include the `X-CSRF-Protection` header with the value `1`. The session cookie expires after eight hours. Set `AUTH_COOKIE_SECURE=true` when serving the app over HTTPS.

### Frontend

In a second PowerShell window, from the repository root:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open [the React dashboard](http://localhost:5173) and sign in as `dana`. Vite forwards API requests to FastAPI on port 8000.
