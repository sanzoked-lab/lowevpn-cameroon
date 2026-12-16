# Architecture

```text
Android client (source skeleton)     Mobile / desktop browser
        | HTTPS                              | HTTPS
        +------------ FastAPI backend -------+
                     |        |        |
        PostgreSQL   |        |        +-- notification queue
        (SQLite dev) |        |
                     |        +-- payment adapters: MTN MoMo / Orange Money / manual reconciliation
                     |
                     +-- VPN control plane: WireGuard adapter -> optional node API
                                      |
                              real Linux VPN node (not supplied)
```

## Module boundaries

- `app/models.py` — normalized entities: users, OTPs, packages, subscriptions, payments, ledger events, audit logs, servers, VPN accounts, devices, traffic, sessions, notifications, settings.
- `app/payments.py` — provider interface. `initiate`, `verify`, `remote_status`. Only `verify` may settle a payment.
- `app/vpn.py` — key generation, encrypted config generation, optional node API push. It never reports CONNECTED.
- `app/notifications.py` — queue plus optional WhatsApp Cloud API send.
- `app/main.py` — REST endpoints, RBAC, settlement state machine, telemetry ingest.

## Money flow

1. `POST /payments/purchase` creates a `PENDING` payment with an idempotency key.
2. Provider adapter initiates the charge on the server. The browser gets a reference and instructions only.
3. Settlement happens only through `POST /payments/webhook/{provider}` after provider verification, or through an authenticated admin manual confirmation with an audit-logged reason.
4. `settle_payment` creates or extends a subscription, writes the ledger, queues FR/EN receipts and records an audit entry.
5. Replaying a webhook or confirming twice is a no-op/conflict, never a second activation.

## VPN states

| State | Source of truth |
|---|---|
| `NOT_CONNECTED` | Default. No telemetry. |
| `provisioned` | A real keypair and config were generated for an active subscription. |
| `CONNECTED` | Only a `POST /node/session` carrying the configured `X-Node-Token` from a real node. |
| `disconnected` / `failed` | Node telemetry. |

The browser never flips a connection state. The Android skeleton only establishes the system `VpnService` interface; it does not claim a tunnel until the data plane is integrated.

## Data rules

- Prices live in the `packages` table, seeded from one JSON catalogue. They are not hardcoded in UI or business logic.
- Traffic usage comes only from `/node/traffic` with a node token. No simulated bytes.
- Dashboard metrics come from SQL aggregates over real records.
- Private keys are encrypted at rest with Fernet using a key derived from `SECRET_KEY`; plaintext is returned only to the authenticated owner.
- FR/EN strings are defined both server-side (errors) and client-side (UI).

## Extension points

- Add a payment provider by subclassing `PaymentProvider` and registering it in `PROVIDERS`.
- Add a VPN engine by subclassing `VpnAdapter` in `vpn.py` and selecting it in `get_adapter`.
- Add a language by extending `MESSAGES` in `app/i18n.py` and the dictionaries in `apps/web/src/i18n.ts`.
