"""Notification queue with optional WhatsApp Business Cloud API delivery."""

from __future__ import annotations

import httpx
from sqlalchemy.orm import Session

from .config import settings
from .models import Notification, User

TEMPLATES = {
    "receipt_fr": "Paiement reçu: {amount} FCFA pour {package}. Reçu #{payment}.",
    "receipt_en": "Payment received: {amount} FCFA for {package}. Receipt #{payment}.",
    "activation_fr": "Votre abonnement {package} est actif jusqu'au {expiry}.",
    "activation_en": "Your {package} subscription is active until {expiry}.",
    "expiry_fr": "Votre abonnement LoweVPN expire le {expiry}. Renouvelez pour continuer.",
    "expiry_en": "Your LoweVPN subscription expires on {expiry}. Renew to continue.",
    "reset_fr": "Votre mot de passe LoweVPN a été réinitialisé. Si ce n'était pas vous, contactez le support.",
    "reset_en": "Your LoweVPN password was reset. If this was not you, contact support.",
    "support_fr": "Votre ticket #{ticket} ({subject}) a reçu une réponse.",
    "support_en": "Your ticket #{ticket} ({subject}) has a new reply.",
    "refund_fr": "Le paiement #{payment} ({amount} FCFA) a été marqué comme remboursé.",
    "refund_en": "Payment #{payment} ({amount} FCFA) has been marked as refunded.",
}


def render(template: str, language: str, **values) -> str:
    key = f"{template}_{language if language in {'fr', 'en'} else 'fr'}"
    text = TEMPLATES.get(key, TEMPLATES.get(f"{template}_fr", template))
    return text.format(**values)


def queue_notification(
    db: Session,
    user: User | None,
    channel: str,
    template: str,
    values: dict,
    language: str = "fr",
) -> Notification:
    message = render(template, language, **values)
    notification = Notification(
        user_id=user.id if user else None,
        channel=channel,
        template=template,
        payload={"message": message, "language": language, **values},
        status="queued",
    )
    db.add(notification)
    db.flush()

    if (
        channel == "whatsapp"
        and user
        and settings.whatsapp_access_token
        and settings.whatsapp_phone_number_id
    ):
        try:
            response = httpx.post(
                f"https://graph.facebook.com/v20.0/{settings.whatsapp_phone_number_id}/messages",
                headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"},
                json={
                    "messaging_product": "whatsapp",
                    "to": user.phone,
                    "type": "text",
                    "text": {"body": message},
                },
                timeout=15,
            )
            notification.status = "sent" if response.status_code < 300 else "failed"
            notification.payload["provider_status"] = response.status_code
        except httpx.HTTPError as exc:
            notification.status = "failed"
            notification.payload["error"] = str(exc)
    else:
        notification.status = "queued_no_provider"

    db.commit()
    return notification
