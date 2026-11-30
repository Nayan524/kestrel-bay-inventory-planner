from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine
from app.routers.auth import require_session, router as auth_router
from app.routers.inventory import router as inventory_router
from app.routers.manual_orders import router as manual_orders_router
from app.routers.purchase_orders import router as purchase_orders_router
from app.routers.purchasing import router as purchasing_router

app = FastAPI(title="Kestrel Bay Inventory Planner")
app.include_router(auth_router)
for router in (purchasing_router, inventory_router, purchase_orders_router, manual_orders_router):
    app.include_router(router, dependencies=[Depends(require_session)])


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/health/db")
def database_health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503, detail="Database unavailable"
        ) from None
    return {"status": "ok"}


static_dir = Path(__file__).resolve().parents[1] / "static"
if static_dir.is_dir():
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
