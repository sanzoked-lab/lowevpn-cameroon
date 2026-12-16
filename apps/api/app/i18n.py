MESSAGES = {
    "fr": {
        "invalid_cameroon_phone": "Numéro camerounais invalide. Utilisez le format +237 6XX XXX XXX.",
        "authentication_required": "Veuillez vous connecter.",
        "invalid_session": "Session invalide ou expirée.",
        "account_inactive": "Compte désactivé.",
        "forbidden": "Accès refusé.",
        "invalid_credentials": "Nom, email, numéro ou mot de passe incorrect.",
        "ambiguous_name": "Plusieurs comptes portent ce nom. Utilisez votre email ou votre numéro.",
        "invalid_email": "Adresse email invalide.",
        "otp_invalid": "Code OTP incorrect ou expiré.",
        "package_unavailable": "Forfait indisponible.",
        "payment_provider_disabled": "Ce moyen de paiement n'est pas encore configuré.",
        "custom_plan_incomplete": "Indiquez la durée et le volume du forfait personnalisé.",
        "custom_plan_invalid": "Durée ou volume hors limites autorisées.",
        "custom_plan_not_allowed": "Les options personnalisées ne s'appliquent qu'au forfait personnalisé.",
        "payment_pending": "Paiement en attente de confirmation du prestataire.",
        "payment_confirmed": "Paiement confirmé.",
        "vpn_unconfigured": "Le serveur VPN n'est pas encore configuré.",
        "duplicate_payment": "Ce paiement a déjà été enregistré.",
        "promo_invalid": "Code promotionnel invalide, expiré ou épuisé.",
        "approval_link_invalid": "Ce lien de confirmation est invalide ou a expiré.",
        "region_payments_disabled": "Les paiements de cette région ne sont pas encore configurés.",
    },
    "en": {
        "invalid_cameroon_phone": "Invalid Cameroon number. Use +237 6XX XXX XXX.",
        "authentication_required": "Please sign in.",
        "invalid_session": "Invalid or expired session.",
        "account_inactive": "Account suspended.",
        "forbidden": "Access denied.",
        "invalid_credentials": "Incorrect name, email, number or password.",
        "ambiguous_name": "Several accounts share that name. Use your email or number.",
        "invalid_email": "Invalid email address.",
        "otp_invalid": "Incorrect or expired OTP code.",
        "package_unavailable": "Package unavailable.",
        "payment_provider_disabled": "This payment method is not configured yet.",
        "custom_plan_incomplete": "Provide both a duration and a data volume for the custom plan.",
        "custom_plan_invalid": "Duration or data volume is outside the allowed limits.",
        "custom_plan_not_allowed": "Custom options only apply to the custom plan.",
        "payment_pending": "Payment awaiting provider confirmation.",
        "payment_confirmed": "Payment confirmed.",
        "vpn_unconfigured": "The VPN server is not configured yet.",
        "duplicate_payment": "This payment has already been recorded.",
        "promo_invalid": "Promo code invalid, expired or fully used.",
        "approval_link_invalid": "This approval link is invalid or has expired.",
        "region_payments_disabled": "Payments for this region are not configured yet.",
    },
    "zh": {
        "invalid_cameroon_phone": "喀麦隆号码无效，请使用 +237 6XX XXX XXX 格式。",
        "authentication_required": "请先登录。",
        "invalid_session": "会话无效或已过期。",
        "account_inactive": "账户已停用。",
        "forbidden": "拒绝访问。",
        "invalid_credentials": "姓名、邮箱、号码或密码不正确。",
        "ambiguous_name": "多个账户使用此姓名，请使用邮箱或号码。",
        "invalid_email": "邮箱地址无效。",
        "otp_invalid": "验证码不正确或已过期。",
        "package_unavailable": "套餐不可用。",
        "payment_provider_disabled": "该支付方式尚未配置。",
        "custom_plan_incomplete": "请填写自定义套餐的时长和流量。",
        "custom_plan_invalid": "时长或流量超出允许范围。",
        "custom_plan_not_allowed": "自定义选项仅适用于自定义套餐。",
        "payment_pending": "付款等待对方确认。",
        "payment_confirmed": "付款已确认。",
        "vpn_unconfigured": "VPN 服务器尚未配置。",
        "duplicate_payment": "该付款已记录。",
        "promo_invalid": "优惠码无效、已过期或已用完。",
        "approval_link_invalid": "此确认链接无效或已过期。",
        "region_payments_disabled": "该地区的支付方式尚未配置。",
    },
}


def lang_of(header: str | None, default: str = "fr") -> str:
    if not header:
        return default
    code = header.split(",")[0].split(";")[0].strip().lower()
    return code[:2] if code[:2] in MESSAGES else default


def t(key: str, language: str = "fr") -> str:
    return MESSAGES.get(language, MESSAGES["fr"]).get(key, MESSAGES["fr"].get(key, key))
