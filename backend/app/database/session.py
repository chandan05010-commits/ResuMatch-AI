import asyncio

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import event
from app.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=settings.log_level == "DEBUG",
    future=True,
    pool_pre_ping=True,
    # Enable foreign keys for SQLite
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
    # Disable insertmanyvalues for SQLite to avoid UUID sentinel mismatch issues
    use_insertmanyvalues=False if settings.database_url.startswith("sqlite") else True,
)

# Enable foreign keys for SQLite connections
if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

class Base(DeclarativeBase):
    pass

async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

async def init_db():
    # PostgreSQL is managed exclusively by Alembic migrations.  Running
    # create_all() here as well would race with Alembic and can attempt to
    # create indexes that already exist.
    if settings.is_postgresql:
        from app.database.migrate import run_migrations

        await asyncio.to_thread(run_migrations)
        return

    # SQLite is used for local development and keeps its existing bootstrap.
    async with engine.begin() as conn:
        # Ensure foreign keys are enabled for this connection too
        if settings.database_url.startswith("sqlite"):
            await conn.exec_driver_sql("PRAGMA foreign_keys=ON")
        await conn.run_sync(Base.metadata.create_all)

async def close_db():
    await engine.dispose()