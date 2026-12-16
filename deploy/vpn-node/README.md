# LoweVPN Cameroon VPN node

This folder turns a clean Ubuntu VPS into a real WireGuard node that the
backend can talk to. It is deliberately independent of the API repository:
the node only exposes a small token-protected peer API.

## What the operator sends back to the app

After running `setup.sh` on the VPS, copy these three values:

1. **Public key** — printed as `Public key : ...`
2. **Endpoint** — printed as `Endpoint   : <ip>:51820`
3. **Node token** — printed as `Node token : ...`

The backend is then started with:

```bash
VPN_MODE=node-api
VPN_SERVER_PUBLIC_KEY=<public key>
VPN_SERVER_ENDPOINT=<ip>:51820
VPN_NODE_API_URL=http://<ip>:8080
VPN_NODE_API_TOKEN=<node token>
```

## On the VPS

```bash
# upload this folder to /root/vpn-node, then:
bash /root/vpn-node/setup.sh
```

The script installs WireGuard, generates `/etc/wireguard/server_private.key`
and `server_public.key`, writes `wg0.conf`, enables IPv4 forwarding and NAT,
starts `wg-quick@wg0`, and starts the peer API as `lowevpn-node.service`.

## Node API

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | none | `{"status":"ok","peers":N}` |
| POST | `/peers` | Bearer token | Add a peer: `{"public_key":"...","address":"10.11.0.101"}` |
| GET | `/peers` | Bearer token | List persisted peers |
| DELETE | `/peers/<public_key>` | Bearer token | Remove a peer |

All peer changes are written to `/etc/wireguard/wg0.conf` and applied live with
`wg set`. No connection is reported as `CONNECTED` from the node API; the
backend still requires a real session/telemetry event before showing that.

## Notes

- UDP `51820` must be reachable from clients. On Vultr there is no default
  inbound block unless you enable a Cloud Firewall.
- TCP `8080` only needs to be reachable by the backend. Restrict it in the
  provider firewall when possible. The token is still required.
- Keep the node token and server private key secret. If leaked, rotate the
  token in `/opt/lowevpn-node/node.env` and restart `lowevpn-node`.
