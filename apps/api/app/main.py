from __future__ import annotations

import csv
import hashlib
import io
import re
import secrets
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock
from typing import Any

import jwt
import pyotp
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import ai_bot, community, emailer, loyalty, notifications, payments, proof as proof_module, promo as promo_module, vpn as vpn_module
from .config import is_retired_demo_password, settings
from .db import Base, engine, get_db
from .i18n import lang_of, t
from .models import (
    AuditLog,
    ConnectionSession,
    Device,
    LowePointsLedger,
    Notification,
    OtpCode,
    Package,
    Payment,
    PaymentProof,
    PointWithdrawal,
    PromoCode,
    ReferralReward,
    Subscription,
    SupportMessage,
    SupportTicket,
    SystemSetting,
    TrafficUsage,
    User,
    VpnAccount,
    VpnServer,
    now,
)
from .payments import available_providers, get_provider
from .regions import cn_catalogue, profile_for, region_of
from .security import (
    STAFF_ROLES,
    create_access_token,
    current_user,
    hash_password,
    normalize_phone,
    require_roles,
    require_staff,
    verify_password,
)
from .seed import seed_database

app = FastAPI(title="LOWEVPN CAMEROON API", version="0.1.0")

# Explicit origins instead of "*" with credentials. Override with the
# CORS_ORIGINS comma-separated setting for preview or custom deployments.
_DEFAULT_CORS_ORIGINS = [
    "https://lowevpn.com",
    "https://www.lowevpn.com",
    "https://cm.lowevpn.com",
    "https://cn.lowevpn.com",
    "https://cam-lowevpn.lowecampuse.com",
    "https://lowevpn-cameroon.app.workbuddy.host",
    "http://localhost:5173",
    "http://localhost:4173",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:4173",
]
_configured_cors = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_configured_cors or _DEFAULT_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_rate_hits: dict[tuple[str, str], list[float]] = defaultdict(list)
_rate_lock = Lock()


def client_address(request: Request) -> str:
    """Behind Cloudflare Tunnel every request arrives from 127.0.0.1.

    Trust the edge-supplied visitor IP when present, otherwise the limiter
    would throttle every customer as one person.
    """
    forwarded = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Small fixed-window limiter for credential and payment endpoints."""
    if settings.app_env == "test":
        return await call_next(request)
    path = request.url.path
    if request.method == "POST" and (
        path.startswith("/auth/") or path == "/payments/purchase" or path == "/support/chat"
    ):
        key = (client_address(request), path)
        limit = 30 if path.startswith("/auth/") else 20
        moment = time.monotonic()
        with _rate_lock:
            hits = _rate_hits[key]
            hits[:] = [value for value in hits if moment - value < 60]
            if len(hits) >= limit:
                return JSONResponse(status_code=429, content={"detail": "rate_limited"})
            hits.append(moment)
    return await call_next(request)


@app.on_event("startup")
def startup() -> None:
    settings.validate_auth_startup()
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
        # Lightweight additive migration for existing SQLite databases.
        with engine.begin() as connection:
            columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(users)")}
            if "phone_bound" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE users ADD COLUMN phone_bound BOOLEAN DEFAULT 0"
                )
            if "referral_code" not in columns:
                connection.exec_driver_sql("ALTER TABLE users ADD COLUMN referral_code VARCHAR(16)")
            if "referred_by_id" not in columns:
                connection.exec_driver_sql("ALTER TABLE users ADD COLUMN referred_by_id INTEGER")
            # Legacy phone-first accounts are already bound to their number.
            connection.exec_driver_sql(
                "UPDATE users SET phone_bound = 1 WHERE phone_bound = 0 AND is_verified = 1 AND phone LIKE '237%'"
            )
    db = next(get_db())
    try:
        seed_database(db)
    finally:
        db.close()


def as_utc(value: datetime) -> datetime:
    """SQLite stores DateTime(timezone=True) without an offset; normalise on read."""
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def language(request: Request) -> str:
    default = "zh" if request_region(request) == "cn" else settings.default_language
    return lang_of(request.headers.get("accept-language"), default)


def request_region(request: Request) -> str:
    """Resolve the edition from the URL first, then the chooser header.

    Host-based deployments (cn.lowevpn.com) must never inherit a stale region
    from browser storage; the URL is authoritative. Path-based deployments
    (/cn) use the path, then the header chosen in the entry screen.
    """
    host_header = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    hostname = host_header.split(",")[0].strip().lower().split(":")[0]
    path = request.url.path.lower()
    if hostname.startswith("cn.") or path == "/cn" or path.startswith("/cn/"):
        return "cn"
    if hostname.startswith("cm.") or path == "/cm" or path.startswith("/cm/"):
        return "cm"
    value = request.headers.get("x-lowevpn-region") or request.query_params.get("region")
    return region_of(value)


def deep_merge(base: dict, override: dict) -> dict:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def region_profile(db: Session, region_id: str) -> dict:
    """Static profile plus operator overrides stored in system_settings."""
    profile = profile_for(region_id)
    row = db.get(SystemSetting, f"region_{region_id}")
    if row and isinstance(row.value, dict):
        profile = deep_merge(profile, row.value)
    return profile


def fail(request: Request, key: str, code: int = 400) -> None:
    raise HTTPException(status_code=code, detail=t(key, language(request)))


def audit(db: Session, actor: User | None, action: str, target: str = "", detail: dict | None = None) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            actor_label=actor.phone if actor else "system",
            action=action,
            target=target,
            detail=detail or {},
        )
    )
    db.commit()


# ---------- schemas ----------


class RegisterIn(BaseModel):
    phone: str
    # Signup is passwordless: name + number + email, code delivered by email.
    # Password stays optional only for legacy callers.
    password: str | None = None
    full_name: str = ""
    email: str | None = None
    referral_code: str | None = None


class OtpRequestIn(BaseModel):
    identifier: str


class OtpVerifyIn(BaseModel):
    identifier: str
    code: str


class LoginIn(BaseModel):
    # The identifier may be a full name, an email, or a +237 number.
    # ``phone`` is kept as the wire field for backwards compatibility.
    phone: str
    password: str
    totp_code: str | None = None


class PackageIn(BaseModel):
    slug: str
    name_fr: str
    name_en: str
    description_fr: str = ""
    description_en: str = ""
    data_gb: int
    price_xaf: int
    duration_days: int = 30
    duration_hours: int = 0
    unlimited: bool = False
    device_limit: int = 3
    active: bool = True
    promotional: bool = False


class PackageUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name_fr: str | None = None
    name_en: str | None = None
    description_fr: str | None = None
    description_en: str | None = None
    data_gb: int | None = None
    price_xaf: int | None = None
    duration_days: int | None = None
    duration_hours: int | None = None
    unlimited: bool | None = None
    device_limit: int | None = None
    active: bool | None = None
    promotional: bool | None = None


class PurchaseIn(BaseModel):
    package_id: int
    provider: str
    phone: str
    idempotency_key: str | None = None
    promo_code: str | None = None
    use_points: bool = False
    friday_promo: bool = False
    # Custom-plan overrides: only honoured for packages with slug "pass-custom".
    custom_hours: int | None = None
    custom_data_gb: int | None = None
    custom_unlimited: bool = False
    custom_device_limit: int | None = None


class CustomPlanIn(BaseModel):
    hours: int = Field(ge=1, le=720)
    data_gb: int = Field(default=1, ge=1, le=500)
    device_limit: int = Field(default=1, ge=1, le=3)
    unlimited: bool = False


class AdminConfirmIn(BaseModel):
    note: str = ""
    force: bool = False


class EmailRequestIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class EmailLoginIn(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    code: str = Field(min_length=6, max_length=6)
    phone: str | None = None
    full_name: str | None = None
    referral_code: str | None = None


class BindPhoneIn(BaseModel):
    phone: str
    code: str | None = None


class WithdrawIn(BaseModel):
    amount_xaf: int = Field(gt=0)


class WithdrawalDecisionIn(BaseModel):
    status: str  # PAID or REJECTED
    note: str = ""


class ReferralApplyIn(BaseModel):
    code: str


class CommunityClaimIn(BaseModel):
    note: str = ""


class FeedbackIn(BaseModel):
    stars: int = Field(ge=1, le=5)
    speed_ok: bool | None = None
    comment: str = ""


class ProofUploadIn(BaseModel):
    image_base64: str
    file_name: str = "receipt.jpg"
    # Fields the customer declares from the screenshot. They are cross-checked
    # against the payment and never treated as proof on their own.
    amount_xaf: int | None = None
    date_text: str | None = None
    reference: str | None = None
    phone: str | None = None


class ServerIn(BaseModel):
    name: str
    region: str
    endpoint: str
    public_key: str = ""
    status: str = "unconfigured"
    capacity: int = 0


class ServerUpdateIn(BaseModel):
    name: str | None = None
    region: str | None = None
    endpoint: str | None = None
    public_key: str | None = None
    status: str | None = None
    capacity: int | None = None


class DeviceIn(BaseModel):
    public_key: str
    label: str = "Android"


class UsageIn(BaseModel):
    bytes_in: int = 0
    bytes_out: int = 0
    subscription_id: int | None = None


class SessionIn(BaseModel):
    public_key: str
    state: str = "connected"


class StaffIn(BaseModel):
    phone: str
    password: str = Field(min_length=8)
    full_name: str = ""
    role: str = "admin"


class CustomerUpdateIn(BaseModel):
    full_name: str | None = None
    email: str | None = None
    is_active: bool | None = None
    role: str | None = None


class AssignPackageIn(BaseModel):
    package_id: int
    extend_days: int | None = None
    extend_hours: int | None = None
    add_gb: int | None = None


class SettingIn(BaseModel):
    value: dict[str, Any]


class ResetPasswordIn(BaseModel):
    identifier: str
    code: str
    new_password: str = Field(min_length=8)


class ProfileUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = None
    email: str | None = None


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class TicketIn(BaseModel):
    subject: str = Field(min_length=3, max_length=160)
    category: str = "general"
    body: str = Field(min_length=1)


class TicketReplyIn(BaseModel):
    body: str = Field(min_length=1)
    status: str | None = None


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class PromoIn(BaseModel):
    code: str = Field(min_length=3, max_length=40)
    description: str = ""
    discount_xaf: int = Field(gt=0)
    max_uses: int = 0
    duration_days: int | None = None
    active: bool = True


class TotpIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)


# ---------- helpers ----------


# Custom-plan pricing. Flat, transparent, and overridable via the
# "custom_pricing" system setting so an admin can change rates without code.
CUSTOM_PRICING_DEFAULT = {
    "xaf_per_hour": 50,
    "xaf_per_gb": 100,
    # Unlimited data is priced by time only, with its own lower hourly rate.
    "xaf_per_hour_unlimited": 20,
    "min_xaf": 200,
    "max_hours": 720,
    "max_gb": 500,
    "max_devices": 3,
}


def custom_pricing(db: Session) -> dict:
    row = db.get(SystemSetting, "custom_pricing")
    value = dict(CUSTOM_PRICING_DEFAULT)
    if row and isinstance(row.value, dict):
        value.update({k: v for k, v in row.value.items() if k in value})
    return value


# Volume discount applied to every purchase whose base price reaches the
# threshold. Stored as a system setting so staff can change it without code.
BULK_DISCOUNT_DEFAULT = {"min_xaf": 2000, "percent": 20, "enabled": True}


def bulk_discount_rule(db: Session | None) -> dict:
    value = dict(BULK_DISCOUNT_DEFAULT)
    if db is not None:
        row = db.get(SystemSetting, "bulk_discount")
        if row and isinstance(row.value, dict):
            value.update({k: row.value[k] for k in value if k in row.value})
    return value


def bulk_discount_xaf(base_price: int, rule: dict) -> int:
    """20% off when the purchase base reaches the threshold (whole FCFA)."""
    if not rule.get("enabled") or base_price < rule["min_xaf"]:
        return 0
    return int(base_price * rule["percent"] / 100)


def quote_price(hours: int, data_gb: int, rules: dict, unlimited: bool = False) -> int:
    """Transparent pricing: time + volume, or time only for unlimited data."""
    if unlimited:
        raw = hours * rules["xaf_per_hour_unlimited"]
    else:
        raw = hours * rules["xaf_per_hour"] + data_gb * rules["xaf_per_gb"]
    return max(rules["min_xaf"], int(raw))


def effective_hours(package: Package) -> int:
    """Authoritative plan length in hours. Sub-day plans use duration_hours.
    Returns 0 for the custom-plan template, which has no fixed length."""
    if package.duration_hours and package.duration_hours > 0:
        return package.duration_hours
    if package.duration_days and package.duration_days > 0:
        return package.duration_days * 24
    return 0


def human_duration(hours: int, lang: str) -> str:
    if lang == "zh":
        if hours <= 0:
            return "自定义"
        if hours < 24:
            return f"{hours} 小时"
        days = hours // 24
        if days % 30 == 0:
            return f"{days // 30} 个月"
        if days % 7 == 0:
            return f"{days // 7} 周"
        return f"{days} 天"
    if hours <= 0:
        return "Personnalisé" if lang == "fr" else "Custom"
    if hours < 24:
        return f"{hours} h" if lang == "fr" else f"{hours} hours"
    days = hours // 24
    if days % 30 == 0:
        months = days // 30
        return f"{months} mois" if lang == "fr" else f"{months} month" + ("" if months == 1 else "s")
    if days % 7 == 0:
        weeks = days // 7
        return f"{weeks} semaine" + ("" if weeks == 1 else "s") if lang == "fr" else f"{weeks} week" + ("" if weeks == 1 else "s")
    return f"{days} jour" + ("" if days == 1 else "s") if lang == "fr" else f"{days} day" + ("" if days == 1 else "s")


def data_label(gb: int, unlimited: bool, lang: str) -> str:
    if unlimited:
        if lang == "zh":
            return "不限量"
        return "Illimité" if lang == "fr" else "Unlimited"
    return f"{gb} GB"


def package_out(package: Package, lang: str, db: Session | None = None) -> dict:
    hours = effective_hours(package)
    discount = bulk_discount_xaf(package.price_xaf, bulk_discount_rule(db))
    final_price = package.price_xaf - discount
    return {
        "id": package.id,
        "slug": package.slug,
        "name": package.name_fr if lang == "fr" else package.name_en,
        "description": package.description_fr if lang == "fr" else package.description_en,
        "data_gb": package.data_gb,
        "data_label": data_label(package.data_gb, package.unlimited, lang),
        "unlimited": bool(package.unlimited),
        "price_xaf": package.price_xaf,
        "price_label": f"{package.price_xaf:,} FCFA",
        "discount_xaf": discount,
        "final_price_xaf": final_price,
        "final_price_label": f"{final_price:,} FCFA",
        "duration_days": package.duration_days,
        "duration_hours": hours,
        "duration_label": human_duration(hours, lang),
        "device_limit": package.device_limit,
        "active": package.active,
        "promotional": package.promotional,
        "customizable": package.slug == "pass-custom",
    }


def cn_package_out(item: dict, lang: str, payments_enabled: bool, package_id: int = 0) -> dict:
    """China catalogue is independent of the FCFA package table."""
    hours = item["duration_hours"] or (item["duration_days"] * 24 if item["duration_days"] else 0)
    price = int(item["price_cny"])
    return {
        "id": package_id,  # real Package row for the CNY deposit-and-proof ledger
        "slug": item["slug"],
        "name": item.get("name_zh", "") if lang == "zh" else item.get("name_en", ""),
        "description": item.get("description_zh", "") if lang == "zh" else item.get("description_en", ""),
        "data_gb": item["data_gb"],
        "data_label": data_label(item["data_gb"], bool(item["unlimited"]), lang),
        "unlimited": bool(item["unlimited"]),
        "price_xaf": 0,
        "price_label": f"¥{price:,}",
        "price_cny": price,
        "currency": "CNY",
        "discount_xaf": 0,
        "final_price_xaf": 0,
        "final_price_label": f"¥{price:,}",
        "duration_days": item["duration_days"],
        "duration_hours": hours,
        "duration_label": human_duration(hours, lang),
        "device_limit": item["device_limit"],
        "active": bool(item["active"]),
        "promotional": bool(item["promotional"]),
        "customizable": False,
        "purchasable": bool(payments_enabled),
    }


def active_subscription(db: Session, user_id: int) -> Subscription | None:
    sub = db.scalar(
        select(Subscription)
        .where(Subscription.user_id == user_id, Subscription.status == "active")
        .order_by(Subscription.starts_at.desc(), Subscription.id.desc())
    )
    if sub and as_utc(sub.expires_at) < now():
        sub.status = "expired"
        db.commit()
        return None
    return sub


def subscription_out(db: Session, sub: Subscription | None, lang: str = "fr") -> dict | None:
    if not sub:
        return None
    package = db.get(Package, sub.package_id)
    used_bytes = db.scalar(
        select(func.coalesce(func.sum(TrafficUsage.bytes_in + TrafficUsage.bytes_out), 0)).where(
            TrafficUsage.subscription_id == sub.id
        )
    ) or 0
    used_gb = round(used_bytes / (1024**3), 3)
    session = db.scalar(
        select(ConnectionSession)
        .where(ConnectionSession.user_id == sub.user_id)
        .order_by(ConnectionSession.started_at.desc())
    )
    return {
        "id": sub.id,
        "package": (package.name_en if lang == "en" else package.name_fr) if package else "",
        "data_total_gb": sub.data_total_gb,
        "data_used_gb": used_gb,
        # No GB cap is reported for unlimited subscriptions; usage is still logged for fair use.
        "unlimited": bool(sub.unlimited),
        "data_label": data_label(sub.data_total_gb, sub.unlimited, lang),
        "data_remaining_gb": None if sub.unlimited else max(0.0, round(sub.data_total_gb - used_gb, 3)),
        "expires_at": sub.expires_at.isoformat(),
        "status": sub.status,
        "device_limit": sub.device_limit,
        "connection_state": session.status.upper() if session else "NOT_CONNECTED",
        "telemetry_available": session is not None,
    }


def payment_out(payment: Payment, lang: str) -> dict:
    ledger = payment.ledger if isinstance(payment.ledger, dict) else {}
    return {
        "id": payment.id,
        "provider": payment.provider,
        "base_xaf": ledger.get("base_xaf", payment.amount_xaf + payment.discount_xaf),
        "amount_xaf": payment.amount_xaf,
        "currency": ledger.get("currency", "XAF"),
        "amount_label": (f"¥{payment.amount_xaf:,}" if ledger.get("currency") == "CNY"
                         else f"{payment.amount_xaf:,} FCFA"),
        "discount_xaf": payment.discount_xaf,
        "bulk_discount_xaf": ledger.get("bulk_discount_xaf", 0),
        "promo_discount_xaf": ledger.get("promo_discount_xaf", 0),
        "points_discount_xaf": ledger.get("points_discount_xaf", 0),
        "friday_discount_xaf": ledger.get("friday_discount_xaf", 0),
        "margin_cap_percent": ledger.get("margin_cap_percent"),
        "status": payment.status,
        "phone": payment.phone,
        "created_at": payment.created_at.isoformat(),
        "confirmed_at": payment.confirmed_at.isoformat() if payment.confirmed_at else None,
        "reference": payment.provider_reference,
        "proof_status": None,
        "proof_note": None,
        "message": t("payment_pending" if payment.status == "PENDING" else "payment_confirmed", lang),
    }


def settle_payment(db: Session, payment: Payment, actor: User | None, verified_by: str) -> Payment:
    if payment.status in {"SUCCESSFUL", "REFUNDED"}:
        return payment
    package = db.get(Package, payment.package_id)
    if not package:
        fail_from_system("package_unavailable", 400)
    user = db.get(User, payment.user_id)

    sub = active_subscription(db, user.id)
    # Custom plans carry their chosen length/volume in the payment ledger.
    custom = payment.ledger.get("custom") if isinstance(payment.ledger, dict) else None
    hours = int(custom["hours"]) if custom and custom.get("hours") else max(1, effective_hours(package))
    unlimited = bool(custom.get("unlimited")) if custom else bool(package.unlimited)
    data_gb = 0 if unlimited else (int(custom["data_gb"]) if custom and custom.get("data_gb") else package.data_gb)
    device_limit = int(custom["device_limit"]) if custom and custom.get("device_limit") else package.device_limit
    duration_kw = {"hours": hours}
    if sub and sub.package_id == package.id:
        base = max(now(), as_utc(sub.expires_at))
        sub.expires_at = base + timedelta(**duration_kw)
        if unlimited:
            sub.unlimited = True
            sub.data_total_gb = 0
        else:
            sub.unlimited = False
            sub.data_total_gb += data_gb
        sub.device_limit = device_limit
        sub.status = "active"
    else:
        sub = Subscription(
            user_id=user.id,
            package_id=package.id,
            data_total_gb=data_gb,
            data_used_gb=0.0,
            unlimited=unlimited,
            starts_at=now(),
            expires_at=now() + timedelta(**duration_kw),
            device_limit=device_limit,
            status="active",
        )
        db.add(sub)
        db.flush()

    payment.status = "SUCCESSFUL"
    payment.confirmed_at = now()
    payment.confirmed_by = verified_by
    payment.subscription_id = sub.id
    reward = loyalty.first_deposit_reward(db, payment)
    payment.ledger = {
        **payment.ledger,
        "referral_points": reward,
        "settlement": {"verified_by": verified_by, "at": now().isoformat(), "amount_xaf": payment.amount_xaf},
    }
    db.commit()

    notifications.queue_notification(
        db, user, "whatsapp", "receipt",
        {"amount": payment.amount_xaf, "package": package.name_fr, "payment": payment.id},
    )
    notifications.queue_notification(
        db, user, "whatsapp", "activation",
        {"package": package.name_fr, "expiry": sub.expires_at.strftime("%d/%m/%Y")},
    )
    audit(db, actor, "payment_settled", f"payment:{payment.id}", {"verified_by": verified_by})
    return payment


def fail_from_system(key: str, code: int) -> None:
    raise HTTPException(status_code=code, detail=t(key, settings.default_language))


def require_node_token(request: Request) -> None:
    if not settings.vpn_node_api_token or request.headers.get("x-node-token") != settings.vpn_node_api_token:
        raise HTTPException(status_code=403, detail="forbidden")


# ---------- public ----------


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "app_env": settings.app_env, "time": now().isoformat()}


@app.get("/settings")
def public_settings(request: Request) -> dict:
    db = next(get_db())
    try:
        region_id = request_region(request)
        profile = region_profile(db, region_id)
        lang = language(request)
        whatsapp = db.get(SystemSetting, "whatsapp_number")
        value = whatsapp.value.get("value", "") if whatsapp else ""
        whatsapp2 = db.get(SystemSetting, "whatsapp_number_2")
        value2 = whatsapp2.value.get("value", "") if whatsapp2 else ""
        deposit = db.get(SystemSetting, "deposit_numbers")
        deposit_value = deposit.value if deposit else {}
        bulk_rule = bulk_discount_rule(db)
    finally:
        db.close()
    support = dict(profile.get("support") or {})
    if region_id == "cm":
        support["whatsapp"] = value or settings.whatsapp_number
        support["whatsapp_2"] = value2 or settings.whatsapp_number_2
    terms = profile.get("terms") or {}
    pricing_note = profile.get("pricing_note") or {}
    return {
        "brand": "LOWEVPN 中国" if region_id == "cn" else "LOWEVPN CAMEROON",
        "country": profile["country"],
        "region": region_id,
        "region_label": profile["label"].get(lang, profile["label"].get("en", region_id)),
        "currency": profile["currency"],
        "currency_label": profile["currency_label"],
        "languages": profile["languages"],
        "default_language": profile["default_language"],
        "dial_code": profile["dial_code"],
        "phone_placeholder": profile["phone_placeholder"],
        "server_region": profile["server_region"],
        "server_label": profile["server_label"].get(lang, profile["server_label"].get("en", "")),
        "terms": terms.get(lang) or terms.get("en") or terms.get("zh") or "",
        "pricing_note": pricing_note.get(lang) or pricing_note.get("en") or "",
        "payments_enabled": bool(profile.get("payments_enabled")),
        "payment_methods": profile.get("payments") or [],
        "support": support,
        "whatsapp_number": value or settings.whatsapp_number or None,
        "whatsapp_number_2": value2 or settings.whatsapp_number_2 or None,
        "vpn_mode": settings.vpn_mode,
        "dev_mode": settings.is_local,
        "dev_otp": settings.expose_dev_otp,
        "bulk_discount": {k: bulk_rule[k] for k in ("min_xaf", "percent", "enabled")},
        "deposit_numbers": {k: deposit_value.get(k, "") for k in ("mtn_momo", "orange_money", "note")},
        "proof_required": True,
        "payments": available_providers(settings) if region_id == "cm" else (["manual"] if profile.get("payments_enabled") else []),
        "qr_codes": ({
            "wechat": "/qr/wechat.png",
            "alipay": "/qr/alipay.png",
        } if region_id == "cn" else {}),
    }


@app.get("/packages")
def list_packages(request: Request, db: Session = Depends(get_db)) -> list[dict]:
    region_id = request_region(request)
    lang = language(request)
    if region_id == "cn":
        profile = region_profile(db, region_id)
        enabled = bool(profile.get("payments_enabled"))
        ids = {
            p.slug: p.id for p in db.scalars(
                select(Package).where(Package.slug.like("cn-%"))
            ).all()
        }
        return [
            cn_package_out(item, lang, enabled, ids.get(item["slug"], 0))
            for item in cn_catalogue()
            if item.get("active", True)
        ]
    items = db.scalars(select(Package).where(Package.active.is_(True))).all()
    items = [p for p in items if not p.slug.startswith("cn-")]
    # Sort by real length (5 h before 1 day), then by data/price within a length.
    items = sorted(items, key=lambda p: (effective_hours(p), p.data_gb, p.price_xaf))
    return [package_out(item, lang, db) for item in items]


@app.get("/promotions/friday")
def friday_promotion() -> dict:
    """Friday-only rotating offer. The same offer is enforced at purchase."""
    return promo_module.friday_offer()


@app.get("/points/me")
def my_points(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    cfg = loyalty.points_config(db)
    code = loyalty.ensure_code(db, user)
    rows = db.scalars(
        select(LowePointsLedger).where(LowePointsLedger.user_id == user.id)
        .order_by(LowePointsLedger.id.desc()).limit(20)
    ).all()
    return {
        "balance": loyalty.balance(db, user.id),
        "value_xaf": loyalty.balance(db, user.id) * cfg["xaf_per_point"],
        "referral_code": code,
        "referred_by": bool(user.referred_by_id),
        "referred_sales": loyalty.referred_sales(db, user.id),
        "can_withdraw": loyalty.withdrawable(db, user.id),
        "config": cfg,
        "ledger": [
            {"points": r.points, "reason": r.reason, "created_at": r.created_at.isoformat()}
            for r in rows
        ],
    }


@app.post("/referral/apply")
def apply_referral(body: ReferralApplyIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    ok = loyalty.apply_referral(db, user, body.code)
    if not ok:
        fail_from_system("referral_invalid", 400)
    return {"applied": True, "referral_code": loyalty.ensure_code(db, user)}


@app.get("/community/tasks")
def community_tasks(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    """Optional missions. Nothing here is required to use LoweVPN."""
    code = loyalty.ensure_code(db, user)
    references = db.scalars(
        select(LowePointsLedger.reference).where(
            LowePointsLedger.user_id == user.id,
            LowePointsLedger.reference.like("community:%"),
        )
    ).all()
    claimed = {value.split(":")[1] for value in references if value and ":" in value}
    return community.tasks_for(language(request), claimed, code)


@app.post("/community/tasks/{task_id}/claim")
def claim_community_task(
    task_id: str, body: CommunityClaimIn,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> dict:
    task = community.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="community_task_not_found")
    reference = f"community:{task_id}:{user.id}"
    already = db.scalar(
        select(LowePointsLedger.id).where(
            LowePointsLedger.user_id == user.id,
            LowePointsLedger.reference == reference,
        )
    )
    if already:
        raise HTTPException(status_code=409, detail="community_task_already_claimed")
    balance = loyalty.add_points(db, user.id, task["points"], "community_task", reference)
    audit(db, user, "community_task_claimed", task_id, {"note": body.note[:300]})
    return {"claimed": True, "points": task["points"], "balance": balance}


@app.post("/feedback")
def submit_feedback(
    body: FeedbackIn, db: Session = Depends(get_db), user: User = Depends(current_user),
) -> dict:
    """A non-blocking 5-star/speed prompt. Rewarded once per account."""
    reference = f"feedback:{user.id}"
    already = db.scalar(
        select(LowePointsLedger.id).where(
            LowePointsLedger.user_id == user.id,
            LowePointsLedger.reference == reference,
        )
    )
    if already:
        raise HTTPException(status_code=409, detail="feedback_already_recorded")
    balance = loyalty.add_points(db, user.id, 5, "feedback", reference)
    audit(db, user, "feedback_submitted", f"user:{user.id}", {
        "stars": body.stars,
        "speed_ok": body.speed_ok,
        "comment": body.comment[:500],
    })
    return {"recorded": True, "points": 5, "balance": balance}


@app.post("/points/withdraw")
def withdraw_points(
    body: WithdrawIn, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    cfg = loyalty.points_config(db)
    if body.amount_xaf % cfg["min_withdrawal_xaf"] != 0:
        fail_from_system("invalid_withdrawal_amount", 400)
    if not loyalty.withdrawable(db, user.id):
        fail_from_system("withdrawal_not_ready", 403)
    points = int(body.amount_xaf // cfg["xaf_per_point"])
    if points <= 0 or loyalty.balance(db, user.id) < points:
        fail_from_system("insufficient_points", 400)
    loyalty.add_points(db, user.id, -points, "withdrawal", f"amount:{body.amount_xaf}")
    row = PointWithdrawal(user_id=user.id, points=points, amount_xaf=body.amount_xaf)
    db.add(row)
    db.commit()
    audit(db, user, "points_withdrawal_requested", f"withdrawal:{row.id}", {"amount_xaf": body.amount_xaf})
    return {"id": row.id, "points": points, "amount_xaf": body.amount_xaf, "status": row.status}


@app.get("/admin/withdrawals")
def admin_withdrawals(db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> list[dict]:
    rows = db.scalars(select(PointWithdrawal).order_by(PointWithdrawal.id.desc())).all()
    return [{
        "id": r.id, "user_id": r.user_id, "points": r.points,
        "amount_xaf": r.amount_xaf, "status": r.status,
        "note": r.note, "created_at": r.created_at.isoformat(),
    } for r in rows]


@app.post("/admin/withdrawals/{withdrawal_id}/decide")
def decide_withdrawal(
    withdrawal_id: int, body: WithdrawalDecisionIn,
    db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "finance")),
) -> dict:
    row = db.get(PointWithdrawal, withdrawal_id)
    if not row:
        raise HTTPException(status_code=404, detail="not_found")
    if row.status != "PENDING" or body.status not in {"PAID", "REJECTED"}:
        raise HTTPException(status_code=400, detail="invalid_decision")
    row.status = body.status
    row.note = body.note
    row.processed_at = now()
    if body.status == "REJECTED":
        loyalty.add_points(db, row.user_id, row.points, "withdrawal_rejected", f"withdrawal:{row.id}")
    db.commit()
    audit(db, actor, "withdrawal_decided", f"withdrawal:{row.id}", {"status": body.status})
    return {"id": row.id, "status": row.status}


@app.get("/pricing-rules")
def pricing_rules(db: Session = Depends(get_db)) -> dict:
    """Transparent rates used by the custom-plan builder. No auth required."""
    return custom_pricing(db)


@app.post("/packages/quote")
def package_quote(body: CustomPlanIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Price a custom plan before purchase. No auth required, no side effects."""
    lang = language(request)
    rules = custom_pricing(db)
    if body.hours > rules["max_hours"] or body.device_limit > rules["max_devices"]:
        raise HTTPException(status_code=400, detail="custom_plan_invalid")
    if not body.unlimited and body.data_gb > rules["max_gb"]:
        raise HTTPException(status_code=400, detail="custom_plan_invalid")
    price = quote_price(body.hours, body.data_gb, rules, body.unlimited)
    discount = bulk_discount_xaf(price, bulk_discount_rule(db))
    final_price = price - discount
    return {
        "hours": body.hours,
        "data_gb": body.data_gb,
        "unlimited": body.unlimited,
        "data_label": data_label(body.data_gb, body.unlimited, lang),
        "device_limit": body.device_limit,
        "price_xaf": price,
        "price_label": f"{price:,} FCFA",
        "discount_xaf": discount,
        "final_price_xaf": final_price,
        "final_price_label": f"{final_price:,} FCFA",
        "duration_label": human_duration(body.hours, lang),
        "rules": rules,
    }


# ---------- auth ----------


def create_otp(db: Session, identifier: str) -> str:
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        OtpCode(
            identifier=identifier,
            code_hash=hashlib.sha256(code.encode()).hexdigest(),
            expires_at=now() + timedelta(minutes=10),
        )
    )
    db.commit()
    return code


def normalize_email(value: str) -> str:
    email = re.sub(r"\s+", "", value.strip()).lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("invalid_email")
    return email


def approval_token(payment_id: int) -> str:
    """Signed, expiring capability for a one-click confirmation from email."""
    return jwt.encode(
        {
            "purpose": "payment_approval",
            "payment_id": payment_id,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=3),
            "iat": datetime.now(timezone.utc),
        },
        settings.secret_key,
        algorithm="HS256",
    )


def approval_url(payment_id: int) -> str:
    """Public one-click URL. Vite/nginx proxy the API under /api."""
    base = settings.public_base_url.rstrip("/")
    if not base.endswith("/api"):
        base += "/api"
    return f"{base}/admin/payments/approve/{approval_token(payment_id)}"


def issue_approval_link(db: Session, payment: Payment, request: Request) -> tuple[str, dict | None]:
    """Send the owner a fresh 3-minute link once per proof, or resend on demand."""
    ledger = payment.ledger if isinstance(payment.ledger, dict) else {}
    if ledger.get("approval_cancelled"):
        raise HTTPException(status_code=409, detail="approval_cancelled")
    url = approval_url(payment.id)
    to = (settings.admin_notification_email or settings.admin_email or "").strip().lower()
    receipt = None
    if to:
        receipt = emailer.queue_email(
            db, None, to, "payment_approval",
            emailer.approval_body(
                payment.id, payment.amount_xaf, url, language(request), request_region(request),
                "CNY" if ledger.get("currency") == "CNY" else "FCFA",
            ),
            region=request_region(request), language=language(request),
            payment_id=payment.id, url=url,
        )
    payment.ledger = {
        **ledger,
        "approval_url": url,
        "approval_sent_at": now().isoformat(),
    }
    db.commit()
    return url, receipt


def consume_otp(db: Session, identifier: str, code: str) -> bool:
    otp = db.scalar(
        select(OtpCode)
        .where(
            OtpCode.identifier == identifier,
            OtpCode.used.is_(False),
            OtpCode.expires_at > now(),
        )
        .order_by(OtpCode.expires_at.desc())
    )
    if not otp or otp.code_hash != hashlib.sha256(code.encode()).hexdigest():
        return False
    otp.used = True
    db.commit()
    return True


@app.post("/auth/register")
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        phone = normalize_phone(body.phone)
    except ValueError:
        fail(request, "invalid_cameroon_phone")
    if db.scalar(select(User).where(User.phone == phone)):
        raise HTTPException(status_code=409, detail="phone_already_registered")

    # New signup: name + number + email, no password chosen by the customer.
    # The verification code is delivered by email only. A supplied password is
    # honoured only for legacy callers, otherwise a random one is generated.
    email = None
    if body.email:
        try:
            email = normalize_email(body.email)
        except ValueError:
            fail(request, "invalid_email")
        if db.scalar(select(User).where(User.email == email)):
            raise HTTPException(status_code=409, detail="email_already_registered")

    user = User(
        phone=phone,
        email=email,
        full_name=(body.full_name or "").strip(),
        password_hash=hash_password(body.password or secrets.token_urlsafe(24)),
        role="customer",
        is_verified=False,
    )
    db.add(user)
    db.flush()
    loyalty.ensure_code(db, user)
    loyalty.apply_referral(db, user, body.referral_code)

    if email:
        code = create_otp(db, email)
        receipt = emailer.queue_email(
            db, user, email, "verification_code",
            emailer.otp_body(code, language(request), request_region(request)),
            region=request_region(request), language=language(request), email=email,
        )
        delivery = receipt["status"]
    else:
        code = create_otp(db, phone)
        delivery = None
    db.commit()
    result = {
        "user_id": user.id, "phone": phone, "email": email,
        "verification_required": True, "email_delivery": delivery,
    }
    if settings.expose_dev_otp:
        result["dev_otp"] = code
    return result


@app.post("/auth/request-otp")
def request_otp(body: OtpRequestIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Send a reset code to an email address (never claim an SMS was sent)."""
    identifier = body.identifier.strip()
    delivery = None
    if "@" in identifier:
        try:
            identifier = normalize_email(identifier)
        except ValueError:
            fail(request, "invalid_email")
        user = db.scalar(select(User).where(User.email == identifier))
        code = create_otp(db, identifier)
        receipt = emailer.queue_email(
            db, user, identifier, "verification_code",
            emailer.otp_body(code, language(request), request_region(request)),
            region=request_region(request), language=language(request), email=identifier,
        )
        delivery = receipt["status"]
    else:
        try:
            identifier = normalize_phone(identifier)
        except ValueError:
            fail(request, "invalid_cameroon_phone")
        code = create_otp(db, identifier)
        # No SMS provider is configured. Return an honest status instead of
        # telling the customer a code was delivered when it was not.
        delivery = "sms_not_configured"
    result = {"sent": delivery == "sent", "email_delivery": delivery}
    if settings.expose_dev_otp:
        result["dev_otp"] = code
    return result


@app.post("/auth/verify-otp")
def verify_otp(body: OtpVerifyIn, request: Request, db: Session = Depends(get_db)) -> dict:
    identifier = body.identifier.strip()
    try:
        identifier = normalize_phone(identifier)
    except ValueError:
        pass
    if not consume_otp(db, identifier, body.code):
        fail(request, "otp_invalid")
    if "@" in identifier:
        user = db.scalar(select(User).where(User.email == identifier))
    else:
        user = db.scalar(select(User).where(User.phone == identifier))
    if user:
        user.is_verified = True
    db.commit()
    return {"verified": True}


@app.post("/auth/reset-password")
def reset_password(body: ResetPasswordIn, request: Request, db: Session = Depends(get_db)) -> dict:
    identifier = body.identifier.strip()
    try:
        identifier = normalize_phone(identifier)
    except ValueError:
        if "@" not in identifier:
            fail(request, "invalid_cameroon_phone")
    if not consume_otp(db, identifier, body.code):
        fail(request, "otp_invalid")
    user = db.scalar(
        select(User).where(User.phone == identifier)
        if "@" not in identifier else select(User).where(User.email == identifier)
    )
    if not user:
        raise HTTPException(status_code=404, detail="not_found")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    notifications.queue_notification(db, user, "whatsapp", "reset", {"phone": user.phone})
    audit(db, user, "password_reset", f"user:{user.id}")
    return {"reset": True}


@app.post("/auth/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)) -> dict:
    raw_identifier = body.phone.strip()
    identifier = raw_identifier if "@" in raw_identifier else re.sub(r"[\s().-]", "", raw_identifier)
    user = None
    if "@" in identifier:
        # Owner and staff log in with email + password. Customers use email OTP.
        user = db.scalar(select(User).where(User.email == identifier.lower()))
        if not user:
            fail(request, "invalid_credentials", 401)
    else:
        try:
            phone = normalize_phone(identifier)
        except ValueError:
            # A full name is a valid login identifier (case-insensitive, exact).
            # Names are not unique, so require the password to disambiguate.
            named = db.scalars(
                select(User).where(func.lower(User.full_name) == raw_identifier.lower())
            ).all()
            matches = [u for u in named if verify_password(body.password, u.password_hash)]
            if len(matches) == 1:
                user = matches[0]
            elif len(matches) > 1:
                fail(request, "ambiguous_name", 409)
            elif any(ch.isalpha() for ch in raw_identifier):
                # A name that matches no account (or the wrong password) is a
                # credential failure, not a malformed phone number.
                fail(request, "invalid_credentials", 401)
            else:
                # Non-Cameroon numeric identifiers are accepted only for
                # provisioned staff.
                staff = db.scalar(
                    select(User).where(User.phone == identifier, User.role.in_(STAFF_ROLES))
                )
                if not staff:
                    fail(request, "invalid_cameroon_phone")
                phone = identifier
        if user is None:
            user = db.scalar(select(User).where(User.phone == phone))
    if (not user or (user.role in STAFF_ROLES and is_retired_demo_password(body.password))
            or not verify_password(body.password, user.password_hash)):
        fail(request, "invalid_credentials", 401)
    if not user.is_verified and settings.is_local:
        user.is_verified = True
        db.commit()
    if not user.is_active:
        fail(request, "account_inactive", 403)
    if user.totp_enabled:
        if not body.totp_code:
            raise HTTPException(status_code=428, detail="totp_required")
        if not user.totp_secret or not pyotp.TOTP(user.totp_secret).verify(body.totp_code, valid_window=1):
            raise HTTPException(status_code=401, detail="totp_invalid")
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "phone": user.phone, "email": user.email,
                 "full_name": user.full_name, "role": user.role},
    }


@app.post("/auth/email/request")
def email_request_code(body: EmailRequestIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Customer sign-in starts with an email; the code is delivered by email."""
    try:
        email = normalize_email(body.email)
    except ValueError:
        fail(request, "invalid_email")
    user = db.scalar(select(User).where(User.email == email))
    code = create_otp(db, email)
    receipt = emailer.queue_email(
        db, user, email, "verification_code",
        emailer.otp_body(code, language(request), request_region(request)),
        region=request_region(request), language=language(request), email=email,
    )
    result = {
        "sent": True, "email": email, "known_account": bool(user),
        "email_delivery": receipt["status"],
    }
    if settings.expose_dev_otp:
        result["dev_otp"] = code
    return result


@app.post("/auth/email/login")
def email_login(body: EmailLoginIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Verify the email code, bind the phone once, and issue a session."""
    try:
        email = normalize_email(body.email)
    except ValueError:
        fail(request, "invalid_email")
    if not consume_otp(db, email, body.code):
        fail(request, "otp_invalid")

    user = db.scalar(select(User).where(User.email == email))
    if not user:
        if not body.phone:
            raise HTTPException(status_code=428, detail="phone_required")
        try:
            phone = normalize_phone(body.phone)
        except ValueError:
            fail(request, "invalid_cameroon_phone")
        if db.scalar(select(User).where(User.phone == phone)):
            raise HTTPException(status_code=409, detail="phone_already_registered")
        user = User(
            phone=phone,
            email=email,
            full_name=(body.full_name or "").strip(),
            password_hash=hash_password(secrets.token_urlsafe(24)),
            role="customer",
            is_verified=True,
            phone_bound=True,
        )
        db.add(user)
        db.flush()
        loyalty.ensure_code(db, user)
        loyalty.apply_referral(db, user, body.referral_code)
    else:
        user.is_verified = True
        if not user.phone_bound and body.phone:
            try:
                phone = normalize_phone(body.phone)
            except ValueError:
                fail(request, "invalid_cameroon_phone")
            if db.scalar(select(User).where(User.phone == phone, User.id != user.id)):
                raise HTTPException(status_code=409, detail="phone_already_registered")
            user.phone = phone
            user.phone_bound = True
    # Do not persist a verified account that never supplied a phone number.
    if not user.phone_bound:
        db.rollback()
        raise HTTPException(status_code=428, detail="phone_required")
    db.commit()
    if not user.is_active:
        fail(request, "account_inactive", 403)
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "phone": user.phone, "email": user.email,
                 "full_name": user.full_name, "role": user.role},
    }


@app.post("/me/bind-phone")
def bind_phone(body: BindPhoneIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    """Bind one Cameroon phone to the signed-in email account, once."""
    if user.phone_bound and user.phone:
        raise HTTPException(status_code=409, detail="phone_already_bound")
    try:
        phone = normalize_phone(body.phone)
    except ValueError:
        fail(request, "invalid_cameroon_phone")
    existing = db.scalar(select(User).where(User.phone == phone, User.id != user.id))
    if existing:
        raise HTTPException(status_code=409, detail="phone_already_registered")
    user.phone = phone
    user.phone_bound = True
    user.is_verified = True
    db.commit()
    audit(db, user, "phone_bound", f"user:{user.id}", {"phone": phone})
    return {"phone": phone, "phone_bound": True}


@app.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return {
        "id": user.id, "phone": user.phone, "email": user.email, "full_name": user.full_name,
        "role": user.role, "is_verified": user.is_verified, "totp_enabled": user.totp_enabled,
    }


@app.patch("/me")
def update_me(body: ProfileUpdateIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    for field in ("full_name", "email"):
        value = getattr(body, field)
        if value is not None:
            setattr(user, field, value or None if field == "email" else value)
    db.commit()
    audit(db, user, "profile_updated", f"user:{user.id}")
    return {"updated": True}


@app.post("/me/password")
def change_password(body: PasswordChangeIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="invalid_credentials")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    audit(db, user, "password_changed", f"user:{user.id}")
    return {"updated": True}


@app.post("/me/totp/setup")
def totp_setup(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    secret = pyotp.random_base32()
    user.totp_secret = secret
    user.totp_enabled = False
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.phone, issuer_name="LOWEVPN CAMEROON")
    return {"secret": secret, "uri": uri}


@app.post("/me/totp/enable")
def totp_enable(body: TotpIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    if not user.totp_secret or not pyotp.TOTP(user.totp_secret).verify(body.code, valid_window=1):
        raise HTTPException(status_code=400, detail="totp_invalid")
    user.totp_enabled = True
    db.commit()
    audit(db, user, "totp_enabled", f"user:{user.id}")
    return {"enabled": True}


@app.post("/me/totp/disable")
def totp_disable(body: TotpIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    if not user.totp_secret or not pyotp.TOTP(user.totp_secret).verify(body.code, valid_window=1):
        raise HTTPException(status_code=400, detail="totp_invalid")
    user.totp_enabled = False
    user.totp_secret = None
    db.commit()
    audit(db, user, "totp_disabled", f"user:{user.id}")
    return {"enabled": False}


# ---------- customer ----------


@app.get("/dashboard")
def dashboard(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    sub = active_subscription(db, user.id)
    payments = db.scalars(
        select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc()).limit(5)
    ).all()
    devices = db.scalars(select(Device).where(Device.user_id == user.id, Device.active.is_(True))).all()
    vpn_accounts = db.scalars(
        select(VpnAccount).where(VpnAccount.user_id == user.id).order_by(VpnAccount.created_at.desc()).limit(1)
    ).all()
    return {
        "user": {"full_name": user.full_name or user.phone, "phone": user.phone},
        "subscription": subscription_out(db, sub, language(request)),
        "recent_payments": [payment_out(p, language(request)) for p in payments],
        "devices": [{"id": d.id, "label": d.label, "last_seen": d.last_seen.isoformat() if d.last_seen else None} for d in devices],
        "vpn_config_available": bool(vpn_accounts and vpn_accounts[0].config_text),
        "vpn_config_id": vpn_accounts[0].id if vpn_accounts else None,
    }


@app.get("/subscriptions")
def subscriptions(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    items = db.scalars(
        select(Subscription).where(Subscription.user_id == user.id).order_by(Subscription.starts_at.desc())
    ).all()
    return [subscription_out(db, s, language(request)) or {} for s in items]


@app.get("/vpn/status")
def vpn_status(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    session = db.scalar(
        select(ConnectionSession).where(ConnectionSession.user_id == user.id).order_by(ConnectionSession.started_at.desc())
    )
    return {
        "state": session.status.upper() if session else "NOT_CONNECTED",
        "telemetry_available": session is not None,
        "mode": settings.vpn_mode,
        "message": None if session else t("vpn_unconfigured", settings.default_language),
    }


@app.post("/vpn/provision")
def provision_vpn(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    sub = active_subscription(db, user.id)
    if not sub:
        fail(request, "package_unavailable", 403)
    device_count = db.scalar(
        select(func.count()).select_from(Device).where(Device.user_id == user.id, Device.active.is_(True))
    ) or 0
    if device_count >= sub.device_limit:
        raise HTTPException(status_code=409, detail="device_limit_reached")
    server = db.scalar(select(VpnServer).order_by(VpnServer.id)) or VpnServer(
        name="Default node", region="Configured externally", endpoint=settings.vpn_server_endpoint,
        public_key=settings.vpn_server_public_key, status=settings.vpn_mode,
    )
    try:
        result = vpn_module.get_adapter(settings).provision(settings, db, user, sub, server)
    except vpn_module.VpnUnconfigured:
        fail(request, "vpn_unconfigured", 503)
    account = VpnAccount(
        user_id=user.id,
        subscription_id=sub.id,
        server_id=server.id if server.id else None,
        public_key=result["public_key"],
        private_key=vpn_module.encrypt_secret(result["private_key"]),
        config_text=vpn_module.encrypt_secret(result["config_text"]),
        status="provisioned",
    )
    db.add(account)
    db.commit()
    audit(db, user, "vpn_provisioned", f"vpn_account:{account.id}")
    return {
        "id": account.id,
        "config_text": result["config_text"],
        "qr_payload": result["config_text"],
        "connection_state": "NOT_CONNECTED",
        "mode": result["mode"],
        "note": "Import this real WireGuard configuration into a client connected to your node. No browser connection is simulated.",
    }


@app.get("/vpn/config/{account_id}")
def vpn_config(account_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    account = db.get(VpnAccount, account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(status_code=404, detail="not_found")
    config = vpn_module.decrypt_secret(account.config_text)
    return {"config_text": config, "qr_payload": config}


@app.get("/me/vpn-public-key")
def my_vpn_public_key(db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    account = db.scalar(
        select(VpnAccount).where(VpnAccount.user_id == user.id).order_by(VpnAccount.created_at.desc())
    )
    if not account:
        raise HTTPException(status_code=404, detail="not_found")
    return {"public_key": account.public_key}


@app.get("/devices")
def list_devices(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    items = db.scalars(select(Device).where(Device.user_id == user.id)).all()
    return [{"id": d.id, "label": d.label, "public_key": d.public_key, "active": d.active} for d in items]


@app.post("/devices")
def add_device(body: DeviceIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    # Email-based accounts must bind a phone first. Legacy phone-first accounts
    # are already tied to a single number and are grandfathered in.
    if user.role == "customer" and user.email and not user.phone_bound:
        raise HTTPException(status_code=403, detail="phone_not_bound")
    sub = active_subscription(db, user.id)
    if not sub:
        raise HTTPException(status_code=403, detail="no_active_subscription")
    # One phone at a time: registering a new device replaces the active one.
    # This keeps the VPN credential tied to a single bound phone/email pair.
    previous = db.scalars(select(Device).where(Device.user_id == user.id, Device.active.is_(True))).all()
    for old in previous:
        old.active = False
        audit(db, user, "device_replaced", f"device:{old.id}", {"reason": "one_phone_at_a_time"})
    if db.scalar(select(Device).where(Device.public_key == body.public_key)):
        raise HTTPException(status_code=409, detail="device_exists")
    device = Device(user_id=user.id, public_key=body.public_key, label=body.label, last_seen=now(), active=True)
    db.add(device)
    db.commit()
    return {"id": device.id, "label": device.label, "active": device.active}


@app.delete("/devices/{device_id}")
def remove_device(device_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    device = db.get(Device, device_id)
    if not device or device.user_id != user.id:
        raise HTTPException(status_code=404, detail="not_found")
    device.active = False
    db.commit()
    audit(db, user, "device_removed", f"device:{device.id}")
    return {"removed": True}


def with_proof(db: Session, result: dict, payment_id: int) -> dict:
    proof = db.scalar(select(PaymentProof).where(PaymentProof.payment_id == payment_id))
    if proof:
        result["proof_status"] = proof.status
        result["proof_note"] = (proof.verification or {}).get("note")
        result["proof_verification"] = proof.verification
        result["proof_file"] = proof.file_name
    return result


@app.get("/payments")
def list_payments(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    items = db.scalars(select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc())).all()
    return [with_proof(db, payment_out(p, language(request)), p.id) for p in items]


@app.post("/payments/{payment_id}/proof")
def upload_proof(
    request: Request, payment_id: int, body: ProofUploadIn,
    db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    """Attach a receipt screenshot. Only image-read fields can auto-activate."""
    payment = db.get(Payment, payment_id)
    if not payment or payment.user_id != user.id:
        raise HTTPException(status_code=404, detail="not_found")
    if payment.status != "PENDING":
        raise HTTPException(status_code=409, detail="payment_already_settled")
    try:
        raw = proof_module.decode_image(body.image_base64)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    content_type, extension = proof_module.sniff_image(raw)
    existing = db.scalar(select(PaymentProof).where(PaymentProof.payment_id == payment_id))
    file_name = f"payment-{payment_id}-{uuid.uuid4().hex[:10]}.{extension}"
    upload_dir = Path(__file__).resolve().parent / "uploads" / "proofs"
    upload_dir.mkdir(parents=True, exist_ok=True)
    (upload_dir / file_name).write_bytes(raw)

    declared = {
        "amount_xaf": body.amount_xaf,
        "date_text": body.date_text,
        "reference": body.reference,
        "phone": body.phone,
    }
    deposit_row = db.get(SystemSetting, "deposit_numbers")
    deposit_value = deposit_row.value if deposit_row and isinstance(deposit_row.value, dict) else {}
    deposit_accounts = [str(deposit_value.get(k) or "") for k in ("mtn_momo", "orange_money")]

    extracted = proof_module.inspect(raw, body.file_name, declared)
    verification = proof_module.verify(payment, extracted, declared, deposit_accounts)
    record = existing or PaymentProof(
        payment_id=payment_id, user_id=user.id, file_name=file_name,
        content_type=content_type, size_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
    )
    record.file_name = file_name
    record.content_type = content_type
    record.size_bytes = len(raw)
    record.sha256 = hashlib.sha256(raw).hexdigest()
    record.extracted = extracted
    record.verification = verification
    record.status = verification["status"]
    db.add(record)
    payment.ledger = {
        **payment.ledger,
        "events": payment.ledger.get("events", []) + [
            {"event": "proof_uploaded", "at": now().isoformat(), "status": verification["status"]}
        ],
    }
    db.commit()
    audit(db, user, "payment_proof_uploaded", f"payment:{payment_id}", {"status": verification["status"]})
    # The owner gets the short-lived confirmation link immediately, not only
    # after manually opening the admin panel.
    if payment.status == "PENDING" and not verification.get("auto_verified"):
        ledger = payment.ledger if isinstance(payment.ledger, dict) else {}
        if not ledger.get("approval_sent_at"):
            try:
                issue_approval_link(db, payment, request)
            except HTTPException:
                pass

    result = {
        "payment_id": payment_id,
        "status": verification["status"],
        "extracted": {k: v for k, v in extracted.items() if k != "declared"},
        "verification": verification,
        "note": verification["note"],
        "auto_confirmed": False,
    }
    if verification["auto_verified"] and payment.status == "PENDING":
        settle_payment(db, payment, None, "auto:verified-proof")
        audit(db, None, "payment_auto_confirmed", f"payment:{payment_id}", {"proof": payment_id})
        result = with_proof(db, payment_out(payment, language(request)), payment_id)
        result["auto_confirmed"] = True
        result["verification"] = verification
        result["note"] = verification["note"]
    return result


@app.get("/payments/{payment_id}/proof")
def get_proof(payment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    payment = db.get(Payment, payment_id)
    if not payment or payment.user_id != user.id:
        raise HTTPException(status_code=404, detail="not_found")
    proof = db.scalar(select(PaymentProof).where(PaymentProof.payment_id == payment_id))
    if not proof:
        raise HTTPException(status_code=404, detail="proof_not_found")
    return {
        "payment_id": payment_id, "file_name": proof.file_name, "status": proof.status,
        "extracted": proof.extracted, "verification": proof.verification,
        "created_at": proof.created_at.isoformat(),
    }


@app.post("/payments/purchase")
def purchase(body: PurchaseIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    provider = get_provider(body.provider)
    lang = language(request)
    region_id = request_region(request)
    is_cn = region_id == "cn"
    if is_cn and not region_profile(db, region_id).get("payments_enabled"):
        fail(request, "region_payments_disabled", 403)
    if not provider or not provider.available(settings):
        fail(request, "payment_provider_disabled")
    if is_cn and body.provider != "manual":
        # QR deposits are confirmed by staff; no merchant API is claimed.
        fail(request, "payment_provider_disabled")
    package = db.get(Package, body.package_id)
    if not package or not package.active or package.slug.startswith("cn-") != is_cn:
        fail(request, "package_unavailable")
    try:
        phone = normalize_phone(body.phone)
    except ValueError:
        fail(request, "invalid_cameroon_phone")

    rules = custom_pricing(db)
    custom: dict | None = None
    if package.slug == "pass-custom":
        if body.custom_hours is None or (not body.custom_unlimited and body.custom_data_gb is None):
            fail(request, "custom_plan_incomplete", 400)
        if not (1 <= body.custom_hours <= rules["max_hours"]):
            fail(request, "custom_plan_invalid", 400)
        if not body.custom_unlimited and not (1 <= body.custom_data_gb <= rules["max_gb"]):
            fail(request, "custom_plan_invalid", 400)
        device_limit = body.custom_device_limit or 1
        if not (1 <= device_limit <= rules["max_devices"]):
            fail(request, "custom_plan_invalid", 400)
        custom = {
            "hours": body.custom_hours,
            "data_gb": 0 if body.custom_unlimited else body.custom_data_gb,
            "device_limit": device_limit,
            "unlimited": body.custom_unlimited,
        }
    elif (
        body.custom_hours is not None or body.custom_data_gb is not None
        or body.custom_unlimited or body.custom_device_limit is not None
    ):
        fail(request, "custom_plan_not_allowed", 400)

    idempotency_key = body.idempotency_key or f"{user.id}-{package.id}-{uuid.uuid4().hex}"
    existing = db.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key))
    if existing:
        return {**payment_out(existing, lang), "duplicate": True}

    base_price = quote_price(custom["hours"], custom["data_gb"], rules, custom["unlimited"]) if custom else package.price_xaf
    rule = bulk_discount_rule(db)
    # CM-only discounts: CNY QR orders stay at the published CNY price.
    bulk_discount = 0 if is_cn else bulk_discount_xaf(base_price, rule)
    promo = None
    promo_discount = 0
    points_discount = 0
    friday_discount = 0
    welcome_discount = 0
    friday_offer = {"active": False}
    cfg = loyalty.points_config(db)
    if not is_cn:
        if body.promo_code:
            promo = db.scalar(select(PromoCode).where(PromoCode.code == body.promo_code.strip().upper()))
            if (
                not promo or not promo.active
                or (promo.expires_at and as_utc(promo.expires_at) < now())
                or (promo.max_uses and promo.used_count >= promo.max_uses)
            ):
                fail(request, "promo_invalid")
            promo_discount = min(promo.discount_xaf, base_price - bulk_discount)
            promo.used_count += 1
        if body.use_points:
            points_discount = loyalty.points_discount(db, user.id, base_price)
        if body.friday_promo:
            friday_offer = promo_module.friday_offer()
            if friday_offer.get("active"):
                friday_discount = promo_module.friday_discount(base_price)
        if user.referred_by_id and not db.scalar(
            select(Payment.id).where(Payment.user_id == user.id, Payment.status == "SUCCESSFUL")
        ):
            welcome_discount = int(base_price * cfg["welcome_percent"] / 100)

        # Keep a real margin: all stacked discounts together cannot exceed the
        # configured share. Promo codes and volume discounts are honoured first;
        # discretionary loyalty/promo extras are trimmed before them.
        cap = int(base_price * cfg["max_total_discount_percent"] / 100)
        total = bulk_discount + promo_discount + points_discount + friday_discount + welcome_discount
        if total > cap:
            excess = total - cap
            cut = min(excess, points_discount); points_discount -= cut; excess -= cut
            cut = min(excess, friday_discount); friday_discount -= cut; excess -= cut
            cut = min(excess, welcome_discount); welcome_discount -= cut; excess -= cut
            cut = min(excess, promo_discount); promo_discount -= cut; excess -= cut
            cut = min(excess, bulk_discount); bulk_discount -= cut

    discount = bulk_discount + promo_discount + points_discount + friday_discount + welcome_discount
    points_spent = int(points_discount // cfg["xaf_per_point"])
    if points_spent:
        loyalty.add_points(db, user.id, -points_spent, "package_discount", idempotency_key)

    ledger = {
        "events": [{"event": "created", "at": now().isoformat()}],
        "currency": "CNY" if is_cn else "XAF",
        "base_xaf": base_price,
        "discount_xaf": discount,
        "bulk_discount_xaf": bulk_discount,
        "promo_discount_xaf": promo_discount,
        "points_discount_xaf": points_discount,
        "friday_discount_xaf": friday_discount,
        "welcome_discount_xaf": welcome_discount,
        "points_spent": points_spent,
        "margin_cap_percent": cfg["max_total_discount_percent"],
        "friday_offer": friday_offer.get("id"),
        "bulk_rule": {"min_xaf": rule["min_xaf"], "percent": rule["percent"]},
    }
    if custom:
        ledger["custom"] = custom
    payment = Payment(
        user_id=user.id,
        package_id=package.id,
        provider=body.provider,
        provider_reference="",
        idempotency_key=idempotency_key,
        amount_xaf=base_price - discount,
        discount_xaf=discount,
        promo_code_id=promo.id if promo else None,
        phone=phone,
        status="PENDING",
        ledger=ledger,
    )
    db.add(payment)
    db.flush()
    result = provider.initiate(settings, db, payment, phone)
    payment.provider_reference = result.provider_reference
    payment.ledger = {
        **payment.ledger,
        "events": payment.ledger.get("events", []) + [{"event": "initiated", "at": now().isoformat(), "detail": result.detail or {}}],
    }
    db.commit()
    audit(db, user, "payment_initiated", f"payment:{payment.id}", {"provider": body.provider})
    return {
        **payment_out(payment, lang),
        "checkout_url": result.checkout_url,
        "instructions": result.instructions,
        "provider_detail": result.detail,
    }


@app.post("/payments/webhook/{provider_name}")
async def payment_webhook(provider_name: str, request: Request, db: Session = Depends(get_db)) -> dict:
    provider = get_provider(provider_name)
    if not provider or not provider.available(settings):
        raise HTTPException(status_code=404, detail="provider_not_found")
    raw = (await request.body()).decode("utf-8", errors="replace")
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    payload["_raw"] = raw
    reference = (
        payload.get("provider_reference")
        or payload.get("reference")
        or payload.get("order_id")
        or payload.get("externalId")
        or request.headers.get("x-reference-id")
    )
    payment = None
    if reference:
        payment = db.scalar(select(Payment).where(Payment.provider_reference == reference))
    if not payment:
        return {"received": True, "matched": False}
    if provider.verify(settings, db, payment, payload, dict(request.headers)):
        settle_payment(db, payment, None, f"webhook:{provider_name}")
    return {"received": True, "matched": True, "status": payment.status}


@app.get("/payments/return")
def payment_return(order: str | None = None) -> dict:
    return {
        "display_only": True,
        "message": "Return URLs are never proof of payment. The authoritative status is checked server-side.",
        "order": order,
    }


# ---------- support ----------


def ticket_out(db: Session, ticket: SupportTicket, with_messages: bool = False) -> dict:
    result = {
        "id": ticket.id, "subject": ticket.subject, "category": ticket.category,
        "status": ticket.status, "created_at": ticket.created_at.isoformat(),
        "updated_at": ticket.updated_at.isoformat(),
    }
    if with_messages:
        messages = db.scalars(
            select(SupportMessage).where(SupportMessage.ticket_id == ticket.id).order_by(SupportMessage.created_at)
        ).all()
        result["messages"] = [
            {"id": m.id, "author_role": m.author_role, "body": m.body, "created_at": m.created_at.isoformat()}
            for m in messages
        ]
    return result


@app.post("/support/chat")
def support_chat(
    body: ChatIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    """Grounded assistant. Without a configured model it says so and never guesses."""
    lang = language(request)
    result = ai_bot.answer(settings, body.message, lang)
    audit(db, user, "ai_support_chat", detail={"status": result["status"], "lang": lang})
    return result


@app.post("/support/tickets")
def create_ticket(body: TicketIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    ticket = SupportTicket(user_id=user.id, subject=body.subject, category=body.category)
    db.add(ticket)
    db.flush()
    db.add(SupportMessage(ticket_id=ticket.id, author_id=user.id, author_role=user.role, body=body.body))
    db.commit()
    audit(db, user, "ticket_created", f"ticket:{ticket.id}")
    return ticket_out(db, ticket, True)


@app.get("/support/tickets")
def list_tickets(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    items = db.scalars(
        select(SupportTicket).where(SupportTicket.user_id == user.id).order_by(SupportTicket.updated_at.desc())
    ).all()
    return [ticket_out(db, item) for item in items]


@app.get("/support/tickets/{ticket_id}")
def get_ticket(ticket_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket or (ticket.user_id != user.id and user.role not in STAFF_ROLES):
        raise HTTPException(status_code=404, detail="not_found")
    return ticket_out(db, ticket, True)


@app.post("/support/tickets/{ticket_id}/reply")
def reply_ticket(ticket_id: int, body: TicketReplyIn, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket or (ticket.user_id != user.id and user.role not in STAFF_ROLES):
        raise HTTPException(status_code=404, detail="not_found")
    if ticket.status == "closed" and user.role == "customer":
        raise HTTPException(status_code=409, detail="ticket_closed")
    db.add(SupportMessage(ticket_id=ticket.id, author_id=user.id, author_role=user.role, body=body.body))
    ticket.status = body.status or ("open" if user.role == "customer" else "answered")
    ticket.updated_at = now()
    db.commit()
    customer = db.get(User, ticket.user_id)
    if user.role != "customer" and customer:
        notifications.queue_notification(
            db, customer, "whatsapp", "support",
            {"ticket": ticket.id, "subject": ticket.subject},
        )
    audit(db, user, "ticket_replied", f"ticket:{ticket.id}")
    return ticket_out(db, ticket, True)


# ---------- admin ----------


@app.get("/admin/overview")
def admin_overview(db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> dict:
    customers = db.scalar(select(func.count()).select_from(User).where(User.role == "customer")) or 0
    active_subs = db.scalar(select(func.count()).select_from(Subscription).where(Subscription.status == "active")) or 0
    successful = db.scalars(select(Payment).where(Payment.status == "SUCCESSFUL")).all()
    pending = db.scalar(select(func.count()).select_from(Payment).where(Payment.status == "PENDING")) or 0
    failed = db.scalar(select(func.count()).select_from(Payment).where(Payment.status.in_(["FAILED", "REFUNDED"]))) or 0
    data_sold = db.scalar(select(func.coalesce(func.sum(Subscription.data_total_gb), 0))) or 0
    bandwidth = db.scalar(select(func.coalesce(func.sum(TrafficUsage.bytes_in + TrafficUsage.bytes_out), 0))) or 0
    servers = db.scalar(select(func.count()).select_from(VpnServer)) or 0
    today = now().date()
    monthly = sum(p.amount_xaf for p in successful if p.confirmed_at and p.confirmed_at.date().month == today.month and p.confirmed_at.date().year == today.year)
    daily = sum(p.amount_xaf for p in successful if p.confirmed_at and p.confirmed_at.date() == today)
    return {
        "customers": customers,
        "active_subscriptions": active_subs,
        "data_sold_gb": data_sold,
        "bandwidth_bytes": bandwidth,
        "daily_revenue_xaf": daily,
        "monthly_revenue_xaf": monthly,
        "successful_transactions": len(successful),
        "failed_transactions": failed,
        "pending_payments": pending,
        "active_vpn_servers": servers,
        "server_health": "no telemetry" if servers == 0 else "see server list",
    }


@app.get("/admin/customers")
def admin_customers(request: Request, db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> list[dict]:
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    result = []
    for user in users:
        sub = active_subscription(db, user.id)
        result.append({
            "id": user.id, "phone": user.phone, "email": user.email, "full_name": user.full_name,
            "role": user.role, "is_active": user.is_active, "is_verified": user.is_verified,
            "subscription": subscription_out(db, sub, language(request)),
        })
    return result


@app.patch("/admin/customers/{user_id}")
def admin_update_customer(user_id: int, body: CustomerUpdateIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="not_found")
    for field in ["full_name", "email", "is_active", "role"]:
        value = getattr(body, field)
        if value is not None:
            setattr(user, field, value)
    db.commit()
    audit(db, actor, "customer_updated", f"user:{user.id}", body.model_dump())
    return {"updated": True}


@app.post("/admin/customers/{user_id}/assign-package")
def admin_assign_package(request: Request, user_id: int, body: AssignPackageIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> dict:
    user = db.get(User, user_id)
    package = db.get(Package, body.package_id)
    if not user or not package:
        raise HTTPException(status_code=404, detail="not_found")
    sub = active_subscription(db, user.id)
    added_hours = body.extend_hours if body.extend_hours is not None else (
        body.extend_days * 24 if body.extend_days is not None else effective_hours(package)
    )
    unlimited = bool(package.unlimited)
    added_gb = 0 if unlimited else (body.add_gb if body.add_gb is not None else package.data_gb)
    if sub:
        sub.expires_at = max(now(), as_utc(sub.expires_at)) + timedelta(hours=added_hours)
        sub.unlimited = unlimited
        sub.data_total_gb = 0 if unlimited else sub.data_total_gb + added_gb
    else:
        sub = Subscription(
            user_id=user.id, package_id=package.id, data_total_gb=added_gb,
            unlimited=unlimited,
            expires_at=now() + timedelta(hours=added_hours),
            device_limit=package.device_limit,
        )
        db.add(sub)
        db.flush()
    db.commit()
    audit(db, actor, "package_assigned", f"user:{user.id}", {"package_id": package.id})
    return subscription_out(db, sub, language(request)) or {}


@app.get("/admin/packages")
def admin_packages(request: Request, db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> list[dict]:
    items = db.scalars(select(Package).order_by(Package.data_gb)).all()
    lang = language(request)
    return [package_out(p, lang, db) | {"name_en": p.name_en, "description_en": p.description_en} for p in items]


@app.post("/admin/packages")
def admin_create_package(request: Request, body: PackageIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> dict:
    if db.scalar(select(Package).where(Package.slug == body.slug)):
        raise HTTPException(status_code=409, detail="slug_exists")
    package = Package(**body.model_dump())
    db.add(package)
    db.commit()
    audit(db, actor, "package_created", f"package:{package.id}", body.model_dump())
    return package_out(package, language(request), db)


@app.patch("/admin/packages/{package_id}")
def admin_update_package(request: Request, package_id: int, body: PackageUpdateIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> dict:
    package = db.get(Package, package_id)
    if not package:
        raise HTTPException(status_code=404, detail="not_found")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(package, key, value)
    db.commit()
    audit(db, actor, "package_updated", f"package:{package.id}", body.model_dump(exclude_unset=True))
    return package_out(package, language(request), db)


@app.get("/admin/payments")
def admin_payments(request: Request, db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> list[dict]:
    items = db.scalars(select(Payment).order_by(Payment.created_at.desc())).all()
    return [with_proof(db, payment_out(p, language(request)), p.id) for p in items]


@app.post("/admin/payments/{payment_id}/confirm")
def admin_confirm_payment(request: Request, payment_id: int, body: AdminConfirmIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "finance"))) -> dict:
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="not_found")
    if payment.provider not in {"manual", "mtn_momo", "orange_money"}:
        raise HTTPException(status_code=400, detail="unsupported_provider")
    if payment.status != "PENDING":
        raise HTTPException(status_code=409, detail="already_settled")
    proof = db.scalar(select(PaymentProof).where(PaymentProof.payment_id == payment_id))
    if not proof:
        raise HTTPException(status_code=409, detail="proof_required")
    actor_label = actor.email or actor.phone
    payment.ledger = {
        **payment.ledger,
        "events": payment.ledger.get("events", []) + [{
            "event": "manual_confirmation", "note": body.note, "by": actor_label,
            "proof_status": proof.status, "at": now().isoformat(),
        }],
    }
    db.commit()
    settle_payment(db, payment, actor, f"manual:{actor_label}")
    return with_proof(db, payment_out(payment, language(request)), payment.id)


@app.post("/admin/payments/{payment_id}/approval-link")
def send_approval_link(
    request: Request, payment_id: int, db: Session = Depends(get_db), actor: User = Depends(require_staff)
) -> dict:
    """Email the owner a signed one-click approval link for a pending payment."""
    payment = db.get(Payment, payment_id)
    if not payment or payment.status != "PENDING":
        raise HTTPException(status_code=409, detail="payment_not_pending")
    proof = db.scalar(select(PaymentProof).where(PaymentProof.payment_id == payment_id))
    if not proof:
        raise HTTPException(status_code=409, detail="proof_required")
    url, receipt = issue_approval_link(db, payment, request)
    to = (settings.admin_notification_email or settings.admin_email or "").strip().lower()
    audit(db, actor, "approval_link_sent", f"payment:{payment_id}", {"to": to or None})
    result = {"sent": bool(receipt and receipt["sent"]), "url": url}
    if receipt:
        result["email_delivery"] = receipt["status"]
    return result


@app.post("/admin/payments/{payment_id}/cancel-approval")
def cancel_approval(
    payment_id: int, db: Session = Depends(get_db), actor: User = Depends(require_staff)
) -> dict:
    """Invalidate the emailed link immediately, e.g. when the receipt looks wrong."""
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="not_found")
    payment.ledger = {
        **(payment.ledger or {}),
        "approval_cancelled": True,
        "approval_cancelled_at": now().isoformat(),
    }
    db.commit()
    audit(db, actor, "approval_cancelled", f"payment:{payment_id}")
    return {"cancelled": True}


@app.post("/admin/payments/{payment_id}/revoke-vip")
def revoke_vip(
    payment_id: int, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "finance"))
) -> dict:
    """Stop a mistaken confirmation: expire the VIP and remove its VPN peers."""
    payment = db.get(Payment, payment_id)
    if not payment or payment.status != "SUCCESSFUL":
        raise HTTPException(status_code=409, detail="payment_not_successful")
    ledger = payment.ledger if isinstance(payment.ledger, dict) else {}
    sub = db.get(Subscription, payment.subscription_id) if payment.subscription_id else None
    if sub:
        accounts = db.scalars(
            select(VpnAccount).where(VpnAccount.subscription_id == sub.id)
        ).all()
        for account in accounts:
            try:
                vpn_module.get_adapter(settings).revoke(settings, db, account.public_key)
            except Exception:
                pass  # node may be offline; the local subscription is still revoked
            db.delete(account)
        sub.status = "revoked"
        sub.expires_at = now()
    spent = int(ledger.get("points_spent", 0))
    if spent:
        loyalty.add_points(db, payment.user_id, spent, "refund_cancelled_payment", f"payment:{payment.id}")
    payment.status = "REFUNDED"
    payment.ledger = {
        **ledger,
        "events": ledger.get("events", []) + [{
            "event": "vip_revoked", "by": actor.email or actor.phone, "at": now().isoformat(),
        }],
    }
    db.commit()
    audit(db, actor, "vip_revoked", f"payment:{payment_id}")
    return {"revoked": True, "status": payment.status}


@app.get("/admin/payments/approve/{token}")
def approve_payment_by_email(token: str, request: Request, db: Session = Depends(get_db)) -> dict:
    """One-click confirmation from the owner's email. No login session needed."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        if payload.get("purpose") != "payment_approval":
            raise ValueError("wrong_purpose")
        payment_id = int(payload["payment_id"])
    except Exception:
        fail(request, "approval_link_invalid", 400)
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="not_found")
    if payment.status != "PENDING":
        raise HTTPException(status_code=409, detail="already_settled")
    if (payment.ledger or {}).get("approval_cancelled"):
        fail(request, "approval_cancelled", 409)
    proof = db.scalar(select(PaymentProof).where(PaymentProof.payment_id == payment_id))
    if not proof:
        raise HTTPException(status_code=409, detail="proof_required")
    owner = db.scalar(select(User).where(User.email == (settings.admin_email or "").lower()))
    payment.ledger = {
        **payment.ledger,
        "events": payment.ledger.get("events", []) + [{
            "event": "email_one_click_confirmation", "proof_status": proof.status,
            "by": settings.admin_email or "owner", "at": now().isoformat(),
        }],
    }
    db.commit()
    settle_payment(db, payment, owner, f"email-link:{settings.admin_email}")
    result = with_proof(db, payment_out(payment, language(request)), payment.id)
    result["confirmed"] = True
    return result


@app.get("/admin/payments/{payment_id}/proof/file")
def admin_payment_proof_file(
    payment_id: int, db: Session = Depends(get_db), actor: User = Depends(require_staff)
) -> FileResponse:
    """Let staff inspect the customer's receipt screenshot before confirming."""
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="not_found")
    proof = db.scalar(select(PaymentProof).where(PaymentProof.payment_id == payment_id))
    if not proof:
        raise HTTPException(status_code=404, detail="proof_not_found")
    file_name = Path(proof.file_name).name
    path = Path(__file__).resolve().parent / "uploads" / "proofs" / file_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="proof_file_missing")
    media_type = proof.content_type if proof.content_type in {
        "image/jpeg", "image/png", "image/webp", "image/gif"
    } else "application/octet-stream"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "no-store"})


@app.get("/admin/servers")
def admin_servers(db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> list[dict]:
    items = db.scalars(select(VpnServer).order_by(VpnServer.id)).all()
    return [{
        "id": s.id, "name": s.name, "region": s.region, "endpoint": s.endpoint,
        "status": s.status, "capacity": s.capacity, "active_connections": s.active_connections,
    } for s in items]


@app.post("/admin/servers")
def admin_create_server(body: ServerIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> dict:
    server = VpnServer(**body.model_dump())
    db.add(server)
    db.commit()
    audit(db, actor, "server_created", f"server:{server.id}", body.model_dump())
    return {"id": server.id, "name": server.name, "status": server.status}


@app.patch("/admin/servers/{server_id}")
def admin_update_server(server_id: int, body: ServerUpdateIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> dict:
    server = db.get(VpnServer, server_id)
    if not server:
        raise HTTPException(status_code=404, detail="not_found")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(server, key, value)
    db.commit()
    audit(db, actor, "server_updated", f"server:{server.id}", body.model_dump(exclude_unset=True))
    return {"updated": True}


@app.get("/admin/audit")
def admin_audit(limit: int = 100, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> list[dict]:
    items = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [{
        "id": a.id, "actor": a.actor_label, "action": a.action, "target": a.target,
        "detail": a.detail, "created_at": a.created_at.isoformat(),
    } for a in items]


@app.get("/admin/settings/{key}")
def admin_get_setting(key: str, db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> dict:
    setting = db.get(SystemSetting, key)
    value = setting.value if setting else {}
    defaults = {
        "whatsapp_number": settings.whatsapp_number,
        "whatsapp_number_2": settings.whatsapp_number_2,
    }
    if key in defaults and not value.get("value"):
        value = {**value, "value": defaults[key]}
    return {"key": key, "value": value}


@app.post("/admin/settings/{key}")
def admin_set_setting(key: str, body: SettingIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> dict:
    setting = db.get(SystemSetting, key) or SystemSetting(key=key, value={})
    setting.value = body.value
    db.add(setting)
    db.commit()
    audit(db, actor, "setting_updated", key, body.value)
    return {"key": key, "value": setting.value}


@app.post("/admin/staff")
def admin_create_staff(body: StaffIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin"))) -> dict:
    if body.role not in STAFF_ROLES:
        raise HTTPException(status_code=400, detail="invalid_role")
    try:
        phone = normalize_phone(body.phone)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid_cameroon_phone")
    if db.scalar(select(User).where(User.phone == phone)):
        raise HTTPException(status_code=409, detail="phone_already_registered")
    user = User(phone=phone, full_name=body.full_name, password_hash=hash_password(body.password), role=body.role, is_verified=True)
    db.add(user)
    db.commit()
    audit(db, actor, "staff_created", f"user:{user.id}", {"role": body.role})
    return {"id": user.id, "phone": user.phone, "role": user.role}


@app.get("/admin/staff")
def admin_staff(db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> list[dict]:
    users = db.scalars(select(User).where(User.role.in_(STAFF_ROLES)).order_by(User.id)).all()
    return [
        {"id": u.id, "phone": u.phone, "full_name": u.full_name, "role": u.role,
         "is_active": u.is_active, "totp_enabled": u.totp_enabled}
        for u in users
    ]


@app.get("/admin/promo-codes")
def admin_promos(db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> list[dict]:
    items = db.scalars(select(PromoCode).order_by(PromoCode.id.desc())).all()
    return [
        {"id": p.id, "code": p.code, "description": p.description, "discount_xaf": p.discount_xaf,
         "max_uses": p.max_uses, "used_count": p.used_count, "active": p.active,
         "expires_at": p.expires_at.isoformat() if p.expires_at else None}
        for p in items
    ]


@app.post("/admin/promo-codes")
def admin_create_promo(body: PromoIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin", "finance"))) -> dict:
    code = body.code.strip().upper()
    if db.scalar(select(PromoCode).where(PromoCode.code == code)):
        raise HTTPException(status_code=409, detail="promo_exists")
    promo = PromoCode(
        code=code, description=body.description, discount_xaf=body.discount_xaf,
        max_uses=body.max_uses, active=body.active,
        expires_at=now() + timedelta(days=body.duration_days) if body.duration_days else None,
    )
    db.add(promo)
    db.commit()
    audit(db, actor, "promo_created", f"promo:{promo.id}", body.model_dump())
    return {"id": promo.id, "code": promo.code}


@app.patch("/admin/promo-codes/{promo_id}")
def admin_update_promo(promo_id: int, active: bool, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin", "finance"))) -> dict:
    promo = db.get(PromoCode, promo_id)
    if not promo:
        raise HTTPException(status_code=404, detail="not_found")
    promo.active = active
    db.commit()
    audit(db, actor, "promo_updated", f"promo:{promo.id}", {"active": active})
    return {"updated": True}


@app.delete("/admin/packages/{package_id}")
def admin_delete_package(package_id: int, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> dict:
    package = db.get(Package, package_id)
    if not package:
        raise HTTPException(status_code=404, detail="not_found")
    if db.scalar(select(Payment).where(Payment.package_id == package_id)) or db.scalar(
        select(Subscription).where(Subscription.package_id == package_id)
    ):
        raise HTTPException(status_code=409, detail="package_in_use")
    db.delete(package)
    db.commit()
    audit(db, actor, "package_deleted", f"package:{package_id}")
    return {"deleted": True}


@app.get("/admin/devices")
def admin_devices(db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> list[dict]:
    items = db.scalars(select(Device).order_by(Device.id.desc())).all()
    return [
        {"id": d.id, "user_id": d.user_id, "label": d.label, "public_key": d.public_key,
         "active": d.active, "last_seen": d.last_seen.isoformat() if d.last_seen else None}
        for d in items
    ]


@app.delete("/admin/devices/{device_id}")
def admin_remove_device(device_id: int, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "admin"))) -> dict:
    device = db.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="not_found")
    device.active = False
    db.commit()
    audit(db, actor, "device_removed", f"device:{device.id}")
    return {"removed": True}


@app.get("/admin/support/tickets")
def admin_tickets(db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> list[dict]:
    items = db.scalars(select(SupportTicket).order_by(SupportTicket.updated_at.desc())).all()
    return [ticket_out(db, item) | {"user_id": item.user_id} for item in items]


@app.patch("/admin/support/tickets/{ticket_id}")
def admin_ticket_status(ticket_id: int, status_value: str = Query(alias="status"), db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> dict:
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="not_found")
    if status_value not in {"open", "answered", "closed"}:
        raise HTTPException(status_code=400, detail="invalid_status")
    ticket.status = status_value
    ticket.updated_at = now()
    db.commit()
    audit(db, actor, "ticket_status_changed", f"ticket:{ticket.id}", {"status": status_value})
    return {"updated": True}


@app.post("/admin/payments/{payment_id}/refund")
def admin_refund_payment(request: Request, payment_id: int, body: AdminConfirmIn, db: Session = Depends(get_db), actor: User = Depends(require_roles("super_admin", "finance"))) -> dict:
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="not_found")
    if payment.status != "SUCCESSFUL":
        raise HTTPException(status_code=409, detail="payment_not_settled")
    payment.status = "REFUNDED"
    payment.ledger = {
        **payment.ledger,
        "events": payment.ledger.get("events", []) + [
            {"event": "refund_marked", "note": body.note, "by": actor.phone, "at": now().isoformat()}
        ],
    }
    db.commit()
    user = db.get(User, payment.user_id)
    if user:
        notifications.queue_notification(db, user, "whatsapp", "refund", {"payment": payment.id, "amount": payment.amount_xaf})
    audit(db, actor, "payment_refunded", f"payment:{payment.id}", {"note": body.note})
    return payment_out(payment, language(request))


@app.get("/admin/reports/transactions.csv")
def admin_transactions_csv(db: Session = Depends(get_db), actor: User = Depends(require_staff)) -> StreamingResponse:
    items = db.scalars(select(Payment).order_by(Payment.created_at.desc())).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "created_at", "provider", "phone", "package_id", "base_xaf", "discount_xaf", "amount_xaf", "status", "reference", "confirmed_by"])
    for payment in items:
        writer.writerow([
            payment.id, payment.created_at.isoformat(), payment.provider, payment.phone,
            payment.package_id, (payment.ledger or {}).get("base_xaf", payment.amount_xaf),
            payment.discount_xaf, payment.amount_xaf, payment.status,
            payment.provider_reference, payment.confirmed_by or "",
        ])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=lowevpn-transactions.csv"},
    )


# ---------- node telemetry ----------


@app.post("/node/traffic")
def node_traffic(body: UsageIn, request: Request, db: Session = Depends(get_db)) -> dict:
    require_node_token(request)
    if body.bytes_in < 0 or body.bytes_out < 0:
        raise HTTPException(status_code=400, detail="invalid_usage")
    usage = TrafficUsage(
        user_id=0,
        subscription_id=body.subscription_id,
        bytes_in=body.bytes_in,
        bytes_out=body.bytes_out,
    )
    if body.subscription_id:
        sub = db.get(Subscription, body.subscription_id)
        if not sub:
            raise HTTPException(status_code=404, detail="not_found")
        usage.user_id = sub.user_id
    db.add(usage)
    db.commit()
    return {"recorded": True, "id": usage.id}


@app.post("/node/session")
def node_session(body: SessionIn, request: Request, db: Session = Depends(get_db)) -> dict:
    require_node_token(request)
    device = db.scalar(select(Device).where(Device.public_key == body.public_key))
    if not device:
        raise HTTPException(status_code=404, detail="device_not_registered")
    sub = active_subscription(db, device.user_id)
    if not sub:
        raise HTTPException(status_code=403, detail="no_active_subscription")
    session = ConnectionSession(
        user_id=device.user_id,
        device_id=device.id,
        status=body.state if body.state in {"connected", "disconnected", "failed"} else "pending",
        ended_at=now() if body.state == "disconnected" else None,
    )
    db.add(session)
    db.commit()
    return {"recorded": True, "state": session.status}
