# SafeHer — API Design (`API_DESIGN.md`)

**Version:** 2.0 (Audited Implemented Surface + Target Endpoints)  
**Date:** 2026-12-28  
**Base Prefix:** `/api/v1`  
**OpenAPI Docs:** `/docs`, `/redoc`, `/api/v1/openapi.json`

---

## 1. Conventions

- **Auth:** `Authorization: Bearer <access_token>` (15-min HS256 JWT with `type: "access"`).
- **Correlation:** `X-Request-ID` accepted or auto-generated and returned in response headers.
- **Idempotency:** `X-Idempotency-Key` header on `POST /api/v1/incidents/sos`.
- **Standard Error Schema (`ErrorResponse`):**
  ```json
  { "success": false, "error_code": "NOT_FOUND", "message": "...", "details": {}, "request_id": "..." }
  ```
- **Security Headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `X-XSS-Protection: 1; mode=block`. *(TODO: add HSTS & CSP in prod.)*

---

## 2. Implemented Endpoints (33 Routes)

### Root & Health (`health.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| `GET` | `/` | Public | App metadata & status |
| `GET` | `/api/v1/health` | Public | Liveness + `[MOCK]`/provider modes + `emergency_fallback_number: "112"` |
| `GET` | `/api/v1/ready` | Public | **GAP:** currently returns static strings; must ping Postgres & Redis |

### Authentication (`auth.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | Public | Creates user, profile, consent records, returns token pair (`201`) |
| `POST` | `/api/v1/auth/login` | Public | Brute-force lockout after 10 fails (`423 Locked`), generic errors |
| `POST` | `/api/v1/auth/refresh` | Public (refresh token) | Rotates refresh token; reuse revokes all sessions |
| `POST` | `/api/v1/auth/logout` | Public (refresh token) | Revokes single session |
| `POST` | `/api/v1/auth/sessions/revoke-all` | Active JWT | Revokes all active sessions |

### Users & Consent (`users.py`, `consent.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| `GET` | `/api/v1/users/me` | Active JWT | Account + profile |
| `PUT` | `/api/v1/users/me/profile` | Active JWT | Update voluntary notes, blood group, language |
| `DELETE` | `/api/v1/users/me` | Active JWT | Soft deactivation + session revocation |
| `GET` | `/api/v1/users/admin/overview` | `admin` | RBAC verification stub |
| `POST` | `/api/v1/consent` | Active JWT | Records explicit DPDPA consent entry (`201`) |
| `GET` | `/api/v1/consent/history` | Active JWT | Historical consent trail |

### Emergency Contacts (`contacts.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| `GET` | `/api/v1/contacts` | Active JWT | List active contacts |
| `POST` | `/api/v1/contacts` | Active JWT | Add contact, generate verification token (`201`) |
| `PUT` | `/api/v1/contacts/{contact_id}` | Active JWT (owner) | Update priority or `location_permission` |
| `DELETE` | `/api/v1/contacts/{contact_id}` | Active JWT (owner) | Remove contact & revoke verification |
| `POST` | `/api/v1/contacts/verify/{token}` | Public (token) | Contact accepts or declines consent |

### Emergency Incidents & SOS (`incidents.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| `POST` | `/api/v1/incidents/sos` | Active JWT | Idempotent trigger (`X-Idempotency-Key`), returns `201` + `share_token` |
| `POST` | `/api/v1/incidents/{incident_id}/activate` | Active JWT (owner) | Moves `created → active`, enqueues & dispatches outbox |
| `POST` | `/api/v1/incidents/{incident_id}/cancel` | Active JWT (owner) | Cancels in grace window, aborts queued alerts |
| `POST` | `/api/v1/incidents/{incident_id}/resolve` | Active JWT (owner) | Resolves active incident |
| `GET` | `/api/v1/incidents/{incident_id}/status` | Active JWT (owner) | Full incident + per-contact receipt statuses |
| `POST` | `/api/v1/incidents/ack/{token}` | Public (token) | Contact acknowledges alert (`acknowledged`) |

### Live Location Tracking (`location.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| `POST` | `/api/v1/incidents/{incident_id}/location` | Active JWT (owner) | Push GPS ping; annotates nearest safe place (`201`) |
| `GET` | `/api/v1/incidents/{incident_id}/location/latest` | Owner JWT or `share_token` | Most recent ping |
| `GET` | `/api/v1/incidents/{incident_id}/location/trail` | Owner JWT or `share_token` | Ordered breadcrumb trail |
| `GET` | `/api/v1/incidents/{incident_id}/location/safety` | Owner JWT or `share_token` | 0–100 Route Safety Score |
| `GET` | `/api/v1/incidents/{incident_id}/location/stream` | `?share_token=` | SSE stream (`connected`, `data:`, `: heartbeat`) |

### Webhooks (`webhooks.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| `POST` | `/api/v1/webhooks/sms/dlr` | `X-Webhook-Signature` (HMAC-SHA256) | Updates `EmergencyNotification` status from carrier DLR |

### Nearby Safe Places (`places.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| `GET` | `/api/v1/places/nearby` | Public | Bounding-box + Haversine proximity search |
| `GET` | `/api/v1/places/{place_id}` | Public | Single place detail |
| `POST` | `/api/v1/places/{place_id}/reviews` | Active JWT | Anonymous rating, updates aggregate score (`201`) |
| `POST` | `/api/v1/places/seed` | **Unauthenticated (FIX)** | Hidden from schema; gate behind `admin` or CLI |

### Community Safety & Moderation (`community.py`)
| Method | Path | Auth | Notes |
|---|---|---|---|
| `GET` | `/api/v1/community/reports` | Public | `verified`/`resolved` only; fuzzed display coords |
| `GET` | `/api/v1/community/reports/{report_id}` | Public | `404` for unverified/rejected; no reporter identity |
| `POST` | `/api/v1/community/reports` | Active JWT | 5/hr rate limit (`429`), dup detection (`201`) |
| `POST` | `/api/v1/community/reports/{report_id}/flag` | Active JWT | Single abuse flag per user per report |
| `GET` | `/api/v1/community/moderation/queue` | `coordinator`/`admin` | Ordered by flag count, severity, age |
| `POST` | `/api/v1/community/moderation/{report_id}/transition` | `coordinator`/`admin` | Enforces state machine, appends audit action |
| `GET` | `/api/v1/community/moderation/{report_id}/reporter` | `coordinator`/`admin` | **FIX:** change to `POST` with body `reason` to keep audit reason out of URL logs |

---

## 3. Planned Endpoints (Upcoming Phases)

| Phase | Domain | Key Planned Routes |
|---|---|---|
| **2** | Auth completion | `POST /auth/verify-email`, `POST /auth/request-reset`, `POST /auth/reset-password`, `POST /auth/otp/send`, `POST /auth/otp/verify`, `GET /auth/sessions` |
| **4** | Email & Webhooks | `POST /webhooks/email/events` (bounce/complaint/delivered, signature-verified) |
| **5** | Sharing Sessions | `POST /location/shares` (15m/30m/1h/custom), `GET /location/shares`, `DELETE /location/shares/{id}`, `GET /location/shared/{token}` |
| **6** | Journey & Timer | `POST/GET /journeys`, `POST /journeys/{id}/checkin`, `POST /journeys/{id}/end`, `POST/GET /timers`, `POST /timers/{id}/extend`, `POST /timers/{id}/confirm` |
| **7** | AI & Automation | `POST /assistant/chat` (strictly isolated from SOS), `GET/POST/DELETE /automations`, `GET /automations/{id}/runs` |
| **8** | Private Incidents | `POST/GET /incident-reports`, `POST /incident-reports/{id}/attachments`, `DELETE /incident-reports/{id}` |
| **10** | Org & Admin | `/orgs/*`, `/admin/health`, `/admin/notifications`, `/admin/audit-logs` |
| **11** | Subscriptions | `GET /plans`, `POST /billing/checkout`, `POST /webhooks/payments`, `GET /billing/history` |
