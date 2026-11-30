from alembic import context

from app.config import settings
from app.database import Base, engine
from app.models.auth import AuthSession, AuthUser  # noqa: F401
from app.models.customer import Customer  # noqa: F401
from app.models.inventory_on_hand import InventoryOnHand  # noqa: F401
from app.models.item import Item  # noqa: F401
from app.models.manual_purchase_order import ManualPurchaseOrder  # noqa: F401
from app.models.purchase_order import PurchaseOrder  # noqa: F401
from app.models.sales_line import SalesLine  # noqa: F401
from app.models.vendor import Vendor  # noqa: F401

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

