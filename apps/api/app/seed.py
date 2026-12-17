import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import is_retired_demo_identity, settings
from .loyalty import DEFAULT_CONFIG as POINTS_CONFIG, ensure_code
from .models import Package, SystemSetting, User
from .regions import cn_catalogue, profile_for
from .security import STAFF_ROLES, hash_password, normalize_phone, verify_password

CATALOGUE_PATH = Path(__file__).with_name("catalogue.json")


def seed_database(db: Session) -> None:
    data = json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))
    if db.scalar(select(Package).limit(1)) is None:
        for item in data["packages"]:
            db.add(Package(**item))

    # China catalogue lives in its own JSON file. Package rows are needed so
    # the ordinary payment ledger and admin confirmation can settle CN orders.
    # `price_xaf` stores the numeric CNY amount here; the payment ledger records
    # the currency explicitly, so no CNY price is ever shown as FCFA.
    for item in cn_catalogue():
        if db.scalar(select(Package).where(Package.slug == item["slug"])) is None:
            db.add(Package(
                slug=item["slug"],
                name_fr=item["name_en"], name_en=item["name_en"],
                description_fr=item["description_en"], description_en=item["description_en"],
                data_gb=item["data_gb"], price_xaf=item["price_cny"],
                duration_days=item["duration_days"], duration_hours=item["duration_hours"],
                unlimited=bool(item["unlimited"]), device_limit=item["device_limit"],
                active=True, promotional=False,
            ))

    if db.get(SystemSetting, "whatsapp_number") is None:
        db.add(SystemSetting(key="whatsapp_number", value={"value": settings.whatsapp_number}))
    if db.get(SystemSetting, "whatsapp_number_2") is None:
        db.add(SystemSetting(key="whatsapp_number_2", value={"value": settings.whatsapp_number_2}))
    if db.get(SystemSetting, "support_email") is None:
        db.add(SystemSetting(key="support_email", value={"value": ""}))
    if db.get(SystemSetting, "vpn_mode") is None:
        db.add(SystemSetting(key="vpn_mode", value={"value": settings.vpn_mode}))
    if db.get(SystemSetting, "custom_pricing") is None:
        db.add(SystemSetting(key="custom_pricing", value={
            "xaf_per_hour": 50, "xaf_per_gb": 100, "xaf_per_hour_unlimited": 20,
            "min_xaf": 200, "max_hours": 720, "max_gb": 500, "max_devices": 3,
        }))
    if db.get(SystemSetting, "bulk_discount") is None:
        db.add(SystemSetting(key="bulk_discount", value={
            "min_xaf": 2000, "percent": 20, "enabled": True,
        }))
    if db.get(SystemSetting, "lowe_points") is None:
        db.add(SystemSetting(key="lowe_points", value=dict(POINTS_CONFIG)))
    if db.get(SystemSetting, "deposit_numbers") is None:
        db.add(SystemSetting(key="deposit_numbers", value={
            "mtn_momo": "653852841 — Bryan SERAPHIN",
            "orange_money": "688059799 — Zangho Rose",
            "note": "",
        }))
    # Region profiles are editable through /admin/settings/region_cm and
    # /admin/settings/region_cn; seeding only fills missing rows.
    for region_id in ("cm", "cn"):
        if db.get(SystemSetting, f"region_{region_id}") is None:
            db.add(SystemSetting(key=f"region_{region_id}", value=profile_for(region_id)))

    # Owner account: email + password. Credentials come from .env only; the
    # password is stored as a bcrypt hash, never in source or the source zip.
    admin_email = (settings.admin_email or "").strip().lower()
    password = settings.admin_password
    # Inactivate only the retired demo staff identity, leaving audit rows intact.
    # Existing access tokens stop working because authentication checks is_active.
    for staff in db.scalars(select(User).where(User.role.in_(STAFF_ROLES))):
        if staff.is_active and is_retired_demo_identity(staff.email):
            staff.is_active = False
    if admin_email and password:
        admin = db.scalar(select(User).where(User.email == admin_email))
        if admin is None:
            phone = settings.admin_phone or "+237600000000"
            try:
                normalized = normalize_phone(phone)
            except ValueError:
                normalized = phone
            if db.scalar(select(User).where(User.phone == normalized)):
                # Never take over a customer or reactivate the retired demo user.
                admin = db.scalar(select(User).where(User.phone == normalized))
                if admin.role not in STAFF_ROLES or is_retired_demo_identity(admin.email):
                    raise RuntimeError("ADMIN_PHONE already belongs to another account; configure a unique phone")
                admin.email = admin_email
                admin.password_hash = hash_password(password)
                admin.is_verified = True
            else:
                db.add(
                    User(
                        phone=normalized,
                        email=admin_email,
                        full_name="LoweVPN Owner",
                        password_hash=hash_password(password),
                        role="super_admin",
                        is_verified=True,
                        phone_bound=True,
                    )
                )
        elif not verify_password(password, admin.password_hash):
            # Only on seed: keep the configured owner password authoritative.
            admin.password_hash = hash_password(password)
            admin.role = "super_admin"
            admin.is_verified = True
    db.commit()
    # Every account, including staff, gets a stable referral code.
    for user in db.scalars(select(User)).all():
        if not user.referral_code:
            ensure_code(db, user)
