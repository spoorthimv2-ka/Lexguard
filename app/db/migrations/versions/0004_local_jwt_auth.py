"""Add password hash for local JWT auth.

Revision ID: 0004_local_jwt_auth
Revises: 0003_document_inference_fields
Create Date: 2026-05-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_local_jwt_auth"
down_revision: Union[str, None] = "0003_document_inference_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "password_hash")
