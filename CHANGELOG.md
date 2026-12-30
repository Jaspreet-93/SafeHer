# Changelog

All notable changes to the SafeHer platform will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added - Unified Background Maintenance Runner
- Added `MaintenanceService` (`backend/app/services/maintenance_service.py`) executing guardian ticks, email retry sweeps, aged deactivation retention purges, and expired sharing-session cleanup with per-job fault isolation.
- Added standalone worker CLI `python -m app.worker --once|--interval` and admin endpoint `POST /api/v1/admin/maintenance/run`.
- Wired `main.py`'s opt-in scheduler loop to reuse `MaintenanceService.run_cycle`.

### Added - Security Hardening (PostgreSQL RLS Wiring & httpOnly Refresh Cookies + CSRF)
- Added `set_rls_org_context(db, org_id)` in `backend/app/core/database.py` calling parameterized transaction-local `set_config('app.current_org_id', ...)` on PostgreSQL inside `OrgAdminService._require_org_role`.
- Added `backend/app/core/cookies.py` setting `HttpOnly`, `SameSite=Lax`, prod-`Secure` refresh-token cookies and double-submit `X-CSRF-Token` verification on cookie-based `/auth/refresh` and `/auth/logout` (preserving JSON body tokens for mobile/CLI compatibility).
- Updated `AuthContext.tsx` to use `credentials: 'include'`, send `X-CSRF-Token`, and stop storing refresh tokens in `localStorage`.

### Added - Modules 13 & 14 (Evidence-Based Route Intelligence & Aggregate Safety Analytics)
- Added swappable routing adapter (`CorridorMockRoutingProvider` `[MOCK]` default + optional `OsrmRoutingProvider` via `OSRM_BASE_URL`).
- Added `POST /api/v1/routes/analyze` comparing candidate corridors strictly by verified `SafePlace` counts and fuzzed verified `CommunityReport` counts (`display_latitude`/`display_longitude`) — never labeling routes safe or dangerous.
- Added admin-only `GET /api/v1/analytics/safety-trends` with strict `< 5` cohort suppression and owner-only `GET /api/v1/journeys/{id}/signals` heuristic checks (`overdue_checkin`, `stale_location`, `unusual_location_jump`).
- Added `SafeRoutesPage` (Routes nav tab with Leaflet map & Guardian handoff) and `SafetyAnalyticsPanel` inside `AdminDashboardPage`.

### Added - Quality, CI & Bundle Hardening
- Installed ESLint 9 (`eslint.config.js`, `npm run lint --max-warnings 0`) and Vitest 2 (`npm test`, `frontend/src/config/api.test.ts`).
- Resolved all 6 ESLint warnings across frontend hooks/contexts (0 errors, 0 warnings).
- Added Vite `manualChunks` splitting (`react`, `leaflet`, `icons`), eliminating the `> 500 kB` chunk warning (largest chunk `206.60 kB` / `43.75 kB` gzip).
- Hardened `.github/workflows/ci.yml`: added `alembic upgrade head` against live PostgreSQL/PostGIS, frontend `npm run lint` and `npm test`, and made `gitleaks` secret scanning blocking (`fetch-depth: 0`).

### Added - Phase 2 Hardening (Auth Verification, Password Reset, Sessions & Hard Erasure — Module 1)
- Added `VerificationToken` model (SHA-256 hashed at rest) and `User.phone_verified` / `User.deletion_requested_at` columns via migration `0009_auth_tokens_and_erasure.py`.
- Added `AuthHardeningService` and API routes for email verification (`/auth/verify-email/*`, wired to Module 7 `EmailService`), phone OTP verification (`/auth/verify-phone/*`, max 5 attempts), non-enumerating password reset (`/auth/password-reset/*`, revokes all sessions), individual session list/revoke (`GET /auth/sessions`, `DELETE /auth/sessions/{id}`), explicit hard erasure (`POST /users/me/erase`), and admin retention purge (`POST /users/admin/purge-deactivated`).
- Added `ForgotPasswordModal`, `TokenActionPage` (`/verify-email`, `/reset-password`), and `SecuritySessionsPanel` inside `ProfilePage`.

### Added - Phase 4 Hardening (Emergency Email Service — Module 7)
- Provider-independent email adapters under `backend/app/integrations/email/` supporting `mock`, `smtp` (stdlib `smtplib` via `asyncio.to_thread`), `resend` (`httpx`), and `ses` (AWS SES v2 `httpx` with pure-stdlib SigV4 signing) — **zero new dependencies**.
- Responsive, XSS-safe, pixel-free EN/HI/PA email templates (`email_templates.py`) for `sos_alert`, `journey_missed_checkin`, `safety_timer_expired`, `contact_verification`, `auth_verification`, `password_reset`, and `incident_confirmation`.
- Added `EmailDeliveryLog`, `EmailSuppression`, and `EmailWebhookEvent` models + migration `0008_email_service.py` with idempotency keys, non-SOS rate limiting isolated from `sos_alert`, suppression enforcement, and exponential-backoff retries.
- Added HMAC-SHA256 verified `POST /api/v1/webhooks/email/events` (syncs `EmergencyNotification`, auto-suppresses hard bounces & complaints) and admin endpoints under `/api/v1/admin/email/*`.
- Wired `NotificationRouter` to `get_email_provider()` with HTML escaping, localized `GuardianService` email fallback, `EmailMonitoringPanel` inside `AdminDashboardPage`, and `docs/EMAIL_DELIVERABILITY.md` (SPF/DKIM/DMARC guide).

### Added & Fixed - Standalone Location Sharing Sessions (Module 4) & Live GPS Tracking Fixes
- Added `LocationSharingSession` and `LocationShareAccessLog` models + migration `0007_location_sharing_sessions.py` with SHA-256 hashed share tokens at rest (raw token shown once), `15m`/`30m`/`1h`/`custom`/`manual` expiry, immediate revoke (`410 Gone`), **Stop All Sharing**, viewer access logging, and explicit `age_seconds` / `is_stale` (>120s) flags.
- Added standalone API routes under `/api/v1/location/shares/*` and public viewer `GET /api/v1/location/shared/{token}` plus `LocationSharingPanel` (in `Guardian → Live Share`) and standalone `SharedLocationPage` (`/shared/<token>`).
- **Fixed live location tracking bugs:**
  - `useGeolocation.ts`: added automatic fallback from `enableHighAccuracy: true` to network/Wi-Fi accuracy on `TIMEOUT`/`POSITION_UNAVAILABLE` (desktop browser compatibility) and explicit `permissionDenied` flag.
  - `useLocationTracker.ts`: accepts initial position from `useGeolocation`, pushes immediately on activation and on first GPS fix, adds high-to-low accuracy fallback, and prevents overlapping in-flight requests.
  - `SOSControl.tsx`: fixed React `StrictMode` double `POST /activate` call by moving activation out of state updater, passed existing GPS fix into `useLocationTracker`, and replaced vague tracking copy with truthful GPS states.
  - `backend/app/api/v1/routes/location.py`: fixed SQLAlchemy connection leak (`SAWarning: non-checked-in connection`) in SSE `/stream` by releasing the request session and opening a short-lived session per poll tick.
  - `LiveTrackingMap.tsx` & `TrackingPage.tsx`: HTML-escaped Leaflet popups, displayed accuracy & stale-location (>120s) warnings, and preserved last-known map view during transient poll errors.
- Added `test_location_shares_api.py` covering token hashing, access logging, stale detection, expiry/revoke `410 Gone`, `stop-all`, and IDOR isolation.

### Added - Phase 11 (Subscriptions, Entitlements & [MOCK] Razorpay Payments — Module 17)
- Swappable `BasePaymentProvider` + `[MOCK]` `MockRazorpayProvider` adapter with HMAC-SHA256 webhook signature verification.
- `Subscription` and `PaymentEvent` (unique `provider_event_id` idempotency) models + migration `0006_subscriptions_and_payments.py`.
- `EntitlementService` enforcing `NEVER_GATED_FEATURES` (`sos`, `call_112`, `emergency_contacts`, `basic_location_sharing`, `emergency_notifications`) always return `True` regardless of plan or subscription status.
- API routes: `GET /api/v1/billing/plans`, `GET /api/v1/billing/me`, `POST /api/v1/billing/checkout`, `POST /api/v1/billing/cancel`, `GET /api/v1/billing/history`, and HMAC-verified idempotent `POST /api/v1/webhooks/payments`.
- Frontend `PlansPage` and **Plans** header nav item clearly showing emergency features are always free and payments are `[MOCK]` in dev.
- Added `test_billing_api.py` (non-gating safety test across `free`/`past_due`/`cancelled`, HMAC rejection, duplicate webhook idempotency, lifecycle): **125/125 backend tests passing**.

### Added - Phase 10 (Organization & Admin Dashboards — Modules 15 & 16)
- Multi-tenant `Organization`, `OrganizationMember`, and append-only `AuditLog` models + migration `0005_organizations_and_audit_logs.py` (with dialect-guarded PostgreSQL RLS policy on `organization_members`).
- Strict `org_id` isolation across `/api/v1/orgs/*` endpoints, verified by cross-tenant `403` integration tests.
- Privacy-preserving aggregate-only org analytics suppressing counts whenever active cohort `< 5`; organizations never see individual live locations or private journeys.
- Platform Admin API (`/api/v1/admin/overview`, `/api/v1/admin/orgs/{id}/verify`, `/api/v1/admin/audit-logs`) gated strictly to `admin` role with append-only audit logging.
- Frontend `OrgDashboardPage` and `AdminDashboardPage` with role-gated **Admin** nav item.
- Added `test_org_admin_api.py`: **123/123 backend tests passing**.

### Added - Phase 8 (Private Incident Reporting & Nearby Services Hardening — Modules 10 & 11)
- Strictly private owner-only `IncidentReport` and `IncidentReportAttachment` models (separate from public `CommunityReport`) with retention target date and cascade delete.
- Provider-independent storage abstraction (`BaseStorageProvider` + `[MOCK]` `MockStorageProvider`) enforcing allowlisted MIME types (`jpeg`/`png`/`webp`/`pdf`), 5 MB max size, path-traversal filename sanitization, and honest metadata (`is_mock_storage: true`, `exif_stripped: false`, `malware_scan_status: "not_configured"`).
- Added API routes under `/api/v1/incident-reports` (`POST`, `GET`, `GET /{id}`, `POST /{id}/attachments`, `DELETE /{id}`).
- Hardened `SafePlace` with data provenance fields (`source`, `external_id`, `last_verified_at`), exposed across API responses and displayed in `SafePlacesPage`.
- Added `localStorage` offline cache for last-fetched nearby safe places with explicit cached timestamp banner.
- Migration `0004_incident_reports_and_place_provenance.py`.
- Frontend `IncidentReportsPage` ("My Reports" nav entry for authenticated users) and updated `SafePlacesPage`.
- Added `test_incident_reports_api.py` and provenance assertions in `test_places_api.py`: **120/120 backend tests passing**.

### Added - Phase 7 (AI Safety Assistant & Controlled Automation Engine — Modules 8 & 9)
- Provider-independent LLM abstraction (`BaseLlmProvider`), deterministic `[MOCK]` adapter (`MockLlmProvider`) with fault injection, and optional `OpenAICompatibleLlmProvider` (`httpx`, active only when `LLM_API_KEY` + `LLM_API_BASE_URL` are set).
- Zero-latency EN / HI / PA deterministic crisis detector (`crisis_detector.py`), prompt-injection / covert-tracking guard, and PII minimizer (masks emails & phone numbers before outbound LLM calls).
- **SOS independence:** crisis fast-path executes before any LLM call and immediately surfaces `112` + `SOS` actions even when the LLM fails or times out; verified by integration test proving `POST /incidents/sos` succeeds while LLM is broken.
- Controlled Automation Engine (`AutomationRule`, `AutomationExecution` append-only audit log) requiring explicit `consent_granted` for sensitive actions (`notify_contacts`, `send_email`, `send_push`).
- Migration `0003_assistant_and_automation.py` adding `assistant_conversations`, `assistant_messages`, `automation_rules`, `automation_executions`.
- Frontend `AssistantPage` (EN/हिन्दी/ਪੰਜਾਬੀ switcher, persistent emergency strip, crisis cards, `[MOCK]` labeling) and `AutomationPanel` (consent toggle, test trigger, audit log viewer).
- EN/HI/PA crisis evaluation suite (`test_crisis_eval.py`) & integration tests (`test_assistant_api.py`): **118/118 backend tests passing**.

### Added - Phase 6 (Journey Guardian & Safety Timer — Modules 5 & 6)
- Added SQLAlchemy models (`Journey`, `JourneyParticipant`, `JourneyCheckin`, `SafetyTimer`, `SafetyTimerContact`) and Alembic migration `0002_journey_and_timers.py`.
- Implemented `GuardianService` enforcing explicit state machines, **prompt-first grace states** (`awaiting_checkin_response` / `expired_grace`) treating missed check-ins as warning signals rather than proof of emergency, and **single-shot idempotent escalation** (`escalated_at` guard).
- Enforced strict contact location scoping: only verified contacts with `location_permission` in (`journeys`, `always`) receive last-known GPS coordinates (with timestamp & non-live notice).
- Added API routes: `/api/v1/journeys/*`, `/api/v1/timers/*`, and `admin`-only `/api/v1/guardian/process-due`, plus opt-in background scheduler loop (`ENABLE_GUARDIAN_SCHEDULER`).
- Built frontend `GuardianPage`, `JourneyGuardianPanel`, and `SafetyTimerPanel` with server-synced countdowns, `"Are you OK?"` grace prompts, honest dispatch status indicators, and persistent `112` button.
- Added 31 new tests (`test_guardian_service.py`: 26 state-machine tests; `test_guardian_api.py`: 5 integration/failure/IDOR tests); **111/111 backend tests passing**.

### Changed - Phase 1 (Project Foundation & Hardening)
- Aligned `backend/requirements.txt` with real runtime imports (`argon2-cffi`, `aiosqlite`, `email-validator`).
- Added fail-fast production startup validation in `Settings` rejecting default `SECRET_KEY`, default `WEBHOOK_SECRET`, and `DEBUG=true`.
- Added `FRONTEND_BASE_URL` setting and replaced hardcoded `http://localhost:5173` links in `IncidentService`; appended live `/track` URL inside SOS SMS payloads.
- Replaced static `GET /api/v1/ready` response with real `SELECT 1` database check and honest Redis ping (returns HTTP `503` when degraded).
- Added baseline `Referrer-Policy` header and production-only `Strict-Transport-Security` header in `main.py`.
- Fixed status-honesty violations: `MockSmsProvider`, `MockEmailProvider`, and `NotificationRouter` email fallback now report `sent` (never fake `delivered` without confirmed provider webhook).
- Hardened `POST /api/v1/places/seed` with `require_role("admin")`.
- Converted `GET /api/v1/community/moderation/{id}/reporter` to `POST` with JSON body so audit reasons never leak into URL query logs.
- Added Alembic configuration (`backend/alembic.ini`, `backend/migrations/env.py`, `script.py.mako`, and `0001_initial_baseline.py` enabling PostGIS on PostgreSQL).
- Centralized frontend API base URL in `frontend/src/config/api.ts` (`VITE_API_BASE_URL`) across all pages, hooks, and components, and escaped HTML + sanitized `tel:` links in `SafePlacesMap.tsx` popups.
- Added generated Vite/TypeScript build artifacts to `.gitignore`.

### Added - Phase 0 (Repository Audit & Architecture Baseline)
- Added root-level baseline docs: `PROJECT_AUDIT.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `API_DESIGN.md`, `SECURITY_AND_PRIVACY.md`, `IMPLEMENTATION_ROADMAP.md`, and `TESTING_STRATEGY.md`.

### Added - Phase 6 (Community Safety Network & Moderation — Module 8)
- `CommunityReport`, `ReportModerationAction` (append-only audit log), and `ReportAbuseFlag` (unique per user/report) SQLAlchemy models.
- Privacy-by-design coordinate fuzzing (`compute_display_coordinates`): sensitive categories (`harassment`) are deterministically displaced 200–320 m so public endpoints never reveal exact locations and repeated reads cannot be triangulated.
- Strict public response DTOs omitting `reporter_id`, email, and internal metadata; unverified/rejected reports return 404 publicly.
- Explicit moderation state machine: `submitted -> under_review -> (verified | rejected) -> resolved` (with appeal `rejected -> under_review`).
- Anti-abuse controls: per-user sliding-window submission limit (5 reports/hour, HTTP 429), nearby duplicate detection (same category within 100 m / 24 h), and single-vote-per-user abuse flagging prioritizing the moderation queue.
- RBAC-protected moderation endpoints (`coordinator`, `admin`) including audited reporter-identity reveal (`GET /api/v1/community/moderation/{id}/reporter`) persisting an append-only `view_reporter` audit record.
- Frontend UI: `CommunityPage` (public verified/resolved feed with "Community Report — User Submitted" and "Approximate area (privacy)" labels), `ReportModal` (pseudonymous default ON), `ModerationQueuePage`, and header navigation (`Community`, plus role-gated `Moderation`).
- Unit and integration test suites (`test_community_service.py`, `test_community_api.py`): 22 new tests, **78/78 backend tests passing**.

### Added - Phase 5 (Route Safety & Live Location Tracking)
- `LocationUpdate` SQLAlchemy model storing time-ordered WGS84 breadcrumb trails per SOS incident with composite `(incident_id, recorded_at)` index and nearest safe place context.
- Added shareable `share_token` UUID on `EmergencyIncident` (exposed in `IncidentDetailResponse`) for read-only emergency contact tracking links.
- `LocationService` annotating each GPS ping with the nearest verified `SafePlace` via Haversine distance and computing a 0–100 Route Safety Score.
- Live Location Tracking API:
  - `POST /api/v1/incidents/{id}/location` (authenticated incident owner pushes GPS pings).
  - `GET /api/v1/incidents/{id}/location/latest` (latest position via owner JWT or constant-time verified `share_token`).
  - `GET /api/v1/incidents/{id}/location/trail` (ordered breadcrumb trail, oldest-first).
  - `GET /api/v1/incidents/{id}/location/safety` (Route Safety Score and closest safe place).
  - `GET /api/v1/incidents/{id}/location/stream` (Server-Sent Events live feed using `?share_token` auth).
- Frontend live tracking experience: `useLocationTracker` auto-push hook wired into `SOSControl` with live share link card, `LiveTrackingMap` Leaflet breadcrumb trail + safety HUD, and standalone `TrackingPage` (`/track?incident=...&token=...`) with SSE + polling fallback.
- Automated unit and integration tests: `test_location_service.py` and `test_location_api.py` (56/56 backend tests passing).

### Added - Phase 4 (Safe Zones & Spatial Intelligence)
- `SafePlace` and `SafePlaceReview` SQLAlchemy models with WGS84 coordinates, verification metadata, and aggregate community safety score.
- `PlaceService` implementing bounding-box SQL pre-filtering, exact Haversine distance sorting, anonymous review aggregation, and idempotent seeding of 12 verified facilities across New Delhi, Bengaluru, Mumbai, and Hyderabad.
- Public discovery API (`GET /api/v1/places/nearby`, `GET /api/v1/places/{id}`), authenticated review submission (`POST /api/v1/places/{id}/reviews`), and hidden idempotent seed endpoint (`POST /api/v1/places/seed`).
- Interactive Leaflet frontend (`SafePlacesMap`, `SafePlacesPage`) with categorized markers, radius/verified filters, sorted cards, one-tap calling, and Google Maps directions deeplinks.
- Automated unit and integration tests: `test_places.py` and `test_places_api.py` (41/41 passing at Phase 4 completion).

### Added - Phase 3 (Real Notification Providers, Multi-Tier Failover & Carrier DLR Webhooks)
- Indian DLT-compliant SMS adapter (`DLTSmsProvider`) adhering to TRAI regulations with mandatory Sender ID (`SAFEHR`) and pre-registered template validation (`SOS_ALERT`, `CONTACT_VERIFY`).
- Robust Indian mobile number sanitizer and validator accepting `+91`, `91`, and standard 10-digit formats with prefix sanity checking.
- Multi-tier emergency failover engine (`NotificationRouter`):
  - **Tier 1:** Primary SMS Gateway (Fast2SMS / Telecom DLT).
  - **Tier 2:** Secondary SMS Gateway (Twilio / Alternate Route) with automatic trigger upon Tier 1 failure.
  - **Tier 3:** High-priority Email & Push fallback if carrier gateways fail.
- Delivery Receipt (DLR) Webhook (`POST /api/v1/webhooks/sms/dlr`) secured with HMAC-SHA256 signature verification (`X-Webhook-Signature`) to prevent message status forgery or spoofing.
- Transactional Outbox integration: `OutboxService` automatically routes notifications through `NotificationRouter` and persists carrier message identifiers.
- Frontend Carrier Delivery Audit Trail Modal (`DeliveryReceiptsModal`) allowing users and responders to inspect carrier transaction IDs, DLR timestamps, and failover diagnostics.
- Rule 5 adherence: All mock providers and dev UI components are prominently tagged `[MOCK]` to never mislead users.
- Automated test suites: `test_notification_providers.py` and `test_failover_engine.py` verifying phone validation, failover ladders, and HMAC webhook security (24/24 tests passing).

### Added - Phase 2 Frontend (UI, Offline Outbox & Contact Ack Viewer)
- `useGeolocation` hook for high-accuracy GPS coordinates, horizontal accuracy, and fresh location timestamps.
- `useOfflineOutbox` hook detecting connectivity loss, queuing SOS incidents locally, displaying fail-loudly warnings ("NOT SENT — NO CONNECTION"), and launching native 112 dialer and pre-formatted emergency SMS.
- `ContactManager` & `AddContactModal` supporting contact creation, priority ranking, and instant copy of consent links.
- `SOSControl` featuring accessible one-thumb trigger, 5-second cancel countdown, and live per-contact delivery receipts feed.
- `EmergencyAckPage` public viewer allowing emergency contacts to review sender coordinates and tap "I Am Responding".
- `ContactVerifyPage` allowing designated contacts to review and consent to being an emergency responder.

### Added - Phase 2 Backend (Contacts, Smart SOS Core, Outbox & Chaos Verification)
- Emergency Contacts engine (`emergency_contacts`) with priority ordering, verification tokens, and scoped location permissions.
- Public Contact Verification endpoint (`/contacts/verify/{token}`) allowing contacts to accept or decline being an emergency responder.
- Smart SOS incident state machine: `created → active → (cancelled | resolved | escalated)` with 5-second grace window cancellation.
- Strict client-driven idempotency (`X-Idempotency-Key`): prevents duplicate incidents and SMS floods during panic multi-taps.
- Transactional Outbox pattern: atomic database persistence of incidents and outbox notification items (`emergency_notifications`).
- `MockSmsProvider` with honest `[MOCK]` logging (Rule 5 compliance) and controllable fault-injection levers for chaos resilience tests.
- Contact emergency acknowledgement endpoint (`/incidents/ack/{token}`) with 112 emergency fallback and location links.
- Comprehensive automated test suite: 17/17 tests passing including unit and chaos/reliability tests.

### Added - Phase 1 (Auth, Consent Records & RBAC)
- Argon2id password hashing implementation (`argon2-cffi`) with `t=3, m=65536, p=4`.
- Short-lived JWT access tokens and opaque rotating refresh tokens with SHA-256 hash persistence.
- Automatic refresh token reuse & theft detection: revoking all active sessions if an already-rotated token is presented.
- Brute-force & credential stuffing defense: 10 consecutive failed attempts triggers 15-minute account lockout (`HTTP 423 Locked`).
- Generic authentication error messages to prevent user enumeration.
- DPDPA 2023 consent records engine (`consent_records`) storing timestamp, IP, and user agent for auditability.
- Role-Based Access Control (RBAC) dependency (`require_role`) supporting `user`, `coordinator`, `org_admin`, and `admin`.
- User and profile endpoints (`/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/users/me`, `/consent/history`).
- Unit and security test suite in `tests/unit/test_auth.py` verifying lockout, rotation, theft detection, and RBAC (11/11 passing).
- React frontend components: `AuthContext`, `LoginForm`, `RegisterForm` with password strength meter, `ConsentNoticeModal`, `AuthPage`, and `ProfilePage`.

### Added - Phase 0 (Foundations)
- Comprehensive system architecture documentation with Mermaid diagrams (`docs/ARCHITECTURE.md`).
- STRIDE threat model and anti-coercion/abuse analysis (`docs/THREAT_MODEL.md`).
- Architecture Decision Records ADR 001 through ADR 005 (`docs/DECISIONS.md`).
- Known limitations and operational realities documentation (`docs/KNOWN_LIMITATIONS.md`).
- Future enhancements and post-MVP backlog (`docs/BACKLOG.md`).
- Monorepo directory structure for backend, frontend, docs, and infra.
- Multi-container Docker Compose configuration (`docker-compose.yml`) orchestrating FastAPI, React, PostgreSQL/PostGIS, and Redis.
- Automated CI pipeline workflow (`.github/workflows/ci.yml`).
- Centralized environment configuration template (`.env.example`).
