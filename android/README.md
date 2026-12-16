# LoweVPN Cameroon Android client (source only)

This directory contains Android-side source for a future client. It is **not a buildable, usable VPN app yet** and it must not be distributed as one. This machine has no Java/Android SDK, so nothing here has been compiled.

## What is implemented in source

- `LoweVpnService.kt` — real `VpnService` interface establishment (`Builder`, routes, DNS, MTU) and refusal to open a tunnel without a portal-issued config.
- `ApiClient.kt` — HTTPS login, dashboard, VPN status, provisioning and config retrieval; token/config stored in `EncryptedSharedPreferences`; `preflight()` rejects expired, exhausted or failed subscriptions using real portal data.
- `MainActivity.kt` — configurable API origin, sign-in, portal preflight before `VpnService.prepare()`, honest status text, disconnect control.
- Manifest, theme, strings and layout carrying the unmodified LoweVPN brand colours.

## What is deliberately missing

- No WireGuard/AmneziaWG userspace engine is vendored. Integrating one has GPL/MPL obligations and needs a real node.
- No packet forwarding, handshake watchdog, kill switch or device-token registration.
- No node-verified session reporting. Only the VPN node holds `X-Node-Token`; this app cannot set `CONNECTED`.
- No signing configuration or release build.

## To finish Phase 5 on a machine with Android Studio

1. Add a maintained WireGuard/AmneziaWG engine and hand it the `ParcelFileDescriptor` from `LoweVpnService`.
2. Point the API origin at the real backend and test login over HTTPS on Cameroonian SIMs.
3. Start a real handshake watchdog; disconnect on expiry, quota exhaustion or failed handshake.
4. Have the node POST real session/traffic telemetry to `/node/session` and `/node/traffic`.
5. Add a notification channel, kill switch, device-token registration and a signing keystore held by the LoweVPN owner.

No claim of a working Android client is made until those steps are completed and tested on real devices.
