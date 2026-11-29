from pathlib import Path

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Settings


def _sqlite_path(database_url: str) -> str | None:
    # sqlite+aiosqlite:///./data/app.db  ->  ./data/app.db
    prefix = "sqlite+aiosqlite:///"
    if database_url.startswith(prefix):
        return database_url[len(prefix) :]
    return None


def create_engine(settings: Settings) -> AsyncEngine:
    if settings.is_sqlite:
        path = _sqlite_path(settings.database_url)
        if path and path != ":memory:" and not path.startswith("file:"):
            Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        engine = create_async_engine(
            settings.database_url,
            echo=settings.db_echo,
            future=True,
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        @event.listens_for(engine.sync_engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - driver hook
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

        return engine

    kwargs: dict = {
        "echo": settings.db_echo,
        "pool_pre_ping": True,
        "connect_args": {
            "server_settings": {
                "timezone": "UTC",
                "application_name": "marshruty-api",
                "statement_timeout": str(settings.db_statement_timeout_ms),
            }
        },
    }
    if settings.db_use_null_pool:
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_size"] = settings.db_pool_size
        kwargs["max_overflow"] = settings.db_max_overflow
    return create_async_engine(settings.database_url, **kwargs)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


# Columns added after the first release. ``create_all`` cannot alter existing
# SQLite tables, so development databases are upgraded in place.
_SQLITE_COLUMN_UPGRADES: tuple[tuple[str, str, str], ...] = (
    ("places", "rating_count", "INTEGER NOT NULL DEFAULT 0"),
    ("places", "rating_sum", "INTEGER NOT NULL DEFAULT 0"),
)


def _upgrade_sqlite(connection) -> None:
    if connection.dialect.name != "sqlite":
        return
    for table, column, ddl in _SQLITE_COLUMN_UPGRADES:
        rows = connection.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
        if column not in {row[1] for row in rows}:
            connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


async def ensure_schema(engine: AsyncEngine) -> None:
    """Create tables for SQLite deployments (Alembic owns PostgreSQL schema)."""
    from app.db.base import Base
    from app.db import models  # noqa: F401  (register mappers)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_upgrade_sqlite)


async def ping(engine: AsyncEngine) -> bool:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return True
