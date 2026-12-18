import os
from pathlib import Path

import pyotp  # noqa: E402

DB_PATH = Path(__file__).resolve().parents[1] / "test_lowevpn.db"
if DB_PATH.exists():
    DB_PATH.unlink()

os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret"
os.environ["DATABASE_URL"] = f"sqlite:///{DB_PATH}"
os.environ["DEV_OTP"] = "true"
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["ADMIN_PHONE"] = "+237600000000"
os.environ["ADMIN_EMAIL"] = "sanzoked@gmail.com"
os.environ["ADMIN_PASSWORD"] = "TestAdmin123!"
os.environ["VPN_MODE"] = "disabled"

from fastapi.testclient import TestClient  # noqa: E402

from app import ai_bot, emailer  # noqa: E402
from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402


def auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def register_and_login(client: TestClient, phone: str, password: str = "Customer123!") -> str:
    response = client.post(
        "/auth/register",
        json={"phone": phone, "password": password, "full_name": "Test Customer"},
    )
    assert response.status_code == 200, response.text
    otp = response.json()["dev_otp"]
    assert client.post("/auth/verify-otp", json={"identifier": phone, "code": otp}).status_code == 200
    login = client.post("/auth/login", json={"phone": phone, "password": password})
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


MINIMAL_PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC"


def attach_proof(client: TestClient, token: str, payment_id: int, amount_xaf: int, reference: str, phone: str) -> dict:
    """Every confirmation now requires a customer-attached receipt screenshot."""
    response = client.post(
        f"/payments/{payment_id}/proof",
        headers=auth_header(token),
        json={
            "image_base64": MINIMAL_PNG,
            "file_name": "receipt.png",
            "amount_xaf": amount_xaf,
            "reference": reference,
            "phone": phone,
        },
    )
    if response.status_code == 409 and response.json().get("detail") == "payment_already_settled":
        return {}
    assert response.status_code == 200, response.text
    return response.json()


def test_public_assets_and_packages():
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        packages = client.get("/packages", headers={"Accept-Language": "en"}).json()
        assert len(packages) == 22
        data5 = next(p for p in packages if p["slug"] == "data-5gb")
        assert data5["data_gb"] == 5
        assert data5["price_xaf"] == 1000
        assert "FCFA" in data5["price_label"]
        public = client.get("/settings").json()
        assert public["whatsapp_number"] == "+8616670919265"
        assert public["whatsapp_number_2"] == "+237698189294"


def test_region_profiles_are_separate():
    with TestClient(app) as client:
        cn_headers = {"Accept-Language": "zh", "X-LoweVPN-Region": "cn"}
        cn_settings = client.get("/settings", headers=cn_headers).json()
        assert cn_settings["region"] == "cn"
        assert cn_settings["currency"] == "CNY"
        assert cn_settings["dial_code"] == "+86"
        assert cn_settings["languages"] == ["zh", "en"]
        assert cn_settings["payments_enabled"] is True
        assert all(p["configured"] for p in cn_settings["payment_methods"])
        assert cn_settings["qr_codes"]["alipay"] == "/qr/alipay.png"
        assert cn_settings["qr_codes"]["wechat"] == "/qr/wechat.png"

        cn_packages = client.get("/packages", headers=cn_headers).json()
        assert len(cn_packages) == 6
        assert all(p["currency"] == "CNY" and "¥" in p["price_label"] for p in cn_packages)
        assert all(p["purchasable"] is True and p["id"] > 0 for p in cn_packages)

        cm_settings = client.get("/settings", headers={"Accept-Language": "en"}).json()
        assert cm_settings["region"] == "cm"
        assert cm_settings["currency"] == "XAF"
        assert cm_settings["languages"] == ["fr", "en"]
        assert cm_settings["payments_enabled"] is True


def test_phone_validation_and_registration_flow():
    with TestClient(app) as client:
        bad = client.post("/auth/register", json={"phone": "+33612345678", "password": "Customer123!"})
        assert bad.status_code == 400
        token = register_and_login(client, "6 12 34 56 78")
        me = client.get("/me", headers=auth_header(token)).json()
        assert me["phone"] == "237612345678"
        assert me["role"] == "customer"


def test_purchase_manual_confirmation_activates_subscription():
    with TestClient(app) as client:
        token = register_and_login(client, "670000001")
        packages = client.get("/packages").json()
        data5 = next(p for p in packages if p["slug"] == "data-5gb")
        purchase = client.post(
            "/payments/purchase",
            headers=auth_header(token),
            json={
                "package_id": data5["id"],
                "provider": "manual",
                "phone": "670000001",
                "idempotency_key": "test-order-1",
            },
        )
        assert purchase.status_code == 200, purchase.text
        assert purchase.json()["status"] == "PENDING"
        assert "no_charge_made" in str(purchase.json())

        duplicate = client.post(
            "/payments/purchase",
            headers=auth_header(token),
            json={
                "package_id": data5["id"],
                "provider": "manual",
                "phone": "670000001",
                "idempotency_key": "test-order-1",
            },
        )
        assert duplicate.json().get("duplicate") is True

        admin = client.post("/auth/login", json={"phone": "sanzoked@gmail.com", "password": "TestAdmin123!"}).json()["access_token"]
        payment_id = purchase.json()["id"]
        attach_proof(client, token, purchase.json()["id"], purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670000001")
        confirm = client.post(
            f"/admin/payments/{payment_id}/confirm",
            headers=auth_header(admin),
            json={"note": "Manual reconciliation test"},
        )
        assert confirm.status_code == 200, confirm.text
        assert confirm.json()["status"] == "SUCCESSFUL"

        dashboard = client.get("/dashboard", headers=auth_header(token)).json()
        assert dashboard["subscription"]["data_total_gb"] == 5
        assert dashboard["subscription"]["status"] == "active"
        assert dashboard["recent_payments"][0]["status"] == "SUCCESSFUL"

        attach_proof(client, token, purchase.json()["id"], purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670000001")
        second = client.post(
            f"/admin/payments/{payment_id}/confirm",
            headers=auth_header(admin),
            json={"note": "again"},
        )
        assert second.status_code == 409


def test_rbac_and_vpn_unconfigured():
    with TestClient(app) as client:
        token = register_and_login(client, "670000002")
        assert client.get("/admin/overview", headers=auth_header(token)).status_code == 403
        response = client.post("/vpn/provision", headers=auth_header(token))
        assert response.status_code in (403, 503)


def test_admin_can_manage_packages_and_settings():
    with TestClient(app) as client:
        admin = client.post("/auth/login", json={"phone": "sanzoked@gmail.com", "password": "TestAdmin123!"}).json()["access_token"]
        created = client.post(
            "/admin/packages",
            headers=auth_header(admin),
            json={
                "slug": "promo-1gb", "name_fr": "1 Go promo", "name_en": "1 GB promo",
                "data_gb": 1, "price_xaf": 200, "duration_days": 7, "promotional": True,
            },
        )
        assert created.status_code == 200, created.text
        package_id = created.json()["id"]
        updated = client.patch(
            f"/admin/packages/{package_id}",
            headers=auth_header(admin),
            json={"price_xaf": 250, "active": False},
        )
        assert updated.json()["price_xaf"] == 250
        setting = client.post(
            "/admin/settings/whatsapp_number",
            headers=auth_header(admin),
            json={"value": {"value": "+237699000000"}},
        )
        assert setting.json()["value"]["value"] == "+237699000000"
        second = client.get(
            "/admin/settings/whatsapp_number_2",
            headers=auth_header(admin),
        )
        assert second.json()["value"]["value"] == "+237698189294"


def admin_token(client: TestClient) -> str:
    response = client.post("/auth/login", json={"phone": "sanzoked@gmail.com", "password": "TestAdmin123!"})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_password_reset_and_profile_update():
    with TestClient(app) as client:
        token = register_and_login(client, "670000010")
        otp = client.post("/auth/request-otp", json={"identifier": "670000010"}).json()["dev_otp"]
        reset = client.post("/auth/reset-password", json={
            "identifier": "670000010", "code": otp, "new_password": "Reset123!",
        })
        assert reset.status_code == 200, reset.text
        assert client.post("/auth/login", json={"phone": "670000010", "password": "Customer123!"}).status_code == 401
        assert client.post("/auth/login", json={"phone": "670000010", "password": "Reset123!"}).status_code == 200

        token = client.post("/auth/login", json={"phone": "670000010", "password": "Reset123!"}).json()["access_token"]
        assert client.patch("/me", headers=auth_header(token), json={"full_name": "Changed Name"}).status_code == 200
        assert client.get("/me", headers=auth_header(token)).json()["full_name"] == "Changed Name"
        change = client.post("/me/password", headers=auth_header(token), json={
            "current_password": "Reset123!", "new_password": "Final123!",
        })
        assert change.status_code == 200, change.text


def test_support_tickets_and_admin_status():
    with TestClient(app) as client:
        token = register_and_login(client, "670000011")
        created = client.post("/support/tickets", headers=auth_header(token), json={
            "subject": "Payment question", "category": "payment", "body": "I paid but no package.",
        })
        assert created.status_code == 200, created.text
        ticket_id = created.json()["id"]
        admin = admin_token(client)
        reply = client.post(f"/support/tickets/{ticket_id}/reply", headers=auth_header(admin), json={
            "body": "We are checking the transaction.", "status": "answered",
        })
        assert reply.status_code == 200, reply.text
        assert reply.json()["status"] == "answered"
        assert client.post(f"/support/tickets/{ticket_id}/reply", headers=auth_header(token), json={"body": "Thanks"}).status_code == 200
        assert client.patch(f"/admin/support/tickets/{ticket_id}?status=closed", headers=auth_header(admin)).status_code == 200
        assert client.post(f"/support/tickets/{ticket_id}/reply", headers=auth_header(token), json={"body": "again"}).status_code == 409


def test_promo_discount_refund_csv_and_device_removal():
    with TestClient(app) as client:
        admin = admin_token(client)
        promo = client.post("/admin/promo-codes", headers=auth_header(admin), json={
            "code": "WELCOME500", "description": "Launch discount", "discount_xaf": 500, "max_uses": 1,
        })
        assert promo.status_code == 200, promo.text
        token = register_and_login(client, "670000012")
        package = next(p for p in client.get("/packages").json() if p["slug"] == "data-5gb")
        purchase = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": package["id"], "provider": "manual", "phone": "670000012",
            "idempotency_key": "promo-order-1", "promo_code": "welcome500",
        })
        assert purchase.status_code == 200, purchase.text
        assert purchase.json()["amount_xaf"] == package["price_xaf"] - 500
        second = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": package["id"], "provider": "manual", "phone": "670000012",
            "idempotency_key": "promo-order-2", "promo_code": "WELCOME500",
        })
        assert second.status_code == 400

        payment_id = purchase.json()["id"]
        attach_proof(client, token, purchase.json()["id"], purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670000001")
        assert client.post(f"/admin/payments/{payment_id}/confirm", headers=auth_header(admin), json={"note": "test"}).status_code == 200
        device = client.post("/devices", headers=auth_header(token), json={"public_key": "test-public-key-012", "label": "Phone"})
        assert device.status_code == 200, device.text
        assert client.delete(f"/devices/{device.json()['id']}", headers=auth_header(token)).status_code == 200
        refund = client.post(f"/admin/payments/{payment_id}/refund", headers=auth_header(admin), json={"note": "customer request"})
        assert refund.status_code == 200, refund.text
        assert refund.json()["status"] == "REFUNDED"
        report = client.get("/admin/reports/transactions.csv", headers=auth_header(admin))
        assert report.status_code == 200
        assert "WELCOME500" not in report.text
        assert "discount_xaf" in report.text
        assert client.get("/admin/staff", headers=auth_header(admin)).json()[0]["role"] == "super_admin"


def test_support_chat_unavailable_without_model(monkeypatch):
    monkeypatch.setattr(settings, "ai_bot_api_url", "")
    monkeypatch.setattr(settings, "ai_bot_api_key", "")
    monkeypatch.setattr(settings, "ai_bot_model", "")
    with TestClient(app) as client:
        token = register_and_login(client, "670000020")
        response = client.post(
            "/support/chat",
            headers={**auth_header(token), "Accept-Language": "en"},
            json={"message": "How do I pay?"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["status"] == "unavailable"
        assert body["answer"] == ""
        assert "support ticket" in body["message"].lower()


def test_support_chat_uses_configured_model_with_grounded_prompt(monkeypatch):
    monkeypatch.setattr(settings, "ai_bot_api_url", "https://bot.example.test/v1")
    monkeypatch.setattr(settings, "ai_bot_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_bot_model", "test-model")
    captured: dict = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "Use MTN MoMo or Orange Money."}}]}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(ai_bot.httpx, "post", fake_post)
    with TestClient(app) as client:
        token = register_and_login(client, "670000021")
        response = client.post(
            "/support/chat",
            headers={**auth_header(token), "Accept-Language": "en"},
            json={"message": "How do I pay?"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "answered"
        assert response.json()["answer"] == "Use MTN MoMo or Orange Money."
        assert captured["url"] == "https://bot.example.test/v1/chat/completions"
        assert captured["headers"]["Authorization"] == "Bearer test-key"
        system_prompt = captured["json"]["messages"][0]["content"]
        assert "Never invent prices" in system_prompt
        assert "MTN MoMo" in system_prompt


def test_support_chat_reports_provider_failure_without_inventing(monkeypatch):
    monkeypatch.setattr(settings, "ai_bot_api_url", "https://bot.example.test/v1")
    monkeypatch.setattr(settings, "ai_bot_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_bot_model", "test-model")

    def broken_post(url, **kwargs):
        raise RuntimeError("provider down")

    monkeypatch.setattr(ai_bot.httpx, "post", broken_post)
    with TestClient(app) as client:
        token = register_and_login(client, "670000022")
        response = client.post(
            "/support/chat",
            headers={**auth_header(token), "Accept-Language": "fr"},
            json={"message": "Où est mon forfait ?"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "error"
        assert response.json()["answer"] == ""


def test_totp_enrollment_enforced_on_login():
    with TestClient(app) as client:
        admin = admin_token(client)
        setup = client.post("/me/totp/setup", headers=auth_header(admin))
        assert setup.status_code == 200, setup.text
        secret = setup.json()["secret"]
        code = pyotp.TOTP(secret).now()
        assert client.post("/me/totp/enable", headers=auth_header(admin), json={"code": code}).status_code == 200
        required = client.post("/auth/login", json={"phone": "sanzoked@gmail.com", "password": "TestAdmin123!"})
        assert required.status_code == 428
        good = client.post("/auth/login", json={
            "phone": "sanzoked@gmail.com", "password": "TestAdmin123!",
            "totp_code": pyotp.TOTP(secret).now(),
        })
        assert good.status_code == 200, good.text
        admin = good.json()["access_token"]
        assert client.post("/me/totp/disable", headers=auth_header(admin), json={"code": pyotp.TOTP(secret).now()}).status_code == 200


def test_duration_presets_and_hour_granularity():
    with TestClient(app) as client:
        packages = {p["slug"]: p for p in client.get("/packages", headers={"Accept-Language": "en"}).json()}
        assert packages["pass-5h"]["duration_hours"] == 5
        assert packages["pass-5h"]["duration_label"] == "5 hours"
        assert packages["pass-3j"]["duration_hours"] == 72
        assert packages["pass-1s"]["duration_hours"] == 168
        assert packages["pass-1m"]["duration_hours"] == 720
        assert packages["data-5gb"]["duration_hours"] == 720
        assert packages["pass-custom"]["customizable"] is True
        assert packages["pass-custom"]["duration_hours"] == 0
        assert packages["pass-custom"]["duration_label"] == "Custom"


def test_custom_plan_quote_and_purchase_uses_chosen_hours():
    with TestClient(app) as client:
        rules = client.get("/pricing-rules").json()
        assert rules["xaf_per_hour"] > 0 and rules["xaf_per_gb"] > 0
        quote = client.post("/packages/quote", json={"hours": 5, "data_gb": 2, "device_limit": 1})
        assert quote.status_code == 200, quote.text
        expected = max(rules["min_xaf"], 5 * rules["xaf_per_hour"] + 2 * rules["xaf_per_gb"])
        assert quote.json()["price_xaf"] == expected

        token = register_and_login(client, "670000099")
        custom = next(p for p in client.get("/packages").json() if p["slug"] == "pass-custom")
        bad = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": custom["id"], "provider": "manual", "phone": "670000099",
            "idempotency_key": "custom-bad",
        })
        assert bad.status_code == 400

        purchase = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": custom["id"], "provider": "manual", "phone": "670000099",
            "idempotency_key": "custom-good", "custom_hours": 5, "custom_data_gb": 2,
        })
        assert purchase.status_code == 200, purchase.text
        assert purchase.json()["amount_xaf"] == expected

        admin = admin_token(client)
        attach_proof(client, token, purchase.json()["id"], purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670000001")
        confirmed = client.post(
            f"/admin/payments/{purchase.json()['id']}/confirm",
            headers=auth_header(admin), json={"note": "custom plan"},
        )
        assert confirmed.status_code == 200, confirmed.text

        from app.db import SessionLocal
        from app.models import Payment, Subscription, User
        db = SessionLocal()
        try:
            user = db.query(User).filter_by(phone="237670000099").first()
            payment_row = db.get(Payment, purchase.json()["id"])
            assert payment_row.ledger["custom"] == {"hours": 5, "data_gb": 2, "device_limit": 1, "unlimited": False}
            sub = db.query(Subscription).filter_by(user_id=user.id).first()
            assert sub is not None
            assert sub.data_total_gb == 2
            from datetime import datetime, timezone
            expires = sub.expires_at.replace(tzinfo=timezone.utc) if sub.expires_at.tzinfo is None else sub.expires_at
            delta = (expires - datetime.now(timezone.utc)).total_seconds() / 3600
            assert 4.9 < delta <= 5.0, delta
        finally:
            db.close()


def test_requested_duration_presets_have_published_prices():
    with TestClient(app) as client:
        packages = {p["slug"]: p for p in client.get("/packages", headers={"Accept-Language": "en"}).json()}
        expected = {
            "pass-5h": (5, 500, False),
            "pass-1j": (24, 600, False),
            "pass-3j": (72, 700, False),
            "pass-1s": (168, 1200, False),
            "pass-2s": (336, 1800, False),
            "pass-1m": (720, 2500, False),
        }
        for slug, (hours, price, unlimited) in expected.items():
            p = packages[slug]
            assert p["duration_hours"] == hours, slug
            assert p["price_xaf"] == price, slug
            assert p["unlimited"] is unlimited, slug

        unlimited_expected = {
            "pass-5h-unlim": (5, 200),
            "pass-1j-unlim": (24, 480),
            "pass-3j-unlim": (72, 1440),
            "pass-1s-unlim": (168, 3360),
            "pass-2s-unlim": (336, 6720),
            "pass-1m-unlim": (720, 14400),
        }
        for slug, (hours, price) in unlimited_expected.items():
            p = packages[slug]
            assert p["duration_hours"] == hours, slug
            assert p["price_xaf"] == price, slug
            assert p["unlimited"] is True and p["data_label"] == "Unlimited", slug


def test_unlimited_quote_and_settlement_have_no_gb_cap():
    with TestClient(app) as client:
        rules = client.get("/pricing-rules").json()
        assert rules["xaf_per_hour_unlimited"] > 0

        quote = client.post("/packages/quote", headers={"Accept-Language": "en"}, json={"hours": 72, "unlimited": True})
        assert quote.status_code == 200, quote.text
        assert quote.json()["price_xaf"] == 72 * rules["xaf_per_hour_unlimited"]
        assert quote.json()["unlimited"] is True
        assert quote.json()["data_label"] == "Unlimited"

        # A capped quote at the same length still charges for volume.
        capped = client.post("/packages/quote", json={"hours": 72, "data_gb": 5}).json()
        assert capped["price_xaf"] > quote.json()["price_xaf"]

        token = register_and_login(client, "670000100")
        custom = next(p for p in client.get("/packages").json() if p["slug"] == "pass-custom")
        purchase = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": custom["id"], "provider": "manual", "phone": "670000100",
            "idempotency_key": "unlim-custom-1", "custom_hours": 72, "custom_unlimited": True,
        })
        assert purchase.status_code == 200, purchase.text
        assert purchase.json()["amount_xaf"] == quote.json()["price_xaf"]

        admin = admin_token(client)
        attach_proof(client, token, purchase.json()["id"], purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670000001")
        confirmed = client.post(
            f"/admin/payments/{purchase.json()['id']}/confirm",
            headers=auth_header(admin), json={"note": "unlimited custom"},
        )
        assert confirmed.status_code == 200, confirmed.text

        from app.db import SessionLocal
        from app.models import Subscription, User
        from datetime import datetime, timezone
        db = SessionLocal()
        try:
            user = db.query(User).filter_by(phone="237670000100").first()
            sub = db.query(Subscription).filter_by(user_id=user.id).first()
            assert sub is not None and sub.unlimited is True
            assert sub.data_total_gb == 0
            expires = sub.expires_at.replace(tzinfo=timezone.utc) if sub.expires_at.tzinfo is None else sub.expires_at
            delta = (expires - datetime.now(timezone.utc)).total_seconds() / 3600
            assert 71.9 < delta <= 72.0, delta
        finally:
            db.close()

        me = client.get("/dashboard", headers=auth_header(token)).json()
        assert me["subscription"]["unlimited"] is True
        assert me["subscription"]["data_remaining_gb"] is None


def test_custom_device_limit_is_charged_and_applied():
    with TestClient(app) as client:
        token = register_and_login(client, "670000101")
        custom = next(p for p in client.get("/packages").json() if p["slug"] == "pass-custom")
        purchase = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": custom["id"], "provider": "manual", "phone": "670000101",
            "idempotency_key": "custom-devices-3", "custom_hours": 10, "custom_data_gb": 1,
            "custom_device_limit": 3,
        })
        assert purchase.status_code == 200, purchase.text
        expected = max(200, 10 * 50 + 1 * 100)
        assert purchase.json()["amount_xaf"] == expected

        too_many = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": custom["id"], "provider": "manual", "phone": "670000101",
            "idempotency_key": "custom-devices-4", "custom_hours": 10, "custom_data_gb": 1,
            "custom_device_limit": 4,
        })
        assert too_many.status_code == 400

        admin = admin_token(client)
        attach_proof(client, token, purchase.json()["id"], purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670000001")
        assert client.post(
            f"/admin/payments/{purchase.json()['id']}/confirm",
            headers=auth_header(admin), json={"note": "3 devices"},
        ).status_code == 200

        from app.db import SessionLocal
        from app.models import Payment, Subscription, User
        db = SessionLocal()
        try:
            user = db.query(User).filter_by(phone="237670000101").first()
            payment_row = db.get(Payment, purchase.json()["id"])
            assert payment_row.ledger["custom"]["device_limit"] == 3
            sub = db.query(Subscription).filter_by(user_id=user.id).first()
            assert sub is not None and sub.device_limit == 3
        finally:
            db.close()


def test_english_dashboard_uses_english_plan_name():
    with TestClient(app) as client:
        token = register_and_login(client, "670000102")
        package = next(p for p in client.get("/packages").json() if p["slug"] == "data-5gb")
        purchase = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": package["id"], "provider": "manual", "phone": "670000102",
            "idempotency_key": "english-plan-1",
        })
        admin = admin_token(client)
        attach_proof(client, token, purchase.json()["id"], purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670000001")
        assert client.post(
            f"/admin/payments/{purchase.json()['id']}/confirm",
            headers=auth_header(admin), json={"note": "english labels"},
        ).status_code == 200
        dashboard = client.get(
            "/dashboard", headers={**auth_header(token), "Accept-Language": "en"},
        ).json()
        assert dashboard["subscription"]["package"] == "5 GB"
        assert dashboard["subscription"]["data_label"] == "5 GB"


def test_admin_tabs_and_management_actions():
    with TestClient(app) as client:
        admin = admin_token(client)
        headers = auth_header(admin)
        for endpoint in [
            "/admin/overview", "/admin/customers", "/admin/packages", "/admin/payments",
            "/admin/servers", "/admin/audit", "/admin/staff", "/admin/promo-codes",
            "/admin/support/tickets", "/admin/settings/whatsapp_number",
            "/admin/devices", "/admin/reports/transactions.csv",
        ]:
            response = client.get(endpoint, headers=headers)
            assert response.status_code == 200, endpoint

        server = client.post("/admin/servers", headers=headers, json={
            "name": "Test node", "region": "Douala", "endpoint": "127.0.0.1:51820",
            "public_key": "test-key", "status": "active", "capacity": 10,
        })
        assert server.status_code == 200, server.text
        assert client.patch(
            f"/admin/servers/{server.json()['id']}", headers=headers, json={"capacity": 20},
        ).status_code == 200

        promo = client.post("/admin/promo-codes", headers=headers, json={
            "code": "ADMINTAB", "discount_xaf": 100, "max_uses": 5,
        })
        assert promo.status_code == 200, promo.text
        promo_id = promo.json()["id"]
        assert client.patch(
            f"/admin/promo-codes/{promo_id}?active=false", headers=headers, json={},
        ).status_code == 200

        package = client.post("/admin/packages", headers=headers, json={
            "slug": "admin-tab-test", "name_fr": "Test 1 Go", "name_en": "Test 1 GB",
            "description_fr": "", "description_en": "", "data_gb": 1, "price_xaf": 300,
        })
        assert package.status_code == 200, package.text
        package_id = package.json()["id"]
        assert client.delete(f"/admin/packages/{package_id}", headers=headers).status_code == 200


def test_node_telemetry_updates_dashboard_state(monkeypatch):
    monkeypatch.setattr(settings, "vpn_node_api_token", "node-secret")
    with TestClient(app) as client:
        token = register_and_login(client, "670000103")
        package = next(p for p in client.get("/packages").json() if p["slug"] == "pass-1j")
        purchase = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": package["id"], "provider": "manual", "phone": "670000103",
            "idempotency_key": "telemetry-1",
        })
        admin = admin_token(client)
        attach_proof(client, token, purchase.json()["id"], purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670000001")
        client.post(
            f"/admin/payments/{purchase.json()['id']}/confirm",
            headers=auth_header(admin), json={"note": "telemetry test"},
        )
        assert client.post("/devices", headers=auth_header(token), json={
            "public_key": "node-telemetry-key-2026", "label": "Phone",
        }).status_code == 200
        sub_id = client.get("/dashboard", headers=auth_header(token)).json()["subscription"]["id"]

        assert client.post("/node/traffic", json={
            "bytes_in": 10, "bytes_out": 10, "subscription_id": sub_id,
        }).status_code == 403
        assert client.post(
            "/node/traffic",
            headers={"x-node-token": "node-secret"},
            json={"bytes_in": 1024**3, "bytes_out": 0, "subscription_id": sub_id},
        ).status_code == 200
        session = client.post(
            "/node/session", headers={"x-node-token": "node-secret"},
            json={"public_key": "node-telemetry-key-2026", "state": "connected"},
        )
        assert session.status_code == 200, session.text
        dashboard = client.get("/dashboard", headers=auth_header(token)).json()
        assert dashboard["subscription"]["connection_state"] == "CONNECTED"
        assert dashboard["subscription"]["data_used_gb"] > 0


def test_newest_purchase_is_the_active_subscription():
    with TestClient(app) as client:
        token = register_and_login(client, "670000104")
        admin = admin_token(client)
        packages = {p["slug"]: p for p in client.get("/packages", headers={"Accept-Language": "en"}).json()}
        for index, slug in enumerate(["pass-1m", "pass-5h"]):
            purchase = client.post("/payments/purchase", headers=auth_header(token), json={
                "package_id": packages[slug]["id"], "provider": "manual", "phone": "670000104",
                "idempotency_key": f"newest-{index}",
            })
            assert purchase.status_code == 200, purchase.text
            attach_proof(client, token, purchase.json()["id"], purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670000001")
            assert client.post(
                f"/admin/payments/{purchase.json()['id']}/confirm",
                headers=auth_header(admin), json={"note": "newest plan"},
            ).status_code == 200
            subscription = client.get(
                "/dashboard", headers={**auth_header(token), "Accept-Language": "en"},
            ).json()["subscription"]
            assert subscription["package"] == packages[slug]["name"]


def test_bulk_discount_applies_at_2000_and_above_for_all_plan_types():
    with TestClient(app) as client:
        rule = client.get("/settings").json()["bulk_discount"]
        assert rule == {"min_xaf": 2000, "percent": 20, "enabled": True}

        packages = {p["slug"]: p for p in client.get("/packages").json()}

        # Below threshold: list price is charged in full.
        small = packages["data-5gb"]
        assert small["price_xaf"] == 1000
        assert small["discount_xaf"] == 0
        assert small["final_price_xaf"] == 1000

        # Fixed package at/above threshold shows the reduced price publicly.
        for slug, price, discounted in [
            ("data-10gb", 2000, 1600),
            ("data-20gb", 4000, 3200),
            ("pass-1m-unlim", 14400, 11520),
        ]:
            pkg = packages[slug]
            assert pkg["price_xaf"] == price, slug
            assert pkg["discount_xaf"] == price - discounted, slug
            assert pkg["final_price_xaf"] == discounted, slug
            assert pkg["final_price_label"].startswith(f"{discounted:,}"), slug

        token = register_and_login(client, "670000200")

        # Fixed package purchase carries the discount in the ledger and total.
        purchase = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": packages["data-20gb"]["id"], "provider": "manual",
            "phone": "670000200", "idempotency_key": "bulk-fixed-1",
        })
        assert purchase.status_code == 200, purchase.text
        body = purchase.json()
        assert body["base_xaf"] == 4000
        assert body["bulk_discount_xaf"] == 800
        assert body["promo_discount_xaf"] == 0
        assert body["discount_xaf"] == 800
        assert body["amount_xaf"] == 3200

        # Custom plans get the same rule at quote time.
        quote = client.post("/packages/quote", json={
            "hours": 24, "data_gb": 30, "device_limit": 1,
        }).json()
        assert quote["price_xaf"] >= 2000
        assert quote["discount_xaf"] == quote["price_xaf"] - quote["final_price_xaf"]
        assert quote["final_price_xaf"] == quote["price_xaf"] * 80 // 100

        # And at purchase time.
        custom = packages["pass-custom"]
        buy_custom = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": custom["id"], "provider": "manual", "phone": "670000200",
            "idempotency_key": "bulk-custom-1", "custom_hours": 24, "custom_data_gb": 30,
        })
        assert buy_custom.status_code == 200, buy_custom.text
        assert buy_custom.json()["amount_xaf"] == quote["final_price_xaf"]
        assert buy_custom.json()["bulk_discount_xaf"] == quote["discount_xaf"]

        # Below-threshold custom purchase is unchanged.
        cheap = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": custom["id"], "provider": "manual", "phone": "670000200",
            "idempotency_key": "bulk-custom-small", "custom_hours": 1, "custom_data_gb": 1,
        })
        assert cheap.status_code == 200, cheap.text
        assert cheap.json()["bulk_discount_xaf"] == 0
        assert cheap.json()["amount_xaf"] == max(200, 1 * 50 + 1 * 100)


def test_bulk_discount_stacks_with_promo_without_going_negative():
    with TestClient(app) as client:
        admin = admin_token(client)
        promo = client.post("/admin/promo-codes", headers=auth_header(admin), json={
            "code": "BIGSALE", "description": "Stacking check", "discount_xaf": 5000, "max_uses": 2,
        })
        assert promo.status_code == 200, promo.text
        token = register_and_login(client, "670000201")
        package = next(p for p in client.get("/packages").json() if p["slug"] == "data-10gb")
        buy = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": package["id"], "provider": "manual", "phone": "670000201",
            "idempotency_key": "bulk-promo-1", "promo_code": "BIGSALE",
        })
        assert buy.status_code == 200, buy.text
        body = buy.json()
        # 2000 base: 400 volume discount plus a 5000 promo would zero the order.
        # The margin rule caps total discounts at 65%, so 700 XAF is retained.
        assert body["bulk_discount_xaf"] == 400
        assert body["promo_discount_xaf"] == 900
        assert body["amount_xaf"] == 700
        assert body["margin_cap_percent"] == 65


def _email_signup(client: TestClient, email: str, phone: str) -> tuple[str, str]:
    started = client.post("/auth/email/request", json={"email": email})
    assert started.status_code == 200, started.text
    otp = started.json()["dev_otp"]
    login = client.post("/auth/email/login", json={
        "email": email, "code": otp, "phone": phone, "full_name": "Email Customer",
    })
    assert login.status_code == 200, login.text
    return login.json()["access_token"], otp


def test_owner_login_is_email_and_password():
    with TestClient(app) as client:
        good = client.post("/auth/login", json={"phone": "sanzoked@gmail.com", "password": "TestAdmin123!"})
        assert good.status_code == 200, good.text
        body = good.json()
        assert body["user"]["role"] == "super_admin"
        assert body["user"]["email"] == "sanzoked@gmail.com"
        assert client.get("/me", headers=auth_header(body["access_token"])).json()["email"] == "sanzoked@gmail.com"

        bad = client.post("/auth/login", json={"phone": "sanzoked@gmail.com", "password": "wrong"})
        assert bad.status_code == 401


def test_login_accepts_full_name_email_and_number():
    with TestClient(app) as client:
        created = client.post("/auth/register", json={
            "phone": "670333444", "email": "name.login@example.com",
            "full_name": "Unique Name Login", "password": "Customer123!",
        })
        otp = created.json()["dev_otp"]
        client.post("/auth/verify-otp", json={"identifier": "name.login@example.com", "code": otp})
        token = client.post("/auth/login", json={
            "phone": "670333444", "password": "Customer123!",
        }).json()["access_token"]
        me = client.get("/me", headers=auth_header(token)).json()
        name = me["full_name"]
        assert name == "Unique Name Login"

        by_name = client.post("/auth/login", json={"phone": name, "password": "Customer123!"})
        assert by_name.status_code == 200, by_name.text
        assert by_name.json()["user"]["phone"] == "237670333444"

        by_number = client.post("/auth/login", json={"phone": "670333444", "password": "Customer123!"})
        assert by_number.status_code == 200
        by_email = client.post("/auth/login", json={
            "phone": "sanzoked@gmail.com", "password": "TestAdmin123!",
        })
        assert by_email.status_code == 200

        wrong = client.post("/auth/login", json={"phone": name, "password": "nope"})
        assert wrong.status_code == 401


def test_signup_is_passwordless_and_code_goes_to_email():
    with TestClient(app) as client:
        started = client.post("/auth/register", json={
            "phone": "670444555", "email": "signup.cm@example.com",
            "full_name": "Nouveau Client",
        })
        assert started.status_code == 200, started.text
        body = started.json()
        assert body["email"] == "signup.cm@example.com"
        assert body["email_delivery"] in {"smtp_not_configured", "sent", "failed"}
        otp = body["dev_otp"]

        # No customer-chosen password: the email code completes sign-in.
        login = client.post("/auth/email/login", json={
            "email": "signup.cm@example.com", "code": otp, "phone": "670444555",
        })
        assert login.status_code == 200, login.text
        me = client.get("/me", headers=auth_header(login.json()["access_token"])).json()
        assert me["full_name"] == "Nouveau Client"
        assert me["phone"] == "237670444555"

        # A duplicate email cannot be registered again.
        dup = client.post("/auth/register", json={
            "phone": "670555666", "email": "signup.cm@example.com", "full_name": "Autre",
        })
        assert dup.status_code == 409


def test_customer_email_otp_binds_one_phone_and_one_device():
    with TestClient(app) as client:
        token, _ = _email_signup(client, "client.cm@example.com", "670111222")
        me = client.get("/me", headers=auth_header(token)).json()
        assert me["email"] == "client.cm@example.com"
        assert me["phone"] == "237670111222"

        # Same phone cannot be bound to a second email account.
        started = client.post("/auth/email/request", json={"email": "second.cm@example.com"})
        otp = started.json()["dev_otp"]
        clash = client.post("/auth/email/login", json={
            "email": "second.cm@example.com", "code": otp, "phone": "670111222",
        })
        assert clash.status_code == 409

        # Email delivery status is honest when SMTP is not configured.
        assert started.json()["email_delivery"] in {"smtp_not_configured", "sent", "failed"}


def test_proof_required_and_one_click_email_approval():
    with TestClient(app) as client:
        token, _ = _email_signup(client, "proof.cm@example.com", "670222333")
        package = next(p for p in client.get("/packages").json() if p["slug"] == "data-5gb")
        purchase = client.post("/payments/purchase", headers=auth_header(token), json={
            "package_id": package["id"], "provider": "manual", "phone": "670222333",
            "idempotency_key": "proof-flow-1",
        })
        assert purchase.status_code == 200, purchase.text
        payment = purchase.json()
        admin = client.post("/auth/login", json={"phone": "sanzoked@gmail.com", "password": "TestAdmin123!"}).json()["access_token"]

        # No proof: cannot confirm, and no approval link can be sent.
        blocked = client.post(f"/admin/payments/{payment['id']}/confirm",
                              headers=auth_header(admin), json={"note": "no proof"})
        assert blocked.status_code == 409 and blocked.json()["detail"] == "proof_required"
        blocked_link = client.post(f"/admin/payments/{payment['id']}/approval-link", headers=auth_header(admin))
        assert blocked_link.status_code == 409

        # Customer uploads proof; customer still cannot confirm themselves.
        uploaded = client.post(f"/payments/{payment['id']}/proof", headers=auth_header(token), json={
            "image_base64": MINIMAL_PNG, "file_name": "receipt.png",
            "amount_xaf": payment["amount_xaf"], "reference": payment["reference"], "phone": "670222333",
        })
        assert uploaded.status_code == 200, uploaded.text
        assert uploaded.json()["status"] in {"verified", "needs_review"}
        admin_rows = client.get("/admin/payments", headers=auth_header(admin)).json()
        admin_row = next(row for row in admin_rows if row["id"] == payment["id"])
        assert admin_row["proof_status"] in {"verified", "needs_review"}
        proof_file = client.get(f"/admin/payments/{payment['id']}/proof/file", headers=auth_header(admin))
        assert proof_file.status_code == 200, proof_file.text
        assert proof_file.content.startswith(b"\x89PNG")
        self_confirm = client.post(f"/payments/{payment['id']}/confirm")
        assert self_confirm.status_code == 404

        # Owner receives a signed one-click link and one click settles payment.
        link = client.post(f"/admin/payments/{payment['id']}/approval-link", headers=auth_header(admin))
        assert link.status_code == 200, link.text
        assert "/api/admin/payments/approve/" in link.json()["url"]
        token_value = link.json()["url"].rsplit("/", 1)[-1]
        approved = client.get(f"/admin/payments/approve/{token_value}")
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "SUCCESSFUL"
        assert client.get(f"/admin/payments/approve/{token_value}").status_code == 409

        payments = client.get("/payments", headers=auth_header(token)).json()
        assert payments[0]["proof_status"] in {"verified", "needs_review"}


def test_deposit_numbers_are_public_and_admin_editable():
    with TestClient(app) as client:
        assert client.get("/settings").json()["deposit_numbers"]["mtn_momo"] == "653852841 — Bryan SERAPHIN"
        admin = client.post("/auth/login", json={"phone": "sanzoked@gmail.com", "password": "TestAdmin123!"}).json()["access_token"]
        saved = client.post("/admin/settings/deposit_numbers", headers=auth_header(admin), json={
            "value": {"mtn_momo": "670000999", "orange_money": "690000999", "note": "Pay then upload receipt"},
        })
        assert saved.status_code == 200, saved.text
        public = client.get("/settings").json()["deposit_numbers"]
        assert public["mtn_momo"] == "670000999"
        assert public["orange_money"] == "690000999"


def test_customer_declared_fields_never_unlock_auto_confirmation():
    """A typed amount/reference is a claim, not proof read from the screenshot."""
    with TestClient(app) as client:
        token = register_and_login(client, "670555777")
        package = next(p for p in client.get("/packages").json() if p["slug"] == "data-5gb")
        purchase = client.post(
            "/payments/purchase",
            headers=auth_header(token),
            json={
                "package_id": package["id"], "provider": "manual",
                "phone": "670555777", "idempotency_key": "declared-only-1",
            },
        )
        assert purchase.status_code == 200, purchase.text
        result = attach_proof(
            client, token, purchase.json()["id"],
            purchase.json()["amount_xaf"], purchase.json()["reference"], "+237670555777",
        )
        assert result["status"] == "needs_review"
        assert result["verification"]["auto_verified"] is False
        assert result["verification"]["image_derived"] is False
        assert "deposit_account" in result["verification"]["missing"]
        assert client.get("/payments", headers=auth_header(token)).json()[0]["status"] == "PENDING"


def test_china_smtp_transport_is_separate(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.cm.invalid")
    monkeypatch.setattr(settings, "smtp_from", "cm@example.invalid")
    monkeypatch.setattr(settings, "smtp_user", "cm@example.invalid")
    monkeypatch.setattr(settings, "smtp_password", "cm-secret")
    monkeypatch.setattr(settings, "smtp_cn_host", "smtp.cn.invalid")
    monkeypatch.setattr(settings, "smtp_cn_port", 465)
    monkeypatch.setattr(settings, "smtp_cn_user", "cn@example.invalid")
    monkeypatch.setattr(settings, "smtp_cn_password", "cn-secret")
    monkeypatch.setattr(settings, "smtp_cn_from", "cn@example.invalid")
    monkeypatch.setattr(settings, "smtp_cn_tls", False)

    cm = emailer.transport_for("cm")
    cn = emailer.transport_for("cn")
    assert cm.host == "smtp.cm.invalid"
    assert cn.host == "smtp.cn.invalid"
    assert cn.port == 465 and cn.tls is False
    assert cn.sender == "cn@example.invalid"
    assert cn.password != cm.password

    monkeypatch.setattr(settings, "smtp_cn_host", "")
    assert emailer.transport_for("cn").host == "smtp.cm.invalid"


def test_region_email_identity_and_chinese_body(monkeypatch):
    from email.header import decode_header, make_header
    from email.utils import parseaddr

    monkeypatch.setattr(settings, "smtp_from", "cm@example.invalid")
    monkeypatch.setattr(settings, "smtp_cn_from", "cn@example.invalid")
    monkeypatch.setattr(settings, "smtp_cn_host", "smtp.cn.invalid")

    assert emailer.brand_for("cm") == "LoweVPN Cameroon"
    assert emailer.brand_for("cn") == "LoweVPN 中国"
    assert emailer.subject_for("verification_code", "cm", "fr") == "LoweVPN Cameroon — Votre code de vérification"
    assert emailer.subject_for("verification_code", "cn", "zh") == "LoweVPN 中国 — 您的验证码"
    assert "验证码" in emailer.otp_body("123456", "zh", "cn")
    assert "LoweVPN 中国" in emailer.otp_body("123456", "zh", "cn")
    assert "LoweVPN Cameroon" in emailer.otp_body("123456", "fr", "cm")
    assert "待确认" in emailer.approval_body(7, 1000, "https://example.invalid", "zh", "cn")

    cn_name, cn_address = parseaddr(emailer.from_header("cn"))
    cm_name, cm_address = parseaddr(emailer.from_header("cm"))
    assert str(make_header(decode_header(cn_name))) == "LoweVPN 中国"
    assert cn_address == "cn@example.invalid"
    assert str(make_header(decode_header(cm_name))) == "LoweVPN Cameroon"
    assert cm_address == "cm@example.invalid"


def test_manual_deposit_provider_is_available_in_production(monkeypatch):
    from app.payments import available_providers, get_provider

    monkeypatch.setattr(settings, "app_env", "production")
    assert settings.is_production
    assert "manual" in available_providers(settings)
    provider = get_provider("manual")
    assert provider is not None
    # A deposit can never settle itself; only admin confirmation does that.
    assert provider.verify(settings, None, None, {}, {}) is False


def test_china_qr_purchase_proof_and_admin_confirmation():
    with TestClient(app) as client:
        cn_headers = {"Accept-Language": "zh", "X-LoweVPN-Region": "cn"}
        token, _ = _email_signup(client, "qr.cn@example.com", "13800138000")
        packages = client.get("/packages", headers=cn_headers).json()
        pkg = next(p for p in packages if p["slug"] == "cn-data-5gb")
        assert pkg["price_cny"] == 29 and pkg["id"] > 0

        purchase = client.post("/payments/purchase", headers={**auth_header(token), **cn_headers}, json={
            "package_id": pkg["id"], "provider": "manual", "phone": "13800138000",
            "idempotency_key": "cn-qr-flow-1",
        })
        assert purchase.status_code == 200, purchase.text
        payment = purchase.json()
        assert payment["currency"] == "CNY"
        assert payment["amount_label"] == "¥29"
        assert "screenshot" in payment["instructions"]

        admin = client.post("/auth/login", json={
            "phone": "sanzoked@gmail.com", "password": "TestAdmin123!",
        }).json()["access_token"]
        blocked = client.post(f"/admin/payments/{payment['id']}/confirm",
                              headers=auth_header(admin), json={"note": "no proof"})
        assert blocked.status_code == 409 and blocked.json()["detail"] == "proof_required"

        uploaded = client.post(f"/payments/{payment['id']}/proof", headers=auth_header(token), json={
            "image_base64": MINIMAL_PNG, "file_name": "cn-receipt.png",
            "amount_xaf": payment["amount_xaf"], "reference": payment["reference"],
            "phone": "13800138000",
        })
        assert uploaded.status_code == 200, uploaded.text
        confirmed = client.post(f"/admin/payments/{payment['id']}/confirm",
                                headers=auth_header(admin), json={"note": "QR receipt verified"})
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json()["status"] == "SUCCESSFUL"
        assert confirmed.json()["currency"] == "CNY"

        rows = client.get("/payments", headers={**auth_header(token), **cn_headers}).json()
        assert rows[0]["currency"] == "CNY" and rows[0]["amount_label"] == "¥29"


def test_community_missions_are_optional_and_reward_once():
    with TestClient(app) as client:
        token = register_and_login(client, "670000701")
        headers = {**auth_header(token), "Accept-Language": "en"}
        tasks = client.get("/community/tasks", headers=headers).json()
        assert len(tasks) == 5
        assert all(not item["claimed"] for item in tasks)
        join = next(item for item in tasks if item["id"] == "join_group")
        assert join["points"] == 10 and "chat.whatsapp.com" in join["link"]

        claim = client.post("/community/tasks/join_group/claim", headers=auth_header(token), json={"note": "joined"})
        assert claim.status_code == 200, claim.text
        assert claim.json()["balance"] >= 10
        assert client.post("/community/tasks/join_group/claim", headers=auth_header(token), json={}).status_code == 409

        feedback = client.post("/feedback", headers=auth_header(token), json={
            "stars": 5, "speed_ok": True, "comment": "Speed is good so far.",
        })
        assert feedback.status_code == 200, feedback.text
        assert feedback.json()["points"] == 5
        assert client.post("/feedback", headers=auth_header(token), json={"stars": 5}).status_code == 409

        refreshed = client.get("/community/tasks", headers=headers).json()
        assert next(item for item in refreshed if item["id"] == "join_group")["claimed"] is True
        ledger = client.get("/points/me", headers=auth_header(token)).json()["ledger"]
        assert any(row["reason"] == "feedback" for row in ledger)


def test_referral_reward_applies_only_to_first_deposit():
    with TestClient(app) as client:
        admin = admin_token(client)
        referrer_token = register_and_login(client, "670000702")
        code = client.get("/points/me", headers=auth_header(referrer_token)).json()["referral_code"]

        created = client.post("/auth/register", json={
            "phone": "670000703", "password": "Customer123!",
            "full_name": "Referred Customer", "referral_code": code,
        })
        assert created.status_code == 200, created.text
        otp = created.json()["dev_otp"]
        assert client.post("/auth/verify-otp", json={"identifier": "670000703", "code": otp}).status_code == 200
        referred = client.post("/auth/login", json={"phone": "670000703", "password": "Customer123!"}).json()["access_token"]

        packages = client.get("/packages").json()
        pkg = next(p for p in packages if p["slug"] == "data-5gb")

        def deposit(key: str):
            buy = client.post("/payments/purchase", headers=auth_header(referred), json={
                "package_id": pkg["id"], "provider": "manual", "phone": "670000703",
                "idempotency_key": key,
            })
            assert buy.status_code == 200, buy.text
            body = buy.json()
            attach_proof(client, referred, body["id"], body["amount_xaf"], body["reference"], "+237670000703")
            assert client.post(f"/admin/payments/{body['id']}/confirm", headers=auth_header(admin), json={}).status_code == 200

        deposit("referral-first-1")
        referrer = client.get("/points/me", headers=auth_header(referrer_token)).json()
        assert referrer["referred_sales"] == 1
        assert referrer["balance"] >= 10
        balance_after_first = referrer["balance"]

        deposit("referral-second-1")
        again = client.get("/points/me", headers=auth_header(referrer_token)).json()
        assert again["referred_sales"] == 1
        assert again["balance"] == balance_after_first


def test_points_reduce_package_price_inside_margin_cap():
    with TestClient(app) as client:
        token = register_and_login(client, "670000704")
        headers = auth_header(token)
        assert client.post("/community/tasks/join_group/claim", headers=headers, json={}).status_code == 200
        assert client.get("/points/me", headers=headers).json()["balance"] == 10

        pkg = next(p for p in client.get("/packages").json() if p["slug"] == "data-5gb")
        buy = client.post("/payments/purchase", headers=headers, json={
            "package_id": pkg["id"], "provider": "manual", "phone": "670000704",
            "idempotency_key": "points-discount-1", "use_points": True,
        })
        assert buy.status_code == 200, buy.text
        body = buy.json()
        assert body["points_discount_xaf"] == 100
        assert body["amount_xaf"] == 900
        assert body["margin_cap_percent"] == 65
        assert client.get("/points/me", headers=headers).json()["balance"] == 0


def test_friday_offer_is_friday_only():
    from datetime import datetime, timedelta, timezone

    from app.promo import friday_offer

    tz = timezone(timedelta(hours=1))
    friday = datetime(2026, 12, 18, 12, tzinfo=tz)
    saturday = datetime(2026, 12, 19, 12, tzinfo=tz)
    assert friday.weekday() == 4 and saturday.weekday() == 5

    offer = friday_offer(friday)
    assert offer["active"] is True
    assert offer["discount_percent"] in (10, 15, 20, 25)
    assert friday_offer(saturday) == {"active": False}


def test_cancel_approval_link_and_revoke_vip_after_mistake():
    import jwt

    with TestClient(app) as client:
        admin = admin_token(client)
        token = register_and_login(client, "670000706")
        headers = auth_header(token)
        pkg = next(p for p in client.get("/packages").json() if p["slug"] == "data-5gb")

        def deposit(key: str) -> dict:
            buy = client.post("/payments/purchase", headers=headers, json={
                "package_id": pkg["id"], "provider": "manual", "phone": "670000706",
                "idempotency_key": key,
            })
            assert buy.status_code == 200, buy.text
            body = buy.json()
            attach_proof(client, token, body["id"], body["amount_xaf"], body["reference"], "+237670000706")
            return body

        pending = deposit("approval-cancel-1")
        link = client.post(f"/admin/payments/{pending['id']}/approval-link", headers=auth_header(admin))
        assert link.status_code == 200, link.text
        signed = link.json()["url"].rsplit("/", 1)[1]
        payload = jwt.decode(signed, settings.secret_key, algorithms=["HS256"])
        assert payload["exp"] - payload["iat"] == 180

        cancelled = client.post(f"/admin/payments/{pending['id']}/cancel-approval", headers=auth_header(admin))
        assert cancelled.status_code == 200, cancelled.text
        blocked = client.get(f"/admin/payments/approve/{signed}")
        assert blocked.status_code == 409

        settled = deposit("vip-revoke-1")
        confirmed = client.post(f"/admin/payments/{settled['id']}/confirm", headers=auth_header(admin), json={"note": "test"})
        assert confirmed.status_code == 200, confirmed.text
        revoked = client.post(f"/admin/payments/{settled['id']}/revoke-vip", headers=auth_header(admin))
        assert revoked.status_code == 200, revoked.text
        assert revoked.json()["revoked"] is True



def test_host_and_path_override_stale_region_header():
    """cn.lowevpn.com must never inherit Cameroon from browser storage."""
    with TestClient(app) as client:
        cm = client.get("/settings", headers={
            "Host": "cm.lowevpn.com", "X-LoweVPN-Region": "cn", "Accept-Language": "fr",
        }).json()
        assert cm["region"] == "cm"
        assert cm["currency"] == "XAF"

        cn = client.get("/settings", headers={
            "Host": "cn.lowevpn.com", "X-LoweVPN-Region": "cm", "Accept-Language": "",
        }).json()
        assert cn["region"] == "cn"
        assert cn["currency"] == "CNY"
        assert cn["brand"] == "LOWEVPN 中国"
        assert cn["default_language"] == "zh"

        cn_packages = client.get("/packages", headers={"Host": "cn.lowevpn.com"}).json()
        assert cn_packages
        assert all(p["slug"].startswith("cn-") for p in cn_packages)

        generic = client.get("/settings", headers={
            "Host": "example.test", "X-LoweVPN-Region": "cn",
        }).json()
        assert generic["region"] == "cn"


def test_recovery_code_is_emailed_and_normalized_email_verifies():
    with TestClient(app) as client:
        created = client.post("/auth/register", json={
            "phone": "670000777", "email": "reset.user@example.com",
            "full_name": "Reset User", "password": "OldPass123!",
        })
        assert created.status_code == 200, created.text

        recovery = client.post("/auth/request-otp", json={"identifier": "RESET.User@Example.com"})
        assert recovery.status_code == 200, recovery.text
        body = recovery.json()
        assert body["email_delivery"] in {"sent", "smtp_not_configured", "failed"}
        assert body["dev_otp"]

        reset = client.post("/auth/reset-password", json={
            "identifier": "reset.user@example.com",
            "code": body["dev_otp"], "new_password": "BrandNew123!",
        })
        assert reset.status_code == 200, reset.text
        assert client.post("/auth/login", json={
            "phone": "reset.user@example.com", "password": "BrandNew123!",
        }).status_code == 200


def test_email_login_without_phone_does_not_persist_account():
    with TestClient(app) as client:
        email = "no.phone@example.com"
        requested = client.post("/auth/email/request", json={"email": email})
        assert requested.status_code == 200, requested.text
        code = requested.json()["dev_otp"]
        response = client.post("/auth/email/login", json={"email": email, "code": code})
        assert response.status_code == 428, response.text

        admin = admin_token(client)
        customers = client.get("/admin/customers", headers=auth_header(admin)).json()
        assert all(c.get("email") != email for c in customers)


def test_cors_rejects_unknown_browser_origin():
    with TestClient(app) as client:
        blocked = client.get("/settings", headers={"Origin": "https://evil.example"})
        assert blocked.headers.get("access-control-allow-origin") != "https://evil.example"
        allowed = client.get("/settings", headers={"Origin": "https://www.lowevpn.com"})
        assert allowed.headers.get("access-control-allow-origin") == "https://www.lowevpn.com"
