# SafeHer — Testing Strategy (`TESTING_STRATEGY.md`)

**Version:** 2.0 (Baseline Audit + Target Matrix)  
**Date:** 2026-12-28

---

## 1. Current Test Inventory (Verified Passing Baseline)

Latest verified run at commit `c4e8740`:
- **Linter:** `python -m ruff check backend/` → `All checks passed!`
- **Backend Tests:** `python -m pytest backend/ -v --tb=short` → **`78 passed`** (in-memory SQLite via `StaticPool`)
- **Frontend Build:** `cd frontend && npm run build` (`tsc -b && vite build`) → **`1599 modules transformed`, `0` errors**

| Suite | File | Scope |
|---|---|---|
| Unit | `tests/unit/test_auth.py` | Register, login, mandatory consent, no-enum login, 10-fail lockout, refresh rotation & theft revoke, profile, RBAC |
| Unit | `tests/unit/test_contacts.py` | Contact CRUD & verification consent flow |
| Unit | `tests/unit/test_sos.py` | SOS lifecycle, idempotency, grace-window cancel |
| Unit | `tests/unit/test_health.py` | Root, health, ready, security/correlation headers |
| Unit | `tests/unit/test_notification_providers.py` | DLT phone validation, mock SMS/push/email, fault injection |
| Unit | `tests/unit/test_places.py` | Haversine distance benchmarks & bounding box math |
| Unit | `tests/unit/test_location_service.py` | Safety score formula bounds, monotonicity, thresholds |
| Unit | `tests/unit/test_community_service.py` | Deterministic `harassment` coordinate fuzzing & moderation state machine |
| Integration | `tests/integration/test_chaos_sos.py` | Provider outage loud failure, duplicate request flood, `none` permission isolation |
| Integration | `tests/integration/test_failover_engine.py` | Multi-tier failover ladder, HMAC DLR webhook verification |
| Integration | `tests/integration/test_places_api.py` | Radius filter, sorting, category, verified-only, detail 404, auth review aggregation |
| Integration | `tests/integration/test_location_api.py` | Ping push, nearest-safe-place annotation, auth/share_token access, trail order, safety score |
| Integration | `tests/integration/test_community_api.py` | Lifecycle, privacy ACs (no identity, fuzzed coords), RBAC 403, dup detection, abuse flag, 429 rate limit |

---

## 2. Critical Testing Gaps Identified

1. **No PostgreSQL / PostGIS test execution:** `conftest.py` always overrides `DATABASE_URL` with SQLite in-memory, even in CI (where PostGIS is booted in `ci.yml` but never actually connected to by pytest!).
2. **No automated frontend tests:** Zero Vitest component/hook tests and zero Playwright E2E browser flows.
3. **Broken frontend lint command:** `npm run lint` calls `eslint`, which is not installed in `devDependencies`.
4. **No SSE streaming test:** `/incidents/{id}/location/stream` has no automated streaming test.
5. **No security dependency audit in CI:** `gitleaks` has `continue-on-error: true`; no `pip-audit` or `npm audit`.
6. **No coverage reporting:** No `pytest-cov` threshold check in CI.
7. **No load / reliability benchmarks:** No k6/Locust suite on SOS & location endpoints yet.

---

## 3. Target Test Matrix (Aligned with Master Instructions Section 10)

| Domain | Required Test Cases | Layer | Target Phase |
|---|---|---|---|
| **Authentication** | Register, login, invalid credentials, lockout, token rotation/reuse, password reset, email/phone OTP expiry, session expiration | Unit + Integration + E2E | Phases 1–2 |
| **SOS & Contacts** | Trigger, duplicate idempotency flood, missing GPS permission, offline outbox UI fallback, provider outage loud failure, cancellation, unacknowledged escalation, unverified contact blocked | Unit + Chaos + E2E | Phase 3 |
| **Notifications & Email** | Status honesty (`accepted`/`sent` ≠ `delivered`), template rendering (EN/HI/PA), retry + backoff, provider failover, duplicate prevention, HMAC webhook verification, bounce/complaint handling | Unit + Integration | Phase 4 |
| **Location Sharing** | Permission denied, GPS unavailable, stale location warning, 15m/30m/1h expiry (`410`), instant revoke, unauthorized access (`403`), viewer access log, SSE live update | Unit + Integration + E2E | Phase 5 |
| **Journey & Timer** | Successful check-in, missed check-in prompt-first behavior, timer expiration surviving app closure, single-shot escalation, notification failure fallback | Unit + Worker + Integration | Phase 6 |
| **AI Assistant & Automation** | Invalid input, provider timeout/unavailable, unsafe prompt injection, crisis detection recall (EN/HI/PA), **proof SOS works with LLM disabled** | Eval + Integration | Phase 7 |
| **Community & Nearby** | Privacy ACs (no PII, fuzzed `harassment` coords), XSS popup escaping, unauthenticated `POST /places/seed` rejected, PostGIS GiST query latency budget (`p95 < 300ms`) | Unit + Integration + Security | Phases 8–9 |
| **Org / Admin / Billing** | Cross-tenant RLS isolation, cohort suppression (`<5`), append-only audit log, webhook idempotency, **test asserting SOS/112/contacts are NEVER paywalled** | Security + Integration | Phases 10–11 |
| **Frontend Quality** | ESLint zero warnings, Vitest hooks/forms, Playwright SOS/tracking/community E2E, axe-core accessibility check, responsive viewport checks | CI | Phases 1+ |

---

## 4. Verification Gates (Every Phase)

Before declaring any phase complete:
1. `ruff check backend/` and `ruff format --check backend/` pass with zero errors.
2. `pytest backend/ -v` passes (including PostgreSQL/PostGIS job once wired in Phase 1).
3. `cd frontend && npm run lint && npm run build` pass with zero errors.
4. Real API responses & browser console inspected for interactive flows modified in the phase.
5. Clear breakdown reported: *fully implemented*, *partially implemented*, *mocked*, *not implemented*, and *blocked by external credentials*.
