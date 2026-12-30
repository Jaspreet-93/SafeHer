# SafeHer Emergency Email Deliverability & DNS Guide

SafeHer uses a **provider-independent transactional email architecture** (`mock`, `smtp`, `resend`, `ses`). It **never** sends emergency alerts through a user's personal Gmail account, and SOS never depends exclusively on email.

## 1. Domain Isolation
Use a dedicated transactional subdomain so emergency alert reputation is never degraded by marketing or bulk traffic:
- **Emergency alerts:** `alerts.yourdomain.in` (From: `emergency@alerts.yourdomain.in`)
- **Auth & receipts:** `auth.yourdomain.in` (From: `no-reply@auth.yourdomain.in`)
- **Return-Path / bounces:** `bounce.alerts.yourdomain.in`

## 2. SPF Configuration
Publish a single TXT record per sending subdomain containing only your active provider(s):

- **Amazon SES:**
  ```dns
  bounce.alerts.yourdomain.in.  TXT  "v=spf1 include:amazonses.com -all"
  ```
- **Resend:**
  ```dns
  send.alerts.yourdomain.in.  TXT  "v=spf1 include:amazonses.com ~all"
  ```
  *(Use the exact SPF record provided in your Resend domain dashboard.)*
- **Custom SMTP relay:** Replace with your SMTP relay's SPF include and keep total DNS lookups ≤ 10.

## 3. DKIM Configuration
1. Enable 2048-bit DKIM signing in your ESP (SES Easy DKIM / Resend DKIM / SMTP gateway).
2. Publish the generated CNAME or TXT selector records (e.g., `<selector>._domainkey.alerts.yourdomain.in`).
3. Verify signing passes (`dkim=pass`) with `d=alerts.yourdomain.in` so DMARC alignment succeeds.

## 4. DMARC Staged Rollout
Start in monitoring mode and tighten only after verifying SPF/DKIM pass on all legitimate mail:

1. **Stage 1 (Week 1–2, Monitor):**
   ```dns
   _dmarc.alerts.yourdomain.in.  TXT  "v=DMARC1; p=none; rua=mailto:dmarc-reports@yourdomain.in; adkim=r; aspf=r; fo=1"
   ```
2. **Stage 2 (Week 3–4, Quarantine):**
   ```dns
   _dmarc.alerts.yourdomain.in.  TXT  "v=DMARC1; p=quarantine; pct=25; rua=mailto:dmarc-reports@yourdomain.in; adkim=s; aspf=s"
   ```
   Increase `pct=100` once aggregate reports are clean.
3. **Stage 3 (Enforcement):**
   ```dns
   _dmarc.alerts.yourdomain.in.  TXT  "v=DMARC1; p=reject; rua=mailto:dmarc-reports@yourdomain.in; adkim=s; aspf=s"
   ```

## 5. Provider Environment Matrix

| `EMAIL_PROVIDER` | Required Env Vars | Delivery Status Returned |
| --- | --- | --- |
| `mock` (dev default) | *(none)* | `sent` (`[MOCK]`) |
| `smtp` | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS`/`SMTP_USE_SSL` | `sent` |
| `resend` | `RESEND_API_KEY` | `accepted` |
| `ses` | `AWS_SES_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `accepted` |

Common settings: `EMAIL_FROM_NAME`, `EMAIL_FROM_ADDRESS`, `EMAIL_REPLY_TO`, `EMAIL_MAX_RETRIES` (default `3`), `EMAIL_RATE_LIMIT_PER_HOUR` (default `10`), `EMAIL_WEBHOOK_SECRET` (defaults to `WEBHOOK_SECRET`).

> **Honest delivery semantics:** Provider acceptance only sets `sent` or `accepted`. A message transitions to `delivered` **only** when a signed webhook confirms delivery.

## 6. Bounce, Complaint & Delivery Webhooks
Point your ESP's event webhook (or SES SNS relay) to:

```text
POST /api/v1/webhooks/email/events
Content-Type: application/json
X-Webhook-Signature: <hex HMAC-SHA256 of raw request body using EMAIL_WEBHOOK_SECRET>
```

Expected normalized JSON payload:
```json
{
  "provider": "resend",
  "event_id": "evt_unique_123",
  "event_type": "delivered | hard_bounce | soft_bounce | complaint | failed",
  "message_id": "<provider message id>",
  "recipient_email": "guardian@example.com",
  "error_message": "optional reason"
}
```
- Duplicate `event_id` values are safely ignored (`status: "duplicate"`).
- `hard_bounce` and `complaint` events automatically add the recipient to `email_suppressions`.
- Matching `EmergencyNotification` rows are synced automatically.
- Admins can inspect logs, trigger retry sweeps, and lift suppressions in **Admin Dashboard → Transactional Email Service**.
