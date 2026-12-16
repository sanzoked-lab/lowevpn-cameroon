"""Friday-only limited campaign.

The offer rotates hourly during Friday so it visibly varies, while the backend
stays the single source of truth for the discount applied at purchase time.
Discounts are capped at 25% so the normal package margin survives the campaign.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

# Cameroon is UTC+1 all year.
CM_TZ = timezone(timedelta(hours=1))
DISCOUNTS = (10, 15, 20, 25)


def friday_offer(at: datetime | None = None) -> dict:
    moment = (at or datetime.now(CM_TZ)).astimezone(CM_TZ)
    if moment.weekday() != 4:  # Monday=0 ... Friday=4
        return {"active": False}
    discount = DISCOUNTS[moment.hour % len(DISCOUNTS)]
    stock = 40 + moment.hour
    remaining = max(2, stock - moment.hour * 2)
    end = datetime.combine(moment.date(), time(23, 59, 59), tzinfo=CM_TZ)
    return {
        "active": True,
        "id": f"FRI-{moment:%Y%m%d}-{moment.hour:02d}",
        "label": "Friday Flash",
        "discount_percent": discount,
        "stock": stock,
        "remaining": remaining,
        "ends_at": end.astimezone(timezone.utc).isoformat(),
    }


def friday_discount(base_price: int) -> int:
    offer = friday_offer()
    if not offer.get("active"):
        return 0
    return int(base_price * offer["discount_percent"] / 100)
