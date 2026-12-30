import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_active_user, require_role
from app.models.user import User
from app.schemas.intelligence import (
    JourneySignalsResponse,
    RouteAnalyzeRequest,
    RouteAnalyzeResponse,
    SafetyTrendsResponse,
)
from app.services.route_intelligence_service import RouteIntelligenceService
from app.services.safety_analytics_service import SafetyAnalyticsService

routes_intelligence_router = APIRouter(prefix="/routes", tags=["Route Intelligence"])
analytics_router = APIRouter(prefix="/analytics", tags=["Aggregate Safety Analytics"])
journey_signals_router = APIRouter(prefix="/journeys", tags=["Journey Signals"])


@routes_intelligence_router.post("/analyze", response_model=RouteAnalyzeResponse)
async def analyze_routes(
    req: RouteAnalyzeRequest,
    _user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> RouteAnalyzeResponse:
    """Compares candidate routes by factual proximity to verified facilities and fuzzed reports."""
    return await RouteIntelligenceService.analyze_routes(db, req)


@analytics_router.get("/safety-trends", response_model=SafetyTrendsResponse)
async def get_safety_trends(
    window_days: int = Query(30, ge=7, le=90),
    _admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> SafetyTrendsResponse:
    """Admin-only aggregate trends with strict cohort suppression (< 5 records)."""
    return await SafetyAnalyticsService.get_safety_trends(db, window_days=window_days)


@journey_signals_router.get("/{journey_id}/signals", response_model=JourneySignalsResponse)
async def get_journey_signals(
    journey_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> JourneySignalsResponse:
    """Owner-only explainable heuristic warning signals for an active journey."""
    return await SafetyAnalyticsService.get_journey_signals(
        db, user_id=current_user.id, journey_id=journey_id
    )
