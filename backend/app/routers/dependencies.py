from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.repositories.purchasing import PurchasingData, load_purchasing_data
from app.services.purchasing_plan import HISTORY_START, PLANNING_DATE


def purchasing_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def load_planning_data(session: Annotated[Session, Depends(purchasing_session)]) -> PurchasingData:
    return load_purchasing_data(session, planning_date=PLANNING_DATE, history_start=HISTORY_START)

