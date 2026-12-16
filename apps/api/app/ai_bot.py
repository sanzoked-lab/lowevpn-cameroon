"""Grounded support assistant.

The model is only called when an API URL, key and model are configured. Every
answer is constrained to the facts below; if the model is unavailable or the
question is outside those facts, the caller is told plainly and directed to a
real support ticket. Nothing here invents prices, speeds or connection states.
"""

from __future__ import annotations

import httpx

from .config import Settings

FACTS: dict[str, list[str]] = {
    "fr": [
        "Les moyens de paiement prévus sont MTN MoMo et Orange Money. En mode développement, seul le paiement manuel est disponible et un administrateur confirme la réception après vérification.",
        "Un navigateur ne crée pas de tunnel VPN sur tout l'appareil. Utilisez l'application Android ou un client WireGuard avec la configuration fournie.",
        "Chaque forfait affiche une date d'expiration. Les forfaits avec volume indiquent un nombre précis de Go ; les forfaits illimités n'ont aucun plafond de données mais restent soumis à un usage raisonnable.",
        "Les forfaits illimités existent pour 5 heures, 1 jour, 3 jours, 7 jours, 2 semaines et 1 mois. Leur prix dépend uniquement de la durée, au tarif horaire illimité publié dans l'application. Aucun débit n'est promis.",
        "Un nœud VPN réel est nécessaire pour mesurer le trafic et appliquer l'usage raisonnable ; tant qu'il n'est pas configuré, l'application ne prétend pas qu'une connexion est active.",
        "Des passes à durée flexible existent (5 heures, 1 jour, 3 jours, 7 jours, 2 semaines, 1 mois) et un forfait personnalisé permet de choisir la durée en heures, le volume en Go (ou illimité) et le nombre d'appareils. Le prix est calculé à partir des tarifs publics affichés dans l'application.",
        "Le nombre d'appareils autorisés dépend du forfait, avec trois appareils au maximum par compte.",
        "Le code OTP vérifie le numéro camerounais +237 lors de l'inscription.",
        "Si le serveur VPN n'est pas configuré, le portail affiche « non configuré » et ne prétend jamais que l'appareil est connecté.",
        "Pour un problème de compte, de paiement ou de configuration, ouvrez un ticket de support : un agent humain répond.",
    ],
    "en": [
        "The intended payment methods are MTN MoMo and Orange Money. In development mode only manual payment is available, and an administrator confirms receipt after verification.",
        "A browser cannot create a device-wide VPN tunnel. Use the Android app or a WireGuard client with the supplied configuration.",
        "Every package has an expiry date. Fixed-volume packages state an exact number of GB; unlimited packages have no data cap but are subject to fair use.",
        "Unlimited plans exist for 5 hours, 1 day, 3 days, 7 days, 2 weeks and 1 month. Their price depends only on duration at the published unlimited hourly rate. No speed is promised.",
        "A real VPN node is needed to measure traffic and apply fair use; until one is configured the app never claims a connection is active.",
        "Duration passes exist (5 hours, 1 day, 3 days, 7 days, 2 weeks, 1 month) and a custom plan lets the customer choose the duration in hours, the volume in GB (or unlimited) and the device count. The price is calculated from the published rates shown in the app.",
        "The number of allowed devices depends on the package, with three devices maximum per account.",
        "An OTP code verifies the Cameroon +237 number at registration.",
        "If the VPN server is not configured, the portal shows 'not configured' and never claims the device is connected.",
        "For account, payment or configuration problems, open a support ticket: a human agent will reply.",
    ],
}

UNAVAILABLE: dict[str, str] = {
    "fr": "L'assistant IA n'est pas encore configuré. Ouvrez un ticket de support : un agent humain vous répondra.",
    "en": "The AI assistant is not configured yet. Open a support ticket and a human agent will reply.",
}

ERROR: dict[str, str] = {
    "fr": "L'assistant IA est momentanément indisponible. Ouvrez un ticket de support pour obtenir une réponse humaine.",
    "en": "The AI assistant is temporarily unavailable. Open a support ticket for a human reply.",
}

SYSTEM_PROMPT = """You are the LoweVPN Cameroon support assistant.
Answer ONLY from the FACTS provided below. Never invent prices, speeds, bandwidth, server addresses, policies or connection status.
If the answer is not in the FACTS, say you do not know and advise opening a support ticket.
Reply in the same language as the user's question. Keep the answer under 120 words and do not use markdown headings.
Do not claim that a VPN is connected unless the FACTS explicitly support it.

FACTS:
"""


def is_configured(settings: Settings) -> bool:
    return bool(settings.ai_bot_api_url and settings.ai_bot_api_key and settings.ai_bot_model)


def _message(lang: str, mapping: dict[str, str]) -> str:
    return mapping.get(lang, mapping["fr"])


def _endpoint(url: str) -> str:
    return url if url.rstrip("/").endswith("/chat/completions") else url.rstrip("/") + "/chat/completions"


def answer(settings: Settings, question: str, lang: str) -> dict[str, str]:
    """Return status + answer/message. Never raises for provider failures."""
    question = question.strip()
    if not question:
        raise ValueError("empty_question")
    language = lang if lang in FACTS else "fr"
    if not is_configured(settings):
        return {"status": "unavailable", "answer": "", "message": _message(language, UNAVAILABLE)}

    facts = "\n".join(f"- {item}" for item in FACTS[language])
    payload = {
        "model": settings.ai_bot_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT + facts},
            {"role": "user", "content": question[:1000]},
        ],
        "temperature": 0,
        "max_tokens": 300,
    }
    try:
        response = httpx.post(
            _endpoint(settings.ai_bot_api_url),
            headers={
                "Authorization": f"Bearer {settings.ai_bot_api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=settings.ai_bot_timeout_seconds,
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"].strip()
        if not text:
            raise ValueError("empty_answer")
        return {"status": "answered", "answer": text, "message": ""}
    except Exception:
        return {"status": "error", "answer": "", "message": _message(language, ERROR)}
