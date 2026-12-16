"""Outbound email delivery for OTP codes and one-click payment approvals.

Delivery is honest: if SMTP is not configured the message is queued locally and
reported as ``smtp_not_configured``. In dev the caller surfaces the OTP/link in
the API response so the flow remains testable without a mail provider.
"""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from email.utils import formataddr
from types import SimpleNamespace

from sqlalchemy.orm import Session

from .config import settings
from .models import Notification, User
from .regions import region_of

APP_NAME = "LOWEVPN CAMEROON"
BRAND_NAMES = {"cm": "LoweVPN Cameroon", "cn": "LoweVPN 中国"}
SUBJECT_NAMES = {
    "verification_code": {
        "fr": "Votre code de vérification",
        "en": "Your verification code",
        "zh": "您的验证码",
    },
    "payment_approval": {
        "fr": "Paiement à confirmer",
        "en": "Payment awaiting confirmation",
        "zh": "待确认的付款",
    },
}


def brand_for(region: str | None = None) -> str:
    """Display name shown to the recipient; the address stays the configured sender."""
    return BRAND_NAMES.get(region_of(region), BRAND_NAMES["cm"])


def subject_for(template: str, region: str | None = None, language: str = "fr") -> str:
    key = language if language in {"fr", "en", "zh"} else (
        "zh" if region_of(region) == "cn" else "fr"
    )
    label = SUBJECT_NAMES.get(template, {}).get(key, template.replace("_", " "))
    return f"{brand_for(region)} — {label}"


def transport_for(region: str | None = None) -> SimpleNamespace:
    """Return the SMTP transport for a region, falling back to Cameroon."""
    if region_of(region) == "cn" and settings.smtp_cn_host:
        return SimpleNamespace(
            host=settings.smtp_cn_host,
            port=settings.smtp_cn_port,
            user=settings.smtp_cn_user,
            password=settings.smtp_cn_password,
            sender=settings.smtp_cn_from or settings.smtp_cn_user,
            tls=settings.smtp_cn_tls,
        )
    return SimpleNamespace(
        host=settings.smtp_host,
        port=settings.smtp_port,
        user=settings.smtp_user,
        password=settings.smtp_password,
        sender=settings.smtp_from or settings.smtp_user,
        tls=settings.smtp_tls,
    )


def configured(region: str | None = None) -> bool:
    cfg = transport_for(region)
    return bool(cfg.host and cfg.sender)


def from_header(region: str | None = None) -> str:
    """RFC 2047-encoded display name plus the real configured sender address."""
    return formataddr((brand_for(region), transport_for(region).sender))


def send_email(to: str, subject: str, body: str, region: str | None = None) -> dict:
    """Send one email using the region's transport. Never report a false success."""
    cfg = transport_for(region)
    if not configured(region):
        return {"sent": False, "status": "smtp_not_configured", "to": to}
    message = EmailMessage()
    message["From"] = from_header(region)
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(cfg.host, cfg.port, timeout=15) as smtp:
            if cfg.tls:
                smtp.starttls()
            if cfg.user and cfg.password:
                smtp.login(cfg.user, cfg.password)
            smtp.send_message(message)
        return {"sent": True, "status": "sent", "to": to}
    except Exception as exc:  # network/auth failures must be visible, not hidden
        return {"sent": False, "status": "failed", "to": to, "error": str(exc)[:200]}


def queue_email(
    db: Session, user: User | None, to: str, template: str, body: str,
    region: str | None = None, language: str = "fr", **values
) -> dict:
    record = Notification(
        user_id=user.id if user else None,
        channel="email",
        template=template,
        payload={"to": to, "message": body, "region": region_of(region), **values},
        status="queued",
    )
    db.add(record)
    db.flush()
    receipt = send_email(to, subject_for(template, region, language), body, region=region)
    record.status = "sent" if receipt["sent"] else receipt["status"]
    # Replace the JSON value so SQLAlchemy tracks the change on SQLite.
    record.payload = {**record.payload, "delivery": receipt}
    db.commit()
    return receipt


def otp_body(code: str, language: str = "fr", region: str | None = None) -> str:
    brand = brand_for(region)
    if language == "en":
        return f"Your {brand} verification code is {code}. It expires in 10 minutes."
    if language == "zh":
        return f"您的 {brand} 验证码是 {code}，10 分钟内有效。"
    return f"Votre code de vérification {brand} est {code}. Il expire dans 10 minutes."


def approval_body(
    payment_id: int, amount_xaf: int, url: str, language: str = "en",
    region: str | None = None, currency: str = "FCFA",
) -> str:
    brand = brand_for(region)
    if language == "zh":
        return (
            f"新的付款待确认：#{payment_id} — {amount_xaf:,} {currency}。\n\n"
            f"请查看付款凭证并一键确认：\n{url}\n\n"
            "此链接仅限本人使用，3 分钟后过期。"
        )
    if language == "fr":
        return (
            f"Nouveau paiement à confirmer: #{payment_id} — {amount_xaf:,} {currency}.\n\n"
            f"Vérifiez la preuve puis confirmez en un clic:\n{url}\n\n"
            "Ce lien est personnel et expire dans 3 minutes."
        )
    return (
        f"Payment awaiting confirmation: #{payment_id} — {amount_xaf:,} {currency}.\n\n"
        f"Review the attached proof and confirm with one click:\n{url}\n\n"
        "This link is private and expires in 3 minutes."
    )
