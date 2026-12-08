import asyncio

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Column, Integer, MetaData, Table, inspect, select, text
from sqlalchemy.exc import IntegrityError

from jarvis.db.database import Database
from jarvis.db.models import Base

# A scratch table used only by these tests (created outside the app's metadata).
_scratch_meta = MetaData()
counter = Table(
    "test_counter", _scratch_meta,
    Column("id", Integer, primary_key=True), Column("value", Integer, nullable=False),
)


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "data" / "jarvis.db")
    d.migrate()
    yield d
    d.close()


def test_migrate_creates_tables_and_is_repeatable(db):
    names = set(inspect(db.engine).get_table_names())
    assert {"audit_log", "permission_grants", "approvals", "alembic_version"} <= names
    db.migrate()  # running again on start-up must be a no-op


def test_models_match_migrations(db):
    with db.engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"include_name": lambda name, kind, _: not (
            kind == "table" and name and name.startswith("memories_fts"))})  # FTS5 shadow tables
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], f"models and migrations differ: {diff}"


def test_wal_and_foreign_keys_enabled(db):
    with db.engine.connect() as conn:
        assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1


async def test_concurrent_writers_do_not_lose_updates(db):
    _scratch_meta.create_all(db.engine)
    await db.write(lambda s: s.execute(counter.insert().values(id=1, value=0)))

    def increment(session):
        current = session.execute(select(counter.c.value).where(counter.c.id == 1)).scalar_one()
        session.execute(counter.update().where(counter.c.id == 1).values(value=current + 1))

    await asyncio.gather(*(db.write(increment) for _ in range(200)))
    value = await db.read(
        lambda s: s.execute(select(counter.c.value).where(counter.c.id == 1)).scalar_one()
    )
    assert value == 200


async def test_failed_write_rolls_back(db):
    _scratch_meta.create_all(db.engine)

    def bad(session):
        session.execute(counter.insert().values(id=7, value=1))
        session.execute(counter.insert().values(id=7, value=2))  # duplicate key

    with pytest.raises(IntegrityError):
        await db.write(bad)
    rows = await db.read(lambda s: s.execute(select(counter)).all())
    assert rows == []


async def test_closed_database_refuses_writes(tmp_path):
    d = Database(tmp_path / "x.db")
    d.close()
    with pytest.raises(RuntimeError):
        await d.write(lambda s: None)
