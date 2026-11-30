# Kestrel Bay Inventory Planner

Dana, Kestrel Bay Seafood’s VP of Purchasing, spent half her Monday reconciling BlueTide exports in Excel. She needed to know which frozen products could run out before a new order arrived and which stock should be moved, discounted, or cleared. This app puts those decisions and the records behind them in one place.

## What I built

- **Purchasing recommendations.** A React dashboard shows projected stockouts, new-order arrival dates, and suggested quantities by SKU. The detail view shows the inventory projection, sales history, forecasts, customer commitments, and incoming POs.
- **Excess inventory.** The dashboard shows inventory coverage, sellable excess, expired and short-dated stock, and stock at risk of aging out. The SKU detail shows affected lots and the Harbor Cold Storage breakdown.
- **Inbound order tracking.** Dana can confirm a PO’s arrival date from the dashboard while preserving the original vendor ETA. Phone-order creation, updates, cancellation, and BlueTide reconciliation are available through the API.
- **Backend and data.** FastAPI serves the dashboard. PostgreSQL is the database for the imported BlueTide records. The backend accesses it through SQLAlchemy, and Alembic manages schema changes. The app uses password-protected accounts and revocable sessions.

## Assumptions

- **Starting inventory.** Use the latest complete snapshot on or before the November 16, 2026 planning date. In the sample data, that is November 15.
- **SKU review.** Flag products that have gone 90 days without a regular customer shipment. Keep them visible while Dana checks whether they are still carried.
- **Forecast.** Use regular sales to estimate typical demand, giving recent weeks more weight. Adjust for seasonal patterns when there is enough sales history.
- **Customer returns.** Count only positive invoiced shipments that qualify for the forecast, which excludes negative return quantities. Use the inventory snapshot to determine whether returned stock is sellable.
- **Daily projection.** The exports provide dates without timestamps. When a PO receipt and customer shipment fall on the same date, assume the PO arrives before the shipment. Use the earliest-expiring lots first. Treat overdue customer bookings as due on the planning date. Carry unfilled bookings forward and treat missed forecast demand as lost sales.
- **Order sizing.** Use a seven-day purchase coverage window from estimated arrival and an eight-week excess review window by default. Round case recommendations up to whole cases. Keep projected expiry risk separate from sellable excess.
- **Uncertain data.** Flag unresolved unit conversions and missing lot expiry dates. For an open PO with a future, unconfirmed ETA, use the later of the BlueTide date and the lead-time estimate.

## Out of scope

- Fresh seafood purchasing and sales workflows such as quotes, customer pricing, and surcharges.
- Automated PO placement, BlueTide synchronization, and warehouse transfers. The app uses an initial load of the supplied CSV exports.
- Harbor storage cost estimates. The exports contain neither pallet counts nor storage rates.

## Future Scope

- Add charts to help Dana and Marc see sales trends and understand where inventory needs attention.
- Run Dana’s Monday review with the dashboard and use her feedback to tune coverage settings, seasonal factors, and recommendations.
- Add a repeatable BlueTide import with validation, reconciliation, and a history of refreshes.
- Add dashboard controls for phone-order management and reconciliation, then verify the full Monday workflow in a browser.

## How I used AI

I used **OpenAI Codex** to profile the CSV exports, draft and implement the backend and React dashboard, and help verify the import, planning calculations, and frontend build. I used the kickoff and Dana’s later clarifications to guide business rules such as SKU eligibility, supplier buffers, and overdue PO handling.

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

## Live React dashboard

- [https://kestrel-bay-inventory-planner.onrender.com/](https://kestrel-bay-inventory-planner.onrender.com/)
