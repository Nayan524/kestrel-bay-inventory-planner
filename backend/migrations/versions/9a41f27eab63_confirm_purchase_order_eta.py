"""Store manually confirmed purchase order arrival dates."""

import sqlalchemy as sa
from alembic import op

revision = "9a41f27eab63"
down_revision = "026cb38ae68d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("purchase_orders", sa.Column("confirmed_arrival_date", sa.Date(), nullable=True))
    op.create_check_constraint(
        "ck_purchase_orders_confirmed_on_or_after_order",
        "purchase_orders",
        "confirmed_arrival_date >= order_date",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_purchase_orders_confirmed_on_or_after_order", "purchase_orders", type_="check"
    )
    op.drop_column("purchase_orders", "confirmed_arrival_date")

