import re
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User

PHONE_RE = re.compile(r"^(?:\+237|237)?[2368]\d{8}$")
STAFF_ROLES = {"super_admin", "admin", "support", "finance"}


def normalize_phone(value: str) -> str:
    raw = re.sub(r"[\s().-]", "", value.strip())
    digits = raw.lstrip("+")
    # China-edition customers use +86 numbers. This check must run before the
    # Cameroon regex, which only accepts 9-digit local numbers.
    if len(digits) == 13 and digits.startswith("86") and digits[2] == "1":
        return digits
    if len(digits) == 11 and digits[0] == "1" and digits[1] in "3456789":
        return "86" + digits
    if not PHONE_RE.match(raw):
        raise ValueError("invalid_cameroon_phone")
    if digits.startswith("237"):
        return "237" + digits[3:]
    return "237" + digits


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "exp": datetime.now(timezone.utc) + timedelta(days=1),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def _token_from_request(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.cookies.get("lowevpn_session")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = _token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail="authentication_required")
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(status_code=401, detail="invalid_session")
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="account_inactive")
    return user


def require_roles(*roles: str):
    allowed = set(roles)

    def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status_code=403, detail="forbidden")
        return user

    return dependency


def require_staff(user: User = Depends(current_user)) -> User:
    if user.role not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="forbidden")
    return user
