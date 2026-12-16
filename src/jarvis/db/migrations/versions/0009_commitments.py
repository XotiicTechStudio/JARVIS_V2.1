"""reminders and commitments JARVIS keeps (due times, repeats)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "commitments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("text", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False, server_default="reminder"),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        sa.Column("due", sa.Float(), nullable=True),          # unix seconds
        sa.Column("repeat", sa.String(60), nullable=False, server_default=""),
        sa.Column("repeat_from", sa.Float(), nullable=True),  # the series' first time
        sa.Column("reminded_at", sa.Float(), nullable=True),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("done_at", sa.Float(), nullable=True),
    )
    op.create_index("commitments_open", "commitments", ["status", "due"])


def downgrade() -> None:
    op.drop_index("commitments_open", "commitments")
    op.drop_table("commitments")
