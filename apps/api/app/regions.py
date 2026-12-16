"""Region profiles for the LoweVPN entry chooser.

Cameroon remains the live deployment: FCFA, MTN MoMo / Orange Money and the
current Vultr WireGuard node.

China is a separate configuration surface. No mainland payment merchant or
China VPN node has been configured, so the Chinese catalogue is display-only
until an operator supplies real credentials and terms. Prices below are a
starting configuration, not a claim that a payment method is live.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import json

CATALOGUE_CN_PATH = Path(__file__).with_name("catalogue_cn.json")

REGION_PROFILES: dict[str, dict] = {
    "cm": {
        "id": "cm",
        "label": {"fr": "Cameroun", "en": "Cameroon", "zh": "喀麦隆"},
        "country": "CM",
        "currency": "XAF",
        "currency_label": "FCFA",
        "languages": ["fr", "en"],
        "default_language": "fr",
        "dial_code": "+237",
        "phone_placeholder": "+237 6XX XXX XXX",
        "server_region": "cameroon",
        "server_label": {"fr": "Serveur Cameroun actif", "en": "Live Cameroon server", "zh": "喀麦隆服务器"},
        "payments": [
            {"id": "mtn_momo", "label": "MTN MoMo", "configured": True},
            {"id": "orange_money", "label": "Orange Money", "configured": True},
        ],
        "payments_enabled": True,
        "support": {
            "whatsapp": "",
            "whatsapp_2": "",
            "email": "",
            "wechat": "",
        },
        "terms": {
            "fr": "Paiement par MTN MoMo ou Orange Money. Le forfait est activé après vérification de la preuve par l’administrateur.",
            "en": "Payment by MTN MoMo or Orange Money. A package is activated after the administrator verifies the proof.",
            "zh": "通过 MTN MoMo 或 Orange Money 付款，管理员核实验证后激活套餐。",
        },
        "pricing_note": {
            "fr": "-20% dès 2 000 FCFA.",
            "en": "20% off from 2,000 FCFA.",
            "zh": "满 2,000 FCFA 减 20%。",
        },
    },
    "cn": {
        "id": "cn",
        "label": {"fr": "Chine", "en": "China", "zh": "中国"},
        "country": "CN",
        "currency": "CNY",
        "currency_label": "CNY",
        "languages": ["zh", "en"],
        "default_language": "zh",
        "dial_code": "+86",
        "phone_placeholder": "+86 138 0000 0000",
        "server_region": "china",
        "server_label": {"fr": "Version Chine à configurer", "en": "China edition awaiting node", "zh": "中国节点待配置"},
        "payments": [
            {"id": "wechat_pay", "label": "WeChat Pay", "configured": True},
            {"id": "alipay", "label": "Alipay", "configured": True},
            {"id": "manual_cn", "label": "QR proof review", "configured": True},
        ],
        "payments_enabled": True,
        "support": {
            "whatsapp": "",
            "whatsapp_2": "",
            "email": "",
            "wechat": "",
        },
        "terms": {
            "zh": "中国版价格以人民币计价。请扫描页面上的微信或支付宝收款码付款，上传付款凭证截图，管理员核实后开通套餐。付款不会自动扣款或自动开通。",
            "en": "China prices are in CNY. Scan the WeChat or Alipay collection QR shown on the checkout page, upload a screenshot of the receipt, and an administrator activates the package after verification. Nothing is charged or activated automatically.",
            "fr": "Les prix Chine sont en CNY. Scannez le QR code WeChat ou Alipay affiché, téléversez une capture du reçu, et l’administrateur active le forfait après vérification.",
        },
        "pricing_note": {
            "zh": "人民币价格与喀麦隆 FCFA 价格独立；扫码付款后需人工核单。",
            "en": "CNY prices are independent of the Cameroon FCFA catalogue; QR payment needs admin confirmation.",
            "fr": "Les prix en CNY sont indépendants du catalogue FCFA du Cameroun ; le paiement par QR nécessite une confirmation admin.",
        },
    },
}


def region_of(value: str | None) -> str:
    return value.strip().lower() if value and value.strip().lower() in REGION_PROFILES else "cm"


def profile_for(region: str | None) -> dict:
    return deepcopy(REGION_PROFILES[region_of(region)])


def cn_catalogue() -> list[dict]:
    """Read the China price list. Never mutate the source object."""
    return json.loads(CATALOGUE_CN_PATH.read_text(encoding="utf-8"))["packages"]
