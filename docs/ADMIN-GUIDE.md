# Administrator guide

## Access

Sign in at `/login` with a staff account. The local development super admin is defined by `ADMIN_PHONE` / `ADMIN_PASSWORD` in `apps/api/.env`; customer accounts must use `+237` numbers. The login form accepts the short dev staff password (currently `lowe`) while customer registration and resets still require 8+ characters. If TOTP is enabled on the staff account, supply the current 6-digit code at login.

## Daily operations

1. **Overview** — customers, active subscriptions, data sold, bandwidth, daily/monthly revenue, pending payments and server count. Every figure comes from the database. "No telemetry" means exactly that.
2. **Payments** — pending rows require manual reconciliation. Verify the money arrived in the MTN/Orange merchant account *before* clicking Confirm receipt. Confirmation activates the subscription and queues notifications.
3. **Finance** — download the CSV ledger for accounting; use Mark refunded only after the provider refund is actually processed. The API records the note and actor but does not call a refund API.
4. **Customers** — view accounts, subscription state and usage; suspend/reactivate via the customer update API; assign or extend packages when commercial policy allows.
5. **Packages** — edit price, data volume, duration and active flag. Prices live in the database; never edit source to change a price.
6. **Promo codes** — create a fixed FCFA discount with an optional usage cap and expiry; deactivate instead of deleting once used.
7. **Support** — answer tickets; closing a ticket stops customer replies.
8. **Servers** — register real nodes. Until a node exists and `VPN_MODE` is configured, provisioning correctly returns 503.
9. **Audit** — staff and sensitive actions are recorded with actor, action, target and timestamp.
10. **Settings** — set the primary WhatsApp number (default `+8616670919265`) and the secondary Cameroon number (default `+237698189294`). Both open directly in WhatsApp from the app.
11. **Volume discount** — the `bulk_discount` system setting defaults to `{"min_xaf": 2000, "percent": 20, "enabled": true}`: 20% off any purchase whose base price reaches 2,000 FCFA. Change it through the settings API if the commercial terms change. It stacks with promo codes but the combined discount is capped at the base price; the split is recorded in each payment ledger as `bulk_discount_xaf` and `promo_discount_xaf`.

## Security habits

- Enable TOTP on every staff account before exposing the panel beyond localhost.
- Never confirm a payment from a screenshot in a browser return URL; use the provider dashboard or verified webhook.
- Leave `DEV_OTP=false` outside development, rotate `SECRET_KEY`, and keep `.env` out of Git.
- Do not share the node token with customers or put it in the Android app; only the node may post telemetry.
- Review `docs/SECURITY-REVIEW.md` before any deployment.

## Known limits

No live MTN/Orange or WhatsApp credentials, VPN node, signed Android APK, TLS endpoint or backup job are included in this workspace. The admin panel will show empty or unavailable states rather than invented numbers.
