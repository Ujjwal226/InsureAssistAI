"""add policy_chunks pgvector table

Revision ID: c3d9e1f4a2b1
Revises: bb4c5a6264f3
Create Date: 2026-12-11 03:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = "c3d9e1f4a2b1"
down_revision: Union[str, Sequence[str], None] = "bb4c5a6264f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create pgvector extension and policy_chunks table."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "policy_chunks",
        sa.Column("chunk_id", sa.String(length=255), nullable=False),
        sa.Column("policy_id", sa.String(length=64), nullable=False),
        sa.Column("document_id", sa.String(length=64), nullable=False),
        sa.Column("source_document", sa.String(length=255), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(length=255), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("chunk_id"),
    )
    op.create_index("ix_policy_chunks_policy_id", "policy_chunks", ["policy_id"], unique=False)
    op.create_index("ix_policy_chunks_document_id", "policy_chunks", ["document_id"], unique=False)
    op.create_index(
        "ix_policy_chunks_policy_version",
        "policy_chunks",
        ["policy_id", "version"],
        unique=False,
    )
    op.execute(
        "CREATE INDEX ix_policy_chunks_embedding_hnsw ON policy_chunks "
        "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )


def downgrade() -> None:
    """Drop policy_chunks table."""
    op.drop_index("ix_policy_chunks_embedding_hnsw", table_name="policy_chunks")
    op.drop_index("ix_policy_chunks_policy_version", table_name="policy_chunks")
    op.drop_index("ix_policy_chunks_document_id", table_name="policy_chunks")
    op.drop_index("ix_policy_chunks_policy_id", table_name="policy_chunks")
    op.drop_table("policy_chunks")
