# SafeHer — Database Design (`DATABASE_DESIGN.md`)

**Version:** 2.0 (Baseline Audit + Target Schema)  
**Date:** 2026-12-28  
**Target Engine:** PostgreSQL 16 + PostGIS 3.4 (`postgis/postgis:16-3.4`)  
**Current Dev Test Engine:** SQLite in-memory (`sqlite+aiosqlite:///:memory:`) via `StaticPool`

> Note: No Alembic `migrations/` directory exists yet. Tables are currently created via `Base.metadata.create_all` in `backend/tests/conftest.py`. Setting up reversible Alembic migrations is a Phase 1 deliverable.

---

## 1. Entity-Relationship Diagram (Current Tables)

```mermaid
erDiagram
    users ||--|| user_profiles : has
    users ||--o{ auth_sessions : owns
    users ||--o{ consent_records : signs
    users ||--o{ emergency_contacts : manages
    users ||--o{ emergency_incidents : triggers
    users ||--o{ location_updates : emits
    users ||--o{ safe_place_reviews : submits
    users ||--o{ community_reports : reports
    users ||--o{ report_moderation_actions : moderates
    users ||--o{ report_abuse_flags : flags

    emergency_incidents ||--o{ emergency_notifications : dispatches
    emergency_contacts ||--o{ emergency_notifications : receives
    emergency_incidents ||--o{ location_updates : records
    safe_places ||--o{ safe_place_reviews : rated_by
    community_reports ||--o{ report_moderation_actions : audited_by
    community_reports ||--o{ report_abuse_flags : flagged_by
    community_reports ||--o| community_reports : duplicate_of
```

---

## 2. Implemented Tables (12 Tables)

All primary keys use the cross-dialect `GUID` type (`PG_UUID` on PostgreSQL, `CHAR(36)` on SQLite).

### `users` (`backend/app/models/user.py`)
| Column | Type | Constraints / Notes |
|---|---|---|
| `id` | UUID | PK |
| `email` | VARCHAR(255) | UNIQUE, NOT NULL, INDEX |
| `phone_number` | VARCHAR(32) | UNIQUE, NULLABLE, INDEX |
| `hashed_password` | VARCHAR(255) | NOT NULL (Argon2id) |
| `role` | VARCHAR(32) | NOT NULL, default `'user'` (`user`, `coordinator`, `org_admin`, `admin`) |
| `is_active` | BOOLEAN | NOT NULL, default `true` |
| `is_verified` | BOOLEAN | NOT NULL, default `false` |
| `failed_login_attempts` | INTEGER | NOT NULL, default `0` |
| `locked_until` | TIMESTAMPTZ | NULLABLE |
| `created_at` / `updated_at` | TIMESTAMPTZ | NOT NULL |

### `user_profiles` (`backend/app/models/user.py`)
`id` (PK), `user_id` (FK `users.id` UNIQUE CASCADE), `full_name` (128), `avatar_url` (512), `emergency_notes` (TEXT), `blood_group` (16), `preferred_language` (16, default `'en'`), `created_at`, `updated_at`.

### `auth_sessions` (`backend/app/models/session.py`)
`id` (PK), `user_id` (FK `users.id` CASCADE, INDEX), `refresh_token_hash` (VARCHAR(64) UNIQUE INDEX — SHA-256), `device_name` (128), `ip_address` (45), `user_agent` (512), `is_revoked` (BOOL), `expires_at`, `created_at`.

### `consent_records` (`backend/app/models/consent.py`)
`id` (PK), `user_id` (FK `users.id` CASCADE, INDEX), `consent_type` (64), `version` (32), `granted` (BOOL), `ip_address` (45), `user_agent` (512), `timestamp`.

### `emergency_contacts` (`backend/app/models/contact.py`)
`id` (PK), `user_id` (FK `users.id` CASCADE, INDEX), `name` (128), `phone_number` (32 — **TODO: encrypt at rest**), `email` (255), `relationship` (64), `priority` (INT), `location_permission` (32: `none`/`sos_only`/`journeys`/`always`), `is_verified` (BOOL), `verification_token` (64 UNIQUE INDEX — **TODO: hash at rest**), `is_active` (BOOL), `created_at`, `updated_at`.

### `emergency_incidents` (`backend/app/models/incident.py`)
`id` (PK), `user_id` (FK `users.id` CASCADE, INDEX), `status` (32: `created`/`active`/`cancelled`/`resolved`/`escalated`), `idempotency_key` (128 UNIQUE INDEX), `latitude`/`longitude`/`accuracy_meters` (FLOAT), `location_timestamp`, `grace_period_seconds` (INT), `triggered_at`, `activated_at`, `cancelled_at`, `resolved_at`, `cancel_reason`, `resolution_notes`, `safe_pin_hash`, `share_token` (UUID INDEX — **TODO: move to hashed `location_sharing_sessions`**).

### `emergency_notifications` (`backend/app/models/incident.py`)
`id` (PK), `incident_id` (FK CASCADE, INDEX), `contact_id` (FK CASCADE, INDEX), `channel` (32), `status` (32: `queued`/`sent`/`delivered`/`failed`/`acknowledged`), `recipient_address` (255), `message_body` (TEXT), `provider_message_id` (128 INDEX), `secure_ack_token` (64 UNIQUE INDEX — **TODO: hash at rest**), `retry_count` (INT), `failure_reason`, `created_at`, `sent_at`, `delivered_at`, `acknowledged_at`.

### `location_updates` (`backend/app/models/location.py`)
`id` (PK), `incident_id` (FK CASCADE, INDEX), `user_id` (FK CASCADE, INDEX), `latitude`/`longitude` (FLOAT), `accuracy_metres`, `speed_ms`, `heading_deg`, `sequence` (INT), `nearest_safe_place_id` (UUID NULLABLE), `nearest_safe_place_distance_km` (FLOAT NULLABLE), `recorded_at` (INDEX).  
Composite index: `ix_location_updates_incident_recorded (incident_id, recorded_at)`.

### `safe_places` (`backend/app/models/place.py`)
`id` (PK), `name` (255), `category` (64 INDEX), `description` (TEXT), `latitude`/`longitude` (FLOAT INDEX), `address`, `city` (INDEX), `state`, `pincode`, `phone_number`, `is_24_7` (BOOL), `operating_hours`, `is_verified` (BOOL), `verified_by`, `safety_score` (FLOAT), `review_count` (INT), `is_active` (BOOL), `created_at`, `updated_at`.  
*Missing per new requirements:* `source`, `external_id` (OSM ID), `last_verified_at`, PostGIS `geom GEOGRAPHY(POINT, 4326)` with GiST index.

### `safe_place_reviews` (`backend/app/models/place.py`)
`id` (PK), `place_id` (FK CASCADE, INDEX), `user_id` (FK `SET NULL`, INDEX), `overall_rating` (INT), `lighting_rating`, `accessibility_rating`, `staff_helpfulness`, `comment`, `created_at`.

### `community_reports` (`backend/app/models/community.py`)
`id` (PK), `reporter_id` (FK `SET NULL`, INDEX), `is_anonymous` (BOOL), `category` (64 INDEX), `severity` (16), `title` (160), `description` (TEXT), `latitude`/`longitude` (exact, moderator-only), `display_latitude`/`display_longitude` (fuzzed for `harassment`), `is_location_fuzzed` (BOOL), `status` (32 INDEX), `possible_duplicate_of_id` (self-FK `SET NULL`), `flag_count` (INT), `created_at`, `updated_at`.  
Composite indexes: `ix_community_reports_status_created`, `ix_community_reports_display_coords`.

### `report_moderation_actions` & `report_abuse_flags` (`backend/app/models/community.py`)
- `report_moderation_actions`: append-only (`id`, `report_id`, `moderator_id`, `action`, `from_status`, `to_status`, `reason`, `created_at`).
- `report_abuse_flags`: `id`, `report_id`, `flagger_id`, `reason`, `created_at`, UNIQUE `(report_id, flagger_id)`.

---

## 3. Target Tables for Upcoming Phases

| Target Phase | Tables | Purpose |
|---|---|---|
| **Phase 1–2** | `verification_tokens`, `password_reset_tokens`, `devices`, `data_deletion_requests` | Email/phone OTP, password recovery, push endpoints, erasure queue |
| **Phase 4** | `notification_delivery_attempts`, `notification_templates`, `email_events` | Multi-tier attempt logs, EN/HI/PA templates, bounces/complaints |
| **Phase 5** | `location_sharing_sessions`, `location_share_access_logs` | Standalone expiring/revocable sharing (15m/30m/1h/custom), hashed tokens, viewer logs |
| **Phase 6** | `journeys`, `journey_participants`, `journey_checkins`, `safety_timers` | Journey Guardian & server-side timers |
| **Phase 7** | `ai_conversations`, `ai_messages`, `automation_rules`, `automation_executions` | Assistant history (retention-bounded) & consent-gated automations |
| **Phase 8** | `incident_reports`, `incident_attachments` | Private user incident reports with S3 metadata & EXIF-stripped flags |
| **Phase 10** | `organizations`, `organization_members`, `audit_logs` | Multi-tenant orgs with Postgres RLS & global append-only audit trail |
| **Phase 11** | `subscriptions`, `payments`, `invoices`, `feature_entitlements` | Billing & non-emergency feature flags |

---

## 4. Indexing & Spatial Strategy

- **Immediate (Phase 1):** Initialize Alembic; add PostgreSQL `CHECK` constraints for enums/ratings/lat-lng bounds and partial indexes on active/queued rows (`WHERE status = 'queued'`).
- **Spatial (Phase 8 / PostGIS migration):** Add `geom GEOGRAPHY(POINT, 4326)` + `CREATE INDEX ... USING GIST (geom)` on `safe_places` and `community_reports` (using fuzzed `display_*` for public queries). Retain Python Haversine fallback for unit tests only.
- **Scale (Stage 2):** Partition `location_updates` by month on `recorded_at`.

---

## 5. Data Retention Policy (Proposed — Requires Legal Review)

| Data Category | Proposed Retention | Action on Expiry |
|---|---|---|
| Raw `location_updates` (non-SOS sharing) | 7 days | Delete or coarsen |
| `location_updates` (SOS incidents) | 90 days post-resolution (or legal hold) | Purge / anonymize |
| `auth_sessions` (expired/revoked) | 30 days | Delete |
| `email_events` / notification attempts | 180 days | Aggregate & purge PII |
| `ai_conversations` | 30 days (opt-out immediate) | Delete |
| Deleted user accounts | 30-day grace window | Hard erase/anonymize PII |
| `consent_records` & `audit_logs` | Per statutory requirement (DPDPA/CERT-In) | Append-only archive |
