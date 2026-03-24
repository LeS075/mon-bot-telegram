"""
Bot Telegram — Captcha Emoji + Redirection Canaux
==================================================
Dépendances : pip install "python-telegram-bot[job-queue]==21.3"
Lancer      : python3.11 bot.py
"""

import logging
import random
from datetime import datetime, timedelta

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes
)
from config import BOT_TOKEN, CHANNELS, SETTINGS

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ── État en mémoire ───────────────────────────────────────────────────────────
user_state: dict = {}

# ── Liste d'emojis groupés par catégorie ─────────────────────────────────────
EMOJI_POOL = [
    ("🍕", "une pizza"),
    ("🍔", "un burger"),
    ("🍣", "des sushis"),
    ("🍩", "un donut"),
    ("🌮", "un taco"),
    ("🍦", "une glace"),
    ("🐶", "un chien"),
    ("🐱", "un chat"),
    ("🦊", "un renard"),
    ("🐻", "un ours"),
    ("🦁", "un lion"),
    ("🐼", "un panda"),
    ("🚗", "une voiture"),
    ("✈️", "un avion"),
    ("🚀", "une fusée"),
    ("🚢", "un bateau"),
    ("🏠", "une maison"),
    ("⚽", "un ballon de foot"),
    ("🎸", "une guitare"),
    ("🎯", "une cible"),
    ("🌍", "la Terre"),
    ("🌈", "un arc-en-ciel"),
    ("⭐", "une étoile"),
    ("🔥", "du feu"),
]


# ══════════════════════════════════════════════════════════════════════════════
# GÉNÉRATION DU CAPTCHA EMOJI
# ══════════════════════════════════════════════════════════════════════════════

def generate_captcha() -> dict:
    """
    Choisit 6 emojis aléatoires, désigne l'un d'eux comme cible.
    L'utilisateur doit cliquer sur le bon emoji parmi les 6 boutons.
    """
    selected = random.sample(EMOJI_POOL, 6)
    target = random.choice(selected)

    return {
        "target_emoji": target[0],
        "target_label": target[1],
        "choices": [e[0] for e in selected],  # les 6 emojis mélangés
    }


# ══════════════════════════════════════════════════════════════════════════════
# CONSTRUCTION DES CLAVIERS INLINE
# ══════════════════════════════════════════════════════════════════════════════

def captcha_keyboard(captcha: dict, user_id: int) -> InlineKeyboardMarkup:
    """6 boutons emojis disposés sur 3 lignes de 2."""
    choices = captcha["choices"][:]
    random.shuffle(choices)
    buttons = [
        InlineKeyboardButton(emoji, callback_data=f"cap:{user_id}:{emoji}")
        for emoji in choices
    ]
    return InlineKeyboardMarkup([buttons[0:2], buttons[2:4], buttons[4:6]])


def channels_keyboard() -> InlineKeyboardMarkup:
    """Un bouton par canal."""
    rows = [
        [InlineKeyboardButton(f"{ch['emoji']}  {ch['name']}", url=ch["url"])]
        for ch in CHANNELS
    ]
    return InlineKeyboardMarkup(rows)


# ══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def is_verified(uid: int) -> bool:
    return user_state.get(uid, {}).get("verified", False)


def session_expired(uid: int) -> bool:
    expires = user_state.get(uid, {}).get("expires")
    return bool(expires and datetime.now() > expires)


def timeout_label() -> str:
    secs = SETTINGS["captcha_timeout"]
    return f"{secs // 60} min" if secs >= 60 else f"{secs} sec"


# ══════════════════════════════════════════════════════════════════════════════
# ENVOI / RAFRAÎCHISSEMENT DU CAPTCHA
# ══════════════════════════════════════════════════════════════════════════════

async def send_captcha(target, uid: int, is_edit: bool = False):
    captcha = generate_captcha()
    expires = datetime.now() + timedelta(seconds=SETTINGS["captcha_timeout"])

    user_state[uid] = {
        "verified": False,
        "captcha": captcha,
        "expires": expires,
    }

    text = (
        f"{SETTINGS['welcome_message']}\n\n"
        f"🔐 <b>Vérification anti-bot</b>\n\n"
        f"👇 Clique sur <b>{captcha['target_label']}</b>\n\n"
        f"⏱ Ce captcha expire dans <b>{timeout_label()}</b>."
    )
    keyboard = captcha_keyboard(captcha, uid)

    if is_edit:
        await target.edit_message_text(text, reply_markup=keyboard, parse_mode="HTML")
    else:
        await target.reply_text(text, reply_markup=keyboard, parse_mode="HTML")


# ══════════════════════════════════════════════════════════════════════════════
# COMMANDES
# ══════════════════════════════════════════════════════════════════════════════

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if is_verified(uid):
        await update.message.reply_text(
            "✅ Tu es déjà vérifié !\n\n📢 <b>Nos canaux :</b>",
            reply_markup=channels_keyboard(),
            parse_mode="HTML"
        )
        return

    await send_captcha(update.message, uid, is_edit=False)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ℹ️ <b>Aide</b>\n\n"
        "/start — Démarrer le bot\n"
        "/help  — Afficher cette aide\n\n"
        "Clique sur le bon emoji pour accéder aux canaux.",
        parse_mode="HTML"
    )


# ══════════════════════════════════════════════════════════════════════════════
# CALLBACK — réponse au captcha
# ══════════════════════════════════════════════════════════════════════════════

async def captcha_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":", 2)
    if len(parts) != 3:
        return

    _, owner_uid_str, chosen_emoji = parts
    owner_uid = int(owner_uid_str)
    uid = query.from_user.id

    if uid != owner_uid:
        await query.answer("❌ Ce captcha ne te concerne pas.", show_alert=True)
        return

    state = user_state.get(uid)

    if not state:
        await query.edit_message_text(
            "⚠️ Session introuvable. Tape /start pour recommencer."
        )
        return

    if session_expired(uid):
        user_state.pop(uid, None)
        await query.edit_message_text(
            "⏰ <b>Captcha expiré.</b>\n\nTape /start pour en obtenir un nouveau.",
            parse_mode="HTML"
        )
        return

    if chosen_emoji == state["captcha"]["target_emoji"]:
        # ✅ Bonne réponse
        state["verified"] = True
        logger.info(f"✅ Utilisateur {uid} vérifié.")

        await query.edit_message_text(
            "✅ <b>Vérification réussie !</b>\n\n"
            "🎉 Bienvenue ! Clique sur un canal pour le rejoindre :",
            reply_markup=channels_keyboard(),
            parse_mode="HTML"
        )
    else:
        # ❌ Mauvaise réponse → nouveau captcha
        logger.info(f"❌ Mauvaise réponse de {uid}.")
        await send_captcha(query, uid, is_edit=True)


# ══════════════════════════════════════════════════════════════════════════════
# NETTOYAGE PÉRIODIQUE
# ══════════════════════════════════════════════════════════════════════════════

async def cleanup_expired(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    expired = [
        uid for uid, s in list(user_state.items())
        if not s.get("verified") and s.get("expires") and now > s["expires"]
    ]
    for uid in expired:
        user_state.pop(uid, None)
    if expired:
        logger.info(f"🧹 {len(expired)} session(s) expirée(s) supprimée(s).")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CallbackQueryHandler(captcha_callback, pattern=r"^cap:"))

    app.job_queue.run_repeating(cleanup_expired, interval=300, first=60)

    logger.info("🤖 Bot démarré — en attente de messages...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
