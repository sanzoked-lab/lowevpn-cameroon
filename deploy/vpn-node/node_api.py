"""Minimal WireGuard node API for LoweVPN Cameroon.

Stdlib only. Manages peers on a local wg0 interface and is called by the
backend with Authorization: Bearer <NODE_TOKEN>.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

TOKEN = os.environ.get("NODE_TOKEN", "")
WG_CONF = os.environ.get("WG_CONF", "/etc/wireguard/wg0.conf")
WG_IFACE = os.environ.get("WG_IFACE", "wg0")
API_PORT = int(os.environ.get("NODE_API_PORT", "8080"))

KEY_RE = re.compile(r"^[A-Za-z0-9+/]{43}=$")
ADDR_RE = re.compile(r"^10\.11\.0\.(\d{1,3})$")


def _send(handler: BaseHTTPRequestHandler, status: int, payload: dict) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _authorized(handler: BaseHTTPRequestHandler) -> bool:
    if not TOKEN:
        return False
    header = handler.headers.get("Authorization", "")
    return header == f"Bearer {TOKEN}"


def _read_conf() -> str:
    with open(WG_CONF, "r", encoding="utf-8") as handle:
        return handle.read()


def _write_conf(text: str) -> None:
    with open(WG_CONF, "w", encoding="utf-8") as handle:
        handle.write(text)


def _peers() -> list[dict]:
    peers = []
    block = None
    for raw in _read_conf().splitlines():
        line = raw.strip()
        if line == "[Peer]":
            block = {}
        elif line.startswith("[") and block is not None:
            peers.append(block)
            block = None
        elif block is not None and "=" in line:
            key, value = (part.strip() for part in line.split("=", 1))
            block[key] = value
    if block is not None:
        peers.append(block)
    return peers


def _valid_key(key: str) -> bool:
    if not isinstance(key, str) or not KEY_RE.match(key):
        return False
    try:
        return len(base64.b64decode(key, validate=True)) == 32
    except Exception:
        return False


def _valid_address(address: str) -> bool:
    if not isinstance(address, str):
        return False
    match = ADDR_RE.match(address)
    return bool(match) and 2 <= int(match.group(1)) <= 254


def _wg(args: list[str]) -> None:
    subprocess.run(["wg", *args], check=True)


def _add_peer(key: str, address: str) -> dict:
    if not _valid_key(key):
        return {"error": "invalid_public_key"}
    if not _valid_address(address):
        return {"error": "invalid_address"}
    existing = {peer.get("PublicKey") for peer in _peers()}
    if key not in existing:
        with open(WG_CONF, "a", encoding="utf-8") as handle:
            handle.write(f"\n[Peer]\nPublicKey = {key}\nAllowedIPs = {address}/32\n")
    _wg(["set", WG_IFACE, "peer", key, "allowed-ips", f"{address}/32"])
    return {"ok": True, "public_key": key, "address": address, "created": key not in existing}


def _remove_peer(key: str) -> dict:
    if not _valid_key(key):
        return {"error": "invalid_public_key"}
    blocks = _read_conf().split("[Peer]")
    kept = [blocks[0]]
    removed = False
    for block in blocks[1:]:
        lines = block.splitlines()
        if any(line.strip() == f"PublicKey = {key}" for line in lines):
            removed = True
            continue
        kept.append(block)
    _write_conf("[Peer]".join(kept))
    _wg(["set", WG_IFACE, "peer", key, "remove"])
    return {"ok": True, "public_key": key, "removed": removed}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:  # keep service logs quiet
        return

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/health":
            _send(self, 200, {"status": "ok", "interface": WG_IFACE, "peers": len(_peers())})
            return
        if path == "/peers":
            if not _authorized(self):
                _send(self, 401, {"error": "unauthorized"})
                return
            _send(self, 200, {"peers": _peers()})
            return
        _send(self, 404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path != "/peers" or not _authorized(self):
            _send(self, 401 if path == "/peers" else 404, {"error": "unauthorized" if path == "/peers" else "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            _send(self, 400, {"error": "invalid_json"})
            return
        result = _add_peer(body.get("public_key", ""), body.get("address", ""))
        _send(self, 200 if result.get("ok") else 400, result)

    def do_DELETE(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if not path.startswith("/peers/") or not _authorized(self):
            _send(self, 401 if path.startswith("/peers/") else 404, {"error": "unauthorized" if path.startswith("/peers/") else "not_found"})
            return
        key = unquote(path[len("/peers/"):])
        result = _remove_peer(key)
        _send(self, 200 if result.get("ok") else 400, result)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", API_PORT), Handler).serve_forever()
