from fastapi import APIRouter

from app.api.v1.routes import (
    assistant,
    auth,
    billing,
    community,
    consent,
    contacts,
    email,
    guardian,
    health,
    incident_reports,
    incidents,
    intelligence,
    location,
    location_shares,
    maintenance,
    org_admin,
    places,
    users,
    webhooks,
    whatsapp_admin,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(consent.router)
api_router.include_router(contacts.router)
api_router.include_router(incidents.router)
api_router.include_router(location.router)
api_router.include_router(location_shares.router)
api_router.include_router(webhooks.router)
api_router.include_router(email.email_webhook_router)
api_router.include_router(email.email_admin_router)
api_router.include_router(whatsapp_admin.whatsapp_admin_router)
api_router.include_router(places.router)
api_router.include_router(community.router)
api_router.include_router(guardian.journeys_router)
api_router.include_router(guardian.timers_router)
api_router.include_router(guardian.guardian_admin_router)
api_router.include_router(assistant.assistant_router)
api_router.include_router(assistant.automations_router)
api_router.include_router(incident_reports.router)
api_router.include_router(org_admin.orgs_router)
api_router.include_router(org_admin.admin_router)
api_router.include_router(billing.billing_router)
api_router.include_router(billing.payment_webhook_router)
api_router.include_router(intelligence.routes_intelligence_router)
api_router.include_router(intelligence.analytics_router)
api_router.include_router(intelligence.journey_signals_router)
api_router.include_router(maintenance.maintenance_router)
