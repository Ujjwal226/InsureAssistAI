"""add policy_chunks_v2 staging table for fastembed reindexing

Revision ID: f6a0b4c3d5e2
Revises: e5f9a3b2c4d1
Create Date: 2026-12-11 04:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = "f6a0b4c3d5e2"
down_revision: Union[str, Sequence[str], None] = "e5f9a3b2c4d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create policy_chunks_v2 table and HNSW index."""
    op.create_table(
        "policy_chunks_v2",
        sa.Column("chunk_id", sa.String(length=255), nullable=False),
        sa.Column("policy_id", sa.String(length=64), nullable=False),
        sa.Column("document_id", sa.String(length=64), nullable=False),
        sa.Column("source_document", sa.String(length=255), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(length=255), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("embedding_model", sa.String(length=255), nullable=False),
        sa.Column("embedding_backend", sa.String(length=50), nullable=False),
        sa.Column("embedding_version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("chunk_id"),
    )
    op.create_index("ix_policy_chunks_v2_policy_id", "policy_chunks_v2", ["policy_id"], unique=False)
    op.create_index("ix_policy_chunks_v2_document_id", "policy_chunks_v2", ["document_id"], unique=False)
    op.create_index(
        "ix_policy_chunks_v2_policy_version",
        "policy_chunks_v2",
        ["policy_id", "version"],
        unique=False,
    )
    op.execute(
        "CREATE INDEX ix_policy_chunks_v2_embedding_hnsw ON policy_chunks_v2 "
        "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )


def downgrade() -> None:
    """Drop policy_chunks_v2 table."""
    op.drop_index("ix_policy_chunks_v2_embedding_hnsw", table_name="policy_chunks_v2")
    op.drop_index("ix_policy_chunks_v2_policy_version", table_name="policy_chunks_v2")
    op.drop_index("ix_policy_chunks_v2_document_id", table_name="policy_chunks_v2")
    op.drop_index("ix_policy_chunks_v2_policy_id", table_name="policy_chunks_v2")
    op.drop_table("policy_chunks_v2")
