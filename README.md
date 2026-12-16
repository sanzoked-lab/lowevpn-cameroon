# LOWEVPN CAMEROON — working product build

A separate, mobile-first VPN and data-subscription platform built in this workspace. **The live `lowevpn.com` site was not modified.** The only assets taken from it are the two unmodified SVG files in `apps/web/public/brand/`, documented in `docs/BRAND-ASSETS.md`.

Status: **runnable local product with real backend, real database, real payment-provider adapters and a real WireGuard config generator. Not yet a production VPN service** — no node server, merchant credentials, WhatsApp credentials, or Android SDK were supplied.

## What actually works now

- Customer landing page, FR/EN language switch, and the original LoweVPN palette: dark charcoal `#1F1D1B` / seal red `#D9493F` by default (matching the reference screenshot), with the light cream/red palette via the theme toggle.
- +237 phone validation, registration, OTP verification (dev code shown when `DEV_OTP=true`), login, sessions.
- Packages seeded from `apps/api/app/catalogue.json`: nine monthly data plans (5–50 GB, 1,000–10,000 FCFA) plus flexible passes for 5 hours, 3 days, 1 week and 1 month. Durations are stored in hours, so sub-day plans work. Admin-editable in the database.
- **Duration passes** for 5 hours, 1 day, 3 days, 7 days, 2 weeks and 1 month, plus **unlimited-data variants** at each of those lengths (no GB cap, fair use applies).
- Customer-facing **custom plan builder**: choose duration (1–720 h), data (1–500 GB) **or unlimited**, and devices (1–3); see a price computed from published, admin-editable rates (`GET /pricing-rules`, `POST /packages/quote`) before paying. The chosen values are applied to the subscription on settlement. No speed or live connection is promised.
- Purchase flow with provider abstraction: MTN MoMo Collections, Orange Money Web Payment and a clearly labelled dev-only manual reconciliation path.
- Server-side payment settlement only. Duplicate idempotency keys and duplicate confirmations are rejected. Browser return URLs never activate anything.
- Customer app interface modelled on the local Lowe VPN app's design: a labelled navigation rail on wide windows and a five-destination bottom bar on phones (Home, Plans, Payments, Account, Settings), a round power-ring home screen, and dashboard tiles — all using the real LoweVPN charcoal/red palette. Telemetry tiles stay honest at zero when no node reports.
- Customer dashboard with real subscription, usage from traffic records, recent payments, devices.
- Admin overview, customer management, package editing, payment reconciliation, server registry, WhatsApp number setting, audit log.
- Real X25519 WireGuard key generation and `.conf`/QR delivery, with private keys encrypted at rest. Connection state stays `NOT_CONNECTED` unless a real node sends telemetry.
- Node telemetry endpoints guarded by `X-Node-Token` for traffic and session state.
- AI support assistant in the app: answers only from verified service facts when `AI_BOT_API_URL`, `AI_BOT_API_KEY` and `AI_BOT_MODEL` are set; otherwise it says it is unavailable and links to real tickets. Never invents prices, speeds or connection states.
- Automated tests: 16 backend, 15 frontend. Both suites pass. Production build passes.

## What is not done (and is not disguised)

- No live VPN node: `VPN_MODE=disabled` by default. `vpn/provision` returns 503 with a real "not configured" message.
- No live MTN/Orange/WhatsApp credentials: provider adapters are implemented but sandbox/live calls are untested.
- No compiled Android app: source skeleton is in `apps/android`; this machine has no Java/Android SDK and no WireGuard userspace engine is vendored.
- No production deployment, TLS certificates, backups, or security audit.

## Quick start

Requires Python 3.13+, Node 22+, npm.

```bash
# Terminal 1 — API
cd apps/api
python -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
APP_ENV=dev SECRET_KEY=local-dev DATABASE_URL=sqlite:///./lowevpn.db \
AUTO_CREATE_TABLES=true DEV_OTP=true ADMIN_PHONE=+8616670919265 ADMIN_PASSWORD=lowe \
VPN_MODE=disabled ./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000

# Terminal 2 — Web
cd apps/web
npm install
npm run dev
```

Open `http://localhost:5173`. The frontend proxies `/api` to port 8000.

Dev admin: `+8616670919265` / `lowe`, stored locally in the gitignored `apps/api/.env` and the local dev database. The login form accepts this short staff password; customer registration and password resets still require 8+ characters. Customer accounts remain strictly `+237`; the API accepts this non-Cameroon identifier only when it exactly matches an existing staff account. Change these before any shared deployment.

## Verification commands

```bash
cd apps/api && ./.venv/Scripts/python.exe -m pytest -q
cd apps/web && npm test && npm run build
```

End-to-end check already run against the local servers: register → OTP → login → purchase → admin confirm → active 5 GB subscription → VPN 503 (correctly unconfigured) → admin overview reflected the new customer.

## Repository layout

```text
apps/api          FastAPI, SQLAlchemy, Alembic, payment/VPN adapters, tests
apps/web          React + TypeScript + Vite + Tailwind-compatible CSS
apps/android      Kotlin VPNService source skeleton (not buildable here)
docs              brand provenance, architecture, deployment, security
PHASE-1-AUDIT.md  (workspace root) research and decisions behind this build
```

## Staff roster — costs verified only

| ID | Staff member | Job title | Salary |
|---|---|---|---|
| S-01 | Customer Web | Mobile-first shopfront and portal | Licence cost $0 (React/Vite MIT); hosting unpriced |
| S-02 | Admin Desk | Operations and finance console | Licence cost $0; hosting unpriced |
| S-03 | API Core | Auth, packages, ledger, subscriptions | Licence cost $0 (FastAPI/SQLAlchemy MIT); hosting unpriced |
| S-04 | Vault | PostgreSQL/SQLite, migrations, backups | Licence cost $0; Postgres hosting unpriced |
| S-05 | Gatekeeper | WireGuard control-plane adapter | Engines free-tier $0 — WireGuard/AmneziaWG GPL-2.0 obligations; node hosting unpriced |
| S-06 | MoMo Clerk | MTN MoMo Collections | Sandbox free tier: self-service, no real funds — production needs registered company + KYC; fees contractual, not yet quoted |
| S-07 | Orange Clerk | Orange Money Web Payment | Sandbox free tier: available after merchant approval — fees contractual, not yet quoted |
| S-08 | Front Desk | WhatsApp/email/SMS notices | Unpriced — provider quote pending |
| S-09 | Flirexa (reference only) | Optional vendor, not deployed | Open core free tier: 80 customers, 1 host, crypto-only payments; $12/$49/$149 per month list tiers |
| H-01 | **LoweVPN owner** | Brand approval, merchant KYC, servers, production sign-off | The only one who can authorise launch |

Monthly licence payroll for the chosen stack is **$0**. Infrastructure, merchant fees and staff time are excluded because no quotes or contracts exist yet — no number is invented.

## Licensing

All dependencies are public open source and listed in `THIRD-PARTY.md`. No source was copied from the live LoweVPN site except the documented brand SVGs. No AGPL code was vendored. See `docs/SECURITY.md` before deployment.
