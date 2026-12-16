"""Screenshot proof inspection for payment confirmations.

The system must not pretend to have read a receipt it could not read. Extraction
happens in this order:

1. Local structural parsing of the image bytes (JPEG EXIF / PNG tEXt). No third
   party OCR is required for this step.
2. An optional OpenAI-compatible vision endpoint configured via
   ``proof_vision_api_url`` / ``proof_vision_api_key`` / ``proof_vision_model``.
   When configured and successful, the text it returns is parsed for the
   payment reference, amount and transaction date.

Whatever cannot be extracted is reported in ``missing`` and the proof is left
for human review. A customer can never mark their own payment as paid.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import struct
from datetime import datetime, timezone

import httpx

from .config import settings

MAX_IMAGE_BYTES = 6 * 1024 * 1024
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}

_AMOUNT_RE = re.compile(r"(?<!\d)(\d[\d\s.,]{2,12})\s*(?:FCFA|XAF|CFA)?", re.I)
_DATE_RE = re.compile(
    r"(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})"
    r"(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?"
)
_REF_RE = re.compile(r"(?:LP-?CM-?|REF(?:ERENCE)?\s*[:#]?\s*|PAY-?)(\d{4,12})", re.I)


def sniff_image(raw: bytes) -> tuple[str, str]:
    """Return (content_type, extension) from magic bytes, or ('', '')."""
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if len(raw) > 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp", "webp"
    return "", ""


def _jpeg_exif_datetime(raw: bytes) -> str | None:
    """Read DateTimeOriginal (0x9003) or DateTime (0x0132) from EXIF bytes."""
    idx = 2
    while idx < len(raw) - 4:
        if raw[idx] != 0xFF:
            idx += 1
            continue
        marker = raw[idx + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            idx += 2
            continue
        if marker == 0xDA:  # start of scan, EXIF lives before this
            break
        length = struct.unpack(">H", raw[idx + 2:idx + 4])[0]
        payload = raw[idx + 4:idx + 2 + length]
        if marker == 0xE1 and payload.startswith(b"Exif\x00\x00"):
            tiff = payload[6:]
            if len(tiff) < 8:
                return None
            endian = "<" if tiff[:2] == b"II" else ">"
            offset = struct.unpack(endian + "I", tiff[4:8])[0]
            if offset + 2 > len(tiff):
                return None
            count = struct.unpack(endian + "H", tiff[offset:offset + 2])[0]
            for i in range(count):
                entry = offset + 2 + i * 12
                if entry + 12 > len(tiff):
                    break
                tag = struct.unpack(endian + "H", tiff[entry:entry + 2])[0]
                if tag not in (0x9003, 0x0132):
                    continue
                size = struct.unpack(endian + "I", tiff[entry + 4:entry + 8])[0]
                loc = struct.unpack(endian + "I", tiff[entry + 8:entry + 12])[0]
                if size > 40 or loc + size > len(tiff):
                    continue
                text = tiff[loc:loc + size].split(b"\x00")[0].decode("ascii", "replace")
                return text.strip() or None
        idx += 2 + length
    return None


def _png_text(raw: bytes) -> str:
    idx = 8
    chunks = []
    while idx + 8 <= len(raw):
        length = struct.unpack(">I", raw[idx:idx + 4])[0]
        kind = raw[idx + 4:idx + 8]
        if length > len(raw) - idx - 12:
            break
        if kind in (b"tEXt", b"iTXt", b"zTXt") and length < 4096:
            chunks.append(raw[idx + 8:idx + 8 + length].decode("utf-8", "replace"))
        idx += 12 + length
        if kind == b"IEND":
            break
    return " ".join(chunks)


def local_extract(raw: bytes, file_name: str) -> dict:
    """Extract what is structurally present without OCR."""
    content_type, _ = sniff_image(raw)
    date_text = None
    text_bits = [file_name]
    if content_type == "image/jpeg":
        date_text = _jpeg_exif_datetime(raw)
        if date_text:
            text_bits.append(date_text)
    elif content_type == "image/png":
        date_text = _png_text(raw)
        if date_text:
            text_bits.append(date_text)
    text = " ".join(text_bits)
    return {
        "content_type": content_type,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "date_text": date_text,
        "reference": (_REF_RE.search(text).group(1) if _REF_RE.search(text) else None),
        "amount_xaf": _first_amount(text),
        "method": "local-structural",
    }


def _parse_amount(text: str) -> int | None:
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def _first_amount(text: str) -> int | None:
    match = _AMOUNT_RE.search(text)
    return _parse_amount(match.group(1)) if match else None


def vision_extract(raw: bytes, content_type: str) -> dict | None:
    """Use a configured vision model to read the receipt. Optional."""
    if not (settings.proof_vision_api_url and settings.proof_vision_api_key and settings.proof_vision_model):
        return None
    data_uri = f"data:{content_type};base64,{base64.b64encode(raw).decode('ascii')}"
    prompt = (
        "Read this payment message screenshot. Reply with JSON only: "
        '{"amount_xaf": number, "date": "YYYY-MM-DD", "time": "HH:MM", '
        '"reference": "string", "payer_phone": "string", '
        '"deposit_account": "string"}. Use null for anything not visible. '
        "deposit_account is the MTN MoMo or Orange Money number/name paid to."
    )
    try:
        response = httpx.post(
            settings.proof_vision_api_url,
            headers={
                "Authorization": f"Bearer {settings.proof_vision_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.proof_vision_model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                }],
                "max_tokens": 200,
            },
            timeout=25,
        )
        if response.status_code >= 300:
            return None
        content = response.json()["choices"][0]["message"]["content"]
        match = re.search(r"\{.*\}", content, re.S)
        parsed = json.loads(match.group(0)) if match else {}
        return {
            "amount_xaf": parsed.get("amount_xaf"),
            "date_text": " ".join(str(parsed.get(k) or "") for k in ("date", "time")).strip() or None,
            "reference": parsed.get("reference"),
            "payer_phone": parsed.get("payer_phone"),
            "deposit_account": parsed.get("deposit_account"),
            "method": "vision-model",
        }
    except Exception:
        return None


def parse_date(text: str | None) -> datetime | None:
    if not text:
        return None
    match = _DATE_RE.search(text)
    if not match:
        return None
    a, b, c, hh, mm, ss = match.groups()
    try:
        if len(a) == 4:
            year, month, day = int(a), int(b), int(c)
        else:
            day, month, year = int(a), int(b), int(c)
            if year < 100:
                year += 2000
        return datetime(
            year, month, day, int(hh or 0), int(mm or 0), int(ss or 0), tzinfo=timezone.utc
        )
    except ValueError:
        return None


def _digits(value: object) -> str:
    return re.sub(r"\D", "", str(value or ""))[-9:]


def verify(payment, extracted: dict, declared: dict, deposit_accounts: list[str] | None = None) -> dict:
    """Cross-check fields read from the screenshot against the payment.

    Only image-derived fields (vision model) can produce ``verified``. Fields
    typed by the customer are stored for the reviewer but can never unlock
    automatic activation, because a typed value is only a claim.
    """
    checks: dict[str, bool | None] = {}
    missing: list[str] = []
    vision_read = bool(extracted.get("vision_available")) and extracted.get("method") == "local+v"

    observed_amount = extracted.get("amount_xaf")
    if observed_amount is None:
        checks["amount"] = None
        missing.append("amount")
    else:
        checks["amount"] = int(observed_amount) == payment.amount_xaf

    observed_ref = extracted.get("reference")
    if observed_ref is None:
        checks["reference"] = None
        missing.append("reference")
    else:
        checks["reference"] = (
            str(payment.provider_reference) in str(observed_ref)
            or str(payment.id) in str(observed_ref)
        )

    observed_date = parse_date(extracted.get("date_text"))
    if observed_date is None:
        checks["date"] = None
        missing.append("date")
    else:
        created = payment.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        checks["date"] = abs((observed_date - created).total_seconds()) <= 3 * 24 * 3600

    observed_phone = extracted.get("payer_phone")
    if observed_phone is None:
        checks["phone"] = None
        missing.append("phone")
    else:
        checks["phone"] = _digits(observed_phone) == _digits(payment.phone)

    expected_accounts = [_digits(item) for item in (deposit_accounts or []) if _digits(item)]
    observed_account = extracted.get("deposit_account")
    if not expected_accounts or observed_account is None:
        checks["deposit_account"] = None
        missing.append("deposit_account")
    else:
        checks["deposit_account"] = any(
            _digits(observed_account).endswith(account) or account.endswith(_digits(observed_account))
            for account in expected_accounts
        )

    values = [v for v in checks.values() if v is not None]
    passed = [v for v in values if v]
    verified = vision_read and not missing and bool(values) and len(passed) == len(values)
    status = "verified" if verified else "needs_review"
    return {
        "status": status,
        "checks": checks,
        "missing": missing,
        "image_derived": vision_read,
        "declared_for_review": {
            "amount_xaf": declared.get("amount_xaf"),
            "date_text": declared.get("date_text"),
            "reference": declared.get("reference"),
            "phone": declared.get("phone"),
        },
        "auto_verified": verified and settings.auto_confirm_verified_proof,
        "note": (
            "Receipt fields were read from the image and agree with the payment record."
            if verified
            else "Receipt fields were not fully readable from the image or did not match. Owner confirmation required."
        ),
    }


def decode_image(image_base64: str) -> bytes:
    try:
        raw = base64.b64decode(image_base64, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("invalid_base64")
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("image_too_large")
    if not sniff_image(raw)[0]:
        raise ValueError("unsupported_image")
    return raw


def inspect(raw: bytes, file_name: str, declared: dict) -> dict:
    content_type, _ = sniff_image(raw)
    extracted = local_extract(raw, file_name)
    vision = vision_extract(raw, content_type)
    if vision:
        for key in ("amount_xaf", "date_text", "reference", "payer_phone", "deposit_account"):
            if vision.get(key) is not None:
                extracted[key] = vision[key]
        extracted["method"] = "local+v"
        extracted["vision_available"] = True
    else:
        extracted["vision_available"] = False
    extracted["declared"] = {
        "amount_xaf": declared.get("amount_xaf"),
        "date_text": declared.get("date_text"),
        "reference": declared.get("reference"),
        "phone": declared.get("phone"),
    }
    return extracted
