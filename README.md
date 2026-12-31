# SafeHer

**A Privacy-First Road & Travel Safety Platform for Girls and Women**

Helping girls and women travel safely on roads with one-tap SOS & **`112`**, real-time GPS tracking with explicit permission controls, revocable live location sharing with custom messages, WhatsApp & email emergency alerts, trip check-ins, nearby police/hospital discovery, route comparisons, and anonymous road-hazard reporting.

[![Python: 3.10 | 3.12](https://img.shields.io/badge/Python-3.10%20%7C%203.12-3776AB?logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React: 18.3](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)](https://react.dev)
[![TypeScript: 5.6](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org)
[![Tailwind CSS: 3.4](https://img.shields.io/badge/TailwindCSS-3.4-38B2AC?logo=tailwind-css&logoColor=white)](https://tailwindcss.com)
[![PostgreSQL: 16 + PostGIS](https://img.shields.io/badge/PostgreSQL-16%20%2B%20PostGIS-336791?logo=postgresql&logoColor=white)](https://postgis.net)

---

## Table of Contents

1. [Core Safety Principles](#1-core-safety-principles)
2. [Feature Status (Honest Overview)](#2-feature-status-honest-overview)
3. [Emergency SOS & Live Tracking Flow](#3-emergency-sos--live-tracking-flow)
4. [Tech Stack](#4-tech-stack)
5. [Project Structure](#5-project-structure)
6. [Quick Start (Local & Docker)](#6-quick-start-local--docker)
7. [Environment Configuration](#7-environment-configuration)
8. [Testing, Linting & Build Commands](#8-testing-linting--build-commands)
9. [Security & Privacy Notes](#9-security--privacy-notes)
10. [Additional Documentation](#10-additional-documentation)

---

## 1. Core Safety Principles

Every feature in SafeHer follows strict, non-negotiable rules:

- **SOS never depends on AI or a single channel** — SMS, email, WhatsApp, and direct `112` calling operate independently.
- **One-tap `112` everywhere** — India's national emergency number (`tel:112`) stays visible on mobile, tablet, and desktop. SafeHer never claims direct police or 112 auto-dispatch.
- **Honest delivery statuses** — `queued`, `accepted`/`sent`, `delivered`, `failed`, and `[MOCK]` are explicitly distinguished. Acceptance by an API or SMTP server is never shown as confirmed inbox delivery.
- **Explicit, revocable, time-limited location sharing** — Zero hidden tracking. Share tokens are stored as SHA-256 hashes, expire automatically, support immediate **Stop Sharing / Stop All**, and log viewer access.
- **Honest location precision** — Browser GPS (`±Xm`), network fixes, approximate IP fallbacks, and stale coordinates are clearly labeled. Approximate or old locations are never presented as live GPS.
- **Essential safety is never paywalled** — SOS, `112`, trusted contacts, and live location sharing remain free.
- **Zero monetization of safety data** — Location and emergency records are never sold or shared for advertising.

---

## 2. Feature Status (Honest Overview)

| Module | Feature | Status |
| :--- | :--- | :--- |
| **Auth & Accounts (M1)** | Argon2id hashing, rotating `httpOnly` refresh cookies + double-submit CSRF, email verify, phone OTP (5-attempt lockout), non-enumerating password reset, session revoke UI, hard account erasure | Implemented |
| **Smart SOS (M2)** | 5s cancel countdown (StrictMode-safe), idempotency keys, offline IndexedDB outbox + native SMS fallback, nearest police station handoff card, **"I'm Safe"** & active cancel updates | Implemented |
| **Trusted Contacts (M3)** | Priority ordering, consent/verification tokens, per-contact location permission (`none` / `journeys` / `always`), optional email alerts | Implemented |
| **Live GPS & Tracking (M4)** | `watchPosition()` high-accuracy flow (`maximumAge: 0`), live permission state tracking (`Allow Live GPS`), SSE breadcrumb stream (`/location/stream`), Leaflet map, UTC-safe timestamps, **Share Live Location with custom message**, expiry (`15m`/`30m`/`1h`/`manual`), immediate revoke, access logs | Implemented |
| **Trip Guardian & Safety Timer (M5–M6)** | Journey tracking, check-in reminders, missed check-in warnings (*warning signal, not proof of emergency*), safety countdown timers, background maintenance runner | Implemented |
| **Transactional Emergency Email (M7)** | Provider-independent adapters (**SMTP**, **Resend**, **AWS SES v2** SigV4, **Mock**), mobile-first EN/HI/PA templates (`sos_alert`, `sos_safe_update`, `location_share`, auth, guardian), short `#REF` ID, IST timestamps, tap-to-call `tel:` links, idempotency, retries, suppression & HMAC bounce webhooks | Implemented *(needs provider credentials for real send)* |
| **WhatsApp Integration** | One-tap client share (`https://wa.me/?text=...`) on **Active SOS** and **Live Location Sharing** (zero API key required; user taps Send) + backend **Meta WhatsApp Business Cloud API** adapter (`WHATSAPP_PROVIDER=meta_cloud`) routed via outbox with template support & loud failure handling | Implemented *(automated Cloud API is `[MOCK]` without Meta credentials)* |
| **AI Safety Assistant & Automation (M8–M9)** | EN/HI/PA guidance (never delays SOS), user-authorized trigger/action automation rules with execution logs | Implemented *(LLM is `[MOCK]` without `LLM_API_KEY`)* |
| **Incident Reporting (M10)** | Private incident reports, categories, optional location & evidence, access controls, deletion | Implemented |
| **Nearby Emergency Services (M11)** | Verified DB places + live **OpenStreetMap Overpass API** fallback (no API key) for real police stations, hospitals & pharmacies, with source attribution | Implemented |
| **Community Safety (M12)** | Moderated hazard reports, spatial fuzzing for sensitive categories, abuse reporting | Implemented |
| **Route Intelligence & Analytics (M13–M14)** | Route comparison (`CorridorMockRoutingProvider` `[MOCK]` + optional `OsrmRoutingProvider`), journey anomaly heuristics, aggregate safety trends with `< 5` cohort suppression | Implemented |
| **Org & Admin Dashboards (M15–M16)** | Multi-tenant RBAC, PostgreSQL RLS tenant context (`set_rls_org_context`), moderation queue, email monitoring panel, audit logs | Implemented |
| **Responsive UI** | Mobile-first layouts across phones, tablets, laptops & desktops; responsive hamburger menu drawer (`< lg`), single-line desktop nav (`lg+`), always-visible `Call 112` | Implemented |
| **SMS / Push / Payments / Google Geo** | Adapter interfaces with honest `[MOCK]` fallbacks in local dev | Ready — requires external keys |

---

## 3. Emergency SOS & Live Tracking Flow

```mermaid
flowchart TD
    A([User taps TRIGGER SOS]) --> B[Capture latest GPS fix & accuracy]
    B --> C{5s Grace Countdown}
    C -- Cancel --> D([Cancelled — zero external alerts sent])
    C -- Timer ends --> E{Internet available?}
    E -- Offline --> F[Queue locally + show NOT SENT banner + 112 / SMS composer]
    E -- Online --> G[POST /api/v1/incidents/sos + Idempotency Key]
    G --> H[Atomic DB write: incident + independent SMS / WhatsApp outbox rows]
    H --> I[Email trusted contacts + configured Safety Officer / Admins]
    H --> J[Continuous watchPosition pings → SSE live tracking map]
    J --> K[Contacts open /track?incident=...&token=... or WhatsApp link]
    K --> L([User taps 'I Am Safe' → safe-update email + stop tracking])
```

---

## 4. Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript 5.6, Vite 5.4, Tailwind CSS 3.4, Leaflet 1.9 + OpenStreetMap, Lucide Icons, ESLint 9, Vitest 2 |
| **Backend** | Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), Alembic, Argon2id, HTTPX, Ruff, Pytest |
| **Database & Infra** | PostgreSQL 16 + PostGIS (production / Docker) or SQLite + `aiosqlite` (lightweight local dev), Redis 7, GitHub Actions CI |
| **Messaging & Maps** | SMTP / Resend / AWS SES v2, Meta WhatsApp Business Cloud API, WhatsApp `wa.me` share, OpenStreetMap Overpass API, optional OSRM / Google Geolocation proxy |

---

## 5. Project Structure

```text
SafeHer/
├── backend/
│   ├── app/
│   │   ├── api/v1/routes/         # auth, incidents, location, location_shares, places, routes, guardian, assistant, community, org, admin, health
│   │   ├── core/                  # config, database, cookies/CSRF, security, errors, logging
│   │   ├── integrations/          # email (SMTP/Resend/SES/Mock), whatsapp (Meta Cloud/Mock), sms, places (Overpass), routing, llm
│   │   ├── models/                # SQLAlchemy ORM models
│   │   ├── schemas/               # Pydantic v2 schemas
│   │   └── services/              # SOS, outbox, location, location_share, email_service, email_templates, maintenance
│   ├── migrations/versions/       # Alembic migrations 0001 → 0010
│   └── tests/                     # Unit & integration test suites
├── frontend/
│   └── src/
│       ├── components/layout/     # Responsive AppHeader (mobile/tablet drawer + desktop nav + Call 112), EmergencyFooter
│       ├── config/api.ts          # API base URL, HTML escaping, parseUtcDate, buildWhatsAppUrl
│       ├── contexts/AuthContext.tsx
│       ├── features/              # emergency, tracking, guardian, places, routes, assistant, community, reports, organization, admin, auth
│       ├── hooks/                 # useGeolocation (permissions + watchPosition), useLocationTracker, useOfflineOutbox
│       └── pages/                 # HomePage, AuthPage, ProfilePage, ContactVerifyPage, EmergencyAckPage
├── docs/
│   ├── EMAIL_DELIVERABILITY.md    # SPF / DKIM / DMARC & provider setup
│   ├── WHATSAPP_SETUP.md          # Meta WhatsApp Business Cloud API & 24h template policy
│   └── ARCHITECTURE.md            # Detailed architecture notes
├── docker-compose.yml
└── README.md
```

---

## 6. Quick Start (Local & Docker)

### Option A: Native Local Run (Windows / macOS / Linux)

#### 1. Clone the repository
```bash
git clone https://github.com/Jaspreet-93/SafeHer.git
cd SafeHer
```

#### 2. Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

#### 3. Frontend (React + Vite)
```bash
# In a second terminal:
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

- **App URL:** `http://127.0.0.1:5173/` *(keep `FRONTEND_BASE_URL=http://127.0.0.1:5173` in `backend/.env` if another local service uses `localhost:5173`)*
- **Swagger API Docs:** `http://127.0.0.1:8000/docs`
- **Health & Integration Modes:** `http://127.0.0.1:8000/api/v1/health`

### Option B: Docker Compose (PostgreSQL + PostGIS + Redis)
```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
```

---

## 7. Environment Configuration

Create `backend/.env` (never commit `.env` files or secrets — already gitignored). Key variables:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | PostgreSQL async URL | Use `sqlite+aiosqlite:///./safeher_dev.db` for lightweight local dev |
| `FRONTEND_BASE_URL` | `http://localhost:5173` | Base URL used in tracking, verification, and location-share links |
| `EMAIL_PROVIDER` | `mock` | `mock` \| `smtp` \| `resend` \| `ses` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | — | SMTP credentials (e.g. Gmail App Password with `smtp.gmail.com:587` TLS) |
| `EMAIL_FROM_ADDRESS`, `EMAIL_FROM_NAME` | — | Sender identity for transactional safety alerts |
| `SAFETY_OFFICER_EMAIL` | — | Optional Safety Officer email notified on activated SOS, **I'm Safe**, and opted-in shares |
| `WHATSAPP_PROVIDER` | `mock` | `mock` \| `meta_cloud` |
| `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | — | Meta WhatsApp Business Cloud API credentials (backend-only) |
| `WHATSAPP_TEMPLATE_NAME`, `WHATSAPP_TEMPLATE_LANG` | — | Pre-approved Meta utility template for outside 24h window |
| `ENABLE_GUARDIAN_SCHEDULER` | `false` | Set `true` to run background Journey Guardian / Timer maintenance loop |
| `GOOGLE_GEOLOCATION_API_KEY` | — | Optional server-side Google Geolocation API fallback |
| `LLM_PROVIDER`, `LLM_API_KEY` | `mock` | Optional LLM provider for AI Safety Assistant |

See [docs/EMAIL_DELIVERABILITY.md](docs/EMAIL_DELIVERABILITY.md) and [docs/WHATSAPP_SETUP.md](docs/WHATSAPP_SETUP.md) for provider-specific setup details.

---

## 8. Testing, Linting & Build Commands

```bash
# Backend lint & tests (from repo root)
python -m ruff check backend/
python -m pytest backend/tests/ -v

# Frontend lint, unit tests & production build
cd frontend
npm run lint -- --max-warnings 0
npx vitest run
npm run build
```

---

## 9. Security & Privacy Notes

- Passwords hashed with **Argon2id**; share tokens and auth tokens stored hashed (**SHA-256**).
- Refresh tokens use **`httpOnly` cookies** paired with double-submit **`X-CSRF-Token`**.
- CORS strictly restricted via `ALLOWED_ORIGINS`; all HTML emails and Leaflet popups are XSS-escaped; external `<img>` tracking pixels are never used.
- Designed with India's **Digital Personal Data Protection Act, 2023 (DPDPA)** principles in mind (explicit consent, data minimization, hard account erasure). *Note: This codebase does not constitute legal certification or compliance advice.*
- **Never commit secrets, API keys, `.env` files, or local `*.db` files.**
- For security or anti-stalking vulnerabilities, do **not** open a public issue — contact the repository maintainer privately.

---

## 10. Additional Documentation

- [docs/WHATSAPP_SETUP.md](docs/WHATSAPP_SETUP.md) — Meta WhatsApp Business Cloud API configuration & policies
- [docs/EMAIL_DELIVERABILITY.md](docs/EMAIL_DELIVERABILITY.md) — SPF, DKIM, DMARC & transactional email setup
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — System architecture specifications
- [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) — Threat model & anti-coercion analysis
- [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) — Honest operational limitations
