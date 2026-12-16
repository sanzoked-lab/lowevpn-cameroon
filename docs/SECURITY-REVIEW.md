# Security review — current state

Implemented:

- Password hashing with bcrypt; short-lived JWT sessions; bearer token in web `sessionStorage`.
- +237 phone validation; OTP codes hashed and single-use with expiry.
- RBAC for staff roles; super-admin-only staff creation; server-side permission checks.
- Payment settlement only from verified provider events or an authenticated, audit-logged manual confirmation.
- Idempotency keys and unique provider references prevent duplicate charges/activations.
- Private VPN keys and configs encrypted at rest; plaintext returned only to the owner.
- Node telemetry endpoints require `X-Node-Token`.
- Webhook HMAC verification support via `PAYMENT_WEBHOOK_SECRET`; Orange status re-check is mandatory.
- Strict separation of telemetry: no client-reported CONNECTED state.
- Audit log for payments, packages, servers, settings, customers and VPN provisioning.

Not yet implemented / must be completed before production:

- HTTPS/TLS termination and HSTS at the edge.
- CSRF protection for cookie-based auth (current web client uses bearer tokens in sessionStorage).
- Rate limiting and brute-force lockout on auth endpoints.
- Secrets vault integration; `.env` is acceptable only for local development.
- Dependency vulnerability scanning in CI.
- Independent penetration test and Cameroon legal/compliance review.
- Verified MTN/Orange webhook signature schemes against current official CM documentation.
- Production key rotation and incident runbook.

Known honest limitations:

- The manual provider is the live Cameroon deposit-and-proof path until MTN/Orange merchant collection is configured. It announces `no_charge_made`, never auto-settles, and can only be activated by an authenticated admin confirmation (or the signed one-click link).
- The dev OTP is printed in the API response only when `DEV_OTP=true` and not in production.
- The Android source skeleton does not contain a VPN data plane and must not be shipped as a working app.
- No production claim about privacy, no-logs, speed or unlimited bandwidth is made anywhere in this product.
