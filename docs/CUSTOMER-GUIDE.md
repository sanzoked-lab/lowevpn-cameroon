# Customer guide

## Getting started

1. Open the portal and choose **French** or **English**.
2. Register with a `+237` phone number and a password of at least 8 characters.
3. Enter the OTP. During local development the code is displayed on screen; in production it is delivered by the configured provider.
4. Sign in. Use **Forgot password?** on the sign-in screen to request a reset code.

## Buying data

1. Open **Data packages**. There are three kinds of plan:
   - **Duration passes** — 5 hours (500 FCFA / 2 GB), 1 day (600 / 3 GB), 3 days (700 / 5 GB), 7 days (1,200 / 10 GB), 2 weeks (1,800 / 15 GB) and 1 month (2,500 / 25 GB), one device.
   - **Unlimited plans** — the same six durations with **no GB cap**, priced by time only: 200 / 480 / 1,440 / 3,360 / 6,720 / 14,400 FCFA. Fair use applies, and no speed is promised.
   - **Monthly data plans** — 5–50 GB, valid 30 days, up to 3 devices.
   - **Volume discount** — every purchase of **2,000 FCFA or more** automatically gets **20% off**. The discounted price is shown on the package card and again at checkout, with the original price and the exact amount saved. It applies to fixed plans, unlimited plans and custom plans alike.
2. To build your own, use **Custom plan** at the bottom of the page. Choose the duration in hours (1–720), tick **Unlimited data** or enter a volume in GB (1–500), and set the device count (1–3), then press **Calculate price**. The price is computed from the published rates (shown under the form) and no payment is taken at quote time. The volume discount is included in the quoted final price when the total reaches 2,000 FCFA.
3. Press **Buy this plan** to continue to checkout with your chosen values. At checkout choose MTN MoMo or Orange Money where the provider is configured, enter the `+237` number that will pay, and optionally enter a promo code.
4. The payment is **pending** until the provider or an administrator verifies receipt. A browser return screen is never proof of payment.
5. Once verified, the subscription appears on the dashboard with exactly the allowance, device limit and expiry you selected. Unlimited plans show **Unlimited** instead of a GB allowance; traffic is still logged so a fair-use policy can be applied later.

> Honest limitation: there is no live VPN node yet. An unlimited plan means the product applies no GB cap — it does not mean a connection or a speed is guaranteed, and fair use cannot be measured until traffic reaches a node.

## Using the VPN

1. Open **Generate my VPN configuration** on the dashboard. This creates a real WireGuard keypair and config only when an active subscription and a configured node exist.
2. Download the `.conf` file or scan the QR code into a WireGuard-compatible client.
3. The dashboard shows **NOT CONNECTED** until the VPN node reports a real handshake. The browser cannot create a device-wide tunnel.
4. Manage registered devices under **Devices**; the active subscription sets the device limit. Removing a device disables it.

## Support and account

- **Support** creates a ticket you can reply to. Two WhatsApp support links open directly in WhatsApp: the main admin line and a secondary Cameroon line.
- **AI assistant** answers questions from verified LoweVPN Cameroon information only. If no model is configured, or the model fails, it says so and links to the ticket form — it never guesses a price, speed or connection state.
- **Profile** edits your name/email, changes your password and can enroll a TOTP authenticator.
- Usage, remaining data and expiry reflect real database telemetry. If telemetry is unavailable, the portal says so instead of inventing numbers.

## Honest expectations in the current build

This workspace has no live VPN node, no merchant credentials and no compiled Android app. Purchases, provisioning and notifications are real code paths, but they cannot complete against live services until those external pieces are supplied.
