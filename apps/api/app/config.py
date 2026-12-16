from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "dev"
    secret_key: str = "dev-only-secret-change-me"
    database_url: str = "sqlite:///./lowevpn.db"
    auto_create_tables: bool = True
    dev_otp: bool = True
    admin_phone: str = ""
    admin_password: str = ""
    # Owner login is email-based. Credentials live in .env, never in source.
    admin_email: str = ""
    admin_notification_email: str = ""
    public_base_url: str = "http://localhost:5173"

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
        return self.app_env.lower() in {"prod", "production"}


settings = Settings()
