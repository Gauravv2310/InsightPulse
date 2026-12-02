"""store assistant message provenance

Revision ID: c21f5af083b4
Revises: bbb1f405e16d
Create Date: 2026-12-02 10:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "c21f5af083b4"
down_revision = "bbb1f405e16d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("metadata_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "metadata_json")
