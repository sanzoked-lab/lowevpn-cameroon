#!/usr/bin/env bash
# Bootstrap a Ubuntu VPS as a LoweVPN Cameroon WireGuard node + node API.
# Run as root:  bash setup.sh
set -euo pipefail

NODE_DIR=/opt/lowevpn-node
WG_DIR=/etc/wireguard
PORT=51820
NETWORK=10.11.0.1/24

echo "==> Installing packages"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq wireguard qrencode python3 openssl >/dev/null

NIC=$(ip route | awk '/default/ {print $5; exit}')
if [ -z "$NIC" ]; then
  echo "Could not detect default network interface" >&2
  exit 1
fi
echo "==> Using uplink interface: $NIC"

mkdir -p "$NODE_DIR" "$WG_DIR"
chmod 700 "$NODE_DIR" "$WG_DIR"
umask 077

if [ ! -f "$WG_DIR/server_private.key" ]; then
  echo "==> Generating server keypair"
  wg genkey > "$WG_DIR/server_private.key"
  wg pubkey < "$WG_DIR/server_private.key" > "$WG_DIR/server_public.key"
fi
PRIVATE_KEY=$(cat "$WG_DIR/server_private.key")
PUBLIC_KEY=$(cat "$WG_DIR/server_public.key")

echo "==> Writing $WG_DIR/wg0.conf"
cat > "$WG_DIR/wg0.conf" <<EOF
[Interface]
Address = $NETWORK
ListenPort = $PORT
PrivateKey = $PRIVATE_KEY
PostUp = iptables -A FORWARD -i wg0 -j ACCEPT; iptables -t nat -A POSTROUTING -o $NIC -j MASQUERADE
PostDown = iptables -D FORWARD -i wg0 -j ACCEPT; iptables -t nat -D POSTROUTING -o $NIC -j MASQUERADE
EOF
chmod 600 "$WG_DIR/wg0.conf"

echo "==> Enabling IP forwarding"
sysctl -w net.ipv4.ip_forward=1 >/dev/null
printf 'net.ipv4.ip_forward=1\n' > /etc/sysctl.d/99-lowevpn.conf

systemctl enable "wg-quick@wg0" >/dev/null 2>&1 || true
systemctl restart "wg-quick@wg0"

if [ ! -f "$NODE_DIR/node.env" ]; then
  echo "==> Creating node API token"
  TOKEN=$(openssl rand -hex 32)
  printf 'NODE_TOKEN=%s\nWG_CONF=%s\nWG_IFACE=wg0\n' "$TOKEN" "$WG_DIR/wg0.conf" > "$NODE_DIR/node.env"
else
  TOKEN=$(awk -F= '/^NODE_TOKEN=/{print $2}' "$NODE_DIR/node.env")
fi
chmod 600 "$NODE_DIR/node.env"

cp "$(dirname "$0")/node_api.py" "$NODE_DIR/node_api.py"
chmod 700 "$NODE_DIR/node_api.py"

cat > /etc/systemd/system/lowevpn-node.service <<EOF
[Unit]
Description=LoweVPN Cameroon WireGuard node API
After=network-online.target wg-quick@wg0.service
Wants=network-online.target

[Service]
Type=simple
EnvironmentFile=$NODE_DIR/node.env
ExecStart=/usr/bin/python3 -u $NODE_DIR/node_api.py
Restart=always
RestartSec=3
User=root

[Install]
WantedBy=multi-user.target
EOF

echo "==> Starting node API"
systemctl daemon-reload
systemctl enable lowevpn-node >/dev/null 2>&1 || true
systemctl restart lowevpn-node

PUBLIC_IP=$(curl -s --max-time 5 https://api.ipify.org || echo "<SERVER_PUBLIC_IP>")
echo
echo "================ NODE READY ================"
echo "Public key : $PUBLIC_KEY"
echo "Endpoint   : $PUBLIC_IP:$PORT"
echo "Node token : $TOKEN"
echo "Health     : curl http://$PUBLIC_IP:8080/health"
echo "============================================"
echo "Send the public key, endpoint and token back to the app operator."
