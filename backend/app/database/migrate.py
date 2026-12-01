"""Programmatic Alembic migration runner used during application startup."""
import asyncio
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings

logger = logging.getLogger(__name__)

# backend/ directory, regardless of the process working directory.
_BACKEND_DIR = Path(__file__).resolve().parents[2]

# Stable, arbitrary PostgreSQL advisory-lock key.  Every worker uses the same
# key so only one of them can run migrations at a time.
_MIGRATION_LOCK_ID = 7272746101


def _build_config() -> Config:
    ini_path = _BACKEND_DIR / "alembic.ini"
    script_location = _BACKEND_DIR / "alembic"

    if not ini_path.is_file():
        raise RuntimeError(f"Alembic configuration not found at {ini_path}")

    config = Config(str(ini_path))
    config.set_main_option("script_location", str(script_location))
    return config


def _run_upgrade(config: Config) -> None:
    logger.info("Applying Alembic migrations to head")
    command.upgrade(config, "head")
    logger.info("Alembic migrations are up to date")


async def _run_upgrade_with_lock(config: Config) -> None:
    """Run migrations while holding a PostgreSQL advisory lock.

    The production image starts several Uvicorn workers.  Without this lock
    every worker would run ``alembic upgrade head`` simultaneously.  The lock
    is held by this dedicated connection while Alembic runs on its own
    connection, so concurrent workers wait and then see an already-current
    schema instead of racing each other.
    """
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            await connection.execute(
                text("SELECT pg_advisory_lock(:lock_id)"),
                {"lock_id": _MIGRATION_LOCK_ID},
            )
            try:
                # Alembic's async env.py owns its own event loop, so run the
                # synchronous Alembic command in a separate thread.
                await asyncio.to_thread(_run_upgrade, config)
            finally:
                await connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_id)"),
                    {"lock_id": _MIGRATION_LOCK_ID},
                )
    finally:
        await engine.dispose()


def run_migrations() -> None:
    """Apply all pending Alembic migrations.

    This is a synchronous function on purpose: Alembic's async environment owns
    its own event loop, so it is invoked from a worker thread by ``init_db``.
    """
    config = _build_config()

    if settings.is_postgresql:
        asyncio.run(_run_upgrade_with_lock(config))
    else:
        # Local SQLite development and tests do not need the PostgreSQL lock.
        _run_upgrade(config)
