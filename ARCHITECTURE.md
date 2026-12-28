# SafeHer — System Architecture (`ARCHITECTURE.md`)

**Version:** 2.0 (Baseline Audit)  
**Date:** 2026-12-28  
**Deployment Model:** Modular Monolith (Stage 1) → Horizontal Workers (Stage 2)

---

## 1. Architectural Principles

1. **Emergency path isolation:** Smart SOS and `tel:112` **never** depend on AI, personal email accounts, or single providers.
2. **Modular monolith first:** Clear domain boundaries (`auth`, `contacts`, `incidents`, `location`, `journeys`, `timers`, `notifications`, `places`, `community`, `assistant`, `automation`, `organizations`, `subscriptions`, `admin`) without premature microservices.
3. **Provider abstractions:** Every external dependency sits behind an interface (`SmsProvider`, `PushProvider`, `EmailProvider`, `PaymentProvider`, `GeocodingProvider`, `RoutingProvider`, `LlmProvider`, `StorageProvider`) with explicit failure contracts and honestly tagged `[MOCK]` adapters for dev/tests.
4. **Transactional Outbox:** Critical incident writes and notification jobs commit in the same DB transaction so crashes never silently lose alerts.
5. **Consent & Privacy by Design:** Scoped permissions, expiring/hashed sharing tokens, fuzzed sensitive community coordinates, append-only audit logs, minimal retention.
6. **Fail loudly, never silently:** Every unreachable network, denied permission, stale GPS fix, or failed provider surfaces plainly with immediate fallback (`tel:112`, native `sms:` composer).

---

## 2. Current vs Target System Topology

```mermaid
flowchart TB
    subgraph Client["Client Layer"]
        WEB["React 18 + TS + Vite PWA<br/>(Leaflet Maps, Offline Outbox)"]
        CONTACT_VIEW["Public Contact Viewer<br/>(/emergency/ack, /contact/verify, /track)"]
        MOBILE["Future React Native Mobile<br/>(Phase 12)"]
    end

    subgraph Edge["API & Realtime Edge"]
        API["FastAPI Modular Monolith<br/>/api/v1/* + SSE /location/stream"]
        MW["Middleware: Request-ID, Security Headers,<br/>CORS, Rate Limits (Target: Redis)"]
    end

    subgraph Core["Application Services"]
        AUTH["Auth, Consent & RBAC"]
        SOS["Smart SOS & Contacts"]
        LOC["Location Sharing & Safe Places"]
        GUARD["Target: Journey Guardian &<br/>Safety Timer"]
        COMM["Community Safety & Moderation"]
        AI["Target: AI Safety Assistant &<br/>Automation Engine (Isolated)"]
        NOTIF["Notification Router &<br/>Transactional Outbox"]
        ORG["Target: Org / Admin / Billing"]
    end

    subgraph Async["Target Async Layer (Phase 1 / 4 / 6)"]
        WORKER["Background Worker<br/>(ARQ or Celery)"]
        REDIS["Redis 7<br/>(Cache, Rate Limit, Locks, Queue)"]
    end

    subgraph Data["Persistence Layer"]
        PG["PostgreSQL 16 + PostGIS 3.4<br/>(Dev tests: SQLite in-memory)"]
        OBJ["Target: S3-Compatible Storage<br/>(Private Bucket, Signed URLs)"]
    end

    subgraph External["External Providers (Swappable)"]
        SMS1["SMS Primary: Fast2SMS DLT"]
        SMS2["SMS Secondary: Twilio (Target)"]
        EMAIL["Email ESP: SES/Resend/SMTP (Target)"]
        PUSH["Push: Web Push VAPID / FCM (Target)"]
        LLM["LLM Provider (Target)"]
        PAY["Payments: Razorpay (Target)"]
        OSM["OpenStreetMap Tiles / Overpass"]
    end

    WEB --> MW
    CONTACT_VIEW --> MW
    MOBILE -.-> MW
    MW --> API
    API --> Core
    Core --> PG
    Core -.-> REDIS
    SOS --> NOTIF
    GUARD -.-> WORKER
    WORKER -.-> REDIS
    WORKER -.-> NOTIF
    NOTIF --> SMS1
    NOTIF --> SMS2
    NOTIF --> EMAIL
    NOTIF --> PUSH
    AI -.-> LLM
    ORG -.-> PAY
    LOC --> OSM
    COMM -.-> OBJ
```

---

## 3. Emergency Alert Path (Zero AI Dependency)

```mermaid
sequenceDiagram
    participant U as User Device
    participant F as Frontend (SOSControl)
    participant A as FastAPI (/incidents/sos)
    participant DB as PostgreSQL
    participant O as OutboxService / Worker
    participant R as NotificationRouter
    participant P as SMS / Push / Email Providers
    participant C as Trusted Contact

    U->>F: Tap SOS (or direct Call 112)
    alt Device Offline
        F->>F: Queue in localStorage Outbox
        F-->>U: Show "NOT SENT - NO CONNECTION" + Call 112 + sms: composer
    else Online
        F->>A: POST /api/v1/incidents/sos (X-Idempotency-Key)
        A->>DB: Commit Incident (status=created)
        A-->>F: 201 Created (5s grace countdown)
        Note over F,A: User can cancel before countdown ends (zero alerts sent)
        F->>A: POST /api/v1/incidents/{id}/activate
        A->>DB: Atomic Tx: status=active + insert queued notifications
        A->>O: Process queued notifications
        O->>R: Dispatch per contact priority
        R->>P: Tier 1 Primary SMS -> Tier 2 Secondary SMS -> Tier 3 Email/Push
        P-->>O: Accepted / Sent / Failed (never fake delivered)
        P-->>A: HMAC-signed DLR Webhook updates status -> delivered / failed
        C->>A: POST /api/v1/incidents/ack/{token}
        A->>DB: status=acknowledged
        F-->>U: Poll shows truthful per-contact receipt
    end
```

---

## 4. Layering & Code Boundaries

### Backend (`backend/app/`)
- **`core/`** — settings (`config.py`), DB engine/session (`database.py`), domain exceptions (`errors.py`), logging (`logging.py`), crypto/JWT/RBAC (`security.py`).
- **`api/v1/routes/`** — thin HTTP handlers (input validation, auth deps, status codes). *Rule: zero business logic in routes.*
- **`services/`** — domain orchestration, state machines, privacy rules, transaction boundaries.
- **`models/`** — SQLAlchemy 2.x declarative models (`GUID` cross-dialect UUID type for Postgres/SQLite).
- **`schemas/`** — Pydantic v2 DTOs separating public, owner, and moderator views.
- **`integrations/`** — abstract provider interfaces (`base.py`), real adapters (`sms/`), and explicit `[MOCK]` adapters (`mock/`).
- **Target additions:** `repositories/` (if queries grow complex), `workers/` (ARQ/Celery jobs for retries, timers, journey check-ins, retention), `middleware/` (Redis rate limiting, security headers).

### Frontend (`frontend/src/`)
- **Current state:** Feature-sliced (`features/auth`, `contacts`, `emergency`, `places`, `tracking`, `community`), shared `contexts/AuthContext.tsx`, custom hooks (`useGeolocation`, `useLocationTracker`, `useOfflineOutbox`), layout components (`AppHeader`, `EmergencyFooter`).
- **Target cleanup:** Centralized typed API client (`src/services/api.ts` using `VITE_API_BASE_URL`), `react-router-dom` routing, `@tanstack/react-query` server-state caching, `zod` form validation, i18n bundles (`en`, `hi`, `pa`).

---

## 5. Realtime & Background Processing Strategy

| Use Case | Mechanism | Status |
|---|---|---|
| Live victim location viewing | SSE (`GET /incidents/{id}/location/stream`) with polling fallback | Implemented (add `db` session-per-poll for Postgres safety) |
| SOS status receipt updates | Short-interval polling (3s while active) | Implemented |
| Outbox notification retries | In-request today → **Target:** dedicated Redis worker with exponential backoff + jitter + DLQ | Partial (sync inside `activate_incident`) |
| Safety timers & Journey missed check-ins | **Target:** Server-side Redis scheduled jobs (survive app closure) | Planned (Phase 6) |
| Retention / account erasure / OSM import | **Target:** Cron/periodic worker tasks | Planned |

---

## 6. Scaling Strategy

- **Stage 1 (0–10k users):** Single FastAPI container, PostgreSQL 16 + PostGIS, Redis 7, 1 worker container, CDN-served static frontend.
- **Stage 2 (10k–500k users):** Horizontal API replicas, separate notification and timer/journey worker pools, PgBouncer, time-partitioned `location_updates`, read replica for analytics, cached nearby-service queries, paid/self-hosted map tile server.
- **Stage 3 (500k+ / multi-region):** India data residency by default; extract hot ingestion/notification workers only when measured latency/throughput justifies it.
