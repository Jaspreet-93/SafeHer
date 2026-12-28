# SafeHer — Implementation Roadmap (`IMPLEMENTATION_ROADMAP.md`)

**Date:** 2026-12-28  
**Alignment:** Maps the **actual completed work** (as of commit `c4e8740`) directly onto the **12-phase roadmap** in Section 11 of the new Master Project Instructions.

> Rule: Work strictly phase by phase. Stop after each phase with the 15-point report and wait for explicit approval before moving to the next phase.

---

## Roadmap Status Overview

| Phase (Master Instructions) | Status | What Already Exists | Work Needed to Close Phase |
|---|---|---|---|
| **Phase 0 — Repository Audit & Architecture** | **Complete (This Delivery)** | Existing `docs/*` + 7 new root audit/architecture docs | User review & approval |
| **Phase 1 — Project Foundation** | **Partially Complete** | Monorepo, Docker Compose, CI, Ruff, FastAPI skeleton, Vite/TS/Tailwind | Fix `requirements.txt` (`argon2-cffi`, `aiosqlite`, `email-validator`), add Alembic baseline migration, real `/ready` DB+Redis ping, fail-fast prod secrets check, centralize `VITE_API_BASE_URL` + `FRONTEND_BASE_URL`, install ESLint, fix `delivered` status honesty bug, escape Leaflet popup HTML, clean tracked `tsbuildinfo`/`vite.config.js` |
| **Phase 2 — Auth & User Management** | **Mostly Complete** | Argon2id, JWT + rotating refresh w/ reuse detection, lockout, profile CRUD, soft delete, DPDPA consent, RBAC | Email/phone OTP verification, password reset flow, active sessions list UI, hard-erasure job, cookie/CSRF review |
| **Phase 3 — Trusted Contacts & Core SOS** | **Mostly Complete** | Contacts CRUD + verify link + location scopes, SOS state machine, idempotency, transactional outbox, offline outbox modal, `112` fallback | Auto-escalation on unacknowledged SOS, contact add abuse rate limit, append `/track` link to SMS body, gate `POST /places/seed` |
| **Phase 4 — Real Notification Infrastructure** | **Partially Complete** | `DLTSmsProvider` (Fast2SMS), `NotificationRouter`, HMAC DLR webhook, `DeliveryReceiptsModal`, `[MOCK]` SMS/Push/Email | Real SMTP/SES/Resend email adapter + EN/HI/PA templates + SPF/DKIM/DMARC docs + email bounce/complaint webhook; real Twilio secondary SMS; real Web Push (VAPID); Redis worker retries w/ backoff + jitter + DLQ |
| **Phase 5 — GPS Location Sharing & Emergency Location** | **Partially Complete** | `LocationUpdate`, `share_token`, `/location/*` + SSE stream, `LiveTrackingMap`, `TrackingPage`, `useLocationTracker` | Standalone `location_sharing_sessions` (15m/30m/1h/custom/manual-stop), SHA-256 hashed tokens, immediate revoke endpoint, viewer access logs, stale-location UI banner, retention purge job |
| **Phase 6 — Journey Guardian & Safety Timer** | **Not Started** | — | Models (`journeys`, `journey_participants`, `journey_checkins`, `safety_timers`), server-side Redis scheduled worker, missed check-in prompts ("Are you OK?"), one-shot escalation, false-alarm test suite, UI |
| **Phase 7 — AI Safety Assistant & Automation** | **Not Started** | `LLM_PROVIDER="mock"` placeholder | Provider-independent `LlmProvider`, EN/HI/PA safety assistant, crisis fast-path eval suite, consent-gated automation engine with audit logs, proof SOS stays independent of AI |
| **Phase 8 — Incident Reporting & Nearby Services** | **Partially Complete** | Public `SafePlace` + Haversine search + 12 seed records + Leaflet UI | PostGIS `geography(Point, 4326)` + GiST index + Overpass/OSM import + `source`/`last_verified_at` + offline cache; private `IncidentReport` module with secure EXIF-stripped attachments |
| **Phase 9 — Community Safety & Safe Route Features** | **Partially Complete** | `CommunityReport`, deterministic fuzzing (`harassment`), state machine, audit log, 5/hr rate limit, dup detection, moderation UI | Fix `GET → POST` on reporter reveal, Leaflet map overlay on `CommunityPage`, Redis IP rate limit, guidelines page, route alternatives (no unverified "safe" claims) |
| **Phase 10 — Organization & Admin Dashboards** | **Not Started** | `admin`/`org_admin`/`coordinator` roles + stub `/users/admin/overview` | Org registration, member management, Postgres RLS tenant isolation + cross-tenant tests, aggregate analytics (cohort >= 5), full Admin dashboard & break-glass audit |
| **Phase 11 — Subscription System** | **Not Started** | `PAYMENTS_PROVIDER="mock"` placeholder | Feature-entitlement service with test proving SOS/112/contacts are NEVER gated, Razorpay adapter, signed idempotent webhooks, billing UI |
| **Phase 12 — Advanced ML, Native Mobile & Hardening** | **Not Started** | — | React Native/Expo mobile app (real background GPS/push), ML analytics (no individual profiling), k6 load tests, DR drill, pen-test fixes, legal review |

---

## Immediate Recommended Next Step: Phase 1 (Targeted Hardening & Foundation Cleanup)

Rather than rebuilding what works, **Phase 1** should be a crisp, high-value foundation stabilization pass:
1. Fix `backend/requirements.txt` (`argon2-cffi`, `aiosqlite`, `email-validator`).
2. Add Alembic initialization + initial migration targeting PostGIS 16.
3. Implement real Postgres & Redis checks in `GET /api/v1/ready` (`503` on failure).
4. Add production fail-fast validation for default `SECRET_KEY` / `WEBHOOK_SECRET`.
5. Fix fake `"delivered"` statuses in `mock/sms.py`, `mock/email.py`, and `notification_router.py`.
6. Gate `POST /api/v1/places/seed` behind `admin` role and change `GET /community/moderation/{id}/reporter` to `POST` with JSON body.
7. Escape HTML in Leaflet popups (`SafePlacesMap.tsx`, `LiveTrackingMap.tsx`).
8. Create `frontend/src/services/api.ts` using `VITE_API_BASE_URL` and replace hardcoded `localhost:8000` calls; install ESLint and verify `npm run lint` + `npm run build` + `pytest`.
9. Clean tracked generated build artifacts (`vite.config.js`, `vite.config.d.ts`, `*.tsbuildinfo`) via `.gitignore`.
