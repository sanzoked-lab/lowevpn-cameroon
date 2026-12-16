"""Payment abstraction layer.

Only a provider-verified server-side event or an authenticated admin
confirmation may activate a subscription. The manual deposit provider is the
live Cameroon path until merchant collection APIs are configured; it never
pretends a provider charged the customer.
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from .config import Settings
from .models import Payment


@dataclass
class PaymentResult:
    provider_reference: str
    status: str
    checkout_url: str | None = None
    instructions: str = ""
    detail: dict | None = None


class PaymentProvider:
    name = "base"

    def available(self, settings: Settings) -> bool:
        return False

    def initiate(self, settings: Settings, db: Session, payment: Payment, phone: str) -> PaymentResult:
        raise NotImplementedError

    def verify(self, settings: Settings, db: Session, payment: Payment, payload: dict, headers: dict) -> bool:
        raise NotImplementedError

    def remote_status(self, settings: Settings, payment: Payment) -> str | None:
        return None


class ManualReconciliationProvider(PaymentProvider):
    """Deposit to a published MTN/Orange number, upload proof, admin confirms.

    This is the live Cameroon payment path while no merchant collection API is
    configured. It never claims a charge was made and never settles a payment
    by itself: only an authenticated admin confirmation can activate a plan.
    """

    name = "manual"

    def available(self, settings: Settings) -> bool:
        return True

    def initiate(self, settings, db, payment, phone):
        return PaymentResult(
            provider_reference=f"MANUAL-{payment.id}-{uuid.uuid4().hex[:8]}",
            status="PENDING",
            instructions=(
                "Pay into the displayed MTN MoMo or Orange Money number, upload the "
                "receipt screenshot, and wait for the administrator to confirm receipt."
            ),
            detail={"mode": "manual_reconciliation", "no_charge_made": True},
        )

    def verify(self, settings, db, payment, payload, headers):
        return False  # only the authenticated admin confirmation endpoint may settle this


class MTNMoMoProvider(PaymentProvider):
    name = "mtn_momo"

    def available(self, settings: Settings) -> bool:
        return bool(
            settings.mtn_momo_subscription_key
            and settings.mtn_momo_api_user
            and settings.mtn_momo_api_key
            and settings.mtn_momo_callback_host
        )

    def _base(self, settings: Settings) -> str:
        return (
            "https://api.mtn.com"
            if settings.mtn_momo_environment == "production"
            else "https://sandbox.momodeveloper.mtn.com"
        )

    def _token(self, settings: Settings) -> str:
        response = httpx.post(
            f"{self._base(settings)}/collection/token/",
            auth=(settings.mtn_momo_api_user, settings.mtn_momo_api_key),
            headers={"Ocp-Apim-Subscription-Key": settings.mtn_momo_subscription_key},
            timeout=15,
        )
        response.raise_for_status()
        return response.json()["access_token"]

    def _headers(self, settings: Settings, token: str, reference: str | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {token}",
            "Ocp-Apim-Subscription-Key": settings.mtn_momo_subscription_key,
            "X-Target-Environment": settings.mtn_momo_environment,
            "Content-Type": "application/json",
        }
        if reference:
            headers["X-Reference-Id"] = reference
        return headers

    def initiate(self, settings, db, payment, phone):
        reference = str(uuid.uuid4())
        token = self._token(settings)
        payload = {
            "amount": str(payment.amount_xaf),
            "currency": "XAF",
            "externalId": f"ORDER-{payment.id}",
            "payer": {"partyIdType": "MSISDN", "partyId": phone.lstrip("+")},
            "payerMessage": "LoweVPN Cameroon data package",
            "payeeNote": f"LoweVPN order {payment.id}",
        }
        response = httpx.post(
            f"{self._base(settings)}/collection/v1_0/requesttopay",
            headers=self._headers(settings, token, reference),
            json=payload,
            timeout=20,
        )
        response.raise_for_status()
        return PaymentResult(
            provider_reference=reference,
            status="PENDING",
            instructions="Approve the MTN MoMo prompt on your phone.",
            detail={"financialTransactionId": response.json().get("financialTransactionId")},
        )

    def remote_status(self, settings, payment):
        token = self._token(settings)
        response = httpx.get(
            f"{self._base(settings)}/collection/v1_0/requesttopay/{payment.provider_reference}",
            headers=self._headers(settings, token),
            timeout=15,
        )
        if response.status_code != 200:
            return None
        return response.json().get("status")

    def verify(self, settings, db, payment, payload, headers):
        if settings.payment_webhook_secret:
            expected = hmac.new(
                settings.payment_webhook_secret.encode(),
                payload.get("_raw", "").encode(),
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(expected, headers.get("x-webhook-signature", "")):
                return False
        return self.remote_status(settings, payment) == "SUCCESSFUL"


class OrangeMoneyProvider(PaymentProvider):
    name = "orange_money"

    def available(self, settings: Settings) -> bool:
        return bool(settings.orange_client_id and settings.orange_client_secret and settings.orange_merchant_key)

    def _base(self, settings: Settings) -> str:
        return "https://api.orange.com"

    def _token(self, settings: Settings) -> str:
        response = httpx.post(
            f"{self._base(settings)}/oauth/v3/token",
            auth=(settings.orange_client_id, settings.orange_client_secret),
            data={"grant_type": "client_credentials"},
            timeout=15,
        )
        response.raise_for_status()
        return response.json()["access_token"]

    def initiate(self, settings, db, payment, phone):
        token = self._token(settings)
        reference = f"LOWE-{payment.id}-{uuid.uuid4().hex[:8]}"
        public_base = settings.mtn_momo_callback_host or "http://localhost:8000"
        payload = {
            "merchant_key": settings.orange_merchant_key,
            "currency": "XAF",
            "order_id": reference,
            "amount": payment.amount_xaf,
            "return_url": f"{public_base}/payments/return?order={reference}",
            "cancel_url": f"{public_base}/payments/cancel?order={reference}",
            "notif_url": f"{public_base}/payments/orange/webhook",
        }
        response = httpx.post(
            f"{self._base(settings)}/orange-money-webpay/cm/v1/webpayment",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=payload,
            timeout=20,
        )
        response.raise_for_status()
        body = response.json()
        return PaymentResult(
            provider_reference=reference,
            status="PENDING",
            checkout_url=body.get("payment_url"),
            instructions="Confirm the Orange Money prompt on your phone.",
            detail={"pay_token": body.get("pay_token")},
        )

    def remote_status(self, settings, payment):
        token = self._token(settings)
        response = httpx.get(
            f"{self._base(settings)}/orange-money-webpay/cm/v1/transactionstatus/{payment.provider_reference}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=15,
        )
        if response.status_code != 200:
            return None
        body = response.json()
        return body.get("status") or body.get("transaction_status")

    def verify(self, settings, db, payment, payload, headers):
        # Orange notifications are not treated as authoritative.
        return str(self.remote_status(settings, payment)).upper() in {"SUCCESS", "SUCCESSFUL"}


PROVIDERS: dict[str, PaymentProvider] = {
    "manual": ManualReconciliationProvider(),
    "mtn_momo": MTNMoMoProvider(),
    "orange_money": OrangeMoneyProvider(),
}


def available_providers(settings: Settings) -> list[str]:
    return [name for name, provider in PROVIDERS.items() if provider.available(settings)]


def get_provider(name: str) -> PaymentProvider | None:
    return PROVIDERS.get(name)
