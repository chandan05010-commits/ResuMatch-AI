"""Programmatic Alembic migration runner used during application startup."""
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

logger = logging.getLogger(__name__)

# backend/ directory, regardless of the process working directory.
_BACKEND_DIR = Path(__file__).resolve().parents[2]


def run_migrations() -> None:
    """Apply all pending Alembic migrations.

    This is a synchronous function on purpose: Alembic's async environment owns
    its own event loop, so it is invoked from a worker thread by ``init_db``.
    """
    ini_path = _BACKEND_DIR / "alembic.ini"
    script_location = _BACKEND_DIR / "alembic"

    if not ini_path.is_file():
        raise RuntimeError(f"Alembic configuration not found at {ini_path}")

    config = Config(str(ini_path))
    config.set_main_option("script_location", str(script_location))

    logger.info("Applying Alembic migrations to head")
    command.upgrade(config, "head")
    logger.info("Alembic migrations are up to date")
