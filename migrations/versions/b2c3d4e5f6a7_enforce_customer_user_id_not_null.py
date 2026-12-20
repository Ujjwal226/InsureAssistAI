"""enforce customer user_id not null

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-20 04:26:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    null_count = conn.execute(
        sa.text("SELECT COUNT(*) FROM customers WHERE user_id IS NULL")
    ).scalar_one()
    if null_count > 0:
        raise RuntimeError(
            f"Cannot enforce NOT NULL on customers.user_id: {null_count} customer(s) "
            "still have NULL user_id. Run scripts/bootstrap_owner.py first."
        )

    op.alter_column("customers", "user_id", nullable=False)


def downgrade() -> None:
    op.alter_column("customers", "user_id", nullable=True)
