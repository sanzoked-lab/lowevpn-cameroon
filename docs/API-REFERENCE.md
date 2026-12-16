# API reference

Interactive OpenAPI docs are served at `http://localhost:8000/docs` when the API is running. All paths below are relative to the API origin. `Bearer` tokens come from `/auth/login`; web requests use the same token in the `Authorization` header.

## Public

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness and environment |
| GET | `/settings` | Brand, country, currency, languages, configured providers, two WhatsApp support numbers (`whatsapp_number`, `whatsapp_number_2`), VPN mode |
| GET | `/packages` | Active catalogue, FR/EN via `Accept-Language`. Each package includes `duration_hours`, `duration_label`, `data_label`, `unlimited` and `customizable` |
| GET | `/pricing-rules` | Current custom-plan rates (FCFA per hour, per GB, per unlimited hour, minimum, limits) |
| POST | `/packages/quote` | Body `{"hours": 24, "data_gb": 5, "device_limit": 1}` or `{"hours": 72, "unlimited": true}` → computed price/label. No auth, no side effects |

Durations are stored in hours so sub-day plans work. `duration_hours > 0` is authoritative; otherwise `duration_days × 24` is used.

Published presets (FCFA):

| Duration | Fixed data | Unlimited data |
| --- | --- | --- |
| 5 hours | `pass-5h` — 500 (2 GB) | `pass-5h-unlim` — 200 |
| 1 day | `pass-1j` — 600 (3 GB) | `pass-1j-unlim` — 480 |
| 3 days | `pass-3j` — 700 (5 GB) | `pass-3j-unlim` — 1,440 |
| 7 days | `pass-1s` — 1,200 (10 GB) | `pass-1s-unlim` — 3,360 |
| 2 weeks | `pass-2s` — 1,800 (15 GB) | `pass-2s-unlim` — 6,720 |
| 1 month | `pass-1m` — 2,500 (25 GB) | `pass-1m-unlim` — 14,400 |

Plus the nine monthly data plans (5–50 GB) and `pass-custom`. Unlimited plans apply no GB cap at settlement and are labelled fair use; a VPN node is still required to measure traffic or enforce that policy.

Custom plans: quote first, then `POST /payments/purchase` with `package_id` of `pass-custom` plus `custom_hours`, either `custom_data_gb` or `custom_unlimited: true`, and optional `custom_device_limit` (1–3, default 1). The chosen values are recorded in the payment ledger and applied to the subscription on settlement. Rates live in the `custom_pricing` system setting (`xaf_per_hour` 50, `xaf_per_gb` 100, `xaf_per_hour_unlimited` 20, minimum 200 FCFA) and are editable by an administrator.

## Auth and account

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | +237 registration; returns dev OTP when `DEV_OTP=true` |
| POST | `/auth/request-otp` | Issue OTP for verification or password recovery |
| POST | `/auth/verify-otp` | Verify account |
| POST | `/auth/reset-password` | Consume OTP and set a new password |
| POST | `/auth/login` | Login; `totp_code` required when staff 2FA is enabled |
| GET/PATCH | `/me` | Read/update profile |
| POST | `/me/password` | Change password |
| POST | `/me/totp/setup`, `/me/totp/enable`, `/me/totp/disable` | TOTP enrolment |
| GET | `/me/vpn-public-key` | Latest provisioned public key |

## Customer

| Method | Path | Purpose |
|---|---|---|
| GET | `/dashboard` | Subscription, usage, payments, devices, config availability |
| GET | `/subscriptions` | Subscription history |
| GET | `/vpn/status` | Honest connection state from node telemetry |
| POST | `/vpn/provision` | Real WireGuard keypair/config; 503 when no node configured |
| GET | `/vpn/config/{id}` | Decrypted config for the owning customer |
| GET/POST/DELETE | `/devices`, `/devices/{id}` | Device registry and removal |
| GET | `/payments` | Payment ledger |
| POST | `/payments/purchase` | Initiate payment; optional `promo_code` |
| POST | `/payments/webhook/{provider}` | Provider callback (verified server-side) |
| GET | `/payments/return` | Display-only return notice; never activates anything |

## Support

| Method | Path | Purpose |
|---|---|---|
| POST/GET | `/support/tickets` | Create/list tickets |
| GET | `/support/tickets/{id}` | Ticket detail with messages (owner or staff) |
| POST | `/support/tickets/{id}/reply` | Reply (owner or staff) |
| POST | `/support/chat` | AI support assistant; body `{"message": "..."}`, max 1000 chars, auth required |

`POST /support/chat` returns `{status, answer, message}`. `status` is `answered` (grounded model reply in `answer`), `unavailable` (no model URL/key/model configured) or `error` (provider failure). In the latter two cases `answer` is empty and `message` tells the customer to open a real ticket. The model is called only when all three `AI_BOT_*` variables are set, is prompted with verified service facts only, and is rate-limited like payment endpoints.

## Admin (staff roles only)

| Method | Path | Purpose |
|---|---|---|
| GET | `/admin/overview` | Operational and financial counters from the real DB |
| GET/PATCH | `/admin/customers`, `/admin/customers/{id}` | Customer management |
| POST | `/admin/customers/{id}/assign-package` | Grant or extend an entitlement |
| GET/POST/PATCH/DELETE | `/admin/packages`, `/admin/packages/{id}` | Catalogue management |
| GET | `/admin/payments` | Full ledger |
| POST | `/admin/payments/{id}/confirm` | Manual reconciliation (super_admin/finance) |
| POST | `/admin/payments/{id}/refund` | Mark refunded; no provider call is invented |
| GET | `/admin/reports/transactions.csv` | Downloadable finance report |
| GET/POST/PATCH | `/admin/promo-codes` | Promo management |
| GET/POST/PATCH | `/admin/servers`, `/admin/servers/{id}` | Node registry |
| GET/DELETE | `/admin/devices`, `/admin/devices/{id}` | Device management |
| GET/PATCH | `/admin/support/tickets`, `/admin/support/tickets/{id}` | Support queue |
| GET | `/admin/staff`, `/admin/audit` | Staff list and audit log |
| GET/POST | `/admin/settings/{key}` | Admin-controlled settings |

## Node telemetry (requires `X-Node-Token`)

| Method | Path | Purpose |
|---|---|---|
| POST | `/node/traffic` | Real byte counters from the VPN node |
| POST | `/node/session` | Real connection state changes from the node |

Rate limiting: auth endpoints and payment initiation are limited per client IP in a fixed 60-second window. This is an in-process limiter; deploy behind a gateway limiter as well.
