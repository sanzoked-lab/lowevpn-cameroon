"""VPN control plane adapter.

No connection is ever reported as CONNECTED from this module. Only a real node
heartbeat/handshake ingested by the server may set that state.
"""

from __future__ import annotations

import base64

import hashlib
import httpx
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from sqlalchemy.orm import Session

from .config import Settings
from .models import Subscription, User, VpnServer


class VpnUnconfigured(RuntimeError):
    pass


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _fernet() -> Fernet:
    from .config import settings

    key = base64.urlsafe_b64encode(hashlib.sha256(settings.secret_key.encode()).digest())
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    return _fernet().decrypt(value.encode()).decode()


def generate_keypair() -> tuple[str, str]:
    private = X25519PrivateKey.generate()
    private_raw = private.private_bytes(
        encoding=Encoding.Raw,
        format=PrivateFormat.Raw,
        encryption_algorithm=NoEncryption(),
    )
    public_raw = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return _b64(private_raw), _b64(public_raw)


def wireguard_config(private_key: str, server_public_key: str, endpoint: str, address: str) -> str:
    return "\n".join(
        [
            "[Interface]",
            f"PrivateKey = {private_key}",
            f"Address = {address}/32",
            "DNS = 1.1.1.1, 8.8.8.8",
            "",
            "[Peer]",
            f"PublicKey = {server_public_key}",
            f"Endpoint = {endpoint}",
            "AllowedIPs = 0.0.0.0/0, ::/0",
            "PersistentKeepalive = 25",
            "",
        ]
    )


class VpnAdapter:
    name = "base"

    def provision(
        self, settings: Settings, db: Session, user: User, subscription: Subscription, server: VpnServer
    ) -> dict:
        raise NotImplementedError

    def revoke(self, settings: Settings, db: Session, public_key: str) -> None:
        return None


class WireGuardAdapter(VpnAdapter):
    name = "wireguard"

    def provision(self, settings, db, user, subscription, server):
        if settings.vpn_mode == "disabled":
            raise VpnUnconfigured("vpn_unconfigured")
        if not settings.vpn_server_public_key:
            raise VpnUnconfigured("vpn_unconfigured")

        private_key, public_key = generate_keypair()
        address = f"10.11.0.{100 + (user.id % 150)}"
        config = wireguard_config(
            private_key,
            settings.vpn_server_public_key or server.public_key,
            server.endpoint or settings.vpn_server_endpoint,
            address,
        )

        node_result = None
        if settings.vpn_mode == "node-api" and settings.vpn_node_api_url:
            response = httpx.post(
                f"{settings.vpn_node_api_url}/peers",
                headers={"Authorization": f"Bearer {settings.vpn_node_api_token}"},
                json={
                    "public_key": public_key,
                    "address": address,
                    "user_id": user.id,
                    "subscription_id": subscription.id,
                    "device_limit": subscription.device_limit,
                },
                timeout=15,
            )
            response.raise_for_status()
            node_result = response.json()

        return {
            "private_key": private_key,
            "public_key": public_key,
            "config_text": config,
            "address": address,
            "mode": settings.vpn_mode,
            "node_result": node_result,
            "connection_state": "NOT_CONNECTED",
        }

    def revoke(self, settings, db, public_key):
        if settings.vpn_mode == "node-api" and settings.vpn_node_api_url:
            httpx.delete(
                f"{settings.vpn_node_api_url}/peers/{public_key}",
                headers={"Authorization": f"Bearer {settings.vpn_node_api_token}"},
                timeout=15,
            )


def get_adapter(settings: Settings) -> VpnAdapter:
    return WireGuardAdapter()
