# Database schema

The application uses SQLAlchemy models in `apps/api/app/models.py` and Alembic migrations in `apps/api/alembic/versions/`. Development uses SQLite; production should set `DATABASE_URL` to PostgreSQL.

## Tables

| Table | Purpose | Key columns / constraints |
|---|---|---|
| `users` | Customers and staff | `phone` unique (customers are normalised to `237…`); `role` (`customer`, `super_admin`, `admin`, `support`, `finance`); `is_active`, `is_verified`; `totp_secret`, `totp_enabled` |
| `otp_codes` | One-time codes | hashed code, `expires_at`, `used`; identifiers can be a phone or email |
| `packages` | Dynamic catalogue | `slug` unique, FR/EN names, `data_gb`, `unlimited` (no GB cap when true), `price_xaf`, `duration_days`, `duration_hours` (authoritative when > 0, enables sub-day plans), `device_limit`, `active`, `promotional` |
| `subscriptions` | Entitlement | `user_id`, `package_id`, `data_total_gb` (0 when unlimited), `unlimited`, `expires_at`, `status`, `device_limit` |
| `payments` | Append-only-style ledger | unique `idempotency_key`, unique (`provider`, `provider_reference`), `amount_xaf`, `discount_xaf`, `promo_code_id`, `status` (`PENDING`/`SUCCESSFUL`/`REFUNDED`/…), JSON `ledger`, `confirmed_by` |
| `promo_codes` | Discounts | `code` unique, `discount_xaf`, `max_uses`, `used_count`, `expires_at`, `active` |
| `vpn_servers` | Node registry | `endpoint`, `public_key`, `status`, `capacity`, `active_connections` |
| `vpn_accounts` | Per-user configs | `public_key`, encrypted `private_key` and `config_text`, `status` |
| `devices` | Device registry | `public_key` unique, `user_id`, `active`, `last_seen` |
| `traffic_usage` | Real node telemetry | `user_id`, `subscription_id`, `bytes_in/out`, `recorded_at` |
| `connection_sessions` | Real node session state | `device_id`, `server_id`, `status`, timestamps |
| `support_tickets` / `support_messages` | Customer support | ticket `status` (`open`/`answered`/`closed`), messages with author role |
| `notifications` | Outbound queue | `channel`, `template`, JSON `payload`, `status` |
| `audit_logs` | Staff and sensitive actions | `actor_label`, `action`, `target`, JSON `detail` |
| `system_settings` | Admin-controlled values | key/value JSON, e.g. `whatsapp_number`, `whatsapp_number_2`, `vpn_mode` |

## Invariants enforced in the API

- Only server-side verified events settle a payment; browser return URLs never activate a subscription.
- Duplicate idempotency keys return the original payment; duplicate confirmations are rejected with 409.
- Active subscriptions are expired on read when `expires_at` has passed.
- Device limits come from the active subscription, never from the browser.
- Private VPN keys and configs are encrypted at rest using `SECRET_KEY`-derived encryption.

## Migrations

```bash
cd apps/api
./.venv/Scripts/python.exe -m alembic upgrade head
./.venv/Scripts/python.exe -m alembic revision --autogenerate -m "change description"
```

`AUTO_CREATE_TABLES=true` is a development convenience. Set it to `false` in production and run migrations explicitly.
