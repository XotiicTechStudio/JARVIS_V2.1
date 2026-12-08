"""memory: long-term notes with full-text search (FTS5)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "memories",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("pinned", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.execute("CREATE VIRTUAL TABLE memories_fts USING fts5("
               "text, content='memories', content_rowid='id', tokenize='porter unicode61')")
    op.execute("CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN "
               "INSERT INTO memories_fts(rowid, text) VALUES (new.id, new.text); END")
    op.execute("CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN "
               "INSERT INTO memories_fts(memories_fts, rowid, text) "
               "VALUES ('delete', old.id, old.text); END")
    op.execute("CREATE TRIGGER memories_au AFTER UPDATE ON memories BEGIN "
               "INSERT INTO memories_fts(memories_fts, rowid, text) "
               "VALUES ('delete', old.id, old.text); "
               "INSERT INTO memories_fts(rowid, text) VALUES (new.id, new.text); END")


def downgrade() -> None:
    for t in ("memories_au", "memories_ad", "memories_ai"):
        op.execute(f"DROP TRIGGER IF EXISTS {t}")
    op.execute("DROP TABLE IF EXISTS memories_fts")
    op.drop_table("memories")
