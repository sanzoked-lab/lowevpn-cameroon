"""Lowe Points: first-deposit referrals, spending and withdrawals.

Business rules (configurable in SystemSetting key ``lowe_points``):
- A referrer earns 10% of a referred customer's FIRST successful deposit.
- 1 point = 10 XAF; China deposits are converted at a fixed CNY -> XAF rate.
- Points can reduce a package price, capped at 15% of that package.
- Withdrawal is only in multiples of 1000 XAF (= 100 points), after at least
  two successful first deposits from referrals, and needs admin approval.
"""
from __future__ import annotations

import secrets
import string

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import LowePointsLedger, Payment, PointWithdrawal, ReferralReward, SystemSetting, User

DEFAULT_CONFIG = {
    "xaf_per_point": 10,
    "cny_to_xaf": 150,
    "referral_percent": 10,
    "welcome_percent": 5,
    "min_withdrawal_xaf": 1000,
    "min_referred_sales": 2,
    "max_discount_percent": 15,
    # All discounts combined may never eat more than this share of the base
    # price. The platform therefore always keeps at least 35% of revenue.
    "max_total_discount_percent": 65,
}


def points_config(db: Session) -> dict:
    row = db.get(SystemSetting, "lowe_points")
    values = dict(DEFAULT_CONFIG)
    if row and isinstance(row.value, dict):
        values.update({k: v for k, v in row.value.items() if k in DEFAULT_CONFIG})
    return values


def new_referral_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "LOWE-" + "".join(secrets.choice(alphabet) for _ in range(6))


def ensure_code(db: Session, user: User) -> str:
    if user.referral_code:
        return user.referral_code
    for _ in range(10):
        code = new_referral_code()
        if db.scalar(select(User).where(User.referral_code == code)) is None:
            user.referral_code = code
            db.commit()
            return code
    raise RuntimeError("could_not_generate_referral_code")


def apply_referral(db: Session, user: User, code: str | None) -> bool:
    if not code or user.referred_by_id:
        return False
    referrer = db.scalar(select(User).where(User.referral_code == code.strip().upper()))
    if not referrer or referrer.id == user.id:
        return False
    user.referred_by_id = referrer.id
    db.commit()
    return True


def balance(db: Session, user_id: int) -> int:
    value = db.scalar(
        select(func.coalesce(func.sum(LowePointsLedger.points), 0)).where(
            LowePointsLedger.user_id == user_id
        )
    )
    return int(value or 0)


def add_points(db: Session, user_id: int, points: int, reason: str, reference: str | None = None) -> int:
    if points == 0:
        return balance(db, user_id)
    db.add(LowePointsLedger(user_id=user_id, points=int(points), reason=reason, reference=reference))
    db.commit()
    return balance(db, user_id)


def gross_xaf(db: Session, payment: Payment) -> int:
    ledger = payment.ledger if isinstance(payment.ledger, dict) else {}
    amount = int(payment.amount_xaf + payment.discount_xaf)
    if ledger.get("currency") == "CNY":
        amount = int(amount * points_config(db)["cny_to_xaf"])
    return max(0, amount)


def first_deposit_reward(db: Session, payment: Payment) -> int:
    """Credit the referrer once, only when the referred user's first deposit settles."""
    user = db.get(User, payment.user_id)
    if not user or not user.referred_by_id:
        return 0
    if db.scalar(select(ReferralReward).where(ReferralReward.referred_id == user.id)):
        return 0
    cfg = points_config(db)
    gross = gross_xaf(db, payment)
    points = int(gross * cfg["referral_percent"] / 100 // cfg["xaf_per_point"])
    if points <= 0:
        return 0
    db.add(ReferralReward(
        referrer_id=user.referred_by_id, referred_id=user.id,
        payment_id=payment.id, points=points,
    ))
    add_points(db, user.referred_by_id, points, "referral_first_deposit", f"payment:{payment.id}")
    return points


def max_discount(db: Session, base_price: int) -> int:
    return int(base_price * points_config(db)["max_discount_percent"] / 100)


def points_discount(db: Session, user_id: int, base_price: int) -> int:
    cfg = points_config(db)
    affordable = balance(db, user_id) * cfg["xaf_per_point"]
    return int(min(affordable, max_discount(db, base_price)) // 10 * 10)


def referred_sales(db: Session, user_id: int) -> int:
    return int(db.scalar(
        select(func.count()).select_from(ReferralReward).where(ReferralReward.referrer_id == user_id)
    ) or 0)


def withdrawable(db: Session, user_id: int) -> bool:
    cfg = points_config(db)
    return referred_sales(db, user_id) >= cfg["min_referred_sales"]
