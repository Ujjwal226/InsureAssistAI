"""add storage_backend and storage_key to policy_documents

Revision ID: d4e8f2a1b3c0
Revises: c3d9e1f4a2b1
Create Date: 2026-12-11 03:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "d4e8f2a1b3c0"
down_revision: Union[str, Sequence[str], None] = "c3d9e1f4a2b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable storage_backend and storage_key columns to policy_documents."""
    op.add_column("policy_documents", sa.Column("storage_backend", sa.String(length=50), nullable=True))
    op.add_column("policy_documents", sa.Column("storage_key", sa.String(length=500), nullable=True))


def downgrade() -> None:
    """Remove storage_backend and storage_key columns from policy_documents."""
    op.drop_column("policy_documents", "storage_key")
    op.drop_column("policy_documents", "storage_backend")
