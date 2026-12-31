# Meta WhatsApp Business Cloud API Setup Guide

SafeHer supports **two honest WhatsApp modes**:

1. **Always-available Client-Side Share (Zero API Keys Required):**
   - Built into **Active SOS** and **Live Location Sharing** via `https://wa.me/?text=...`.
   - Opens WhatsApp (mobile app or WhatsApp Web) with the emergency message, Google Maps link, and live tracking URL pre-filled.
   - The user explicitly taps **Send** inside WhatsApp — SafeHer never claims these were auto-delivered.

2. **Automated Backend Dispatch via Meta WhatsApp Business Cloud API (`WHATSAPP_PROVIDER=meta_cloud`):**
   - Triggered automatically inside the SOS Transactional Outbox as an **independent channel** alongside SMS and Email (a failure on one channel never blocks the others).
   - Credentials remain **strictly backend-only** (`backend/.env` or secrets manager) — never exposed to the frontend.

## Required Environment Variables (`backend/.env`)

```env
WHATSAPP_PROVIDER=meta_cloud
WHATSAPP_ACCESS_TOKEN=<your_permanent_system_user_token>
WHATSAPP_PHONE_NUMBER_ID=<your_meta_phone_number_id>
WHATSAPP_API_VERSION=v21.0

# Strongly recommended for initiating alerts outside the 24-hour customer service window:
WHATSAPP_TEMPLATE_NAME=safeher_sos_alert
WHATSAPP_TEMPLATE_LANG=en
WHATSAPP_WEBHOOK_VERIFY_TOKEN=<random_secret_for_webhook_verification>
WHATSAPP_APP_SECRET=<your_meta_app_secret_for_x_hub_signature_256>
```

## Webhook Callback Setup

- **Callback URL:** `https://<your-domain>/api/v1/webhooks/whatsapp`
- **Verify Token:** value of `WHATSAPP_WEBHOOK_VERIFY_TOKEN`
- **Subscribed Field:** `messages` (delivers `sent` / `delivered` / `read` / `failed` status events)
- **Signature Verification:** `POST` requests fail closed (`401`) unless `X-Hub-Signature-256` matches `WHATSAPP_APP_SECRET`.

## Meta Policy Notes

- **24-Hour Messaging Window:** Free-form `text` messages are only delivered by Meta if the recipient has messaged your WhatsApp Business number within the last 24 hours. To reach emergency contacts at any time, create and get **Meta approval** for a Utility message template (`WHATSAPP_TEMPLATE_NAME`).
- **Honest Delivery Statuses:**
  - API `200 OK` is recorded as **`sent`** (accepted by Meta Cloud API — NOT proof the phone received it).
  - If credentials are missing (`MISSING_CONFIG`) or Meta rejects the call, the outbox records **`failed`** with the exact error code and message.
  - When `WHATSAPP_PROVIDER=mock`, `GET /api/v1/health` reports `"whatsapp": "[MOCK]"` and no automated WhatsApp API call is queued.
