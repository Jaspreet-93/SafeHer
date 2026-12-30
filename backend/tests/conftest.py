import os
from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

# Set testing environment before app initialization
os.environ["APP_ENV"] = "testing"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-at-least-32-characters-long"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

from app.core.database import Base, get_db
from app.main import app

# Import all models to ensure registered in Base.metadata
from app.models.assistant import (  # noqa: F401
    AssistantConversation,
    AssistantMessage,
    AutomationExecution,
    AutomationRule,
)
from app.models.auth_token import VerificationToken  # noqa: F401
from app.models.billing import PaymentEvent, Subscription  # noqa: F401
from app.models.community import (  # noqa: F401
    CommunityReport,
    ReportAbuseFlag,
    ReportModerationAction,
)
from app.models.consent import ConsentRecord  # noqa: F401
from app.models.contact import EmergencyContact  # noqa: F401
from app.models.email import EmailDeliveryLog, EmailSuppression, EmailWebhookEvent  # noqa: F401
from app.models.guardian import (  # noqa: F401
    Journey,
    JourneyCheckin,
    JourneyParticipant,
    SafetyTimer,
    SafetyTimerContact,
)
from app.models.incident import EmergencyIncident, EmergencyNotification  # noqa: F401
from app.models.incident_report import (  # noqa: F401
    IncidentReport,
    IncidentReportAttachment,
)
from app.models.location import LocationUpdate  # noqa: F401
from app.models.location_share import (  # noqa: F401
    LocationShareAccessLog,
    LocationSharingSession,
)
from app.models.organization import AuditLog, Organization, OrganizationMember  # noqa: F401
from app.models.place import SafePlace, SafePlaceReview  # noqa: F401
from app.models.session import AuthSession  # noqa: F401
from app.models.user import User, UserProfile  # noqa: F401

# Create in-memory test engine with StaticPool so all sessions share the same memory DB
test_engine = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
    future=True,
)

TestingSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


@pytest.fixture(autouse=True)
async def prepare_database() -> AsyncGenerator[None, None]:
    """Creates tables before test run and drops them cleanly afterward."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with TestingSessionLocal() as session:
        yield session


@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with TestingSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
