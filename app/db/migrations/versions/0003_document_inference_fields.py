"""add missing document status values and inference columns

Revision ID: 0003_document_inference_fields
Revises: 0002_audit_logs
Create Date: 2026-05-17

Adds:
  - overall_risk_score (Float) to documents
  - risk_score (Integer) and risk_rationale (Text) to clauses
  - Missing document_status enum values: queued, completed
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision: str = "0003_document_inference_fields"
down_revision: str | None = "0002_audit_logs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Add new document_status enum values ────────────────
    # PostgreSQL requires ALTER TYPE to add enum values
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'queued'")
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'completed'")

    # ── Add overall_risk_score to documents ─────────────────
    op.add_column(
        "documents",
        sa.Column("overall_risk_score", sa.Float(), nullable=True),
    )

    # ── Add inference columns to clauses ────────────────────
    op.add_column(
        "clauses",
        sa.Column("risk_score", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "clauses",
        sa.Column("risk_rationale", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("clauses", "risk_rationale")
    op.drop_column("clauses", "risk_score")
    op.drop_column("documents", "overall_risk_score")
    # NOTE: PostgreSQL does not support removing enum values without dropping/recreating the type
