# SafeHer — Repository & Project Audit (`PROJECT_AUDIT.md`)

**Audit Date:** 2026-12-28  
**Branch / HEAD:** `main` @ `c4e8740` (`feat(phase-6): Community Safety Network & Moderation`)  
**Mode:** Phase 0 Read-Only Audit (no application code modified)

> Note: Existing historical docs live under `docs/` (`docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/THREAT_MODEL.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/BACKLOG.md`). They were preserved intact. These 7 root-level documents establish the audited baseline against the current Master Project Instructions.

---

## 1. Executive Summary

SafeHer is **not** a greenfield repo. It is a working monorepo (FastAPI + SQLAlchemy 2 async backend, React 18 + TypeScript + Vite + Tailwind + Leaflet frontend, Docker Compose for Postgres/PostGIS + Redis, GitHub Actions CI) with **6 implemented slices** and **78 passing backend pytest tests** (on in-memory SQLite) plus a clean Vite production build (`1599` modules).

**Core strengths:**
- Clean modular backend layering (`routes → services → models/integrations`).
- Argon2id password hashing, rotating SHA-256-hashed refresh tokens with theft detection, progressive lockout, DPDPA consent records, RBAC helper (`require_role`).
- Idempotent SOS state machine, transactional outbox table, HMAC-SHA256 DLR webhook verification, offline outbox modal with `tel:112` and `sms:` fallbacks.
- Privacy-preserving community reporting with deterministic 200–320 m coordinate fuzzing for `harassment` and append-only moderation audit logging.

**Critical gaps / safety-honesty findings:**
1. **Fake `delivered` status:** `MockSmsProvider`, `MockEmailProvider`, and `NotificationRouter` (email fallback, line 99) return `"status": "delivered"` without provider delivery confirmation — violating Critical Safety Requirement #7.
2. **No database migrations / PostGIS / Redis runtime usage:** `geoalchemy2`, `alembic`, and `redis` are in `backend/requirements.txt`, yet there is **no `migrations/` directory**, zero PostGIS `Geometry` columns (all spatial queries use `Float` lat/lng + Python Haversine), and zero runtime Redis connections.
3. **Static readiness probe:** `GET /api/v1/ready` returns hardcoded `"database": "configured", "redis": "configured"` without actually pinging Postgres or Redis.
4. **Missing/mismatched backend dependencies:** `requirements.txt` lists `pwdlib[argon2]` while `app/core/security.py` imports `argon2` (`argon2-cffi`); `aiosqlite` (used by `tests/conftest.py`) and `email-validator` (for `EmailStr`) are missing from `requirements.txt`.
5. **Hardcoded API/app URLs & unused frontend libraries:** All frontend fetch calls hardcode `http://localhost:8000/api/v1` (ignoring `VITE_API_BASE_URL`); `backend/app/services/incident_service.py` hardcodes `http://localhost:5173`. `react-router-dom`, `@tanstack/react-query`, and `zod` are installed in `frontend/package.json` but unused; `eslint` is referenced in `scripts.lint` but missing from `devDependencies`.
6. **Major unbuilt modules:** Journey Guardian, Safety Timer, real Email service (SES/SMTP/Resend + webhooks + templates + i18n), AI Safety Assistant, AI Automation Engine, private Incident Reporting, Organization/Admin dashboards, Subscriptions & Payments, and Mobile app do **not** exist yet.

---

## 2. Current Project Structure

```text
safeher/
├── .env.example
├── .github/workflows/ci.yml
├── CHANGELOG.md
├── README.md
├── docker-compose.yml              # postgres (postgis:16-3.4), redis:7-alpine, backend, frontend
├── docs/                           # Existing Phase 0 docs (ARCHITECTURE, BACKLOG, DECISIONS, KNOWN_LIMITATIONS, THREAT_MODEL)
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml              # ruff (py310, line-length 100) + pytest-asyncio config
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                 # FastAPI app, correlation/security middleware, CORS, exception handlers
│   │   ├── api/v1/
│   │   │   ├── api.py              # Router aggregator (10 route modules)
│   │   │   └── routes/             # auth, community, consent, contacts, health, incidents, location, places, users, webhooks
│   │   ├── core/                   # config.py, database.py, errors.py, logging.py, security.py
│   │   ├── integrations/
│   │   │   ├── base.py             # BaseSmsProvider, BasePushProvider, BaseEmailProvider
│   │   │   ├── mock/               # email.py, push.py, sms.py
│   │   │   └── sms/dlt_provider.py # Fast2SMS DLT adapter (falls back to mock when API key absent)
│   │   ├── models/                 # consent, contact, community, incident, location, place, session, user
│   │   ├── schemas/                # auth, community, consent, contact, incident, location, place, user
│   │   └── services/               # auth, community, contact, incident, location, notification_router, outbox, place, user
│   └── tests/
│       ├── conftest.py             # In-memory sqlite+aiosqlite StaticPool fixture
│       ├── unit/                   # 8 test files
│       └── integration/            # 5 test files
└── frontend/
    ├── Dockerfile / nginx.conf / index.html / package.json / tsconfig*.json / vite.config.ts / tailwind.config.js
    └── src/
        ├── App.tsx                 # Manual useState view router + pathname/query parsing
        ├── main.tsx / index.css / types/index.ts
        ├── components/layout/      # AppHeader.tsx, EmergencyFooter.tsx
        ├── contexts/               # AuthContext.tsx (localStorage token + user)
        ├── hooks/                  # useGeolocation.ts, useLocationTracker.ts, useOfflineOutbox.ts
        ├── pages/                  # AuthPage, ContactVerifyPage, EmergencyAckPage, HomePage, ProfilePage
        └── features/
            ├── auth/               # ConsentNoticeModal, LoginForm, RegisterForm
            ├── community/          # CommunityPage, ModerationQueuePage, ReportModal
            ├── contacts/           # AddContactModal, ContactManager
            ├── emergency/          # DeliveryReceiptsModal, SOSControl
            ├── places/             # SafePlacesMap, SafePlacesPage
            └── tracking/           # LiveTrackingMap, TrackingPage
```

---

## 3. Technology Stack Audit

| Layer | Declared / Configured | Actually Used Today | Gap / Drift |
|---|---|---|---|
| **Backend Runtime** | CI: Python 3.12; Ruff target: `py310` | Host Python `3.10.11` | Align target version explicitly |
| **API Framework** | FastAPI `>=0.115.0`, Pydantic `>=2.7.0`, Uvicorn | Active across 10 routers under `/api/v1` | Good |
| **ORM & DB** | SQLAlchemy `>=2.0.30`, `asyncpg`, `geoalchemy2`, `alembic` | Async SQLAlchemy; tests use `sqlite+aiosqlite` | `migrations/` absent; `geoalchemy2` unused; `aiosqlite` missing from `requirements.txt` |
| **Cache / Queue** | `redis>=5.0.0`, Docker `redis:7-alpine` | Not imported anywhere in `backend/app/` | No background worker (ARQ/Celery) or Redis rate limiter |
| **Auth Crypto** | `pwdlib[argon2]`, `python-jose[cryptography]` | `argon2` (`argon2-cffi`) + `python-jose` | `requirements.txt` mismatch (`pwdlib` vs `argon2-cffi`) |
| **HTTP Client** | `httpx>=0.27.0` | `DLTSmsProvider` + tests | Good |
| **Frontend Core** | React `18.3.1`, TS `5.6.3`, Vite `5.4.9`, Tailwind `3.4.14` | Active | Good |
| **Maps** | `leaflet` `^1.9.4`, `@types/leaflet` | `SafePlacesMap`, `LiveTrackingMap` (OSM public tiles) | No paid/self-hosted tile plan for production |
| **Frontend Libs** | `react-router-dom`, `@tanstack/react-query`, `zod` | Installed in `package.json`, unused in `src/` | Bundle/dep bloat until adopted |
| **Frontend Linting** | `scripts.lint` calls `eslint` | Not installed in `devDependencies`; skipped in CI | Broken `npm run lint` |
| **Build Artifacts** | Vite `dist/` | Built cleanly (`1599` modules); `vite.config.js`/`.d.ts` + `tsbuildinfo` tracked in `frontend/` | Add generated artifacts to `.gitignore` |

---

## 4. Module Implementation Status Matrix

| Module (New Instructions) | Status | What Exists | What Is Missing / Mocked |
|---|---|---|---|
| **1. Auth & User Management** | Partially implemented | Register, login, rotating refresh + reuse detection, logout, revoke-all, lockout (10 fails / 15m), profile CRUD, soft delete, consent history, RBAC helper | Email/phone OTP verification, password reset, MFA/TOTP, hard-erasure job, httpOnly cookie option, per-IP rate limit |
| **2. Smart SOS** | Partially implemented | Idempotent trigger, 5s grace cancel, resolve, ack link, 112 tel link, offline outbox UI, delivery receipt modal | Auto-escalation on unacknowledged SOS, retries with exponential backoff & jitter, persistent dead-letter worker, live `/track` URL inside SMS text |
| **3. Trusted Contacts** | Partially implemented | CRUD, priority, verification link (accept/decline), location permission scopes (`none`, `sos_only`, `journeys`, `always`) | OTP verification, automatic contact notification on add, opt-out audit log, abuse limits on mass contact adds |
| **4. GPS Live Location Tracker** | Partially implemented | `LocationUpdate` breadcrumbs, `share_token`, `POST /location`, `GET /latest`, `/trail`, `/safety`, SSE `/stream`, `LiveTrackingMap`, `TrackingPage`, `useLocationTracker` | Dedicated sharing-session entity with 15m/30m/1h/custom expiry, immediate revoke endpoint, viewer access log, raw location retention job, hashed share tokens at rest, stale-location UI warning |
| **5. Journey Guardian** | Not implemented | — | Models, routes, check-ins, route deviation/stop signals, false-alarm prompts, UI |
| **6. Safety Timer** | Not implemented | — | Server-side timer model, scheduled background worker, reminders, one-shot escalation, UI |
| **7. Emergency Email System** | Mocked / Not implemented | `BaseEmailProvider`, `MockEmailProvider` (returns fake `delivered`) | Real SMTP/SES/Resend adapter, responsive templates (EN/HI/PA), SPF/DKIM/DMARC docs, email webhooks (bounce/complaint), idempotency, rate limits |
| **8. AI Safety Assistant** | Not implemented | `LLM_PROVIDER="mock"` config placeholder only | Provider abstraction, EN/HI/PA safety assistant, prompt-injection defense, crisis fast-path evals, UI |
| **9. AI Safety Automation Engine** | Not implemented | — | Trigger/condition rules, consent gating, execution history, retry, audit log |
| **10. Incident Reporting (Private)** | Not implemented | Only public/moderated `CommunityReport` exists | Private user incident reports with evidence attachments, EXIF stripping, malware scan, retention/deletion |
| **11. Nearby Emergency Services** | Partially implemented | `SafePlace` + `SafePlaceReview`, Haversine + bounding-box search, 12 seeded Indian facilities, `SafePlacesMap`/`SafePlacesPage` | PostGIS `ST_DWithin` + GiST index, Overpass/OSM import pipeline, explicit `source` + `last_verified_at` fields, offline cache of last list, auth gate on `POST /places/seed` |
| **12. Community Safety** | Partially implemented | `CommunityReport`, `ReportModerationAction`, `ReportAbuseFlag`, deterministic fuzzing (`harassment`), state machine, 5/hr rate limit, dup detection, moderation queue UI | Map overlay on `CommunityPage`, attachment upload pipeline, Redis IP rate limit, community guidelines page |
| **13. Safe Route Intelligence** | Not implemented | Basic `RouteSafetyScore` based on avg distance to nearest safe place | Route alternatives, routing provider integration, lighting/facility overlay |
| **14. ML Safety Intelligence** | Not implemented | — | Dataset docs, baselines, model cards, trend analytics |
| **15. Organization Dashboard** | Not implemented | `org_admin` / `coordinator` role strings exist only | `organizations`, memberships, RLS tenant isolation, cohort-suppressed aggregate analytics, UI |
| **16. Admin Dashboard** | Not implemented | Stub `GET /users/admin/overview` only | Full platform admin UI, system health, break-glass audited access |
| **17. Subscriptions & Payments** | Not implemented | `PAYMENTS_PROVIDER="mock"` config placeholder only | Entitlement service (with non-gating tests for SOS/112), Razorpay adapter, signed webhooks, billing UI |

---

## 5. External Integrations Audit

| Integration | Status | Notes |
|---|---|---|
| **SMS (`Fast2SMS DLT`)** | Partially implemented / **Mocked in dev** | `DLTSmsProvider` calls `fast2sms.com/dev/bulkV2` when `FAST2SMS_API_KEY` is set; otherwise delegates to `MockSmsProvider`. `secondary_sms` in `NotificationRouter` is hardcoded to `mock_sms_provider` (no real Twilio adapter yet). |
| **Push** | **Mocked** | `MockPushProvider` only; VAPID config keys exist in `config.py`, no `pywebpush`/FCM adapter. |
| **Email** | **Mocked** | `MockEmailProvider` only; SMTP config keys exist in `config.py`, no SMTP/SES/Resend adapter. |
| **Maps / Geocoding / Routing** | Public OSM tiles only | Leaflet uses `tile.openstreetmap.org`. No geocoding or routing adapter. |
| **Payments** | Placeholder only | `PAYMENTS_PROVIDER="mock"` in `config.py`; no code. |
| **LLM / AI** | Placeholder only | `LLM_PROVIDER="mock"` in `config.py`; no code. |
| **Object Storage** | Not implemented | No S3/local storage provider abstraction. |
| **112 / ERSS** | Native `tel:112` link only | Honest: no official police API integration exists. |

---

## 6. Incomplete Features, Technical Debt & Risks

| Severity | Issue | Location | Recommended Fix |
|---|---|---|---|
| **Critical** | False `delivered` status returned for mocked SMS/Email & Tier 3 email fallback | `integrations/mock/sms.py`, `mock/email.py`, `services/notification_router.py:99` | Return `sent` or `accepted` unless carrier/ESP webhook confirms delivery; tag mock results `[MOCK]`. |
| **High** | Default insecure `SECRET_KEY` and `WEBHOOK_SECRET` with no fail-fast in prod | `backend/app/core/config.py:20,86` | Refuse startup when `APP_ENV=production` and defaults are active. |
| **High** | Unauthenticated `POST /api/v1/places/seed` | `backend/app/api/v1/routes/places.py:124` | Require `admin` role or move to CLI script. |
| **High** | Share token stored plaintext (unhashed) on `emergency_incidents`, no expiry/revoke, no viewer log | `backend/app/models/incident.py:64` | Introduce `location_sharing_sessions` with SHA-256 token hash, `expires_at`, `revoked_at`, viewer log. |
| **High** | `GET /community/moderation/{id}/reporter` performs audited state mutation with `reason` in URL query | `backend/app/api/v1/routes/community.py:157` | Change to `POST` with JSON body so `reason` is not leaked to HTTP access logs. |
| **High** | Static `/api/v1/ready` probe lies about DB/Redis health | `backend/app/api/v1/routes/health.py:43` | Execute `SELECT 1` and Redis `PING`; return `503` on failure. |
| **Medium** | No Alembic migrations; CI runs pytest on SQLite, never Postgres | `backend/tests/conftest.py`, `.github/workflows/ci.yml` | Add Alembic baseline migration + run integration tests against PostGIS in CI. |
| **Medium** | Hardcoded `http://localhost:8000` (frontend) & `http://localhost:5173` (backend SMS links) | Multiple frontend files, `incident_service.py:155` | Centralize `VITE_API_BASE_URL` API client & `FRONTEND_BASE_URL` setting. |
| **Medium** | Access/refresh tokens stored in `localStorage` | `frontend/src/contexts/AuthContext.tsx` | Document XSS risk; consider httpOnly SameSite cookies + CSRF protection or strict CSP. |
| **Medium** | `gitleaks` CI step has `continue-on-error: true`; no frontend lint/tests | `.github/workflows/ci.yml` | Install ESLint, add Vitest/Playwright, make security checks blocking before release. |
| **Low** | Generated `vite.config.js`, `vite.config.d.ts`, `*.tsbuildinfo` sit in repo | `frontend/` | Add to `.gitignore` and remove from tracking during Phase 1 cleanup. |

---

## 7. Architecture Adaptation Recommendation

**Keep the existing stack — do NOT rewrite.** FastAPI + async SQLAlchemy 2 + PostgreSQL/PostGIS + Redis + React/TypeScript/Vite/Tailwind/Leaflet matches the proposed architecture in Section 5 directly.

Recommended targeted adaptations in **Phase 1 (Project Foundation)**:
1. Fix `requirements.txt` (`argon2-cffi`, `aiosqlite`, `email-validator`, remove unused or defer until needed).
2. Add Alembic + PostGIS-ready migration baseline and wire real Redis & DB checks in `/ready`.
3. Create a typed centralized frontend API client reading `VITE_API_BASE_URL` (replacing all hardcoded `localhost:8000` strings).
4. Fix status-honesty bugs (`delivered` → `accepted`/`sent` until DLR confirmed).
5. Install ESLint + align Python version target + clean tracked build artifacts.
6. Adopt `react-router-dom` and `@tanstack/react-query` incrementally rather than big-bang refactoring.
