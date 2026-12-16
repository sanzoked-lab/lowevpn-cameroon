"""Optional Lowe community missions.

These are rewards, not obligations. A customer never has to complete them to
buy, connect or withdraw. Each mission can be claimed once per account so the
points cannot be farmed by repeatedly clicking the same button.
"""
from __future__ import annotations

COMMUNITY_URL = "https://chat.whatsapp.com/BCr8ZrumMLnDAXF5Fk90cZ?s=cl&p=i&iam=2"

TASKS = (
    {"id": "join_group", "points": 10, "link": COMMUNITY_URL},
    {"id": "share_referral", "points": 20, "link": "/register?ref={code}"},
    {"id": "five_star_comment", "points": 20, "link": COMMUNITY_URL},
    {"id": "speed_report", "points": 15, "link": "/support"},
    {"id": "publicity", "points": 25, "link": COMMUNITY_URL},
)

TEXT = {
    "en": {
        "join_group": ("Join the official WhatsApp group", "Meet other Lowe users and get help from the community.", "Open group"),
        "share_referral": ("Share your referral link", "Invite a friend. They get a welcome discount and you earn on their first deposit.", "Copy my link"),
        "five_star_comment": ("Post a 5-star comment", "If Lowe helped you, tell the group honestly what worked.", "Open group"),
        "speed_report": ("Report your speed", "Tell us your network, city and real speed so we can improve the service.", "Open report"),
        "publicity": ("Help Lowe grow", "Share the app where it is useful. No spam, no fake claims.", "Open group"),
    },
    "fr": {
        "join_group": ("Rejoindre le groupe WhatsApp officiel", "Rencontrez d’autres utilisateurs Lowe et recevez de l’aide de la communauté.", "Ouvrir le groupe"),
        "share_referral": ("Partager votre lien de parrainage", "Invitez un ami. Il reçoit une réduction de bienvenue et vous gagnez sur son premier dépôt.", "Copier mon lien"),
        "five_star_comment": ("Publier un avis 5 étoiles", "Si Lowe vous a aidé, dites honnêtement au groupe ce qui a fonctionné.", "Ouvrir le groupe"),
        "speed_report": ("Signaler votre vitesse", "Indiquez votre réseau, votre ville et votre vitesse réelle pour nous aider à améliorer le service.", "Faire un signalement"),
        "publicity": ("Aider Lowe à grandir", "Partagez l’application là où c’est utile. Pas de spam, pas de fausses promesses.", "Ouvrir le groupe"),
    },
    "zh": {
        "join_group": ("加入官方 WhatsApp 群", "认识其他 Lowe 用户，并从社区获得帮助。", "打开群组"),
        "share_referral": ("分享你的推荐链接", "邀请朋友。对方获得首单优惠，你从其首次充值中获得积分。", "复制我的链接"),
        "five_star_comment": ("发布五星评价", "如果 Lowe 帮到了你，请在群里诚实说明好用之处。", "打开群组"),
        "speed_report": ("反馈你的网速", "告诉我们你的网络、城市和真实速度，帮助我们改进服务。", "提交反馈"),
        "publicity": ("帮助 Lowe 推广", "在合适的地方分享应用。不要刷屏，也不要夸大宣传。", "打开群组"),
    },
}


def task_out(task: dict, lang: str, claimed: bool, referral_code: str) -> dict:
    strings = TEXT.get(lang, TEXT["en"])[task["id"]]
    link = task["link"].format(code=referral_code)
    return {
        "id": task["id"],
        "title": strings[0],
        "description": strings[1],
        "cta": strings[2],
        "link": link,
        "points": task["points"],
        "claimed": claimed,
    }


def tasks_for(lang: str, claimed_ids: set[str], referral_code: str) -> list[dict]:
    return [task_out(task, lang, task["id"] in claimed_ids, referral_code) for task in TASKS]


def get_task(task_id: str) -> dict | None:
    return next((task for task in TASKS if task["id"] == task_id), None)
