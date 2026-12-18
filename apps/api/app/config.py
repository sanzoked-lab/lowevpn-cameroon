from hashlib import sha256

from pydantic_settings import BaseSettings, SettingsConfigDict


# Compare fingerprints only; do not restore the published demo values.
_RETIRED_DEMO_EMAIL = "dc3fafd9257f8d43eae808fad0dc2e74d27e8bff062538af8be9b7b2419655d4"
_RETIRED_DEMO_PASSWORDS = {
    "3921f27b71c63787339bfe869833d9c216698a7faa9984c12860415d295f5184",
    "3eb3fe66b31e3b4d10fa70b5cad49c7112294af6ae4e476a1c405155d45aa121",
}


def is_retired_demo_identity(email: str | None) -> bool:
    return sha256((email or "").strip().lower().encode()).hexdigest() == _RETIRED_DEMO_EMAIL


def is_retired_demo_password(password: str) -> bool:
    return sha256(password.encode()).hexdigest() in _RETIRED_DEMO_PASSWORDS


class Settings(BaseSettings):
    app_env: str = "dev"
    secret_key: str = "dev-only-secret-change-me"
    database_url: str = "sqlite:///./lowevpn.db"
    auto_create_tables: bool = True
    dev_otp: bool = False
    admin_phone: str = ""
    admin_password: str = ""
    # Owner login is email-based. Credentials live in .env, never in source.
    admin_email: str = ""
    admin_notification_email: str = ""
    public_base_url: str = "http://localhost:5173"
    # Comma-separated browser origins allowed to call the API with credentials.
    cors_origins: str = ""

    # Outbound SMTP for email OTPs and one-click payment approval links.
    # Without these, codes are shown in-app in dev (dev_otp) and delivery is
    # recorded as "smtp_not_configured" — no email is silently claimed as sent.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_tls: bool = True

    # China edition can use a separate sender/password. Falls back to the
    # Cameroon SMTP settings when CN values are absent.
    smtp_cn_host: str = ""
    smtp_cn_port: int = 587
    smtp_cn_user: str = ""
    smtp_cn_password: str = ""
    smtp_cn_from: str = ""
    smtp_cn_tls: bool = True

    # Optional OpenAI-compatible vision endpoint for screenshot verification.
    proof_vision_api_url: str = ""
    proof_vision_api_key: str = ""
    proof_vision_model: str = ""
    # Only a proof whose fields were read from the image itself (vision) can
    # activate a plan. Customer-declared fields never satisfy auto-confirmation.
    auto_confirm_verified_proof: bool = False

    default_language: str = "fr"
    currency: str = "XAF"
    country_code: str = "CM"

    mtn_momo_subscription_key: str = ""
    mtn_momo_api_user: str = ""
    mtn_momo_api_key: str = ""
    mtn_momo_callback_host: str = ""
    mtn_momo_environment: str = "sandbox"

    orange_client_id: str = ""
    orange_client_secret: str = ""
    orange_merchant_key: str = ""
    orange_environment: str = "sandbox"
    payment_webhook_secret: str = ""

    whatsapp_number: str = "+8616670919265"
    whatsapp_number_2: str = "+237698189294"
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""

    # OpenAI-compatible chat completions endpoint for the support assistant.
    # All three values are required; otherwise the endpoint reports unavailable.
    ai_bot_api_url: str = ""
    ai_bot_api_key: str = ""
    ai_bot_model: str = ""
    ai_bot_timeout_seconds: float = 12.0

    vpn_mode: str = "disabled"
    vpn_server_public_key: str = ""
    vpn_server_endpoint: str = "demo.lowevpn.example:51820"
    vpn_node_api_url: str = ""
    vpn_node_api_token: str = ""

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in {"prod", "production"}

    @property
    def is_local(self) -> bool:
        return self.app_env.strip().lower() in {"dev", "development", "test"}

    @property
    def expose_dev_otp(self) -> bool:
        return self.is_local and self.dev_otp

    def validate_auth_startup(self) -> None:
        if not self.is_local and (self.dev_otp or len(self.secret_key.strip()) < 32):
            raise RuntimeError("Shared deployments require DEV_OTP=false and a unique SECRET_KEY (at least 32 characters)")
        if is_retired_demo_identity(self.admin_email) or (
            self.admin_password and is_retired_demo_password(self.admin_password)
        ):
            raise RuntimeError("Retired demo staff credentials are not permitted")
        if bool(self.admin_email.strip()) != bool(self.admin_password):
            raise RuntimeError("Set both ADMIN_EMAIL and ADMIN_PASSWORD, or leave both unset")


settings = Settings()
