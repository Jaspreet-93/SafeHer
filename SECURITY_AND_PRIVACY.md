# SafeHer — Security & Privacy Assessment (`SECURITY_AND_PRIVACY.md`)

**Version:** 2.0 (Baseline Audit)  
**Date:** 2026-12-28  
**Compliance Posture:** Designed with India's **DPDPA 2023** and **IT Act / CERT-In** expectations in mind. **Legal, privacy, and security reviews plus an independent penetration test are mandatory before public launch. Legal compliance is NOT claimed.**

> See also existing STRIDE threat model in `docs/THREAT_MODEL.md`.

---

## 1. Security Controls Currently Implemented

| Control | Implementation | Evidence |
|---|---|---|
| **Password hashing** | Argon2id (`t=3, m=65536, p=4`) | `backend/app/core/security.py` |
| **Token design** | 15-min HS256 JWT (`type: "access"`) + 30-day opaque refresh token hashed with SHA-256 at rest | `core/security.py`, `models/session.py` |
| **Token reuse detection** | Presenting an already-rotated refresh token revokes all user sessions | `services/auth_service.py`, `tests/unit/test_auth.py` |
| **Brute-force protection** | 10 consecutive failed logins trigger 15-minute lockout (`HTTP 423`) | `services/auth_service.py` |
| **No user enumeration on login** | Generic invalid-credentials error | `services/auth_service.py` |
| **RBAC & ownership** | `require_role`, owner checks on contacts, incidents, location pushes | `core/security.py`, routes |
| **Webhook authenticity** | HMAC-SHA256 verification (`hmac.compare_digest`) on `/webhooks/sms/dlr` | `routes/webhooks.py` |
| **Constant-time share token check** | `secrets.compare_digest` in `location.py` | `routes/location.py` |
| **Sensitive community privacy** | Deterministic 200–320 m polar coordinate fuzzing (`harassment`); public DTO strips `reporter_id` | `services/community_service.py` |
| **Moderation audit trail** | Append-only `report_moderation_actions`, including `view_reporter` | `models/community.py` |
| **Basic HTTP headers** | `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `X-XSS-Protection` | `backend/app/main.py` |
| **Anti-abuse limits** | 5 community reports/hr/user (`429`); unique abuse flag per user/report | `services/community_service.py` |

---

## 2. Security & Privacy Risks Found in Audit

| Priority | Risk | Current Location | Remediation |
|---|---|---|---|
| **P0 (Critical)** | Insecure default `SECRET_KEY` and `WEBHOOK_SECRET` accepted at startup regardless of `APP_ENV` | `core/config.py:20,86` | Fail fast when `APP_ENV=production` and defaults or weak keys are set. |
| **P0 (Critical)** | False `delivered` status returned for mocked SMS/Email and email fallback | `mock/sms.py`, `mock/email.py`, `notification_router.py:99` | Only mark `delivered` after verified provider delivery webhook. |
| **P1 (High)** | Unauthenticated `POST /api/v1/places/seed` | `routes/places.py:124` | Require `admin` role or convert to CLI command. |
| **P1 (High)** | `share_token`, `secure_ack_token`, and `verification_token` stored unhashed in DB | `models/incident.py`, `models/contact.py` | Store SHA-256 hashes at rest; add expiry & instant revoke (`location_sharing_sessions`). |
| **P1 (High)** | Sensitive PII columns (`phone_number`, `emergency_contacts.phone_number/email`, `emergency_notes`) stored plaintext | `models/user.py`, `models/contact.py` | Application-level envelope encryption (KMS/Fernet key in env) before production pilot. |
| **P1 (High)** | `GET /community/moderation/{id}/reporter?reason=...` uses GET with audit side-effect and logs `reason` in URL | `routes/community.py:157` | Switch to `POST` with JSON body. |
| **P1 (High)** | Access & refresh tokens stored in `localStorage` | `frontend/src/contexts/AuthContext.tsx` | Migrate refresh tokens to `httpOnly; Secure; SameSite=Lax` cookies + CSRF token, or enforce strict CSP. |
| **P2 (Medium)** | Missing `Strict-Transport-Security` (HSTS) and `Content-Security-Policy` headers | `backend/app/main.py` | Add production security headers middleware / reverse-proxy headers. |
| **P2 (Medium)** | Registration leaks whether email exists (`"An account with this email address already exists."`) | `services/auth_service.py:52` | Acceptable trade-off if IP rate-limited; otherwise use email-verification neutral response. |
| **P2 (Medium)** | No per-IP rate limiting (Redis unused) | App-wide | Add Redis-backed rate limits on `/auth/*`, `/incidents/sos`, `/contacts`, `/webhooks/*`. |
| **P2 (Medium)** | `gitleaks` in CI uses `continue-on-error: true` | `.github/workflows/ci.yml:104` | Remove `continue-on-error` and add `pip-audit` / `npm audit`. |
| **P3 (Low)** | `Report.description` / user text relies on React escaping; verify no `dangerouslySetInnerHTML` / raw HTML popup injection | `SafePlacesMap.tsx`, `LiveTrackingMap.tsx` | **Check Leaflet `bindPopup` HTML interpolation!** `SafePlacesMap.tsx:135` interpolates `place.name`/`address` into raw HTML string — escape HTML before interpolating to eliminate stored XSS risk. |

> **Sharp audit catch:** `SafePlacesMap.tsx` builds popup markup via template literals with `place.name` and `place.address`. Even though seed data is trusted today, once OSM imports or admin-submitted places arrive, unescaped HTML interpolation becomes a stored XSS vector. Escape all dynamic strings or render popups safely via DOM text nodes.

---

## 3. Stalking, Coercion & Anti-Abuse Protections

Required before public launch:
- Persistent visible banner whenever live location sharing is active (implemented in active SOS; must extend to standalone sharing sessions).
- Immediate one-tap **Stop All Sharing** and **"Who can see my location?"** privacy audit screen.
- Automatic notification to trusted contacts when added (consent-gated via verification link today; add real SMS/email delivery).
- Rate-limit contact additions and repeated share-link creation to prevent covert monitoring abuse.
- No hidden/stealth tracking features unless vetted by domestic-safety domain experts.

---

## 4. DPDPA 2023 & CERT-In Checklist (Needs Legal Review)

- [x] Explicit versioned consent records with timestamp, IP, user-agent (`consent_records`).
- [x] User-initiated account deactivation with immediate session revocation (`DELETE /users/me`).
- [x] Privacy-preserving fuzzing on sensitive community reports.
- [ ] Plain-language Privacy Notice in English, Hindi, and Punjabi.
- [ ] Automated hard-erasure / anonymization job after grace period (data principal right to erasure).
- [ ] Data export endpoint (JSON download of user data).
- [ ] Verifiable parental consent workflow if minors (<18) are permitted.
- [ ] Automated retention purge jobs (raw location points, expired sessions, logs).
- [ ] Breach response runbook documenting CERT-In 6-hour incident reporting obligations (`docs/RUNBOOK.md`).
- [ ] External legal review & penetration test sign-off.

---

## 5. AI & Safety Boundaries (For Future Phases 7 & 9)

- AI must **never** sit in the SOS critical path or delay emergency dispatch.
- Crisis-phrase detection (EN/HI/PA) must immediately surface SOS and `112` before conversational output.
- No personal data beyond minimum necessary context sent to external LLM APIs; prompt-injection isolation; zero cross-user tool access.
- No ML-based dangerousness scoring or profiling of individuals.
