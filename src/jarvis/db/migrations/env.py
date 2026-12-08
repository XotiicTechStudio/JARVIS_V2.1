"""Alembic environment. Run through `Database.migrate()`, which passes a live connection."""

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.engine import Connection

from jarvis.db.models import Base

config = context.config
target_metadata = Base.metadata


def _run(connection: Connection) -> None:
    context.configure(
        connection=connection, target_metadata=target_metadata, render_as_batch=True
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("offline (SQL script) migrations are not supported")

_conn = config.attributes.get("connection")
if _conn is not None:
    _run(_conn)
else:
    _engine = create_engine(config.get_main_option("sqlalchemy.url") or "")
    with _engine.begin() as _c:
        _run(_c)
