import uuid
from collections.abc import AsyncGenerator

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


class Base(DeclarativeBase):
    """Base model for all SQLAlchemy declarative models."""

    pass


_is_sqlite = settings.DATABASE_URL.startswith("sqlite")
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG and settings.APP_ENV == "development",
    future=True,
    pool_pre_ping=True,
    connect_args={"timeout": 30} if _is_sqlite else {},
)

if _is_sqlite and ":memory:" not in settings.DATABASE_URL:
    @event.listens_for(engine.sync_engine, "connect")
    def _configure_sqlite_wal(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA busy_timeout=30000;")
        cursor.close()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency that yields an asynchronous database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def set_rls_org_context(db: AsyncSession, org_id: uuid.UUID) -> None:
    """
    Sets the transaction-local PostgreSQL RLS tenant variable `app.current_org_id`
    so migration 0005's Row-Level Security policies enforce tenant isolation in Postgres.
    Safely no-ops on non-PostgreSQL dialects (e.g., local/test SQLite).
    """
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await db.execute(
            text("SELECT set_config('app.current_org_id', :org_id, true)"),
            {"org_id": str(org_id)},
        )
