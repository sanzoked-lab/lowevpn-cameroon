# Security review (pre-production, honest status)

This is an internal review of the code in this workspace, **not** an independent audit or a production sign-off.

## Controls implemented

- Password hashing with bcrypt; JWT sessions with expiry; session token kept in `sessionStorage` on the web and encrypted storage in the Android source.
- Customer registration restricted to `+237`; staff identifiers are exact-match only.
- OTP codes stored as SHA-256 hashes with expiry and single use; password recovery consumes a valid OTP.
- Optional TOTP for staff; enabled codes are required at login (`428` when missing).
- RBAC: super_admin, admin, support, finance; each sensitive endpoint checks a role server-side.
- Append-only-style payment ledger with idempotency keys, unique provider references, verified webhooks and manual reconciliation; return URLs never settle.
- Privacy: VPN private keys and configs encrypted at rest; node token only accepted in `X-Node-Token` headers; never sent to the browser or Android app.
- Input validation via Pydantic, parameterised SQL via SQLAlchemy, audit logs for sensitive actions.
- Fixed-window rate limiting on auth and payment initiation endpoints.
- Dependency list and licences recorded in `THIRD-PARTY.md`; no AGPL source vendored.

## Open gaps that block production

1. No TLS/HSTS termination or CSP configured in this workspace; deployment must add Caddy/Nginx with HTTPS.
2. CORS currently allows all origins. Restrict to the actual customer/admin domains before deployment.
3. The in-process rate limiter is not shared across workers; add a gateway or Redis-backed limiter.
4. Webhook signature verification depends on provider-specific secrets that are not supplied; adapters must be verified against real sandbox callbacks.
5. No company KYC, merchant credentials, Android signing key, VPN node, backup job or restore drill exists yet.
6. No independent penetration test, dependency CVE scan in CI, or Cameroon legal/privacy review.
7. The "no traffic logs" claim from the original LoweVPN site has not been reused in this product; traffic counters are stored for billing and must be disclosed in the privacy notice.

## Gate to production

Set `APP_ENV=production` and `AUTO_CREATE_TABLES=false`, rotate all secrets, disable `DEV_OTP`, restrict CORS, enable HTTPS, run migrations, complete a restore drill, verify two phones on Cameroonian SIMs, and obtain explicit owner approval. Until then this remains a runnable local product, not a live service.
