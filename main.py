import os
import re
import time
import json
import html
import shutil
import sqlite3
import tempfile
import zipfile
import asyncio
import logging
import uuid
import stat
import random
import xml.etree.ElementTree as ET
import aiohttp
import aiosqlite
from pathlib import Path
from urllib.parse import quote, urlparse, unquote, parse_qs
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from cryptography.fernet import Fernet
import phonenumbers

try:
    from opentele2.td import TDesktop
    from opentele2.api import UseCurrentSession
    from opentele2.tl import TelegramClient as OpenTeleTelegramClient
    OPENTELE_AVAILABLE = True
except ImportError:
    TDesktop = None
    UseCurrentSession = None
    OpenTeleTelegramClient = None
    OPENTELE_AVAILABLE = False
    logging.warning("opentele2 не установлен; конвертация tdata будет недоступна")
from telethon import TelegramClient, functions, connection as telethon_connection
from telethon.sessions import StringSession, SQLiteSession
from telethon.crypto import AuthKey
from telethon.errors import (
    RPCError,
    FloodWaitError,
    ServerError,
    TimedOutError,
    SessionPasswordNeededError,
    PhoneCodeInvalidError,
    PhoneCodeExpiredError,
    PasswordHashInvalidError,
)

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, Message, FSInputFile,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove, BotCommand, BotCommandScopeChat,
    LabeledPrice,
)
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError

# =====================================================================
# 1. КОНФИГУРАЦИЯ И ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ
# =====================================================================
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
XROCKET_TOKEN = os.getenv("XROCKET_TOKEN")
CRYPTO_PAY_API_TOKEN = os.getenv("CRYPTO_PAY_API_TOKEN")
CRYPTO_PAY_API_URL = "https://pay.crypt.bot/api"
CRYSTALPAY_LOGIN = os.getenv("CRYSTALPAY_LOGIN")
CRYSTALPAY_SECRET = os.getenv("CRYSTALPAY_SECRET")
CRYSTALPAY_API_URL = "https://api.crystalpay.io/v3/invoice"
PLATEGA_MERCHANT_ID = os.getenv("PLATEGA_MERCHANT_ID")
PLATEGA_SECRET = os.getenv("PLATEGA_SECRET")
ADMIN_ID = int(os.getenv("ADMIN_ID", 0))
ADMIN_IDS = {ADMIN_ID} if ADMIN_ID > 0 else set()
for _configured_admin_id in os.getenv("ADMIN_IDS", "").split(","):
    try:
        _configured_admin_id = int(_configured_admin_id.strip())
    except ValueError:
        continue
    if _configured_admin_id > 0:
        ADMIN_IDS.add(_configured_admin_id)
XROCKET_FEE_LABEL = "1,5%"
CRYPTOPAY_FEE_LABEL = "3%"
PLATEGA_SBP_FEE_LABEL = "12%"
STARS_PER_USDT = Decimal(os.getenv("STARS_PER_USDT", "100"))
TOPUP_MAX_RUB = Decimal("10000")
TOPUP_CONTEST_PERIOD_DAYS = max(1, int(os.getenv("TOPUP_CONTEST_PERIOD_DAYS", "7")))
TOPUP_CONTEST_MIN_TOPUP_CENTS = 50
TOPUP_CONTEST_POOL_RATE = 7
TOPUP_CONTEST_PRIZE_SHARES = (50, 30, 20)
DIGITAL_DELIVERY_CONSENT_VERSION = 1

TELEGRAM_API_ID = int(os.getenv("TELEGRAM_API_ID", 0))
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH")
TELEGRAM_PROXY = os.getenv("TELEGRAM_PROXY", "").strip()
TELEGRAM_DC_OPTIONS: dict[int, list[tuple[str, int]]] = {}
TELEGRAM_DC_OPTIONS_REFRESHED_AT = 0.0

ENCRYPTION_KEY = os.getenv("SESSION_ENCRYPTION_KEY")
if not ENCRYPTION_KEY:
    raise ValueError("SESSION_ENCRYPTION_KEY не задан в .env!")

if not XROCKET_TOKEN:
    raise ValueError("XROCKET_TOKEN не задан в .env!")

fernet = Fernet(ENCRYPTION_KEY.encode())

XROCKET_API_URL = "https://pay.api.xrocket.exchange"
SUPPORT_URL = "https://t.me/lasry"
BOT_USERNAME: str | None = None
DB_PATH = Path("shop.db").resolve()
MAIN_MENU_BANNER_PATH = Path(__file__).resolve().with_name("main_menu_banner.png")
IMPORT_BASE_DIR = Path("./imports").resolve()

CUSTOM_EMOJI = {
    # IDs are populated from the selected premium emoji set at bot startup.
    "wave": ("5870734657384877785", "👋"),
    "shop": ("5983399041197675256", "🏪"),
    "settings": ("5877260593903177342", "⚙️"),
    "support": ("5884510167986343350", "💬"),
    "refresh": ("5877410604225924969", "🔄"),
    "search": ("5874960879434338403", "🔍"),
    "trash": ("5879896690210639947", "🗑"),
    "key": ("6005570495603282482", "🔑"),
    "check": ("5825794181183836432", "✅"),
    "info": ("5879785854284599288", "ℹ️"),
    "back": ("5875082500023258804", "↩️"),
    "forward": ("5877468380125990242", "↗️"),
    "announce": ("5771695636411847302", "📢"),
    "card": ("5927169041595634481", "💳"),
    "wallet": ("5769403330761593044", "👛"),
    "chart": ("5931472654660800739", "📊"),
    "download": ("5899757765743615694", "⬇️"),
    "tag": ("5985433648810171091", "🏷"),
    "warning": ("5879813604068298387", "❗"),
    "soon": ("5877613700344450910", "⏲"),
    "cancel": ("5872829476143894491", "🚫"),
    "dollar": ("5769403330761593044", "👛"),
    "sbp": ("5927169041595634481", "💳"),
    "package": ("5924720918826848520", "📦"),
    "file": ("5967456680940671207", "🗃"),
    "folder": ("5967456680940671207", "🗃"),
    "target": (None, "🎯"),
    "inbox": (None, "📥"),
    "participants": (None, "👥"),
    "hourglass": (None, "⌛"),
    "gold_medal": (None, "🥇"),
}

PREMIUM_EMOJI_SETS = ("tgiosicons", "tgciosicons", "Color_Emoji")


def premium_emoji(key: str) -> str:
    emoji_id, fallback = CUSTOM_EMOJI[key]
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>' if emoji_id else fallback


PACK_EMOJI_ALIASES = {
    "announce": "📣",
    "back": "↩️",
    "card": "💰",
    "cancel": "🚫",
    "chart": "📊",
    "check": "✅",
    "dollar": "💰",
    "download": "⬇️",
    "file": "📄",
    "forward": "➡️",
    "folder": "📂",
    "info": "ℹ️",
    "key": "🔒",
    "package": "🎁",
    "refresh": "🔄",
    "search": "🔎",
    "settings": "⚙️",
    "shop": "🏪",
    "soon": "⏲️",
    "support": "💬",
    "tag": "🏷",
    "trash": "🗑",
    "wallet": "💰",
    "warning": "❗",
    "wave": "👋",
    "sbp": "💰",
    "target": "🎯",
    "inbox": "📥",
    "participants": "👥",
    "hourglass": "⌛",
    "gold_medal": "🥇",
}

PREFERRED_EMOJI_PACK = {
    "announce": "tgciosicons",
    "chart": "tgciosicons",
    "download": "tgciosicons",
    "file": "tgciosicons",
    "folder": "tgciosicons",
    "support": "tgciosicons",
    "trash": "tgciosicons",
    "target": "tgiosicons",
    "inbox": "tgiosicons",
    "participants": "tgciosicons",
    "hourglass": "tgiosicons",
    "gold_medal": "tgiosicons",
}


async def load_custom_emoji_pack() -> None:
    ids_by_pack = {}
    for pack_name in PREMIUM_EMOJI_SETS:
        try:
            sticker_set = await bot.get_sticker_set(name=pack_name)
        except Exception as error:
            logging.warning("Не удалось загрузить премиум-набор %s (%s)", pack_name, type(error).__name__)
            continue

        ids_by_emoji = {}
        for sticker in sticker_set.stickers:
            emoji_id = getattr(sticker, "custom_emoji_id", None)
            fallback = getattr(sticker, "emoji", None)
            if emoji_id and fallback:
                normalized = fallback.replace("\ufe0f", "")
                ids_by_emoji[normalized] = str(emoji_id)
        ids_by_pack[pack_name] = ids_by_emoji

    missing = []
    for key, (_, fallback) in CUSTOM_EMOJI.items():
        pack_emoji = PACK_EMOJI_ALIASES[key]
        preferred_pack = PREFERRED_EMOJI_PACK.get(key)
        pack_order = ([preferred_pack] if preferred_pack else []) + [
            pack for pack in PREMIUM_EMOJI_SETS if pack != preferred_pack
        ]
        emoji_id = next((
            ids_by_pack.get(pack, {}).get(pack_emoji.replace("\ufe0f", ""))
            for pack in pack_order
            if ids_by_pack.get(pack, {}).get(pack_emoji.replace("\ufe0f", ""))
        ), None)
        if emoji_id:
            CUSTOM_EMOJI[key] = (emoji_id, pack_emoji)
        else:
            missing.append(key)

    if missing:
        logging.warning("Для некоторых значков не нашёл премиум-эмодзи в наборах: %s", ", ".join(missing))
    logging.info(
        "Загружены премиум-наборы %s: значки для %s из %s элементов; reply-меню поддерживает premium icons: %s",
        ", ".join(ids_by_pack),
        sum(emoji_id is not None for emoji_id, _ in CUSTOM_EMOJI.values()),
        len(CUSTOM_EMOJI),
        "icon_custom_emoji_id" in (
            getattr(KeyboardButton, "model_fields", None)
            or getattr(KeyboardButton, "__fields__", {})
        ),
    )


def ui_button(key: str, label: str, **kwargs) -> InlineKeyboardButton:
    emoji_id, _ = CUSTOM_EMOJI[key]
    fields = getattr(InlineKeyboardButton, "model_fields", None)
    if fields is None:
        fields = getattr(InlineKeyboardButton, "__fields__", {})
    styles = {
        "shop": "success",
        "package": "success",
        "check": "success",
        "key": "success",
        "cancel": "danger",
        "trash": "danger",
        "warning": "danger",
        "back": "primary",
        "wallet": "primary",
        "tag": "primary",
        "support": "primary",
        "info": "primary",
        "settings": "primary",
        "announce": "primary",
        "card": "success",
        "sbp": "success",
        "file": "primary",
        "folder": "primary",
        "chart": "primary",
        "download": "primary",
        "refresh": "primary",
        "soon": "primary",
        "dollar": "success",
    }
    if "style" in fields and "style" not in kwargs:
        kwargs["style"] = styles.get(key, "primary")
    if "icon_custom_emoji_id" in fields and emoji_id:
        return InlineKeyboardButton(text=label, icon_custom_emoji_id=emoji_id, **kwargs)
    return InlineKeyboardButton(text=label, **kwargs)


def reply_button(key: str, label: str, style: str | None = None) -> KeyboardButton:
    emoji_id, _ = CUSTOM_EMOJI[key]
    fields = getattr(KeyboardButton, "model_fields", None)
    if fields is None:
        fields = getattr(KeyboardButton, "__fields__", {})
    styles = {
        "shop": "success",
        "package": "success",
        "check": "success",
        "key": "success",
        "cancel": "danger",
        "trash": "danger",
        "warning": "danger",
        "back": "primary",
        "wallet": "primary",
        "tag": "primary",
        "support": "primary",
        "info": "primary",
        "settings": "primary",
        "announce": "primary",
        "card": "success",
        "sbp": "success",
        "file": "primary",
        "folder": "primary",
        "chart": "primary",
        "download": "primary",
        "refresh": "primary",
        "soon": "primary",
        "dollar": "success",
    }
    kwargs = {"style": style or styles.get(key, "primary")} if "style" in fields else {}
    if "icon_custom_emoji_id" in fields and emoji_id:
        return KeyboardButton(text=label, icon_custom_emoji_id=emoji_id, **kwargs)
    return KeyboardButton(text=label, **kwargs)


def support_button() -> InlineKeyboardButton:
    return ui_button("support", "Поддержка", url=SUPPORT_URL)


def remember_screen(message: Message) -> Message:
    LAST_BOT_SCREEN_MESSAGE[message.chat.id] = message.message_id
    return message


async def clear_previous_screen(chat_id: int) -> None:
    message_id = LAST_BOT_SCREEN_MESSAGE.pop(chat_id, None)
    if message_id is None:
        return
    try:
        await bot.delete_message(chat_id, message_id)
    except (TelegramBadRequest, TelegramNetworkError):
        pass


RESERVATION_TIMEOUT_SEC = 900  # 15 минут брони

HTTP_SESSION: aiohttp.ClientSession | None = None
USER_COOLDOWNS: dict[int, float] = {}
USD_RUB_RATE_CACHE: tuple[Decimal, float, str] | None = None
USD_RUB_RATE_REFRESH_TASK: asyncio.Task | None = None
BROADCAST_WAITING: set[int] = set()
BROADCAST_DRAFTS: dict[int, int] = {}
CATEGORY_WAITING: set[int] = set()
CATEGORY_NAME_DRAFTS: dict[int, str] = {}
CATEGORY_PRICE_WAITING: dict[int, int | None] = {}
PENDING_UPLOADS: dict[int, dict[str, object]] = {}
SESSION_CONVERSION_WAITING: dict[int, str] = {}
RELOGIN_WAITING: dict[int, dict] = {}
WALLET_TOPUP_WAITING: dict[int, str] = {}
CATALOG_BUTTON_ITEMS: dict[int, dict[str, tuple[str, int]]] = {}
CATALOG_BUTTON_CATEGORIES: dict[int, dict[str, int]] = {}
CATALOG_SELECTED_CATEGORY: dict[int, int] = {}
CATALOG_SELECTED_TYPE: dict[int, str] = {}
CATALOG_QUANTITY_WAITING: dict[int, int] = {}
PENDING_CATALOG_PURCHASES: dict[str, tuple[int, int, int]] = {}
ADMIN_CATEGORY_PRICE_BUTTONS: dict[int, dict[str, int]] = {}
ADMIN_CATEGORY_TYPE_BUTTONS: dict[int, dict[str, int]] = {}
ADMIN_UPLOAD_CATEGORY_BUTTONS: dict[int, dict[str, int]] = {}
ADMIN_ITEM_DELETE_BUTTONS: dict[int, dict[str, int]] = {}
ADMIN_BROADCAST_CONFIRM: set[int] = set()
ADMIN_BALANCE_TOPUP_WAITING: dict[int, dict[str, int | str]] = {}
LAST_BOT_SCREEN_MESSAGE: dict[int, int] = {}
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

def encrypt_string(data: str) -> bytes:
    return fernet.encrypt(data.encode())

def decrypt_bytes(data: bytes) -> str:
    return fernet.decrypt(data).decode()


async def notify_admin_topup(user, amount_cents: int, provider_name: str):
    username = f"@{user.username}" if user.username else "нет username"
    name = html.escape(user.full_name or "Без имени")
    text = (
        "💳 <b>Подтверждённое пополнение</b>\n\n"
        f"Пользователь: {name} ({html.escape(username)})\n"
        f"Telegram ID: <code>{user.id}</code>\n"
        f"Зачислено: <b>{amount_cents / 100:.2f} USDT</b>\n"
        f"Способ: {html.escape(provider_name)}"
    )
    for admin_id in sorted(ADMIN_IDS - {0}):
        try:
            await bot.send_message(admin_id, text, parse_mode="HTML")
        except Exception as error:
            logging.info("Не удалось отправить админу лог пополнения: %s", type(error).__name__)


def parse_callback_id(data: str, prefix: str) -> int | None:
    if not data or not data.startswith(prefix):
        return None
    raw_id = data[len(prefix):]
    return int(raw_id) if raw_id.isdigit() else None

PHONE_IN_TITLE_RE = re.compile(r"\(\+{1,2}([0-9][0-9\s().-]{5,})\)")


def mask_phone_in_title(title: str) -> str:
    def mask(match: re.Match) -> str:
        digits = re.sub(r"\D", "", match.group(1))
        try:
            parsed = phonenumbers.parse(f"+{digits}", None)
            calling_code = str(parsed.country_code) if parsed.country_code else ""
        except phonenumbers.NumberParseException:
            calling_code = ""
        return f"(+{calling_code}••••)" if calling_code else "(+••••)"

    return PHONE_IN_TITLE_RE.sub(mask, title)


def country_flag_from_title(title: str) -> str:
    match = PHONE_IN_TITLE_RE.search(title)
    if not match:
        return ""

    digits = re.sub(r"\D", "", match.group(1))
    if not 7 <= len(digits) <= 15:
        return ""

    try:
        phone_number = phonenumbers.parse(f"+{digits}", None)
        if not phonenumbers.is_valid_number(phone_number):
            return ""
        region = phonenumbers.region_code_for_number(phone_number)
    except phonenumbers.NumberParseException:
        return ""

    if not region or region == "001":
        return ""
    return "".join(chr(ord(letter) + 127397) for letter in region)

def product_button_label(title: str, price_cents: int, mask_number: bool = True) -> str:
    title = title.strip()
    flag = country_flag_from_title(title)
    if mask_number:
        title = mask_phone_in_title(title)
    max_title_length = 36 if flag else 40
    if len(title) > max_title_length:
        title = title[:max_title_length - 1].rstrip() + "…"
    prefix = f"{flag} " if flag else ""
    return f"{prefix}{title} · ${price_cents / 100:.2f}"

async def get_http_session() -> aiohttp.ClientSession:
    global HTTP_SESSION
    if HTTP_SESSION is None or HTTP_SESSION.closed:
        timeout = aiohttp.ClientTimeout(total=10)
        HTTP_SESSION = aiohttp.ClientSession(timeout=timeout)
    return HTTP_SESSION

async def get_usd_rub_rate() -> tuple[Decimal, str] | None:
    """Get USD/RUB from the official CBR feed, then its JSON mirror, with caching."""
    global USD_RUB_RATE_CACHE
    now = time.time()
    if USD_RUB_RATE_CACHE and now - USD_RUB_RATE_CACHE[1] < 6 * 60 * 60:
        return USD_RUB_RATE_CACHE[0], USD_RUB_RATE_CACHE[2]

    session = await get_http_session()
    timeout = aiohttp.ClientTimeout(total=5)
    errors = []

    try:
        async with session.get("https://www.cbr.ru/scripts/XML_daily.asp", timeout=timeout) as resp:
            if resp.status != 200:
                raise RuntimeError(f"ЦБ РФ вернул HTTP {resp.status}")
            root = ET.fromstring(await resp.read())
        usd = next((node for node in root.findall("Valute") if node.findtext("CharCode") == "USD"), None)
        if usd is None:
            raise ValueError("Курс USD отсутствует в ответе ЦБ РФ")
        nominal = Decimal(usd.findtext("Nominal", "1"))
        value = Decimal(usd.findtext("Value", "0").replace(",", ".")) / nominal
        rate_date = root.attrib.get("Date", "")
        if value <= 0:
            raise ValueError("ЦБ РФ вернул некорректный курс USD/RUB")
        USD_RUB_RATE_CACHE = (value, now, rate_date)
        return value, rate_date
    except Exception as error:
        errors.append(f"ЦБ РФ: {type(error).__name__}")

    try:
        async with session.get("https://www.cbr-xml-daily.ru/daily_json.js", timeout=timeout) as resp:
            if resp.status != 200:
                raise RuntimeError(f"зеркало вернуло HTTP {resp.status}")
            payload = await resp.json(content_type=None)
        usd = payload.get("Valute", {}).get("USD", {})
        nominal = Decimal(str(usd.get("Nominal", 1)))
        value = Decimal(str(usd.get("Value", 0)).replace(",", ".")) / nominal
        rate_date = str(payload.get("Date", ""))[:10]
        if value <= 0 or not rate_date:
            raise ValueError("зеркало вернуло некорректный курс")
        USD_RUB_RATE_CACHE = (value, now, rate_date)
        logging.info("Курс USD/RUB получен из резервного зеркала ЦБ РФ")
        return value, rate_date
    except Exception as error:
        errors.append(f"зеркало: {type(error).__name__}")

    logging.error("Не удалось получить курс USD/RUB (%s)", "; ".join(errors))
    if USD_RUB_RATE_CACHE and now - USD_RUB_RATE_CACHE[1] < 48 * 60 * 60:
        return USD_RUB_RATE_CACHE[0], USD_RUB_RATE_CACHE[2]
    return None


async def get_usd_rub_rate_nonblocking() -> tuple[Decimal, str] | None:
    """Return a usable cached rate immediately and refresh an old/missing rate in background."""
    global USD_RUB_RATE_REFRESH_TASK
    now = time.time()
    cached = USD_RUB_RATE_CACHE
    if cached and now - cached[1] < 6 * 60 * 60:
        return cached[0], cached[2]

    if USD_RUB_RATE_REFRESH_TASK is None or USD_RUB_RATE_REFRESH_TASK.done():
        USD_RUB_RATE_REFRESH_TASK = asyncio.create_task(get_usd_rub_rate())

    if cached and now - cached[1] < 48 * 60 * 60:
        return cached[0], cached[2]
    return None


def buyer_tier(paid_purchases: int) -> tuple[str, int, int | None]:
    if paid_purchases >= 200:
        return "Золото", 7, None
    if paid_purchases >= 100:
        return "Серебро", 5, 200
    if paid_purchases >= 50:
        return "Бронза", 3, 100
    return "Старт", 0, 50


def referral_tier(invited_users: int) -> tuple[str, int, int | None]:
    if invited_users >= 250:
        return "Золото", 7, None
    if invited_users >= 100:
        return "Серебро", 5, 250
    if invited_users >= 30:
        return "Бронза", 4, 100
    return "Старт", 3, 30


def discounted_price_cents(price_cents: int, discount_percent: int) -> int:
    return int(
        (Decimal(price_cents) * Decimal(100 - discount_percent) / Decimal(100))
        .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )


async def get_paid_purchase_count(db: aiosqlite.Connection, user_id: int) -> int:
    async with db.execute(
        "SELECT COUNT(*) FROM orders WHERE user_id = ? AND status = 'paid'",
        (user_id,),
    ) as cursor:
        return int((await cursor.fetchone())[0] or 0)


def format_customer_price(
    base_cents: int,
    discount_percent: int,
    rate_info: tuple[Decimal, str] | None = None,
) -> tuple[int, str, str]:
    final_cents = discounted_price_cents(base_cents, discount_percent)
    base_usdt = Decimal(base_cents) / Decimal("100")
    final_usdt = Decimal(final_cents) / Decimal("100")
    rub_label = None
    base_rub_label = None
    if rate_info:
        rub_per_usd, _ = rate_info
        final_rub = int((final_usdt * rub_per_usd).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        base_rub = int((base_usdt * rub_per_usd).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        rub_label = f"{final_rub:,} ₽".replace(",", " ")
        base_rub_label = f"{base_rub:,} ₽".replace(",", " ")
    if discount_percent:
        if rub_label and base_rub_label:
            html_text = (
                f"<s>{base_rub_label}</s> → <b>{rub_label}</b> <i>−{discount_percent}%</i> "
                f"<i>({final_usdt:.2f} USDT)</i>"
            )
            plain_text = f"{rub_label} · {final_usdt:.2f} USDT −{discount_percent}%"
        else:
            html_text = (
                f"<s>{base_usdt:.2f} USDT</s> → <b>{final_usdt:.2f} USDT</b> "
                f"<i>−{discount_percent}%</i>"
            )
            plain_text = f"{final_usdt:.2f} USDT −{discount_percent}%"
    else:
        if rub_label:
            html_text = f"<b>{rub_label}</b> <i>({final_usdt:.2f} USDT)</i>"
            plain_text = f"{rub_label} · {final_usdt:.2f} USDT"
        else:
            html_text = f"<b>{final_usdt:.2f} USDT</b>"
            plain_text = f"{final_usdt:.2f} USDT"
    return final_cents, html_text, plain_text


async def award_referral_reward(
    db: aiosqlite.Connection,
    order_id: int,
    referred_user_id: int,
    purchase_cents: int,
    created_at: float,
) -> int:
    """Accrue the referrer's current tier rate and credit whole balance cents."""
    if purchase_cents <= 0:
        return 0

    async with db.execute(
        "SELECT referred_by_user_id FROM users WHERE user_id = ?",
        (referred_user_id,),
    ) as cursor:
        row = await cursor.fetchone()
    referrer_user_id = int(row[0]) if row and row[0] is not None else 0
    if not referrer_user_id or referrer_user_id == referred_user_id:
        return 0

    async with db.execute(
        "SELECT COUNT(*) FROM users WHERE referred_by_user_id = ?",
        (referrer_user_id,),
    ) as cursor:
        invited_count = int((await cursor.fetchone())[0] or 0)
    _, commission_percent, _ = referral_tier(invited_count)

    async with db.execute(
        """INSERT OR IGNORE INTO referral_rewards
           (order_id, referrer_user_id, referred_user_id, amount_cents, accrued_units, rate_percent, created_at)
           VALUES (?, ?, ?, 0, ?, ?, ?)""",
        (order_id, referrer_user_id, referred_user_id, purchase_cents * commission_percent, commission_percent, created_at),
    ) as cursor:
        if cursor.rowcount != 1:
            return 0

    async with db.execute(
        """SELECT COALESCE(SUM(accrued_units), 0), COALESCE(SUM(amount_cents), 0)
           FROM referral_rewards WHERE referrer_user_id = ?""",
        (referrer_user_id,),
    ) as cursor:
        total_accrued_units, total_credited_cents = await cursor.fetchone()
    reward_cents = max(0, int(total_accrued_units) // 100 - int(total_credited_cents))
    if reward_cents <= 0:
        return 0

    await db.execute(
        "UPDATE referral_rewards SET amount_cents = ? WHERE order_id = ?",
        (reward_cents, order_id),
    )

    await db.execute(
        "UPDATE users SET balance_cents = balance_cents + ? WHERE user_id = ?",
        (reward_cents, referrer_user_id),
    )
    await db.execute(
        """INSERT INTO wallet_transactions
           (user_id, kind, amount_cents, created_at, order_id, description)
           VALUES (?, 'referral', ?, ?, ?, ?)""",
        (
            referrer_user_id,
            reward_cents,
            created_at,
            order_id,
            f"Бонус за покупку приглашённого пользователя, заказ #{order_id}",
        ),
    )
    return reward_cents

def check_user_cooldown(user_id: int, cooldown_sec: int = 15) -> tuple[bool, int]:
    now = time.time()
    if len(USER_COOLDOWNS) > 500:
        expired_keys = [k for k, v in USER_COOLDOWNS.items() if now - v > cooldown_sec]
        for k in expired_keys:
            del USER_COOLDOWNS[k]

    last_time = USER_COOLDOWNS.get(user_id, 0)
    if now - last_time < cooldown_sec:
        return True, int(cooldown_sec - (now - last_time))

    USER_COOLDOWNS[user_id] = now
    return False, 0

# =====================================================================
# 2. МИГРАЦИЯ И ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ
# =====================================================================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute("PRAGMA busy_timeout=5000;")
        await db.execute("PRAGMA synchronous=NORMAL;")

        await db.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                price_cents INTEGER NOT NULL DEFAULT 0,
                encrypted_session BLOB NOT NULL,
                status TEXT DEFAULT 'available',
                reserved_until REAL DEFAULT 0,
                reserved_by_order_id INTEGER DEFAULT NULL
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                invoice_id TEXT UNIQUE NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at REAL NOT NULL DEFAULT 0
            )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                first_seen REAL NOT NULL,
                balance_cents INTEGER NOT NULL DEFAULT 0,
                referred_by_user_id INTEGER DEFAULT NULL
            )
        """)
        async with db.execute("PRAGMA table_info(users)") as cursor:
            user_columns = {row[1] for row in await cursor.fetchall()}
        if "balance_cents" not in user_columns:
            await db.execute("ALTER TABLE users ADD COLUMN balance_cents INTEGER NOT NULL DEFAULT 0")
        if "referred_by_user_id" not in user_columns:
            await db.execute("ALTER TABLE users ADD COLUMN referred_by_user_id INTEGER DEFAULT NULL")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS wallet_topups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                invoice_id TEXT NOT NULL UNIQUE,
                amount_cents INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at REAL NOT NULL,
                paid_at REAL DEFAULT NULL
            )
        """)
        async with db.execute("PRAGMA table_info(wallet_topups)") as cursor:
            wallet_topup_columns = {row[1] for row in await cursor.fetchall()}
        if "payment_provider" not in wallet_topup_columns:
            await db.execute(
                "ALTER TABLE wallet_topups ADD COLUMN payment_provider TEXT NOT NULL DEFAULT 'xrocket'"
            )
        if "stars_amount" not in wallet_topup_columns:
            await db.execute("ALTER TABLE wallet_topups ADD COLUMN stars_amount INTEGER DEFAULT NULL")
        if "telegram_payment_charge_id" not in wallet_topup_columns:
            await db.execute(
                "ALTER TABLE wallet_topups ADD COLUMN telegram_payment_charge_id TEXT DEFAULT NULL"
            )
        if "provider_invoice_id" not in wallet_topup_columns:
            await db.execute("ALTER TABLE wallet_topups ADD COLUMN provider_invoice_id TEXT DEFAULT NULL")
        if "invoice_payload" not in wallet_topup_columns:
            await db.execute("ALTER TABLE wallet_topups ADD COLUMN invoice_payload TEXT DEFAULT NULL")
        if "payment_amount" not in wallet_topup_columns:
            await db.execute("ALTER TABLE wallet_topups ADD COLUMN payment_amount TEXT DEFAULT NULL")
        if "payment_currency" not in wallet_topup_columns:
            await db.execute("ALTER TABLE wallet_topups ADD COLUMN payment_currency TEXT DEFAULT NULL")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS wallet_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                created_at REAL NOT NULL,
                invoice_id TEXT UNIQUE DEFAULT NULL,
                order_id INTEGER DEFAULT NULL,
                description TEXT NOT NULL DEFAULT ''
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS topup_contest_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                period_start REAL NOT NULL,
                period_end REAL NOT NULL,
                next_post_at REAL NOT NULL,
                next_post_date TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 0
            )
        """)
        async with db.execute("PRAGMA table_info(topup_contest_state)") as cursor:
            contest_state_columns = {row[1] for row in await cursor.fetchall()}
        if "active" not in contest_state_columns:
            await db.execute(
                "ALTER TABLE topup_contest_state ADD COLUMN active INTEGER NOT NULL DEFAULT 0"
            )
        await db.execute("""
            CREATE TABLE IF NOT EXISTS topup_contest_periods (
                period_start REAL PRIMARY KEY,
                period_end REAL NOT NULL,
                settled_at REAL NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS topup_contest_awards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                period_start REAL NOT NULL,
                user_id INTEGER NOT NULL,
                rank INTEGER NOT NULL,
                topup_sum_cents INTEGER NOT NULL,
                prize_cents INTEGER NOT NULL,
                UNIQUE(period_start, user_id),
                UNIQUE(period_start, rank)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS topup_contest_daily_posts (
                post_date TEXT PRIMARY KEY,
                posted_at REAL NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS account_check_runs (
                check_date TEXT PRIMARY KEY,
                completed_at REAL NOT NULL
            )
        """)
        state_row = await (await db.execute(
            "SELECT period_start FROM topup_contest_state WHERE id = 1"
        )).fetchone()
        if not state_row:
            now = time.time()
            local_now = datetime.now().astimezone()
            post_at = local_now.replace(
                hour=random.randint(10, 21), minute=random.randint(0, 59),
                second=random.randint(0, 59), microsecond=0,
            )
            if post_at.timestamp() <= now + 60:
                post_at = (post_at + timedelta(days=1)).replace(
                    hour=random.randint(10, 21), minute=random.randint(0, 59),
                    second=random.randint(0, 59), microsecond=0,
                )
            period_start = now
            await db.execute(
                "INSERT INTO topup_contest_state "
                "(id, period_start, period_end, next_post_at, next_post_date, active) "
                "VALUES (1, ?, ?, ?, ?, 0)",
                (period_start, period_start, post_at.timestamp(), post_at.date().isoformat()),
            )
        await db.execute("""
            CREATE TABLE IF NOT EXISTS referral_rewards (
                order_id INTEGER PRIMARY KEY,
                referrer_user_id INTEGER NOT NULL,
                referred_user_id INTEGER NOT NULL,
                amount_cents INTEGER NOT NULL,
                accrued_units INTEGER NOT NULL DEFAULT 0,
                rate_percent INTEGER NOT NULL DEFAULT 3,
                created_at REAL NOT NULL
            )
        """)
        async with db.execute("PRAGMA table_info(referral_rewards)") as cursor:
            reward_columns = {row[1] for row in await cursor.fetchall()}
        if "accrued_units" not in reward_columns:
            await db.execute(
                "ALTER TABLE referral_rewards ADD COLUMN accrued_units INTEGER NOT NULL DEFAULT 0"
            )
            await db.execute(
                "UPDATE referral_rewards SET accrued_units = amount_cents * 100 WHERE accrued_units = 0"
            )
        if "rate_percent" not in reward_columns:
            await db.execute(
                "ALTER TABLE referral_rewards ADD COLUMN rate_percent INTEGER NOT NULL DEFAULT 3"
            )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_referral_rewards_referrer "
            "ON referral_rewards(referrer_user_id)"
        )
        await db.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                price_cents INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            )
        """)
        async with db.execute("PRAGMA table_info(categories)") as cursor:
            category_columns = {row[1] for row in await cursor.fetchall()}
        if "price_cents" not in category_columns:
            await db.execute("ALTER TABLE categories ADD COLUMN price_cents INTEGER NOT NULL DEFAULT 0")
        if "catalog_type" not in category_columns:
            await db.execute("ALTER TABLE categories ADD COLUMN catalog_type TEXT NOT NULL DEFAULT 'ordinary'")

        await db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_invoice ON orders(invoice_id);")
        async with db.execute("PRAGMA table_info(orders)") as cursor:
            order_columns = {row[1] for row in await cursor.fetchall()}
        if "payment_provider" not in order_columns:
            await db.execute("ALTER TABLE orders ADD COLUMN payment_provider TEXT NOT NULL DEFAULT 'xrocket'")
        if "payment_amount" not in order_columns:
            await db.execute("ALTER TABLE orders ADD COLUMN payment_amount TEXT DEFAULT NULL")
        if "payment_currency" not in order_columns:
            await db.execute("ALTER TABLE orders ADD COLUMN payment_currency TEXT DEFAULT NULL")
        if "price_usdt" not in order_columns:
            await db.execute("ALTER TABLE orders ADD COLUMN price_usdt TEXT DEFAULT NULL")
        if "discount_percent" not in order_columns:
            await db.execute("ALTER TABLE orders ADD COLUMN discount_percent INTEGER NOT NULL DEFAULT 0")
        if "digital_delivery_consent_at" not in order_columns:
            await db.execute("ALTER TABLE orders ADD COLUMN digital_delivery_consent_at REAL DEFAULT NULL")
        if "digital_delivery_consent_version" not in order_columns:
            await db.execute(
                "ALTER TABLE orders ADD COLUMN digital_delivery_consent_version INTEGER NOT NULL DEFAULT 0"
            )
        async with db.execute("PRAGMA table_info(items)") as cursor:
            item_columns = {row[1] for row in await cursor.fetchall()}
        if "reserved_by_user_id" not in item_columns:
            await db.execute("ALTER TABLE items ADD COLUMN reserved_by_user_id INTEGER DEFAULT NULL")
        if "category_id" not in item_columns:
            await db.execute("ALTER TABLE items ADD COLUMN category_id INTEGER DEFAULT NULL")
        if "encrypted_2fa_password" not in item_columns:
            await db.execute("ALTER TABLE items ADD COLUMN encrypted_2fa_password BLOB DEFAULT NULL")
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_items_category_status_reserved "
            "ON items(category_id, status, reserved_until)"
        )
        await db.execute(
            "INSERT OR IGNORE INTO categories (name, created_at) VALUES (?, ?)",
            ("Без категории", time.time()),
        )
        async with db.execute("SELECT id FROM categories WHERE name = ?", ("Без категории",)) as cursor:
            default_category_id = (await cursor.fetchone())[0]
        await db.execute(
            "UPDATE items SET category_id = ? WHERE category_id IS NULL",
            (default_category_id,),
        )
        await db.execute(
            """UPDATE categories SET price_cents = COALESCE(
                   (SELECT price_cents FROM items WHERE items.category_id = categories.id
                    GROUP BY price_cents ORDER BY COUNT(*) DESC, price_cents DESC LIMIT 1), 0)
               WHERE price_cents = 0"""
        )
        await db.execute(
            """UPDATE items SET price_cents = (
                   SELECT price_cents FROM categories WHERE categories.id = items.category_id)
               WHERE status IN ('available', 'reserved')
                 AND EXISTS (SELECT 1 FROM categories WHERE categories.id = items.category_id AND price_cents > 0)"""
        )
        await db.commit()

    if os.name == "posix":
        try:
            os.chmod(DB_PATH, 0o600)
        except OSError as e:
            logging.error(f"Не удалось установить права на {DB_PATH}: {e}")

async def reservation_cleanup_loop():
    while True:
        try:
            await asyncio.sleep(30)
            now = time.time()
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    """UPDATE items 
                       SET status = 'available', reserved_until = 0, reserved_by_order_id = NULL, reserved_by_user_id = NULL 
                       WHERE status = 'reserved' AND reserved_until < ?""",
                    (now,)
                )
                await db.commit()
        except Exception as e:
            logging.error(f"Ошибка в фоновой очистке брони: {e}")


def random_contest_post_time(after_timestamp: float) -> datetime:
    now = datetime.fromtimestamp(after_timestamp).astimezone()
    candidate = now.replace(
        hour=random.randint(10, 21), minute=random.randint(0, 59),
        second=random.randint(0, 59), microsecond=0,
    )
    if candidate.timestamp() <= after_timestamp + 60:
        tomorrow = now + timedelta(days=1)
        candidate = tomorrow.replace(
            hour=random.randint(10, 21), minute=random.randint(0, 59),
            second=random.randint(0, 59), microsecond=0,
        )
    return candidate


async def contest_entries(period_start: float, period_end: float):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT user_id, SUM(amount_cents) AS topup_sum, COUNT(*) AS topup_count,
                      MAX(COALESCE(paid_at, created_at)) AS reached_at
               FROM wallet_topups
               WHERE status = 'paid' AND COALESCE(paid_at, created_at) >= ?
                 AND COALESCE(paid_at, created_at) < ? AND amount_cents >= ?
               GROUP BY user_id
               ORDER BY topup_sum DESC, reached_at ASC, user_id ASC
               """,
            (period_start, period_end, TOPUP_CONTEST_MIN_TOPUP_CENTS),
        ) as cursor:
            return await cursor.fetchall()


async def broadcast_lasryrace(text: str):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cursor:
            recipients = {int(row[0]) for row in await cursor.fetchall()}
    recipients.update(ADMIN_IDS)
    sent = 0
    for user_id in recipients:
        try:
            await bot.send_message(user_id, text, parse_mode="HTML")
            sent += 1
        except Exception as error:
            logging.info("LasryRace: не удалось отправить сообщение %s: %s", user_id, type(error).__name__)
        await asyncio.sleep(0.05)
    return sent


async def broadcast_catalog_notice(text: str):
    """Send a short catalog update to every registered user and administrator."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cursor:
            recipients = {int(row[0]) for row in await cursor.fetchall()}
    recipients.update(ADMIN_IDS)
    sent = 0
    for user_id in recipients:
        try:
            await bot.send_message(user_id, text, parse_mode="HTML")
            sent += 1
        except Exception as error:
            logging.info("Catalog notice: не удалось отправить сообщение %s: %s", user_id, type(error).__name__)
        await asyncio.sleep(0.05)
    return sent


async def lasryrace_number(period_start: float) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM topup_contest_periods WHERE period_start < ?",
            (period_start,),
        ) as cursor:
            completed_count = int((await cursor.fetchone())[0] or 0)
    return completed_count + 1


async def lasryrace_display_name(user_id: int) -> str:
    try:
        chat = await bot.get_chat(user_id)
    except Exception:
        return f"Участник ··{str(user_id)[-4:].rjust(4, '0')}"
    if chat.username:
        return f"@{html.escape(chat.username)}"
    display_name = " ".join(filter(None, (chat.first_name, chat.last_name)))
    display_name = html.escape(display_name or f"Участник ··{str(user_id)[-4:].rjust(4, '0')}")
    return f'<a href="tg://user?id={user_id}">{display_name}</a>'


def lasryrace_time_left(period_end: float) -> str:
    total_minutes = max(0, int((period_end - time.time()) // 60))
    days, remainder = divmod(total_minutes, 24 * 60)
    hours, minutes = divmod(remainder, 60)
    if days:
        return f"{days} д. {hours} ч. {minutes} мин."
    return f"{hours} ч. {minutes} мин."


async def format_lasryrace_leaderboard(
    period_start: float,
    period_end: float,
    rows,
    *,
    final: bool = False,
    prize_by_user: dict[int, int] | None = None,
) -> str:
    race_number = await lasryrace_number(period_start)
    total_cents = sum(int(row[1]) for row in rows)
    topup_count = sum(int(row[2]) for row in rows)
    pool_cents = total_cents * TOPUP_CONTEST_POOL_RATE // 100
    participants = len(rows)
    if final and participants < len(TOPUP_CONTEST_PRIZE_SHARES) and participants:
        available_shares = TOPUP_CONTEST_PRIZE_SHARES[:participants]
        available_total = sum(available_shares)
        prize_description = ", ".join(
            f"{rank} место — {Decimal(share * 100) / Decimal(available_total):g}%"
            for rank, share in enumerate(available_shares, start=1)
        )
    else:
        prize_description = "1 место — 50%, 2 место — 30%, 3 место — 20%"
    end_label = datetime.fromtimestamp(period_end).astimezone().strftime("%d.%m.%Y %H:%M:%S %Z")
    state_text = "завершилась" if final else "идёт прямо сейчас!"
    lines = [
        f"{premium_emoji('announce')} <b>LasryRace #{race_number} {state_text}</b>",
        "",
        f"{premium_emoji('target')} Участвуют пополнения от <b>{TOPUP_CONTEST_MIN_TOPUP_CENTS / 100:.2f} USDT</b>",
        f"{premium_emoji('package')} Призовой фонд: <b>{TOPUP_CONTEST_POOL_RATE}%</b> от пополнений",
        f"{premium_emoji('chart')} Призовых мест: <b>3</b>",
        f"{premium_emoji('tag')} Призы: {prize_description}",
        f"{premium_emoji('inbox')} Уже пополнили: <b>{total_cents / 100:.2f} USDT</b> · {topup_count} пополнений",
        f"{premium_emoji('wallet')} Фонд сейчас: <b>{pool_cents / 100:.2f} USDT</b>",
        f"{premium_emoji('participants')} Участников: <b>{participants}</b>",
    ]
    if not final:
        lines.append(f"{premium_emoji('hourglass')} До конца: <b>{lasryrace_time_left(period_end)}</b>")
    lines.extend([
        f"{premium_emoji('hourglass')} Конец: <b>{end_label}</b>",
        "",
        f"{premium_emoji('chart')} <b>{'Победители' if final else 'Текущие лидеры'}:</b>",
    ])

    if rows:
        for rank, (user_id, topup_sum_cents, count, _) in enumerate(rows[:10], start=1):
            display_name = await lasryrace_display_name(int(user_id))
            line = (
                f"{premium_emoji('gold_medal')} <b>{rank}.</b> {display_name} — "
                f"{int(topup_sum_cents) / 100:.2f} USDT ({int(count)} поп.)"
            )
            prize_cents = (prize_by_user or {}).get(int(user_id))
            if final and prize_cents:
                line += f" · приз {prize_cents / 100:.2f} USDT"
            lines.append(line)
    else:
        lines.append(
            f"Пока участников нет. Пополните баланс от "
            f"{TOPUP_CONTEST_MIN_TOPUP_CENTS / 100:.2f} USDT, чтобы войти в рейтинг."
        )

    if final:
        if prize_by_user:
            lines.extend(["", f"{premium_emoji('check')} Призы зачислены на внутренние балансы победителей."])
        else:
            lines.extend(["", "В гонке не было участников, выполнивших условия."])
    else:
        lines.extend(["", "Статус и текущий топ LasryRace доступны в профиле."])
    return "\n".join(lines)


async def settle_topup_contest(period_start: float, period_end: float):
    entries = await contest_entries(period_start, period_end)
    total_cents = sum(int(row[1]) for row in entries)
    pool_cents = total_cents * TOPUP_CONTEST_POOL_RATE // 100
    winners = entries[:len(TOPUP_CONTEST_PRIZE_SHARES)]
    share_weights = TOPUP_CONTEST_PRIZE_SHARES[:len(winners)]
    weight_total = sum(share_weights)
    prizes = {}
    if weight_total:
        for (user_id, _, _, _), weight in zip(winners, share_weights):
            prizes[int(user_id)] = pool_cents * weight // weight_total
        if winners:
            distributed = sum(prizes.values())
            prizes[int(winners[0][0])] += pool_cents - distributed
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT 1 FROM topup_contest_periods WHERE period_start = ?", (period_start,)
        ) as cursor:
            if await cursor.fetchone():
                await db.rollback()
                return

        await db.execute(
            "INSERT INTO topup_contest_periods (period_start, period_end, settled_at) VALUES (?, ?, ?)",
            (period_start, period_end, now),
        )
        for rank, (user_id, topup_sum_cents, _, _) in enumerate(winners, start=1):
            prize_cents = prizes.get(int(user_id), 0)
            if prize_cents <= 0:
                continue
            await db.execute(
                "INSERT INTO topup_contest_awards "
                "(period_start, user_id, rank, topup_sum_cents, prize_cents) VALUES (?, ?, ?, ?, ?)",
                (period_start, user_id, rank, topup_sum_cents, prize_cents),
            )
            await db.execute(
                "UPDATE users SET balance_cents = balance_cents + ? WHERE user_id = ?",
                (prize_cents, user_id),
            )
            await db.execute(
                "INSERT INTO wallet_transactions "
                "(user_id, kind, amount_cents, created_at, description) VALUES (?, 'topup_contest', ?, ?, ?)",
                (user_id, prize_cents, now, f"Бонус за {rank}-е место в рейтинге пополнений"),
            )

        await db.execute(
            "UPDATE topup_contest_state SET active = 0 WHERE id = 1"
        )
        await db.commit()

    for rank, (user_id, _, _, _) in enumerate(winners, start=1):
        prize_cents = prizes.get(int(user_id), 0)
        if prize_cents <= 0:
            continue
        try:
            await bot.send_message(
                user_id,
                f"{premium_emoji('check')} Вы заняли {rank}-е место в LasryRace!\n"
                f"{premium_emoji('wallet')} Приз {prize_cents / 100:.2f} USDT зачислен на внутренний баланс.",
                parse_mode="HTML",
            )
        except Exception as error:
            logging.info("Не удалось уведомить победителя рейтинга %s: %s", user_id, type(error).__name__)

    final_date = datetime.now().astimezone().date().isoformat()
    await broadcast_lasryrace(await format_lasryrace_leaderboard(
        period_start, period_end, entries, final=True, prize_by_user=prizes,
    ))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO topup_contest_daily_posts (post_date, posted_at) VALUES (?, ?)",
            (final_date, time.time()),
        )
        await db.commit()


async def publish_topup_contest_leaderboard(period_start: float, period_end: float, post_date: str):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM topup_contest_daily_posts WHERE post_date = ?", (post_date,)
        ) as cursor:
            already_posted = bool(await cursor.fetchone())
    if already_posted:
        next_post = random_contest_post_time(time.time())
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE topup_contest_state SET next_post_at = ?, next_post_date = ? WHERE id = 1",
                (next_post.timestamp(), next_post.date().isoformat()),
            )
            await db.commit()
        return True

    rows = await contest_entries(period_start, period_end)
    await broadcast_lasryrace(await format_lasryrace_leaderboard(period_start, period_end, rows))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO topup_contest_daily_posts (post_date, posted_at) VALUES (?, ?)",
            (post_date, time.time()),
        )
        next_post = random_contest_post_time(time.time())
        await db.execute(
            "UPDATE topup_contest_state SET next_post_at = ?, next_post_date = ? WHERE id = 1",
            (next_post.timestamp(), next_post.date().isoformat()),
        )
        await db.commit()
    return True


async def topup_contest_loop():
    while True:
        try:
            now = time.time()
            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                    "SELECT period_start, period_end, next_post_at, next_post_date, active "
                    "FROM topup_contest_state WHERE id = 1"
                ) as cursor:
                    state = await cursor.fetchone()
            if not state:
                await asyncio.sleep(60)
                continue
            period_start, period_end, next_post_at, next_post_date, active = state
            if not active:
                await asyncio.sleep(60)
                continue
            if now >= period_end:
                await settle_topup_contest(period_start, period_end)
                continue
            if now >= next_post_at:
                await publish_topup_contest_leaderboard(period_start, period_end, next_post_date)
            await asyncio.sleep(60)
        except Exception as error:
            logging.error("Ошибка рейтинга пополнений: %s", type(error).__name__)
            await asyncio.sleep(60)

# =====================================================================
# 3. XROCKET API
# =====================================================================
async def create_xrocket_invoice(amount_usdt: Decimal, description: str) -> dict | None:
    headers = {
        "Authorization": f"Bearer {XROCKET_TOKEN}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    payload = {
        "priceAmount": str(amount_usdt),
        "priceCurrency": "USDT",
        "description": description,
    }
    try:
        session = await get_http_session()
        async with session.post(
            f"{XROCKET_API_URL}/api/v1/invoices",
            headers=headers,
            json=payload,
        ) as resp:
            if not 200 <= resp.status < 300:
                logging.error(f"Ошибка xRocket API [{resp.status}]: {await resp.text()}")
                return None

            inv_data = await resp.json()
            pay_url = (inv_data.get("links") or {}).get("telegramBotLink")
            invoice_id = inv_data.get("id")
            if not invoice_id or not pay_url:
                logging.error("xRocket Pay API вернул счёт без id или ссылки оплаты")
                return None
            return {"invoice_id": str(invoice_id), "pay_url": pay_url}
    except Exception as e:
        logging.error(f"Ошибка создания счета xRocket: {e}")
        return None

async def check_xrocket_invoice(invoice_id: str) -> dict | None:
    headers = {
        "Authorization": f"Bearer {XROCKET_TOKEN}",
        "Accept": "application/json",
    }
    try:
        session = await get_http_session()
        async with session.get(
            f"{XROCKET_API_URL}/api/v1/invoice",
            headers=headers,
            params={"invoiceId": invoice_id},
        ) as resp:
            if resp.status == 200:
                return await resp.json()
            logging.error(f"Ошибка проверки счёта xRocket [{resp.status}]: {await resp.text()}")
            return None
    except Exception as e:
        logging.error(f"Ошибка проверки счета xRocket: {e}")
        return None


async def create_platega_sbp_payment(amount_rub: int, description: str, user_id: int) -> dict | None:
    if not PLATEGA_MERCHANT_ID or not PLATEGA_SECRET:
        return None
    headers = {
        "X-MerchantId": PLATEGA_MERCHANT_ID,
        "X-Secret": PLATEGA_SECRET,
        "Content-Type": "application/json",
    }
    payload = {
        "paymentMethod": 2,
        "paymentDetails": {"amount": amount_rub, "currency": "RUB"},
        "description": description[:128],
        "payload": f"telegram_user_id={user_id}",
        "metadata": {"userId": str(user_id)},
    }
    try:
        session = await get_http_session()
        async with session.post(
            "https://app.platega.io/v2/transaction/process",
            headers=headers,
            json=payload,
        ) as response:
            if not 200 <= response.status < 300:
                logging.error("Ошибка Platega API [%s]: %s", response.status, await response.text())
                return None
            data = await response.json()
            payment_id = data.get("transactionId")
            pay_url = data.get("url") or data.get("redirect")
            if not payment_id or not pay_url:
                logging.error("Platega вернула платёж без transactionId или ссылки оплаты")
                return None
            return {"invoice_id": str(payment_id), "pay_url": pay_url}
    except Exception as error:
        logging.error("Ошибка создания платежа Platega: %s", error)
        return None


async def check_platega_payment(payment_id: str) -> dict | None:
    if not PLATEGA_MERCHANT_ID or not PLATEGA_SECRET:
        return None
    try:
        session = await get_http_session()
        async with session.get(
            f"https://app.platega.io/transaction/{payment_id}",
            headers={"X-MerchantId": PLATEGA_MERCHANT_ID, "X-Secret": PLATEGA_SECRET},
        ) as response:
            if response.status == 200:
                return await response.json()
            logging.error("Ошибка проверки платежа Platega [%s]: %s", response.status, await response.text())
            return None
    except Exception as error:
        logging.error("Ошибка проверки платежа Platega: %s", error)
        return None

# =====================================================================
# 4. ОБРАБОТКА TDATA, .SESSION И .JSON АРХИВОВ
# =====================================================================
def extract_session_credentials(session_db_path: Path) -> tuple[int, str, int, bytes] | None:
    """Извлекает ключи из SQLite файла .session (Telethon / Pyrogram)"""
    try:
        conn = sqlite3.connect(session_db_path)
        cur = conn.cursor()
        # Попытка формата Telethon
        try:
            cur.execute("SELECT dc_id, server_address, port, auth_key FROM sessions LIMIT 1")
            row = cur.fetchone()
            if row and row[3]:
                conn.close()
                return row[0], row[1], row[2], row[3]
        except sqlite3.OperationalError:
            pass

        # Попытка формата Pyrogram
        try:
            cur.execute("SELECT dc_id, auth_key FROM sessions LIMIT 1")
            row = cur.fetchone()
            if row and row[1]:
                dc_id = row[0]
                dc_ips = {1: "149.154.175.50", 2: "149.154.167.51", 3: "149.154.175.100", 4: "149.154.167.91", 5: "91.108.56.130"}
                ip = dc_ips.get(dc_id, "149.154.167.51")
                conn.close()
                return dc_id, ip, 443, row[1]
        except sqlite3.OperationalError:
            pass

        conn.close()
    except Exception as e:
        logging.error(f"Ошибка чтения .session базы {session_db_path}: {e}")
    return None


TWOFA_METADATA_KEYS = (
    "twofapassword", "twofapass", "twofapassword", "two_fa_password",
    "2fa_password", "password_2fa", "password2fa", "two_factor_password",
    "twofactorpassword", "twofa", "2fa", "cloud_password",
)
TWOFA_SIDECAR_NAMES = {
    "2fa.txt", "twofa.txt", "2fa_password.txt", "password_2fa.txt",
    "password.txt", "cloud_password.txt", "пароль 2fa.txt", "пароль2fa.txt", "пароль.txt",
    "2fa", "twofa", "password.2fa", "2fa_password", "password_2fa",
}


def twofa_password_from_metadata(metadata: dict) -> str | None:
    allowed = {re.sub(r"[^a-zа-я0-9]", "", key.lower()) for key in TWOFA_METADATA_KEYS}
    for key, value in metadata.items():
        normalized_key = re.sub(r"[^a-zа-я0-9]", "", str(key).lower())
        if normalized_key not in allowed:
            continue
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def read_twofa_password_file(path: Path) -> str | None:
    try:
        if not path.is_file() or path.stat().st_size > 4096:
            return None
        text = path.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        return None
    if not text:
        return None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines:
        if ":" in line or "=" in line:
            separator = ":" if ":" in line else "="
            label, value = line.split(separator, 1)
            normalized_label = re.sub(r"[^a-zа-я0-9]", "", label.lower())
            if normalized_label in {
                "2fa", "twofa", "twofapassword", "2fapassword", "password2fa",
                "пароль2fa", "пароль", "password", "cloudpassword",
            }:
                return value.strip() or None
            if normalized_label in {"phone", "number", "номер", "телефон", "login"}:
                continue
            return line
    for line in lines:
        if ":" not in line and "=" not in line:
            return line
    return None


def find_twofa_password(
    directories: list[Path],
    *,
    stem: str = "",
    phone: str = "",
    allow_generic: bool = False,
) -> str | None:
    phone_digits = re.sub(r"\D", "", phone)
    identifiers = [value for value in (stem, phone_digits) if value]
    sidecars = []
    for directory in directories:
        for identifier in identifiers:
            sidecars.extend([
                directory / f"{identifier}.2fa",
                directory / f"{identifier}.2fa.txt",
                directory / f"{identifier}_2fa.txt",
                directory / f"{identifier}.password",
                directory / f"2fa_{identifier}.txt",
            ])
        if allow_generic:
            sidecars.extend(
                path for path in directory.iterdir()
                if path.is_file() and path.name.casefold() in TWOFA_SIDECAR_NAMES
            )
    for path in sidecars:
        password = read_twofa_password_file(path)
        if password:
            return password
    return None


def safe_extract_tdata_zip(zip_path: Path, destination: Path) -> Path | None:
    """Extract a small tdata archive without allowing path traversal or symlinks."""
    max_entries = 4096
    max_uncompressed = 100 * 1024 * 1024
    total_uncompressed = 0
    with zipfile.ZipFile(zip_path, "r") as archive:
        entries = archive.infolist()
        if not entries or len(entries) > max_entries:
            raise ValueError("Некорректный архив")
        root = destination.resolve()
        for entry in entries:
            target = (root / entry.filename).resolve()
            if not target.is_relative_to(root):
                raise ValueError("Недопустимый путь в архиве")
            if stat.S_ISLNK(entry.external_attr >> 16):
                raise ValueError("Символические ссылки в архиве запрещены")
            total_uncompressed += entry.file_size
            if total_uncompressed > max_uncompressed:
                raise ValueError("Архив слишком большой после распаковки")
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry, "r") as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)

    tdata_dirs = [path for path in destination.rglob("tdata") if path.is_dir()]
    return tdata_dirs[0] if tdata_dirs else None


async def user_owns_session_key(user_id: int, auth_key_bytes: bytes) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT i.encrypted_session FROM orders o JOIN items i ON i.id = o.item_id
               WHERE o.user_id = ? AND o.status = 'paid' AND i.status = 'sold'""",
            (user_id,),
        ) as cursor:
            sessions = await cursor.fetchall()
    for (encrypted_session,) in sessions:
        try:
            source = StringSession(decrypt_bytes(encrypted_session))
            key = source.auth_key
            if key and key.key == auth_key_bytes:
                return True
        except Exception:
            continue
    return False


def get_telethon_proxy_options():
    if not TELEGRAM_PROXY:
        return {}
    parsed = urlparse(TELEGRAM_PROXY)
    if parsed.scheme.lower() == "mtproxy":
        secret = parse_qs(parsed.query).get("secret", [None])[0]
        if not parsed.hostname or not parsed.port or not secret:
            raise ValueError("TELEGRAM_PROXY MTProto должен иметь вид mtproxy://host:port?secret=...")
        return {
            "connection": telethon_connection.ConnectionTcpMTProxyRandomizedIntermediate,
            "proxy": (parsed.hostname, parsed.port, secret),
        }
    proxy_types = {
        "socks5": "SOCKS5",
        "socks5h": "SOCKS5",
        "socks4": "SOCKS4",
        "http": "HTTP",
    }
    proxy_type_name = proxy_types.get(parsed.scheme.lower())
    if not proxy_type_name or not parsed.hostname or not parsed.port:
        raise ValueError("TELEGRAM_PROXY должен иметь вид socks5://host:port, http://host:port или mtproxy://host:port?secret=...")
    import socks
    return {"proxy": (
        getattr(socks, proxy_type_name),
        parsed.hostname,
        parsed.port,
        True,
        unquote(parsed.username) if parsed.username else None,
        unquote(parsed.password) if parsed.password else None,
    )}


async def get_current_dc_addresses(dc_id: int) -> list[tuple[str, int]]:
    global TELEGRAM_DC_OPTIONS_REFRESHED_AT
    if not TELEGRAM_API_ID or not TELEGRAM_API_HASH:
        return []
    if time.time() - TELEGRAM_DC_OPTIONS_REFRESHED_AT > 1800:
        client = TelegramClient(
            StringSession(), TELEGRAM_API_ID, TELEGRAM_API_HASH,
            **get_telethon_proxy_options(), timeout=8, connection_retries=1,
            request_retries=1, retry_delay=1, auto_reconnect=False,
        )
        try:
            await asyncio.wait_for(client.connect(), timeout=12)
            config = await asyncio.wait_for(client(functions.help.GetConfigRequest()), timeout=10)
            updated: dict[int, list[tuple[str, int]]] = {}
            for option in config.dc_options:
                if getattr(option, "ipv6", False) or getattr(option, "cdn", False) or getattr(option, "media_only", False):
                    continue
                address = str(getattr(option, "ip_address", ""))
                port = int(getattr(option, "port", 443) or 443)
                if address:
                    choices = updated.setdefault(int(option.id), [])
                    if (address, port) not in choices:
                        choices.append((address, port))
            TELEGRAM_DC_OPTIONS.clear()
            TELEGRAM_DC_OPTIONS.update(updated)
        except Exception as error:
            logging.warning("Не удалось обновить адреса дата-центров Telegram: %s", type(error).__name__)
        finally:
            TELEGRAM_DC_OPTIONS_REFRESHED_AT = time.time()
            try:
                if client.is_connected():
                    await asyncio.wait_for(client.disconnect(), timeout=3)
            except Exception:
                pass
    return list(TELEGRAM_DC_OPTIONS.get(dc_id, []))


async def connect_import_session(
    dc_id: int,
    saved_address: str,
    saved_port: int,
    auth_key_bytes: bytes,
    api_id: int,
    api_hash: str,
) -> tuple[StringSession | None, TelegramClient | None, str | None]:
    candidates = await get_current_dc_addresses(dc_id)
    if (saved_address, saved_port) not in candidates:
        candidates.append((saved_address, saved_port))
    failures: list[str] = []
    for address, port in candidates:
        session = StringSession()
        session.set_dc(dc_id, address, port)
        session.auth_key = AuthKey(auth_key_bytes) if isinstance(auth_key_bytes, bytes) else auth_key_bytes
        client = TelegramClient(
            session, api_id, api_hash, **get_telethon_proxy_options(),
            timeout=7, connection_retries=1, request_retries=1,
            retry_delay=1, auto_reconnect=False,
        )
        try:
            await asyncio.wait_for(client.connect(), timeout=11)
            if client.is_connected():
                return session, client, None
            failures.append(f"{address}:{port} — соединение не установлено")
        except (asyncio.TimeoutError, TimeoutError):
            failures.append(f"{address}:{port} — таймаут")
        except Exception as error:
            failures.append(f"{address}:{port} — {type(error).__name__}: {error}")
        try:
            if client.is_connected():
                await asyncio.wait_for(client.disconnect(), timeout=3)
        except Exception:
            pass
    reason = f"Не удалось подключиться к DC {dc_id}. " + ("; ".join(failures) or "Нет адресов для проверки.")
    return None, None, reason[:350]


async def verify_account_saved_messages(client: TelegramClient) -> bool:
    """Check the session by sending a small marker to that account's Saved Messages."""
    try:
        await client.send_message("me", "Проверка аккаунта")
        return True
    except Exception as error:
        logging.warning("Аккаунт не прошёл проверку сообщением в Избранное: %s", type(error).__name__)
        return False


async def verify_account_saved_messages_with_reason(client: TelegramClient) -> tuple[bool, str | None]:
    try:
        await client.send_message("me", "Проверка аккаунта")
        return True, None
    except Exception as error:
        reason = f"{type(error).__name__}: {error}".strip()
        logging.warning("Проверка сообщения в Избранное не прошла: %s", reason)
        return False, reason[:240]


async def check_catalog_account(encrypted_session: bytes) -> bool | None:
    """Return True for healthy, False for invalid, None for a temporary check failure."""
    try:
        session_string = decrypt_bytes(encrypted_session)
        client = TelegramClient(
            StringSession(session_string), TELEGRAM_API_ID, TELEGRAM_API_HASH,
            **get_telethon_proxy_options(),
        )
    except Exception as error:
        logging.warning("Не удалось прочитать сессию аккаунта: %s", type(error).__name__)
        return False

    try:
        await client.connect()
        if not await client.is_user_authorized():
            return False
        await client.get_me()
        await client.send_message("me", "Проверка аккаунта")
        return True
    except (FloodWaitError, ServerError, TimedOutError, asyncio.TimeoutError, ConnectionError, OSError) as error:
        logging.warning("Временная ошибка проверки аккаунта: %s", type(error).__name__)
        return None
    except RPCError as error:
        logging.warning("Аккаунт не прошёл проверку Telegram: %s", type(error).__name__)
        return False
    except Exception as error:
        logging.warning("Не удалось проверить аккаунт: %s", type(error).__name__)
        return None
    finally:
        try:
            if client.is_connected():
                await client.disconnect()
        except Exception:
            pass


async def daily_catalog_account_check_loop():
    while True:
        now = datetime.now().astimezone()
        check_date = now.date().isoformat()
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                    "SELECT 1 FROM account_check_runs WHERE check_date = ?", (check_date,)
                ) as cursor:
                    already_checked = await cursor.fetchone()

            if not already_checked:
                async with aiosqlite.connect(DB_PATH) as db:
                    async with db.execute(
                        "SELECT id, encrypted_session FROM items WHERE status = 'available' ORDER BY id"
                    ) as cursor:
                        items = await cursor.fetchall()

                removed = 0
                deferred = 0
                for item_id, encrypted_session in items:
                    result = await check_catalog_account(encrypted_session)
                    if result is False:
                        async with aiosqlite.connect(DB_PATH) as db:
                            cursor = await db.execute(
                                "DELETE FROM items WHERE id = ? AND status = 'available'", (item_id,)
                            )
                            await db.commit()
                            removed += cursor.rowcount
                    elif result is None:
                        deferred += 1
                    await asyncio.sleep(0.2)

                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        "INSERT OR REPLACE INTO account_check_runs (check_date, completed_at) VALUES (?, ?)",
                        (check_date, time.time()),
                    )
                    await db.commit()

                logging.info(
                    "Ежедневная проверка каталога завершена: всего %s, удалено %s, временно пропущено %s",
                    len(items), removed, deferred,
                )
                if removed:
                    for admin_id in ADMIN_IDS:
                        try:
                            await bot.send_message(
                                admin_id,
                                f"🧹 Ежедневная проверка каталога завершена. Удалено нерабочих аккаунтов: <b>{removed}</b>.",
                                parse_mode="HTML",
                            )
                        except Exception as error:
                            logging.info("Не удалось отправить отчёт проверки администратору %s: %s", admin_id, type(error).__name__)

        except Exception:
            logging.exception("Ошибка ежедневной проверки аккаунтов каталога")

        now = datetime.now().astimezone()
        if now.date().isoformat() != check_date:
            continue
        next_day = (now + timedelta(days=1)).date()
        next_run = now.replace(
            year=next_day.year, month=next_day.month, day=next_day.day,
            hour=0, minute=5, second=0, microsecond=0,
        )
        await asyncio.sleep(max(60, (next_run - now).total_seconds()))

async def process_zip_archive(
    zip_file_path: Path,
    title_prefix: str,
    price_usdt: Decimal,
    category_id: int,
    progress_message: Message | None = None,
) -> tuple[int, int]:
    temp_dir = Path(tempfile.mkdtemp())
    tdata_count = 0
    session_count = 0
    price_cents = int(price_usdt * Decimal("100"))
    last_progress_at = 0.0

    async def report_progress(text: str) -> None:
        nonlocal last_progress_at
        now_mono = time.monotonic()
        if progress_message is None or (last_progress_at and now_mono - last_progress_at < 1.5):
            return
        last_progress_at = now_mono
        try:
            await progress_message.edit_text(f"{premium_emoji('soon')} <i>{html.escape(text)}</i>", parse_mode="HTML")
        except (TelegramBadRequest, TelegramNetworkError):
            pass

    try:
        with zipfile.ZipFile(zip_file_path, 'r') as zip_ref:
            zip_ref.extractall(temp_dir)
        archive_sessions = list(Path(temp_dir).rglob("*.session"))
        archive_tdata_dirs = sorted(path for path in Path(temp_dir).rglob("tdata") if path.is_dir())

        # 1. Поиск и обработка папок tdata
        tdata_account_number = 0
        for tdata_index, tdata_path in enumerate(archive_tdata_dirs, start=1):
            root = tdata_path.parent
            tdata_full_path = str(tdata_path)
            try:
                await report_progress(f"Загружаю tdata {tdata_index}/{len(archive_tdata_dirs)}…")
                tdesk = TDesktop(tdata_full_path)
                if not tdesk.isLoaded():
                    continue
                for account_index, account in enumerate(tdesk.accounts, start=1):
                    tdata_account_number += 1
                    await report_progress(
                        f"Проверяю аккаунт tdata {account_index}/{len(tdesk.accounts)}…"
                    )
                    client = None
                    try:
                        string_session = StringSession()
                        client = await asyncio.wait_for(
                            account.ToTelethon(session=string_session, flag=UseCurrentSession),
                            timeout=20,
                        )
                        await asyncio.wait_for(client.connect(), timeout=18)
                        if await asyncio.wait_for(client.is_user_authorized(), timeout=10):
                            me = await asyncio.wait_for(client.get_me(), timeout=10)
                            is_valid = await asyncio.wait_for(verify_account_saved_messages(client), timeout=12)
                            if is_valid:
                                phone = me.phone or "NoPhone"
                                encrypted_blob = encrypt_string(string_session.save())
                                twofa_password = find_twofa_password(
                                    [tdata_path, tdata_path.parent, root, Path(temp_dir)],
                                    phone=phone,
                                    allow_generic=(
                                        len(tdesk.accounts) == 1
                                        and len(archive_tdata_dirs) == 1
                                        and not archive_sessions
                                    ),
                                )
                                encrypted_twofa = encrypt_string(twofa_password) if twofa_password else None
                                async with aiosqlite.connect(DB_PATH) as db:
                                    await db.execute(
                                        "INSERT INTO items (title, price_cents, encrypted_session, category_id, encrypted_2fa_password) VALUES (?, ?, ?, ?, ?)",
                                        (f"{title_prefix.strip()} (+{phone})" if title_prefix.strip() else f"(+{phone})", price_cents, encrypted_blob, category_id, encrypted_twofa)
                                    )
                                    await db.commit()
                                tdata_count += 1
                            else:
                                logging.warning("tdata аккаунт пропущен: не удалось отправить проверочное сообщение в Избранное")
                    except (asyncio.TimeoutError, TimeoutError):
                        logging.warning("Таймаут проверки аккаунта tdata %s/%s", tdata_index, account_index)
                    except Exception as e:
                        logging.error("Ошибка tdata аккаунта: %s", e)
                    finally:
                        if client and client.is_connected():
                            try:
                                await asyncio.wait_for(client.disconnect(), timeout=3)
                            except Exception:
                                pass
            except Exception as e:
                logging.error("Ошибка обработки tdata в %s: %s", tdata_full_path, e)

        # 2. Поиск и обработка .session + .json файлов
        for session_index, session_file_path in enumerate(sorted(archive_sessions), start=1):
            file = session_file_path.name
            await report_progress(f"Проверяю файл .session {session_index} из {len(archive_sessions)}…")
            base_name = session_file_path.stem
            json_file_path = session_file_path.with_suffix(".json")

            api_id = TELEGRAM_API_ID
            api_hash = TELEGRAM_API_HASH
            phone_fallback = base_name
            metadata = {}

            if json_file_path.exists():
                try:
                    with open(json_file_path, "r", encoding="utf-8") as jf:
                        meta = json.load(jf)
                        if isinstance(meta, dict):
                            metadata = meta
                        api_id = meta.get("app_id", TELEGRAM_API_ID)
                        api_hash = meta.get("app_hash", TELEGRAM_API_HASH)
                        phone_fallback = str(meta.get("phone") or meta.get("session_file") or base_name)
                except Exception as e:
                    logging.warning("Не удалось распарсить JSON %s: %s", json_file_path, e)

            creds = extract_session_credentials(session_file_path)
            if not creds:
                logging.warning("Пропущен неподдерживаемый или повреждённый файл .session: %s", file)
                continue

            dc_id, server_address, port, auth_key_bytes = creds

            client = None
            try:
                str_sess, client, connection_error = await connect_import_session(
                    dc_id, server_address, port, auth_key_bytes, api_id, api_hash
                )
                if not client or not str_sess:
                    logging.warning("Не удалось подключить .session %s: %s", file, connection_error)
                    continue

                if await asyncio.wait_for(client.is_user_authorized(), timeout=8):
                    me = await asyncio.wait_for(client.get_me(), timeout=8)
                    if await asyncio.wait_for(verify_account_saved_messages(client), timeout=10):
                        phone = me.phone or phone_fallback
                        encrypted_blob = encrypt_string(str_sess.save())
                        twofa_password = twofa_password_from_metadata(metadata) or find_twofa_password(
                            [session_file_path.parent, Path(temp_dir)],
                            stem=base_name,
                            phone=phone,
                            allow_generic=(
                                sum(1 for path in session_file_path.parent.glob("*.session")) == 1
                                and len(archive_sessions) == 1
                                and not archive_tdata_dirs
                            ),
                        )
                        encrypted_twofa = encrypt_string(twofa_password) if twofa_password else None

                        async with aiosqlite.connect(DB_PATH) as db:
                            await db.execute(
                                "INSERT INTO items (title, price_cents, encrypted_session, category_id, encrypted_2fa_password) VALUES (?, ?, ?, ?, ?)",
                                (f"{title_prefix.strip()} (+{phone})" if title_prefix.strip() else f"(+{phone})", price_cents, encrypted_blob, category_id, encrypted_twofa)
                            )
                            await db.commit()
                        session_count += 1
                    else:
                        logging.warning(".session аккаунт %s пропущен: не удалось отправить проверочное сообщение в Избранное", file)
            except (asyncio.TimeoutError, TimeoutError):
                logging.warning("Таймаут проверки .session файла %s", file)
            except Exception as e:
                logging.error("Ошибка проверки .session %s: %s", file, e)
            finally:
                if client and client.is_connected():
                    try:
                        await asyncio.wait_for(client.disconnect(), timeout=3)
                    except Exception:
                        pass

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    return tdata_count, session_count

async def get_latest_login_code(encrypted_session: bytes, min_timestamp: float) -> str | None:
    try:
        session_str = decrypt_bytes(encrypted_session)
    except Exception:
        return "DECRYPTION_ERROR"

    client = TelegramClient(StringSession(session_str), TELEGRAM_API_ID, TELEGRAM_API_HASH, **get_telethon_proxy_options())
    try:
        await client.connect()
        if not await client.is_user_authorized():
            return "UNAUTHORIZED"

        messages = await client.get_messages(777000, limit=5)
        for msg in messages:
            if msg.text and msg.date:
                if msg.date.timestamp() < (min_timestamp - 10):
                    continue
                match = re.search(r'(?:code|код|login|вход)[^\d]*(\d{5})\b', msg.text, re.IGNORECASE)
                if match:
                    return match.group(1)
        return None
    except Exception as e:
        logging.error(f"Ошибка получения кода: {e}")
        return None
    finally:
        if client.is_connected():
            await client.disconnect()

# =====================================================================
# 5. КЛИЕНТСКИЕ ХЕНДЛЕРЫ
# =====================================================================
def main_menu_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        [reply_button("shop", "Каталог"), reply_button("wallet", "Профиль")],
        [reply_button("wallet", "Пополнить баланс", style="success"), reply_button("file", "Документы")],
        [reply_button("forward", "Пригласить друга"), reply_button("support", "Поддержка")],
    ]
    if user_id in ADMIN_IDS:
        rows.append([reply_button("settings", "Админ")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, input_field_placeholder="Выберите раздел")


def main_menu_caption(user) -> str:
    name = html.escape(user.first_name or "")
    greeting = f", {name}" if name else ""
    return (
        f"{premium_emoji('wave')} <b>Добро пожаловать{greeting}!</b>\n"
        "<i>LasryAccs</i>\n\n"
        "<blockquote>В каталоге собраны доступные аккаунты. В карточке товара можно посмотреть описание, цену и наличие.\n\n"
        "Для покупки пополните баланс, выберите аккаунт и подтвердите заказ — стоимость спишется с баланса.\n\n"
        "После покупки бот предложит получить код входа или скачать файл аккаунта. Если понадобится помощь, нажмите «Поддержка».</blockquote>"
    )


async def send_main_menu(message: Message, text: str, user_id: int | None = None):
    await clear_previous_screen(message.chat.id)
    keyboard = main_menu_keyboard(user_id or message.from_user.id)
    if MAIN_MENU_BANNER_PATH.is_file():
        try:
            sent = await message.answer_photo(
                FSInputFile(MAIN_MENU_BANNER_PATH),
                caption=text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
            remember_screen(sent)
            return
        except (TelegramBadRequest, TelegramNetworkError) as error:
            logging.warning("Не удалось отправить баннер главного меню: %s", error)
    else:
        logging.debug("Баннер главного меню не найден: %s", MAIN_MENU_BANNER_PATH)
    remember_screen(await message.answer(text, parse_mode="HTML", reply_markup=keyboard))


def bot_commands() -> list[BotCommand]:
    return [
        BotCommand(command="start", description="Запустить бота и открыть главное меню"),
        BotCommand(command="catalog", description="Открыть каталог товаров"),
        BotCommand(command="profile", description="Баланс, заказы и история операций"),
        BotCommand(command="referral", description="Пригласить друга и посмотреть бонусы"),
        BotCommand(command="converter", description="Конвертер .session и tdata"),
        BotCommand(command="documents", description="Политика и пользовательское соглашение"),
        BotCommand(command="cancel", description="Отменить текущий ввод"),
    ]


@dp.message(CommandStart())
async def cmd_start(message: Message):
    await clear_previous_screen(message.chat.id)
    if message.chat.type == "private":
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "INSERT OR IGNORE INTO users (user_id, first_seen) VALUES (?, ?)",
                (message.from_user.id, time.time()),
            ) as cursor:
                is_new_user = cursor.rowcount == 1
            if is_new_user and message.text:
                payload = message.text.partition(" ")[2].strip()
                referral_match = re.fullmatch(r"ref_(\d{1,20})", payload)
                if referral_match:
                    referrer_id = int(referral_match.group(1))
                    if referrer_id != message.from_user.id:
                        await db.execute(
                            """UPDATE users SET referred_by_user_id = ?
                               WHERE user_id = ? AND EXISTS (
                                   SELECT 1 FROM users WHERE user_id = ?
                               )""",
                            (referrer_id, message.from_user.id, referrer_id),
                        )
            await db.commit()

    await send_main_menu(message, main_menu_caption(message.from_user))


@dp.message(Command("catalog"))
@dp.message(F.text == "Каталог")
async def catalog_menu_entry(message: Message):
    await render_catalog(message)


@dp.message(Command("profile"))
@dp.message(F.text == "Профиль")
async def profile_menu_entry(message: Message):
    await render_profile(message, message.from_user)


@dp.message(Command("referral"))
@dp.message(F.text == "Пригласить друга")
async def referral_menu_entry(message: Message):
    await clear_previous_screen(message.chat.id)
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM users WHERE referred_by_user_id = ?",
            (message.from_user.id,),
        ) as cursor:
            referral_count = int((await cursor.fetchone())[0] or 0)
        async with db.execute(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM referral_rewards WHERE referrer_user_id = ?",
            (message.from_user.id,),
        ) as cursor:
            earned_cents = int((await cursor.fetchone())[0] or 0)

    bot_username = BOT_USERNAME or "LasryAccs_bot"
    referral_link = f"https://t.me/{bot_username}?start=ref_{message.from_user.id}"
    referral_level, commission_percent, next_referral_level = referral_tier(referral_count)
    share_text = "Присоединяйся к LasryAccs! Здесь можно выбрать товар в каталоге бота."
    share_url = (
        "https://t.me/share/url?url=" + quote(referral_link, safe="")
        + "&text=" + quote(share_text, safe="")
    )
    referral_progress = (
        f" · до следующего уровня осталось <b>{next_referral_level - referral_count}</b> приглашённых."
        if next_referral_level else " · максимальный уровень достигнут."
    )
    referral_tiers = [
        ("Старт", 0, 3),
        ("Бронза", 30, 4),
        ("Серебро", 100, 5),
        ("Золото", 250, 7),
    ]
    referral_tier_lines = "\n".join(
        f"{premium_emoji('check') if referral_level == name else '·'} <b>{name}</b> — "
        f"{rate}% с покупок · от {threshold} приглашённых"
        for name, threshold, rate in referral_tiers
    )
    sent = await message.answer(
        f"{premium_emoji('forward')} <b>Приглашай друзей</b>\n"
        "и получай бонусы за их покупки.\n\n"
        f"{premium_emoji('dollar')} <b>Твой бонус</b>\n"
        f"{commission_percent}% с каждой оплаченной покупки приглашённого друга. Без порога и ограничений по сумме.\n"
        "Доли цента накапливаются и зачисляются на баланс, когда набирается 0,01 USDT.\n\n"
        f"{premium_emoji('tag')} <b>Уровень: {referral_level}</b>{referral_progress}\n\n"
        f"<b>Уровни рефералов</b>\n{referral_tier_lines}\n\n"
        f"{premium_emoji('forward')} <b>Твоя ссылка</b>\n"
        f"<code>{html.escape(referral_link)}</code>\n\n"
        f"{premium_emoji('package')} <b>Твоя статистика</b>\n"
        f"Приглашено друзей: <b>{referral_count}</b>\n"
        f"Начислено: <b>{earned_cents / 100:.2f} USDT</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("forward", "Поделиться приглашением", url=share_url)],
        ]),
    )
    remember_screen(sent)


@dp.message(Command("converter"))
@dp.message(F.text == "Конвертер .session ↔ tdata")
async def session_converter_menu(message: Message):
    await clear_previous_screen(message.chat.id)
    remember_screen(await message.answer(
        f"{premium_emoji('settings')} <b>Конвертер сессий</b>\n\n"
        "Преобразуй файл <code>.session</code> в архив <code>tdata</code> или архив <code>tdata</code> в файл <code>.session</code>.\n\n"
        "Можно конвертировать только сессию аккаунта, купленного в этом боте. Файлы проверяются по оплаченным заказам и удаляются после обработки.\n\n"
        f"{premium_emoji('warning')} Здесь также можно завершить авторизацию загруженной сессии. Все её копии перестанут работать, а бот больше не сможет получать через неё коды входа. Другие устройства останутся подключены.\n\n"
        "Для повторного входа аккаунта с 2FA можно добавить пароль в JSON или отдельный файл рядом с сессией; если пароля в архиве нет, бот запросит его при входе. Файлы сессий и пароли дают доступ к аккаунту — не пересылай их посторонним.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("forward", ".session → tdata", callback_data="convert_session_to_tdata")],
            [ui_button("forward", "tdata → .session", callback_data="convert_tdata_to_session")],
            [ui_button("cancel", "Выйти из аккаунта в сессии", callback_data="logout_account_session")],
        ]),
    ))


@dp.callback_query(F.data.in_({"convert_session_to_tdata", "convert_tdata_to_session", "logout_account_session"}))
async def choose_session_conversion(callback: CallbackQuery):
    if callback.message.chat.type != "private":
        await callback.answer("Конвертер работает только в личном чате.", show_alert=True)
        return
    direction = {
        "convert_session_to_tdata": "session_to_tdata",
        "convert_tdata_to_session": "tdata_to_session",
        "logout_account_session": "logout_session",
    }[callback.data]
    SESSION_CONVERSION_WAITING[callback.from_user.id] = direction
    if direction == "session_to_tdata":
        prompt = "Отправь файл <code>.session</code> от аккаунта, купленного в этом боте."
    elif direction == "logout_session":
        prompt = (
            "Отправь файл <code>.session</code> от купленного в этом боте аккаунта. "
            "После обработки эта авторизация и все её копии перестанут работать. "
            "Бот также больше не сможет получать через неё коды входа."
        )
    else:
        prompt = "Отправь ZIP-архив с папкой <code>tdata</code> от аккаунта, купленного в этом боте."
    await clear_previous_screen(callback.message.chat.id)
    remember_screen(await callback.message.answer(
        f"{premium_emoji('download')} {prompt}\n\nДля отмены нажми «Отмена» или отправь /cancel.",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[reply_button("cancel", "Отмена")]],
            resize_keyboard=True,
        ),
    ))
    await callback.answer()


@dp.message(F.text == "Цены")
async def stale_prices_button(message: Message):
    await render_catalog(message)


@dp.message(Command("documents"))
@dp.message(F.text == "Документы")
async def documents_menu_entry(message: Message):
    await render_documents_menu(message)


@dp.message(F.text == "Поддержка")
async def support_menu_entry(message: Message):
    await clear_previous_screen(message.chat.id)
    remember_screen(await message.answer(
        f"Поддержка: {SUPPORT_URL}", reply_markup=main_menu_keyboard(message.from_user.id)
    ))

@dp.callback_query(F.data == "documents")
async def show_documents_menu(callback: CallbackQuery):
    await render_documents_menu(callback.message)
    await callback.answer()


async def render_documents_menu(message: Message):
    await clear_previous_screen(message.chat.id)
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [reply_button("info", "Политика конфиденциальности")],
        [reply_button("file", "Пользовательское соглашение")],
        [reply_button("back", "Главное меню")],
    ], resize_keyboard=True, input_field_placeholder="Выберите документ")
    remember_screen(await message.answer(
        f"{premium_emoji('file')} <b>Документы</b>\n\nВыберите документ для просмотра.",
        parse_mode="HTML",
        reply_markup=keyboard,
    ))

@dp.callback_query(F.data == "home")
async def show_home_menu(callback: CallbackQuery):
    await send_main_menu(
        callback.message,
        main_menu_caption(callback.from_user),
        user_id=callback.from_user.id,
    )
    await callback.answer()

@dp.callback_query(F.data == "profile")
async def show_profile(callback: CallbackQuery):
    await render_profile(callback.message, callback.from_user)
    await callback.answer()


async def render_profile(message: Message, user):
    await clear_previous_screen(message.chat.id)
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, first_seen) VALUES (?, ?)",
            (user.id, now),
        )
        async with db.execute(
            "SELECT balance_cents FROM users WHERE user_id = ?", (user.id,)
        ) as cursor:
            user_row = await cursor.fetchone()
        async with db.execute(
            "SELECT COUNT(*) FROM users WHERE referred_by_user_id = ?", (user.id,)
        ) as cursor:
            referral_count = int((await cursor.fetchone())[0] or 0)
        async with db.execute(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM referral_rewards WHERE referrer_user_id = ?",
            (user.id,),
        ) as cursor:
            referral_earned_cents = int((await cursor.fetchone())[0] or 0)
        async with db.execute(
            "SELECT COUNT(*) FROM orders WHERE user_id = ? AND status = 'paid'",
            (user.id,),
        ) as cursor:
            paid_count = int((await cursor.fetchone())[0] or 0)
        await db.commit()

    balance_cents = int(user_row[0] or 0) if user_row else 0
    buyer_level, buyer_discount, next_buyer_level = buyer_tier(paid_count)
    buyer_progress = (
        f"До следующего уровня: <b>{next_buyer_level - paid_count}</b> покупок"
        if next_buyer_level else "Открыта максимальная скидка"
    )
    referral_level, referral_percent, next_referral_level = referral_tier(referral_count)
    referral_progress = (
        f"Ещё <b>{next_referral_level - referral_count}</b> приглашённых до повышения бонуса"
        if next_referral_level else "Открыт максимальный бонус"
    )
    text = "\n".join([
        f"{premium_emoji('wallet')} <b>Мой профиль</b>",
        "",
        f"<b>Баланс</b> · {balance_cents / 100:.2f} USDT",
        "",
        f"{premium_emoji('tag')} <b>Покупки</b> · {paid_count}",
        f"Уровень {buyer_level} · скидка <b>{buyer_discount}%</b>",
        buyer_progress,
        "",
        f"{premium_emoji('forward')} <b>Рефералы</b> · {referral_count}",
        f"Уровень {referral_level} · бонус с покупок друзей <b>{referral_percent}%</b>",
        referral_progress,
        f"Бонусы · {referral_earned_cents / 100:.2f} USDT",
    ])

    keyboard = ReplyKeyboardMarkup(keyboard=[
        [reply_button("wallet", "Пополнить баланс")],
        [reply_button("package", "Мои покупки")],
        [reply_button("chart", "LasryRace")],
        [reply_button("chart", "История операций")],
        [reply_button("forward", "Пригласить друга")],
        [reply_button("settings", "Конвертер .session ↔ tdata")],
        [reply_button("shop", "Каталог"), reply_button("back", "Главное меню")],
        [reply_button("support", "Поддержка")],
    ], resize_keyboard=True, input_field_placeholder="Действия с профилем")
    try:
        photos = await bot.get_user_profile_photos(user.id, limit=1)
        if photos.total_count:
            photo = photos.photos[0][-1]
            sent = await message.answer_photo(
                photo=photo.file_id,
                caption=text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
            remember_screen(sent)
        else:
            remember_screen(await message.answer(text, parse_mode="HTML", reply_markup=keyboard))
    except Exception as error:
        logging.warning("Не удалось показать аватар профиля %s: %s", user.id, error)
        remember_screen(await message.answer(text, parse_mode="HTML", reply_markup=keyboard))


async def render_purchase_history(message: Message, user_id: int, page: int = 0, edit: bool = False):
    if not edit:
        await clear_previous_screen(message.chat.id)
    page_size = 10
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM orders WHERE user_id = ? AND status = 'paid'",
            (user_id,),
        ) as cursor:
            total = int((await cursor.fetchone())[0] or 0)

        if total == 0:
            text = f"{premium_emoji('package')} <b>Мои покупки</b>\n\nПокупок пока нет."
            if edit:
                await message.edit_text(text, parse_mode="HTML")
            else:
                remember_screen(await message.answer(text, parse_mode="HTML"))
            return

        page_count = (total + page_size - 1) // page_size
        page = max(0, min(page, page_count - 1))
        async with db.execute(
            """SELECT o.id, o.created_at, i.title, o.price_usdt, i.price_cents
               FROM orders o JOIN items i ON i.id = o.item_id
               WHERE o.user_id = ? AND o.status = 'paid'
               ORDER BY o.created_at DESC, o.id DESC LIMIT ? OFFSET ?""",
            (user_id, page_size, page * page_size),
        ) as cursor:
            purchases = await cursor.fetchall()

    lines = [f"{premium_emoji('package')} <b>Мои покупки</b> · {total}", ""]
    purchase_rows = []
    for order_id, created_at, title, price_usdt, price_cents in purchases:
        purchase_date = datetime.fromtimestamp(created_at).strftime("%d.%m.%Y") if created_at else "—"
        price = Decimal(str(price_usdt)) if price_usdt is not None else Decimal(price_cents or 0) / Decimal("100")
        lines.extend([
            f"<b>Заказ #{order_id}</b> · {purchase_date}",
            f"{html.escape(str(title or ''))}",
            f"Цена: <b>{price:.2f} USDT</b>",
            "",
        ])
        purchase_rows.extend([
            [
                ui_button("key", "Получить код", callback_data=f"getcode_{order_id}"),
                ui_button("download", "Скачать ZIP", callback_data=f"getzip_{order_id}"),
            ],
            [ui_button("forward", f"Зайти ещё раз · #{order_id}", callback_data=f"relogin_{order_id}")],
        ])
    lines.append(f"Страница {page + 1} из {page_count}")

    navigation = []
    if page > 0:
        navigation.append(ui_button("back", "Назад", callback_data=f"purchases_page_{page - 1}"))
    if page + 1 < page_count:
        navigation.append(ui_button("forward", "Далее", callback_data=f"purchases_page_{page + 1}"))
    rows = purchase_rows
    if navigation:
        rows.append(navigation)
    rows.append([ui_button("wallet", "Профиль", callback_data="profile")])
    keyboard = InlineKeyboardMarkup(inline_keyboard=rows)
    text = "\n".join(lines).rstrip()
    if edit:
        await message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
        remember_screen(message)
    else:
        remember_screen(await message.answer(text, parse_mode="HTML", reply_markup=keyboard))


@dp.message(F.text == "Мои покупки")
async def purchases_from_profile(message: Message):
    await render_purchase_history(message, message.from_user.id)


@dp.callback_query(F.data.startswith("purchases_page_"))
async def purchases_page(callback: CallbackQuery):
    page = parse_callback_id(callback.data, "purchases_page_")
    if page is None:
        await callback.answer("Страница не найдена.", show_alert=True)
        return
    await render_purchase_history(callback.message, callback.from_user.id, page, edit=True)
    await callback.answer()


async def close_relogin_flow(user_id: int):
    flow = RELOGIN_WAITING.pop(user_id, None)
    client = flow.get("client") if flow else None
    expiry_task = flow.get("expiry_task") if flow else None
    if expiry_task and expiry_task is not asyncio.current_task():
        expiry_task.cancel()
    try:
        if client and client.is_connected():
            await client.disconnect()
    except Exception as error:
        logging.warning("Не удалось закрыть клиент повторного входа: %s", type(error).__name__)


async def expire_relogin_flow(user_id: int, client):
    await asyncio.sleep(600)
    flow = RELOGIN_WAITING.get(user_id)
    if flow and flow.get("client") is client:
        await close_relogin_flow(user_id)
        await bot.send_message(user_id, "Время повторного входа истекло. Открой «Мои покупки», чтобы начать заново.")


@dp.callback_query(F.data.startswith("relogin_"))
async def begin_purchase_relogin(callback: CallbackQuery):
    user_id = callback.from_user.id
    order_id = parse_callback_id(callback.data, "relogin_")
    if order_id is None:
        await callback.answer("Покупка не найдена.", show_alert=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT i.title, i.encrypted_session, i.encrypted_2fa_password
               FROM orders o JOIN items i ON i.id = o.item_id
               WHERE o.id = ? AND o.user_id = ? AND o.status = 'paid' AND i.status = 'sold'""",
            (order_id, user_id),
        ) as cursor:
            purchase = await cursor.fetchone()
    if not purchase:
        await callback.answer("Оплаченная покупка не найдена.", show_alert=True)
        return
    if not TELEGRAM_API_ID or not TELEGRAM_API_HASH:
        await callback.answer("Повторный вход сейчас недоступен. Напишите в поддержку.", show_alert=True)
        return
    stored_twofa_password = None
    if purchase[2]:
        try:
            stored_twofa_password = decrypt_bytes(purchase[2])
        except Exception as error:
            logging.warning("Не удалось прочитать сохранённый пароль 2FA заказа #%s: %s", order_id, type(error).__name__)

    phone_match = PHONE_IN_TITLE_RE.search(str(purchase[0] or ""))
    if not phone_match:
        await callback.answer("Для этого аккаунта не найден номер. Напишите в поддержку.", show_alert=True)
        return
    phone_digits = re.sub(r"\D", "", phone_match.group(1))
    try:
        parsed_phone = phonenumbers.parse(f"+{phone_digits}", None)
        if not phonenumbers.is_valid_number(parsed_phone):
            raise ValueError("invalid phone")
        phone = phonenumbers.format_number(parsed_phone, phonenumbers.PhoneNumberFormat.E164)
    except (phonenumbers.NumberParseException, ValueError):
        await callback.answer("Для этого аккаунта не найден корректный номер.", show_alert=True)
        return

    await close_relogin_flow(user_id)
    SESSION_CONVERSION_WAITING.pop(user_id, None)
    WALLET_TOPUP_WAITING.pop(user_id, None)
    await callback.answer("Проверяю сессию…")

    existing_client = None
    try:
        existing_session = StringSession(decrypt_bytes(purchase[1]))
        existing_client = TelegramClient(existing_session, TELEGRAM_API_ID, TELEGRAM_API_HASH, **get_telethon_proxy_options())
        await existing_client.connect()
        if await existing_client.is_user_authorized():
            await callback.message.answer(
                f"Аккаунт из заказа <b>#{order_id}</b> уже авторизован. Выбери действие:",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [ui_button("key", "Получить код входа", callback_data=f"getcode_{order_id}")],
                    [ui_button("download", "Скачать аккаунт .zip", callback_data=f"getzip_{order_id}")],
                ]),
            )
            return
    except Exception as error:
        logging.info("Сохранённая сессия заказа #%s требует повторного входа: %s", order_id, type(error).__name__)
    finally:
        if existing_client and existing_client.is_connected():
            await existing_client.disconnect()

    client = TelegramClient(StringSession(), TELEGRAM_API_ID, TELEGRAM_API_HASH, **get_telethon_proxy_options())
    try:
        await client.connect()
        sent_code = await client.send_code_request(phone)
    except Exception as error:
        if client.is_connected():
            await client.disconnect()
        logging.warning("Не удалось запросить код повторного входа для заказа #%s: %s", order_id, type(error).__name__)
        await callback.message.answer("Не удалось запросить код Telegram. Попробуйте позже или напишите в поддержку.")
        return

    RELOGIN_WAITING[user_id] = {
        "client": client,
        "order_id": order_id,
        "phone": phone,
        "phone_code_hash": sent_code.phone_code_hash,
        "twofa_password": stored_twofa_password,
        "stage": "code",
        "created_at": time.time(),
        "attempts": 0,
    }
    RELOGIN_WAITING[user_id]["expiry_task"] = asyncio.create_task(expire_relogin_flow(user_id, client))
    await callback.message.answer(
        "Telegram отправил код входа на активную сессию аккаунта или другим доступным способом. "
        "Введи код сюда в течение 10 минут. Если Telegram попросит пароль 2FA, бот использует пароль из архива "
        "или запросит его отдельно. Введённый в чате пароль не сохраняется.\n\n"
        "Если код не приходит, проверь Telegram на другом устройстве. Для отмены отправь «Отмена».",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[reply_button("cancel", "Отмена")]],
            resize_keyboard=True,
        ),
    )


async def ask_for_relogin_2fa_password(message: Message, flow: dict):
    flow["stage"] = "password"
    flow["attempts"] = 0
    await message.answer(
        "Telegram требует пароль 2FA. Отправь его отдельным сообщением. "
        "Бот удалит сообщение после получения и не сохранит введённый пароль. Для отмены отправь «Отмена».",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[reply_button("cancel", "Отмена")]],
            resize_keyboard=True,
        ),
    )


async def complete_purchase_relogin(message: Message, user_id: int, flow: dict):
    client = flow["client"]
    order_id = int(flow["order_id"])
    try:
        new_session = encrypt_string(client.session.save())
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                """UPDATE items SET encrypted_session = ? WHERE id = (
                       SELECT item_id FROM orders WHERE id = ? AND user_id = ? AND status = 'paid'
                   ) AND status = 'sold'""",
                (new_session, order_id, user_id),
            ) as cursor:
                updated = cursor.rowcount == 1
            await db.commit()
    except Exception as error:
        logging.error("Не удалось сохранить повторный вход заказа #%s: %s", order_id, type(error).__name__)
        await close_relogin_flow(user_id)
        await message.answer("Вход выполнен, но не удалось обновить покупку. Напиши в поддержку.")
        return

    await close_relogin_flow(user_id)
    if not updated:
        await message.answer("Вход выполнен, но не удалось обновить покупку. Напиши в поддержку.")
        return
    await message.answer(
        f"{premium_emoji('check')} <b>Вход выполнен</b> для заказа <code>#{order_id}</code>.\n\n"
        "Новая сессия сохранена в покупке. Её можно скачать в разделе «Мои покупки».",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("download", "Скачать аккаунт .zip", callback_data=f"getzip_{order_id}")],
            [ui_button("key", "Получить код входа", callback_data=f"getcode_{order_id}")],
            [ui_button("package", "Мои покупки", callback_data="purchases_page_0")],
        ]),
    )


@dp.message(lambda message: message.from_user and message.from_user.id in RELOGIN_WAITING)
async def accept_purchase_relogin_code(message: Message):
    user_id = message.from_user.id
    flow = RELOGIN_WAITING.get(user_id)
    if not flow:
        return
    raw_code = (message.text or "").strip()
    try:
        await message.delete()
    except Exception:
        pass
    if raw_code.lower() in {"отмена", "/cancel"}:
        await close_relogin_flow(user_id)
        await message.answer("Повторный вход отменён.", reply_markup=main_menu_keyboard(user_id))
        return
    code = re.sub(r"\s+", "", raw_code)
    if not re.fullmatch(r"\d{4,8}", code):
        await message.answer("Отправь код Telegram цифрами или нажми «Отмена».")
        return
    if time.time() - float(flow.get("created_at", 0)) > 600:
        await close_relogin_flow(user_id)
        await message.answer("Срок действия входа истёк. Открой «Мои покупки» и начни заново.")
        return

    client = flow["client"]
    if flow.get("stage") == "password":
        if not raw_code or len(raw_code) > 256:
            await message.answer("Отправь пароль 2FA или нажми «Отмена».")
            return
        try:
            await client.sign_in(password=raw_code)
        except PasswordHashInvalidError:
            flow["attempts"] = int(flow.get("attempts", 0)) + 1
            if flow["attempts"] >= 5:
                await close_relogin_flow(user_id)
                await message.answer("Пароль не подошёл. Начни повторный вход заново.")
            else:
                await message.answer("Пароль 2FA неверный. Попробуй ещё раз или нажми «Отмена».")
            return
        except Exception as error:
            logging.warning("Не удалось завершить 2FA вход для заказа #%s: %s", flow["order_id"], type(error).__name__)
            await close_relogin_flow(user_id)
            await message.answer("Не удалось войти с этим паролем. Начни заново или обратись в поддержку.")
            return
        await complete_purchase_relogin(message, user_id, flow)
        return

    try:
        await client.sign_in(
            phone=flow["phone"],
            code=code,
            phone_code_hash=flow["phone_code_hash"],
        )
    except PhoneCodeInvalidError:
        flow["attempts"] = int(flow.get("attempts", 0)) + 1
        if flow["attempts"] >= 5:
            await close_relogin_flow(user_id)
            await message.answer("Слишком много неверных кодов. Начни повторный вход заново.")
        else:
            await message.answer("Код неверный. Проверь сообщение от Telegram и попробуй ещё раз.")
        return
    except PhoneCodeExpiredError:
        await close_relogin_flow(user_id)
        await message.answer("Код истёк. Открой «Мои покупки» и запроси новый.")
        return
    except SessionPasswordNeededError:
        stored_password = flow.get("twofa_password")
        if stored_password:
            try:
                await client.sign_in(password=stored_password)
            except PasswordHashInvalidError:
                flow["twofa_password"] = None
                await ask_for_relogin_2fa_password(message, flow)
            except Exception as error:
                logging.warning("Не удалось применить пароль 2FA заказа #%s: %s", flow["order_id"], type(error).__name__)
                await close_relogin_flow(user_id)
                await message.answer("Не удалось войти с данными 2FA. Проверь файл пароля или напиши в поддержку.")
            else:
                await complete_purchase_relogin(message, user_id, flow)
        else:
            await ask_for_relogin_2fa_password(message, flow)
        return
    except Exception as error:
        logging.warning("Не удалось завершить повторный вход для заказа #%s: %s", flow["order_id"], type(error).__name__)
        await close_relogin_flow(user_id)
        await message.answer("Не удалось войти по этому коду. Начни заново или обратись в поддержку.")
        return

    await complete_purchase_relogin(message, user_id, flow)


@dp.message(F.text == "История операций")
async def profile_history_from_keyboard(message: Message):
    await clear_previous_screen(message.chat.id)
    user_id = message.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT o.id, o.status, o.created_at, i.title, i.price_cents, o.price_usdt
               FROM orders o JOIN items i ON i.id = o.item_id
               WHERE o.user_id = ? ORDER BY o.created_at DESC LIMIT 5""",
            (user_id,),
        ) as cursor:
            orders = await cursor.fetchall()
        async with db.execute(
            "SELECT kind, amount_cents, created_at FROM wallet_transactions "
            "WHERE user_id = ? ORDER BY created_at DESC LIMIT 5",
            (user_id,),
        ) as cursor:
            transactions = await cursor.fetchall()

    status_labels = {
        "paid": "оплачен", "pending": "ожидает оплаты", "conflict_paid": "проверяется",
        "cancelled": "отменён", "failed": "ошибка оплаты",
    }
    lines = [f"{premium_emoji('chart')} <b>История операций</b>"]
    if orders:
        lines.extend(["", "<b>Заказы</b>"])
        for order_id, status, created_at, title, price_cents, price_usdt in orders:
            order_date = datetime.fromtimestamp(created_at).strftime("%d.%m.%Y") if created_at else "—"
            price = Decimal(str(price_usdt)) if price_usdt is not None else Decimal(price_cents or 0) / Decimal("100")
            lines.append(
                f"#{order_id} · {order_date} · {html.escape(title)} · {price:.2f} USDT · "
                f"{status_labels.get(status, 'в обработке')}"
            )
    if transactions:
        labels = {
            "topup": "Пополнение", "purchase": "Покупка",
            "referral": "Реферальный бонус", "topup_contest": "Приз LasryRace",
        }
        lines.extend(["", "<b>Баланс</b>"])
        for kind, amount_cents, created_at in transactions:
            operation_date = datetime.fromtimestamp(created_at).strftime("%d.%m.%Y")
            amount = Decimal(amount_cents) / Decimal("100")
            lines.append(f"{operation_date} · {labels.get(kind, kind)} · {amount:+.2f} USDT")
    if not orders and not transactions:
        lines.append("\nОпераций пока нет.")
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [reply_button("wallet", "Пополнить баланс")],
        [reply_button("back", "Профиль"), reply_button("wave", "Главное меню")],
    ], resize_keyboard=True)
    remember_screen(await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=keyboard))


async def send_wallet_topup_menu(message: Message):
    await clear_previous_screen(message.chat.id)
    remember_screen(await message.answer(
        f"{premium_emoji('wallet')} <b>Пополнение баланса</b>\n\nВыберите способ оплаты:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("card", f"Crypto Pay · комиссия {CRYPTOPAY_FEE_LABEL}", callback_data="wallet_method_cryptopay")],
            [ui_button("card", "CrystalPay", callback_data="wallet_method_crystalpay")],
            [ui_button("card", f"xRocket · комиссия {XROCKET_FEE_LABEL}", callback_data="wallet_method_xrocket")],
            [ui_button("card", f"СБП · комиссия {PLATEGA_SBP_FEE_LABEL}", callback_data="wallet_method_platega")],
            [ui_button("dollar", "Telegram Stars", callback_data="wallet_method_stars")],
            [ui_button("back", "Профиль", callback_data="profile")],
        ]),
    ))


@dp.callback_query(F.data.in_({"wallet_method_cryptopay", "wallet_method_crystalpay", "wallet_method_xrocket", "wallet_method_platega", "wallet_method_stars"}))
async def choose_wallet_topup_method(callback: CallbackQuery):
    method = {
        "wallet_method_cryptopay": "cryptopay",
        "wallet_method_crystalpay": "crystalpay",
        "wallet_method_platega": "platega",
        "wallet_method_stars": "stars",
    }.get(callback.data, "xrocket")
    if method == "cryptopay" and not CRYPTO_PAY_API_TOKEN:
        await callback.answer("Crypto Pay не настроен. Добавьте CRYPTO_PAY_API_TOKEN в .env.", show_alert=True)
        return
    if method == "crystalpay" and (not CRYSTALPAY_LOGIN or not CRYSTALPAY_SECRET):
        await callback.answer("CrystalPay не настроен. Добавьте CRYSTALPAY_LOGIN и CRYSTALPAY_SECRET в .env.", show_alert=True)
        return
    if method == "platega" and (not PLATEGA_MERCHANT_ID or not PLATEGA_SECRET):
        await callback.answer("СБП временно не настроена.", show_alert=True)
        return
    WALLET_TOPUP_WAITING[callback.from_user.id] = method
    note = f"Курс: {format(STARS_PER_USDT.normalize(), 'f')} Stars = 1 USDT.\n" if method == "stars" else ""
    provider_name = {"stars": "Telegram Stars", "cryptopay": "Crypto Pay", "crystalpay": "CrystalPay", "xrocket": "xRocket", "platega": "СБП"}[method]
    await callback.message.edit_text(
        f"{premium_emoji('wallet')} <b>Пополнение через {provider_name}</b>\n\n"
        f"{note}Лимит пополнения — <b>10 000 ₽</b> по курсу ЦБ.\n"
        f"{f'Комиссия Crypto Pay: {CRYPTOPAY_FEE_LABEL}. ' if method == 'cryptopay' else ''}"
        f"{f'Комиссия xRocket: {XROCKET_FEE_LABEL}. ' if method == 'xrocket' else ''}"
        f"{f'Комиссия СБП: {PLATEGA_SBP_FEE_LABEL}. ' if method == 'platega' else ''}"
        "Введите сумму в USDT (можно с копейками).",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("cancel", "Отмена", callback_data="wallet_topup")],
        ]),
    )
    await callback.answer()


@dp.message(lambda message: message.from_user and message.from_user.id in WALLET_TOPUP_WAITING)
async def accept_wallet_topup_amount(message: Message):
    user_id = message.from_user.id
    method = WALLET_TOPUP_WAITING.get(user_id)
    raw_amount = (message.text or "").strip().replace(",", ".")
    if raw_amount == "Пополнить баланс":
        WALLET_TOPUP_WAITING.pop(user_id, None)
        await send_wallet_topup_menu(message)
        return
    if raw_amount in {"/cancel", "Отмена"}:
        WALLET_TOPUP_WAITING.pop(user_id, None)
        await send_wallet_topup_menu(message)
        return
    if not re.fullmatch(r"(?:\d+(?:\.\d{1,2})?|\.\d{1,2})", raw_amount):
        await message.answer("Введите сумму числом, не больше двух знаков после точки.")
        return

    amount_cents = int((Decimal(raw_amount) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if amount_cents < 1:
        await message.answer("Минимальная сумма — 0.01 USDT.")
        return
    WALLET_TOPUP_WAITING.pop(user_id, None)
    if method == "stars":
        await create_stars_wallet_topup(message, user_id, amount_cents)
    elif method == "cryptopay":
        await create_crypto_pay_wallet_topup(message, user_id, amount_cents)
    elif method == "crystalpay":
        await create_crystalpay_wallet_topup(message, user_id, amount_cents)
    elif method == "platega":
        await create_platega_wallet_topup(message, user_id, amount_cents)
    else:
        await create_wallet_topup_invoice(message, user_id, amount_cents)


async def check_wallet_topup_rub_limit(message: Message, amount_cents: int) -> bool:
    rate_info = await get_usd_rub_rate()
    if not rate_info:
        await message.answer("Не удалось получить курс ЦБ. Попробуйте создать пополнение позже.")
        return False
    rub_per_usd, _ = rate_info
    amount_usdt = Decimal(amount_cents) / Decimal("100")
    amount_rub = amount_usdt * rub_per_usd
    if amount_rub > TOPUP_MAX_RUB:
        max_usdt_cents = int(
            (TOPUP_MAX_RUB / rub_per_usd * 100).to_integral_value(rounding=ROUND_DOWN)
        )
        await message.answer(
            f"Лимит пополнения — <b>10 000 ₽</b>. Эта сумма составляет примерно "
            f"<b>{amount_rub:.0f} ₽</b>. Сейчас можно пополнить не более "
            f"<b>{max_usdt_cents / 100:.2f} USDT</b>.",
            parse_mode="HTML",
        )
        return False
    return True


async def crypto_pay_api(method: str, payload: dict | None = None) -> dict | list | None:
    if not CRYPTO_PAY_API_TOKEN:
        return None
    headers = {"Crypto-Pay-API-Token": CRYPTO_PAY_API_TOKEN}
    try:
        session = await get_http_session()
        async with session.post(
            f"{CRYPTO_PAY_API_URL}/{method}",
            headers=headers,
            json=payload or {},
        ) as response:
            data = await response.json(content_type=None)
            if response.status < 200 or response.status >= 300 or not data.get("ok"):
                logging.error("Crypto Pay %s failed: HTTP %s, %s", method, response.status, data.get("error"))
                return None
            return data.get("result")
    except Exception as error:
        logging.error("Crypto Pay %s error: %s", method, type(error).__name__)
        return None


async def crystalpay_api(action: str, payload: dict | None = None) -> dict | None:
    if not CRYSTALPAY_LOGIN or not CRYSTALPAY_SECRET:
        return None
    request_data = {
        "auth_login": CRYSTALPAY_LOGIN,
        "auth_secret": CRYSTALPAY_SECRET,
        **(payload or {}),
    }
    try:
        session = await get_http_session()
        async with session.post(
            f"{CRYSTALPAY_API_URL}/{action}/",
            json=request_data,
        ) as response:
            data = await response.json(content_type=None)
            if response.status < 200 or response.status >= 300 or not isinstance(data, dict) or data.get("error"):
                errors = data.get("errors") if isinstance(data, dict) else None
                logging.error("CrystalPay %s failed: HTTP %s, %s", action, response.status, errors)
                return None
            return data
    except Exception as error:
        logging.error("CrystalPay %s error: %s", action, type(error).__name__)
        return None


async def create_crystalpay_wallet_topup(message: Message, user_id: int, amount_cents: int):
    if not await check_wallet_topup_rub_limit(message, amount_cents):
        WALLET_TOPUP_WAITING[user_id] = "crystalpay"
        return
    if not CRYSTALPAY_LOGIN or not CRYSTALPAY_SECRET:
        await message.answer("CrystalPay не настроен. Добавьте CRYSTALPAY_LOGIN и CRYSTALPAY_SECRET в .env.")
        return

    amount_usdt = Decimal(amount_cents) / Decimal("100")
    invoice = await crystalpay_api("create", {
        "amount": f"{amount_usdt:.2f}",
        "type": "purchase",
        "lifetime": 15,
        "currency": "USD",
        "subtract_from": "amount",
        "description": f"Пополнение баланса пользователя {user_id}",
        "extra": f"wallet:{user_id}:{uuid.uuid4().hex}",
    })
    if not invoice:
        await message.answer("CrystalPay не создал счёт. Проверьте настройки кассы и попробуйте позже.")
        return

    provider_invoice_id = str(invoice.get("id", ""))
    pay_url = invoice.get("url")
    invoice_amount = Decimal(str(invoice.get("amount", "0")))
    invoice_currency = str(invoice.get("currency", "")).upper()
    if (
        not provider_invoice_id
        or not pay_url
        or invoice_amount != amount_usdt
        or invoice_currency != "USD"
    ):
        logging.error("CrystalPay returned invoice with unexpected id, amount, or currency")
        await message.answer("CrystalPay вернул счёт с неверной суммой или валютой. Напишите в поддержку.")
        return

    now = time.time()
    local_invoice_id = f"crystalpay:{provider_invoice_id}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, first_seen, balance_cents) VALUES (?, ?, 0)",
            (user_id, now),
        )
        async with db.execute(
            """INSERT INTO wallet_topups
               (user_id, invoice_id, amount_cents, created_at, payment_provider,
                provider_invoice_id, payment_amount, payment_currency)
               VALUES (?, ?, ?, ?, 'crystalpay', ?, ?, ?)""",
            (user_id, local_invoice_id, amount_cents, now, provider_invoice_id, str(invoice_amount), invoice_currency),
        ) as cursor:
            topup_id = int(cursor.lastrowid)
        await db.commit()

    await message.answer(
        f"{premium_emoji('wallet')} <b>Счёт CrystalPay</b>\n\n"
        f"К зачислению: <b>{amount_usdt:.2f} USDT</b>\n"
        "Счёт действует 15 минут. После оплаты нажмите «Проверить пополнение».",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("card", "Оплатить через CrystalPay", url=pay_url)],
            [ui_button("check", "Проверить пополнение", callback_data=f"wallet_check_{topup_id}")],
        ]),
    )


async def create_crypto_pay_wallet_topup(message: Message, user_id: int, amount_cents: int):
    if not await check_wallet_topup_rub_limit(message, amount_cents):
        WALLET_TOPUP_WAITING[user_id] = "cryptopay"
        return
    if not CRYPTO_PAY_API_TOKEN:
        await message.answer("Crypto Pay не настроен. Добавьте CRYPTO_PAY_API_TOKEN в .env.")
        return

    amount_usdt = Decimal(amount_cents) / Decimal("100")
    invoice_payload = f"wallet:{user_id}:{uuid.uuid4().hex}"
    invoice = await crypto_pay_api("createInvoice", {
        "currency_type": "crypto",
        "asset": "USDT",
        "amount": f"{amount_usdt:.2f}",
        "description": f"Пополнение баланса пользователя {user_id}",
        "payload": invoice_payload,
        "expires_in": 900,
        "allow_comments": False,
        "allow_anonymous": False,
    })
    if not isinstance(invoice, dict):
        await message.answer("Crypto Pay не создал счёт. Проверьте API-токен и попробуйте позже.")
        return

    provider_invoice_id = str(invoice.get("invoice_id", ""))
    pay_url = invoice.get("bot_invoice_url") or invoice.get("pay_url")
    if not provider_invoice_id or not pay_url:
        logging.error("Crypto Pay returned an invoice without an ID or payment URL")
        await message.answer("Crypto Pay вернул неполный счёт. Попробуйте позже.")
        return

    now = time.time()
    local_invoice_id = f"cryptopay:{provider_invoice_id}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, first_seen, balance_cents) VALUES (?, ?, 0)",
            (user_id, now),
        )
        async with db.execute(
            "INSERT INTO wallet_topups "
            "(user_id, invoice_id, amount_cents, created_at, payment_provider, provider_invoice_id, invoice_payload) "
            "VALUES (?, ?, ?, ?, 'crypto_pay', ?, ?)",
            (user_id, local_invoice_id, amount_cents, now, provider_invoice_id, invoice_payload),
        ) as cursor:
            topup_id = int(cursor.lastrowid)
        await db.commit()

    await message.answer(
        f"{premium_emoji('wallet')} <b>Счёт Crypto Pay</b>\n\n"
        f"К зачислению: <b>{amount_usdt:.2f} USDT</b>\n"
        f"Комиссия Crypto Pay: <b>{CRYPTOPAY_FEE_LABEL}</b>.\n"
        "Счёт действует 15 минут. После оплаты нажмите «Проверить оплату».",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("card", "Оплатить в Crypto Pay", url=pay_url)],
            [ui_button("check", "Проверить оплату", callback_data=f"cryptopay_check_{topup_id}")],
        ]),
    )


@dp.callback_query(F.data.startswith("cryptopay_check_"))
async def check_crypto_pay_topup(callback: CallbackQuery):
    topup_id = parse_callback_id(callback.data, "cryptopay_check_")
    if topup_id is None:
        await callback.answer("Счёт не найден.", show_alert=True)
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT invoice_id, provider_invoice_id, invoice_payload, amount_cents, status "
            "FROM wallet_topups WHERE id = ? AND user_id = ? AND payment_provider = 'crypto_pay'",
            (topup_id, callback.from_user.id),
        ) as cursor:
            topup = await cursor.fetchone()
    if not topup:
        await callback.answer("Счёт не найден.", show_alert=True)
        return
    local_invoice_id, provider_invoice_id, invoice_payload, amount_cents, status = topup
    if status == "paid":
        await callback.answer("Пополнение уже зачислено.", show_alert=True)
        return

    await callback.answer("Проверяю оплату…")
    result = await crypto_pay_api("getInvoices", {"invoice_ids": str(provider_invoice_id)})
    invoices = result.get("items", []) if isinstance(result, dict) else result
    invoice = next((
        candidate for candidate in invoices or []
        if str(candidate.get("invoice_id")) == str(provider_invoice_id)
    ), None)
    if not invoice or invoice.get("status") != "paid":
        await callback.message.answer("Оплата пока не найдена. После оплаты проверьте ещё раз.")
        return
    if (
        invoice.get("payload") != invoice_payload
        or invoice.get("asset") != "USDT"
        or Decimal(str(invoice.get("amount", "0"))) != Decimal(amount_cents) / Decimal("100")
    ):
        logging.error("Crypto Pay invoice verification mismatch for topup %s", topup_id)
        await callback.message.answer("Не удалось подтвердить параметры платежа. Напишите в поддержку.")
        return

    credited = False
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "UPDATE wallet_topups SET status = 'paid', paid_at = ? "
            "WHERE id = ? AND user_id = ? AND status = 'pending'",
            (time.time(), topup_id, callback.from_user.id),
        ) as cursor:
            if cursor.rowcount == 1:
                await db.execute(
                    "UPDATE users SET balance_cents = balance_cents + ? WHERE user_id = ?",
                    (amount_cents, callback.from_user.id),
                )
                await db.execute(
                    "INSERT INTO wallet_transactions "
                    "(user_id, kind, amount_cents, created_at, invoice_id, description) "
                    "VALUES (?, 'topup', ?, ?, ?, 'Пополнение через Crypto Pay')",
                    (callback.from_user.id, amount_cents, time.time(), local_invoice_id),
                )
                credited = True
        async with db.execute(
            "SELECT balance_cents FROM users WHERE user_id = ?", (callback.from_user.id,)
        ) as cursor:
            balance_row = await cursor.fetchone()
        balance_cents = int(balance_row[0] or 0) if balance_row else 0
        await db.commit()

    if not credited:
        await callback.message.answer(f"Пополнение уже обработано. Баланс: {balance_cents / 100:.2f} USDT")
        return
    await notify_admin_topup(callback.from_user, amount_cents, "Crypto Pay · USDT")
    await callback.message.answer(
        f"{premium_emoji('check')} Зачислено: <b>{amount_cents / 100:.2f} USDT</b>\n"
        f"Баланс: <b>{balance_cents / 100:.2f} USDT</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("wallet", "Открыть профиль", callback_data="profile")],
            [ui_button("shop", "Каталог", callback_data="catalog")],
        ]),
    )


async def create_stars_wallet_topup(message: Message, user_id: int, amount_cents: int):
    if not await check_wallet_topup_rub_limit(message, amount_cents):
        WALLET_TOPUP_WAITING[user_id] = "stars"
        return
    if STARS_PER_USDT <= 0:
        await message.answer("Оплата Stars временно недоступна.")
        return
    stars_amount = int(
        (Decimal(amount_cents) / Decimal("100") * STARS_PER_USDT)
        .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    if stars_amount < 1:
        await message.answer("Для этой суммы получается меньше одной Stars. Введите сумму побольше.")
        WALLET_TOPUP_WAITING[user_id] = "stars"
        return

    now = time.time()
    invoice_payload = f"wallet_stars:{uuid.uuid4().hex}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, first_seen, balance_cents) VALUES (?, ?, 0)",
            (user_id, now),
        )
        await db.execute(
            "INSERT INTO wallet_topups (user_id, invoice_id, amount_cents, created_at, payment_provider, stars_amount) "
            "VALUES (?, ?, ?, ?, 'telegram_stars', ?)",
            (user_id, invoice_payload, amount_cents, now, stars_amount),
        )
        await db.commit()

    amount_usdt = Decimal(amount_cents) / Decimal("100")
    try:
        await bot.send_invoice(
            chat_id=user_id,
            title="Пополнение баланса",
            description=f"Зачисление {amount_usdt:.2f} USDT на баланс бота",
            payload=invoice_payload,
            currency="XTR",
            prices=[LabeledPrice(label=f"Пополнение {amount_usdt:.2f} USDT", amount=stars_amount)],
        )
    except Exception as error:
        logging.error("Ошибка создания счёта Telegram Stars: %s", error)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE wallet_topups SET status = 'failed' WHERE invoice_id = ? AND status = 'pending'",
                (invoice_payload,),
            )
            await db.commit()
        await message.answer("Не удалось создать счёт Stars. Попробуйте позже.")


@dp.pre_checkout_query()
async def approve_stars_topup(pre_checkout_query):
    payload = pre_checkout_query.invoice_payload
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT user_id, status, stars_amount FROM wallet_topups "
            "WHERE invoice_id = ? AND payment_provider = 'telegram_stars'",
            (payload,),
        ) as cursor:
            topup = await cursor.fetchone()
    valid = bool(
        topup
        and topup[0] == pre_checkout_query.from_user.id
        and topup[1] == "pending"
        and pre_checkout_query.currency == "XTR"
        and pre_checkout_query.total_amount == topup[2]
    )
    await pre_checkout_query.answer(
        ok=valid,
        error_message=None if valid else "Счёт не найден или его сумма изменилась. Создайте новый счёт.",
    )


@dp.message(F.successful_payment)
async def complete_stars_wallet_topup(message: Message):
    payment = message.successful_payment
    if not payment or payment.currency != "XTR":
        return
    credited = False
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT id, amount_cents, stars_amount FROM wallet_topups "
            "WHERE invoice_id = ? AND user_id = ? AND payment_provider = 'telegram_stars' AND status = 'pending'",
            (payment.invoice_payload, message.from_user.id),
        ) as cursor:
            topup = await cursor.fetchone()
        if topup and int(topup[2]) == payment.total_amount:
            topup_id, amount_cents, _ = topup
            async with db.execute(
                "UPDATE wallet_topups SET status = 'paid', paid_at = ?, telegram_payment_charge_id = ? "
                "WHERE id = ? AND status = 'pending'",
                (time.time(), payment.telegram_payment_charge_id, topup_id),
            ) as cursor:
                if cursor.rowcount == 1:
                    await db.execute(
                        "UPDATE users SET balance_cents = balance_cents + ? WHERE user_id = ?",
                        (amount_cents, message.from_user.id),
                    )
                    await db.execute(
                        "INSERT INTO wallet_transactions "
                        "(user_id, kind, amount_cents, created_at, invoice_id, description) "
                        "VALUES (?, 'topup', ?, ?, ?, 'Пополнение через Telegram Stars')",
                        (message.from_user.id, amount_cents, time.time(), payment.invoice_payload),
                    )
                    credited = True
        async with db.execute(
            "SELECT balance_cents FROM users WHERE user_id = ?", (message.from_user.id,)
        ) as cursor:
            balance_row = await cursor.fetchone()
        balance_cents = int(balance_row[0] or 0) if balance_row else 0
        await db.commit()

    if not credited:
        await message.answer("Платёж Stars получен, но не удалось сопоставить его со счётом. Напишите в поддержку.")
        return
    await notify_admin_topup(message.from_user, int(topup[1]), "Telegram Stars")
    await message.answer(
        f"{premium_emoji('check')} Зачислено: <b>{int(topup[1]) / 100:.2f} USDT</b>\n"
        f"Баланс: <b>{balance_cents / 100:.2f} USDT</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("wallet", "Открыть профиль", callback_data="profile")],
            [ui_button("shop", "Каталог", callback_data="catalog")],
        ]),
    )


@dp.message(F.text == "Пополнить баланс")
async def wallet_topup_menu_from_keyboard(message: Message):
    await send_wallet_topup_menu(message)


async def create_platega_wallet_topup(message: Message, user_id: int, amount_cents: int):
    if not await check_wallet_topup_rub_limit(message, amount_cents):
        WALLET_TOPUP_WAITING[user_id] = "platega"
        return
    if not PLATEGA_MERCHANT_ID or not PLATEGA_SECRET:
        await message.answer("СБП временно не настроена.")
        return

    rate_info = await get_usd_rub_rate()
    if not rate_info:
        await message.answer("Не удалось получить курс ЦБ. Попробуйте создать пополнение позже.")
        return
    amount_usdt = Decimal(amount_cents) / Decimal("100")
    amount_rub = int((amount_usdt * rate_info[0]).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    await message.answer("Создаю счёт СБП…")
    invoice = await create_platega_sbp_payment(
        amount_rub,
        f"Пополнение баланса пользователя {user_id}",
        user_id,
    )
    if not invoice:
        await message.answer("Не удалось создать счёт СБП. Попробуйте позже.")
        return

    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, first_seen, balance_cents) VALUES (?, ?, 0)",
            (user_id, now),
        )
        async with db.execute(
            """INSERT INTO wallet_topups
               (user_id, invoice_id, amount_cents, created_at, payment_provider,
                provider_invoice_id, payment_amount, payment_currency)
               VALUES (?, ?, ?, ?, 'platega_sbp', ?, ?, 'RUB')""",
            (user_id, invoice["invoice_id"], amount_cents, now, invoice["invoice_id"], str(amount_rub)),
        ) as cursor:
            topup_id = int(cursor.lastrowid)
        await db.commit()

    await message.answer(
        f"{premium_emoji('wallet')} <b>Счёт СБП</b>\n\n"
        f"К зачислению: <b>{amount_usdt:.2f} USDT</b>\n"
        f"К оплате: <b>{amount_rub} ₽</b>\n"
        f"Комиссия провайдера: {PLATEGA_SBP_FEE_LABEL}.\n"
        "После оплаты нажмите «Проверить пополнение».",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("card", "Оплатить по СБП", url=invoice["pay_url"])],
            [ui_button("check", "Проверить пополнение", callback_data=f"wallet_check_{topup_id}")],
        ]),
    )


async def create_wallet_topup_invoice(message: Message, user_id: int, amount_cents: int):
    if not await check_wallet_topup_rub_limit(message, amount_cents):
        WALLET_TOPUP_WAITING[user_id] = "xrocket"
        return
    await message.answer("Создаю счёт xRocket…")
    amount_usdt = Decimal(amount_cents) / Decimal("100")
    invoice = await create_xrocket_invoice(
        amount_usdt,
        f"Пополнение баланса Telegram user {user_id}",
    )
    if not invoice:
        await message.answer("Не удалось создать счёт. Попробуйте ещё раз позже.")
        return
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, first_seen, balance_cents) VALUES (?, ?, 0)",
            (user_id, now),
        )
        async with db.execute(
            "INSERT INTO wallet_topups (user_id, invoice_id, amount_cents, created_at) VALUES (?, ?, ?, ?)",
            (user_id, invoice["invoice_id"], amount_cents, now),
        ) as cursor:
            topup_id = cursor.lastrowid
        await db.commit()
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [ui_button("card", "Оплатить в xRocket", url=invoice["pay_url"])],
        [ui_button("check", "Проверить пополнение", callback_data=f"wallet_check_{topup_id}")],
    ])
    await message.answer(
        f"{premium_emoji('wallet')} <b>Счёт на пополнение</b>\n\n"
        f"К зачислению: <b>{amount_usdt:.2f} USDT</b>\n"
        "После оплаты нажмите «Проверить пополнение».",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


@dp.callback_query(F.data == "wallet_topup")
async def wallet_topup_menu(callback: CallbackQuery):
    WALLET_TOPUP_WAITING.pop(callback.from_user.id, None)
    await send_wallet_topup_menu(callback.message)
    await callback.answer()


@dp.callback_query(F.data.startswith("wallet_topup_order_"))
async def topup_from_order(callback: CallbackQuery):
    item_id = parse_callback_id(callback.data, "wallet_topup_order_")
    if item_id is None:
        await callback.answer("Некорректный товар.", show_alert=True)
        return
    WALLET_TOPUP_WAITING.pop(callback.from_user.id, None)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE items SET status = 'available', reserved_until = 0,
                      reserved_by_user_id = NULL, reserved_by_order_id = NULL
               WHERE id = ? AND status = 'reserved' AND reserved_by_user_id = ?
                 AND reserved_by_order_id IS NULL""",
            (item_id, callback.from_user.id),
        )
        await db.commit()
    await send_wallet_topup_menu(callback.message)
    await callback.answer("Резерв снят; товар можно будет выбрать после пополнения.")


@dp.callback_query(F.data.startswith("wallet_topup_"))
async def create_wallet_topup(callback: CallbackQuery):
    amount_cents = parse_callback_id(callback.data, "wallet_topup_")
    if amount_cents is None or amount_cents < 1:
        await callback.answer("Некорректная сумма пополнения.", show_alert=True)
        return

    if not await check_wallet_topup_rub_limit(callback.message, amount_cents):
        await callback.answer()
        return
    await callback.answer("Создаю счёт xRocket…")
    amount_usdt = Decimal(amount_cents) / Decimal("100")
    invoice = await create_xrocket_invoice(
        amount_usdt,
        f"Пополнение баланса Telegram user {callback.from_user.id}",
    )
    if not invoice:
        await callback.message.answer("Не удалось создать счёт. Попробуйте ещё раз позже.")
        return

    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, first_seen, balance_cents) VALUES (?, ?, 0)",
            (callback.from_user.id, now),
        )
        async with db.execute(
            "INSERT INTO wallet_topups (user_id, invoice_id, amount_cents, created_at) VALUES (?, ?, ?, ?)",
            (callback.from_user.id, invoice["invoice_id"], amount_cents, now),
        ) as cursor:
            topup_id = cursor.lastrowid
        await db.commit()

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [ui_button("card", "Оплатить в xRocket", url=invoice["pay_url"])],
        [ui_button("check", "Проверить пополнение", callback_data=f"wallet_check_{topup_id}")],
        [ui_button("back", "К балансу", callback_data="profile")],
    ])
    await callback.message.answer(
        f"{premium_emoji('wallet')} <b>Счёт на пополнение</b>\n\n"
        f"К зачислению: <b>{amount_usdt:.2f} USDT</b>\n"
        "После оплаты нажмите «Проверить пополнение».",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


@dp.callback_query(F.data.startswith("wallet_check_"))
async def check_wallet_topup(callback: CallbackQuery):
    topup_id = parse_callback_id(callback.data, "wallet_check_")
    if topup_id is None:
        await callback.answer("Некорректный счёт.", show_alert=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT invoice_id, amount_cents, status, payment_provider, provider_invoice_id, payment_amount, payment_currency "
            "FROM wallet_topups WHERE id = ? AND user_id = ?",
            (topup_id, callback.from_user.id),
        ) as cursor:
            topup = await cursor.fetchone()
    if not topup:
        await callback.answer("Счёт не найден.", show_alert=True)
        return

    invoice_id, amount_cents, status, payment_provider, provider_invoice_id, stored_payment_amount, stored_payment_currency = topup
    if status == "paid":
        await callback.answer("Пополнение уже зачислено.", show_alert=True)
        return

    await callback.answer("Проверяю оплату…")
    if payment_provider == "platega_sbp":
        invoice_info = await check_platega_payment(provider_invoice_id or invoice_id)
        if not invoice_info or str(invoice_info.get("status", "")).upper() != "CONFIRMED":
            await callback.message.answer("Оплата пока не найдена. После оплаты проверьте ещё раз.")
            return
        payment_details = invoice_info.get("paymentDetails") or {}
        paid_asset = str(payment_details.get("currency", invoice_info.get("currency", ""))).upper()
        paid_amount = Decimal(str(payment_details.get("amount", invoice_info.get("amount", "0"))))
        expected_amount = Decimal(str(stored_payment_amount or "0"))
        expected_currency = (stored_payment_currency or "RUB").upper()
        provider_name = "Platega / СБП"
        if paid_asset != expected_currency or paid_amount < expected_amount:
            await callback.message.answer("Платёж подтверждён с неверной суммой или валютой. Напишите в поддержку.")
            return
    elif payment_provider == "crystalpay":
        invoice_info = await crystalpay_api("info", {"id": provider_invoice_id or invoice_id})
        if not invoice_info or str(invoice_info.get("state", "")).lower() != "payed":
            await callback.message.answer("Оплата пока не найдена. После оплаты проверьте ещё раз.")
            return
        paid_asset = str(invoice_info.get("currency", "")).upper()
        paid_amount = Decimal(str(invoice_info.get("amount", "0")))
        expected_amount = Decimal(amount_cents) / Decimal("100")
        expected_currency = (stored_payment_currency or "USD").upper()
        provider_name = "CrystalPay"
        if (
            str(invoice_info.get("id", "")) != str(provider_invoice_id)
            or str(invoice_info.get("type", "")).lower() != "purchase"
            or paid_asset != expected_currency
            or paid_amount != expected_amount
        ):
            await callback.message.answer("Платёж подтверждён с неверной суммой или валютой. Напишите в поддержку.")
            return
    else:
        invoice_info = await check_xrocket_invoice(invoice_id)
        if not invoice_info or str(invoice_info.get("status", "")).lower() != "paid":
            await callback.message.answer("Оплата пока не найдена. После оплаты проверьте ещё раз.")
            return
        paid_asset = str(invoice_info.get("priceCurrency", "")).upper()
        paid_amount = Decimal(str(invoice_info.get("priceAmount", "0")))
        expected_amount = Decimal(amount_cents) / Decimal("100")
        provider_name = "xRocket"
        if paid_asset != "USDT" or paid_amount < expected_amount:
            await callback.message.answer("Платёж подтверждён с неверной суммой или валютой. Напишите в поддержку.")
            return

    if paid_amount <= 0:
        await callback.message.answer("Платёж подтверждён с неверной суммой или валютой. Напишите в поддержку.")
        return

    credited = False
    balance_cents = 0
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT status, user_id, amount_cents FROM wallet_topups WHERE id = ?",
            (topup_id,),
        ) as cursor:
            current_topup = await cursor.fetchone()
        if current_topup and current_topup[0] == "pending" and current_topup[1] == callback.from_user.id:
            async with db.execute(
                "UPDATE wallet_topups SET status = 'paid', paid_at = ? WHERE id = ? AND status = 'pending'",
                (time.time(), topup_id),
            ) as cursor:
                if cursor.rowcount == 1:
                    credited_amount = int(current_topup[2])
                    await db.execute(
                        "UPDATE users SET balance_cents = balance_cents + ? WHERE user_id = ?",
                        (credited_amount, callback.from_user.id),
                    )
                    await db.execute(
                        "INSERT INTO wallet_transactions "
                        "(user_id, kind, amount_cents, created_at, invoice_id, description) "
                        "VALUES (?, 'topup', ?, ?, ?, ?)",
                        (callback.from_user.id, credited_amount, time.time(), invoice_id, f"Пополнение через {provider_name}"),
                    )
                    credited = True
        async with db.execute(
            "SELECT balance_cents FROM users WHERE user_id = ?", (callback.from_user.id,)
        ) as cursor:
            balance_row = await cursor.fetchone()
        balance_cents = int(balance_row[0] or 0) if balance_row else 0
        await db.commit()

    if credited:
        await notify_admin_topup(
            callback.from_user,
            int(current_topup[2]),
            "СБП · Platega" if payment_provider == "platega_sbp" else
            "CrystalPay · USD" if payment_provider == "crystalpay" else
            "Crypto Pay · USDT" if payment_provider == "crypto_pay" else
            "xRocket · USDT",
        )
    await callback.message.answer(
        f"{premium_emoji('check')} Пополнение зачислено: <b>{expected_amount:.2f} USDT</b>\n"
        f"Баланс: <b>{balance_cents / 100:.2f} USDT</b>" if credited else
        f"Пополнение уже обработано. Баланс: <b>{balance_cents / 100:.2f} USDT</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("wallet", "Открыть баланс", callback_data="profile")],
            [ui_button("shop", "В каталог", callback_data="catalog")],
        ]),
    )


@dp.callback_query(F.data == "privacy")
async def show_privacy_policy(callback: CallbackQuery):
    await clear_previous_screen(callback.message.chat.id)
    await render_privacy_policy(callback.message)
    await callback.answer()


@dp.message(F.text == "Политика конфиденциальности")
async def privacy_menu_entry(message: Message):
    await render_privacy_policy(message)


async def send_document_text(message: Message, text: str, keyboard: ReplyKeyboardMarkup):
    """Send a full legal document in Telegram-sized paragraphs."""
    await clear_previous_screen(message.chat.id)
    header, separator, body = text.partition("\n\n")
    if not separator:
        header, body = "", text

    chunks = []
    current = ""
    for paragraph in body.split("\n\n"):
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) > 3700 and current:
            chunks.append(current)
            current = paragraph
        else:
            current = candidate
    if current:
        chunks.append(current)

    for index, chunk in enumerate(chunks):
        visible_header = header if index == 0 else "<i>Продолжение документа</i>"
        formatted_chunk = f"{visible_header}\n\n<blockquote expandable>{chunk}</blockquote>"
        sent = await message.answer(
            formatted_chunk,
            parse_mode="HTML",
            reply_markup=keyboard if index == len(chunks) - 1 else None,
        )
        remember_screen(sent)


async def render_privacy_policy(message: Message):
    policy_text = (
        f"{premium_emoji('info')} <b>Политика конфиденциальности</b>\n"
        f"<i>Редакция от {datetime.now().strftime('%d.%m.%Y')}</i>\n\n"
        "Политика описывает обработку данных при использовании Telegram-бота <code>@LasryAccs_bot</code> (далее — Сервис). "
        "По вопросам обработки данных можно написать в поддержку <a href=\"https://t.me/lasry\">@lasry</a>.\n\n"
        "<b>1. Общие положения</b>\n"
        "Политика применяется при запуске бота, оформлении и оплате заказа, пополнении баланса и обращении в поддержку. "
        "Telegram и платёжные сервисы также обрабатывают данные по собственным правилам.\n\n"
        "<b>2. Какие данные обрабатываются</b>\n"
        "Бот получает Telegram ID, отображаемое имя, username (если он указан) и сообщения, которые вы отправляете боту. "
        "В базе Сервиса сохраняются Telegram ID и дата первого запуска, сведения о заказе и товаре, сумма, валюта, "
        "способ и статус оплаты, дата и идентификатор счёта. Для баланса сохраняются суммы и статусы пополнений и списаний, "
        "идентификаторы счетов и заказов и даты операций. Имя используется для ответа и отдельно в базе не сохраняется.\n\n"
        "Для отображения профиля бот может запросить у Telegram фотографию профиля; бот не сохраняет её в своей базе данных. "
        "Бот самостоятельно не собирает IP-адрес, сведения о браузере, устройстве или операционной системе. "
        "Telegram, платёжные провайдеры и хостинг могут обрабатывать технические данные по своим правилам. "
        "Бот не получает и не хранит данные банковских карт.\n\n"
        "<b>3. Цели обработки</b>\n"
        "Данные нужны для работы каталога и профиля, оформления и резервирования заказа, проверки оплаты, "
        "зачисления и списания баланса, выдачи товара, поддержки, предотвращения повторного зачисления и разбора спорных операций.\n\n"
        "<b>4. Передача данных</b>\n"
        "Сообщения доставляются через Telegram. Для оплаты сведения о заказе передаются выбранному платёжному провайдеру: "
        "Platega (в том числе СБП) или xRocket. Telegram ID включается в данные платежа Platega и описание счёта xRocket, "
        "чтобы сопоставить платёж с аккаунтом. Платёжные провайдеры обрабатывают полученные сведения по собственным правилам. "
        "Данные также обрабатываются провайдером хостинга, на котором работает бот и хранится его база. "
        "Для пересчёта цены в рубли бот получает опубликованный курс ЦБ РФ; Telegram ID и данные заказа в этот запрос не передаются. "
        "Данные могут быть переданы государственным органам, когда этого требует закон. Администрация не продаёт данные пользователей.\n\n"
        "<b>5. Хранение и защита</b>\n"
        "Данные заказов и операций баланса хранятся для исполнения заказов, учёта платежей, поддержки и разрешения связанных с ними вопросов. "
        "Сейчас бот не удаляет такие записи автоматически по истечении установленного срока. Данные удаляются или обезличиваются, "
        "когда они больше не нужны для этих целей и их дальнейшее хранение не требуется по закону. Администрация принимает разумные "
        "меры защиты, но не может гарантировать абсолютную безопасность передачи данных через интернет.\n\n"
        "<b>6. Обращения и изменения</b>\n"
        "Запрос на доступ, исправление или удаление данных можно направить в поддержку <a href=\"https://t.me/lasry\">@lasry</a>. "
        "Удаление может быть ограничено, если сведения необходимы для учёта платежей, исполнения заказа или рассмотрения спора. "
        "Актуальная редакция публикуется в меню документов бота; дата редакции указана в начале текста."
    )
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [reply_button("file", "Документы"), reply_button("back", "Главное меню")],
    ], resize_keyboard=True)
    await send_document_text(message, policy_text, keyboard)

@dp.callback_query(F.data == "terms")
async def show_user_agreement(callback: CallbackQuery):
    await render_user_agreement(callback.message)
    await callback.answer()


@dp.message(F.text == "Пользовательское соглашение")
async def terms_menu_entry(message: Message):
    await render_user_agreement(message)


async def render_user_agreement(message: Message):
    agreement_text = (
        f"{premium_emoji('file')} <b>Пользовательское соглашение</b>\n"
        f"<i>Редакция от {datetime.now().strftime('%d.%m.%Y')}</i>\n\n"
        "<b>1. Общие положения</b>\n"
        "Соглашение регулирует использование Telegram-бота <code>@LasryAccs_bot</code> (далее — Сервис). "
        "Используя бота и оформляя заказ, пользователь подтверждает, что ознакомился с условиями. "
        "До оплаты в боте показываются выбранный товар, описание, цена и доступный способ оплаты.\n\n"
        "<b>2. Товары и оформление заказа</b>\n"
        "Сервис продаёт цифровые товары — доступы к учётным записям Telegram. Характеристики, цена и наличие указаны в каталоге. "
        "До оплаты проверьте предложение и итоговую сумму. Если данные счёта не совпадают с заказом, не оплачивайте его и напишите в поддержку. "
        "Выбранный товар резервируется на 15 минут. Если оплата за это время не подтверждена, резерв может быть снят. "
        "Заказ считается оплаченным после подтверждения платежа провайдером или успешного списания с баланса.\n\n"
        "<b>3. Цена и оплата</b>\n"
        "Цены каталога указываются в USDT. Валюта и итоговая сумма выбранного способа оплаты показываются до оплаты. "
        "При оплате через СБП сумма в рублях рассчитывается по курсу ЦБ РФ, указанному при оформлении; сумма созданного счёта фиксируется. "
        "Доступные способы оплаты: xRocket, Platega/СБП и внутренний баланс — в зависимости от настроек и доступности. "
        "Комиссия провайдера показывается отдельно до оплаты.\n\n"
        "<b>Баланс</b>\n"
        "Внутренний баланс ведётся в USDT и предназначен для оплаты заказов в Сервисе. Пополнение создаётся через xRocket на выбранную сумму. "
        "Средства зачисляются после подтверждения статуса, валюты и суммы платежа провайдером. Стоимость заказа списывается при успешной покупке. "
        "Перевод баланса другому пользователю и его вывод через бота не предусмотрены. История операций доступна в профиле. "
        "Если платёж подтверждён, но баланс не пополнился, обратитесь в поддержку с номером счёта или транзакции.\n\n"
        "<b>4. Получение товара</b>\n"
        "После подтверждения оплаты бот показывает доступный для товара способ получения. В зависимости от товара это может быть получение "
        "кода входа через бота или скачивание ZIP-архива с данными сессии. Пользователь отвечает за сохранность полученных данных доступа. "
        "Перед списанием бот отдельно запрашивает согласие на немедленное предоставление и подтверждение последствий для права на отказ, "
        "если к покупке применяется предусмотренное законом исключение для цифрового контента; согласие и его версия фиксируются в заказе, "
        "а подтверждение отправляется в чате. "
        "Сразу после получения проверьте доступ. О проблеме, неполучении товара или несоответствии описанию просим сообщить поддержке "
        "как можно скорее, желательно в течение 3 минут; этот срок не ограничивает права пользователя, предусмотренные законом. "
        "Для безопасности используйте официальное приложение Telegram, не передавайте коды входа и проверьте активные сеансы. "
        "Сервис не управляет Telegram и не может гарантировать "
        "доступность сторонней платформы после передачи товара.\n\n"
        "<b>5. Обращения, отмена и возвраты</b>\n"
        "По вопросу неполученного товара, несоответствия описанию, ошибочного списания или возврата напишите в поддержку "
        "<a href=\"https://t.me/lasry\">@lasry</a>, указав номер заказа и сведения об оплате. Обращения рассматриваются индивидуально "
        "с учётом статуса оплаты и выдачи, условий заказа и обязательных прав пользователя. Если оплата прошла, но товар не предоставлен "
        "или произошла подтверждённая техническая ошибка при выдаче, можно запросить решение проблемы или возврат через поддержку.\n\n"
        "<b>6. Использование Сервиса</b>\n"
        "Пользователь обязуется соблюдать применимое законодательство и правила сторонних платформ. Работа Сервиса может быть временно ограничена "
        "из-за технических сбоев, проверки платежа или требований платёжного провайдера. Ничто в Соглашении не ограничивает ответственность "
        "или права пользователя в случаях, когда такое ограничение запрещено законом.\n\n"
        "<b>7. Данные пользователя</b>\n"
        "При работе Сервис обрабатывает Telegram ID и сведения о заказах и платежах, необходимые для оформления заказа, проверки оплаты, "
        "выдачи товара и рассмотрения обращений. Подробности указаны в Политике конфиденциальности в меню документов бота.\n\n"
        "<b>8. Поддержка и обновление условий</b>\n"
        "По вопросам заказа обращайтесь в Telegram-поддержку <a href=\"https://t.me/lasry\">@lasry</a>. "
        "Актуальная редакция соглашения доступна в меню документов бота; дата редакции указана в начале текста."
    )
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [reply_button("file", "Документы"), reply_button("back", "Главное меню")],
    ], resize_keyboard=True)
    await send_document_text(message, agreement_text, keyboard)

async def render_catalog(message: Message, catalog_type: str | None = None) -> None:
    await clear_previous_screen(message.chat.id)
    CATALOG_QUANTITY_WAITING.pop(message.from_user.id, None)
    if catalog_type not in {"ordinary", "non_ordinary"}:
        CATALOG_SELECTED_TYPE.pop(message.chat.id, None)
        CATALOG_SELECTED_CATEGORY.pop(message.chat.id, None)
        CATALOG_BUTTON_CATEGORIES[message.chat.id] = {}
        CATALOG_BUTTON_ITEMS[message.chat.id] = {}
        keyboard = ReplyKeyboardMarkup(
            keyboard=[
                [reply_button("package", "Обычные аккаунты")],
                [reply_button("soon", "Необычные аккаунты")],
                [reply_button("wave", "Главное меню")],
            ],
            resize_keyboard=True,
            input_field_placeholder="Выберите тип аккаунтов",
        )
        remember_screen(await message.answer(
            f"{premium_emoji('shop')} <b>Каталог</b>\n\nВыберите тип аккаунтов:",
            parse_mode="HTML",
            reply_markup=keyboard,
        ))
        return

    CATALOG_SELECTED_TYPE[message.chat.id] = catalog_type
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT c.id, c.name, c.price_cents, COUNT(i.id), c.catalog_type
               FROM categories c JOIN items i ON i.category_id = c.id
                 AND (i.status = 'available' OR (i.status = 'reserved' AND i.reserved_until < ?))
               GROUP BY c.id
               HAVING COUNT(i.id) > 0
               ORDER BY c.name COLLATE NOCASE, c.id""",
            (now,),
        ) as cursor:
            categories = [
                category for category in await cursor.fetchall()
                if category[4] == catalog_type
            ]

    async with aiosqlite.connect(DB_PATH) as db:
        paid_purchase_count = await get_paid_purchase_count(db, message.from_user.id)
    buyer_level, buyer_discount, next_buyer_level = buyer_tier(paid_purchase_count)
    rate_info = await get_usd_rub_rate_nonblocking() if categories else None
    keyboard_rows: list[list[KeyboardButton]] = []
    category_row: list[KeyboardButton] = []
    category_buttons: dict[str, int] = {}
    category_lines = []
    for category_id, category_name, price_cents, count, _category_type in categories:
        _, price_text, _ = format_customer_price(int(price_cents or 0), buyer_discount, rate_info)
        category_lines.append(
            f"{premium_emoji('package')} <b>{html.escape(category_name)}</b> · "
            f"{count} шт. в наличии · {price_text}"
        )
        button_text = f"{category_name} · {count} шт."
        if button_text in category_buttons:
            button_text = f"{button_text} · {category_id}"
        category_buttons[button_text] = category_id
        category_row.append(reply_button("package", button_text))
        if len(category_row) == 2:
            keyboard_rows.append(category_row)
            category_row = []

    if category_row:
        keyboard_rows.append(category_row)

    CATALOG_BUTTON_CATEGORIES[message.chat.id] = category_buttons
    CATALOG_BUTTON_ITEMS[message.chat.id] = {}
    CATALOG_SELECTED_CATEGORY.pop(message.chat.id, None)
    type_title = "Обычные аккаунты" if catalog_type == "ordinary" else "Необычные аккаунты"
    title = f"{premium_emoji('shop')} <b>Каталог · {type_title}</b>\n\n"
    if categories:
        progress = (
            f"До скидки следующего уровня: {next_buyer_level - paid_purchase_count} покупок."
            if next_buyer_level else "Максимальная скидка открыта."
        )
        title += (
            f"🏅 <b>{buyer_level}</b> · скидка <b>{buyer_discount}%</b>\n"
            f"<i>{progress}</i>\n\nВыберите категорию:\n\n"
            + "\n\n".join(category_lines)
        )
    else:
        title += "Сейчас нет категорий с товарами в наличии."
    keyboard_rows.append([reply_button("refresh", "Обновить каталог"), reply_button("back", "Сменить тип")])
    keyboard_rows.append([reply_button("wave", "Главное меню")])
    reply_keyboard = ReplyKeyboardMarkup(
        keyboard=keyboard_rows,
        resize_keyboard=True,
        input_field_placeholder="Выберите категорию",
    )
    remember_screen(await message.answer(
        title,
        parse_mode="HTML",
        reply_markup=reply_keyboard,
    ))


@dp.callback_query(F.data == "catalog")
async def show_catalog(callback: CallbackQuery):
    await render_catalog(callback.message)
    await callback.answer()


@dp.callback_query(F.data == "catalog_categories")
async def show_catalog_categories(callback: CallbackQuery):
    await render_catalog(callback.message, CATALOG_SELECTED_TYPE.get(callback.message.chat.id))
    await callback.answer()


@dp.message(F.text == "Обычные аккаунты")
async def show_ordinary_catalog(message: Message):
    await render_catalog(message, "ordinary")


@dp.message(F.text == "Необычные аккаунты")
async def show_non_ordinary_catalog(message: Message):
    await render_catalog(message, "non_ordinary")


async def render_category_items(message: Message, category_id: int) -> None:
    await clear_previous_screen(message.chat.id)
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT c.name, c.price_cents, COUNT(i.id)
               FROM categories c JOIN items i ON i.category_id = c.id
               WHERE c.id = ? AND (i.status = 'available' OR (i.status = 'reserved' AND i.reserved_until < ?))
               GROUP BY c.id""",
            (category_id, now),
        ) as cursor:
            category = await cursor.fetchone()

    if not category:
        await message.answer("В этой категории товары закончились. Покажу актуальные категории.")
        await render_catalog(message)
        return

    category_name, category_price_cents, stock_count = category
    async with aiosqlite.connect(DB_PATH) as db:
        paid_purchase_count = await get_paid_purchase_count(db, message.from_user.id)
    buyer_level, buyer_discount, _ = buyer_tier(paid_purchase_count)
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT balance_cents FROM users WHERE user_id = ?", (message.from_user.id,)) as cursor:
            balance_row = await cursor.fetchone()
    balance_cents = int(balance_row[0] or 0) if balance_row else 0
    unit_price = discounted_price_cents(int(category_price_cents), buyer_discount)
    affordable_count = min(int(stock_count), balance_cents // unit_price) if unit_price > 0 else int(stock_count)
    _, price_html, _ = format_customer_price(int(category_price_cents), buyer_discount, await get_usd_rub_rate_nonblocking())

    CATALOG_SELECTED_CATEGORY[message.chat.id] = category_id
    CATALOG_BUTTON_ITEMS[message.chat.id] = {}
    CATALOG_BUTTON_CATEGORIES[message.chat.id] = {}
    CATALOG_QUANTITY_WAITING.pop(message.from_user.id, None)
    keyboard_rows: list[list[InlineKeyboardButton]] = []
    for start in range(1, min(int(stock_count), 20) + 1, 5):
        keyboard_rows.append([
            ui_button("package", str(quantity), callback_data=f"catalog_qty_{category_id}_{quantity}")
            for quantity in range(start, min(start + 5, min(int(stock_count), 20) + 1))
        ])
    if int(stock_count) > 20:
        keyboard_rows.append([ui_button("package", f"Все {stock_count}", callback_data=f"catalog_qty_{category_id}_{stock_count}")])
    keyboard_rows.append([ui_button("tag", "Ввести количество", callback_data=f"catalog_customqty_{category_id}")])
    keyboard_rows.extend([
        [ui_button("back", "К категориям", callback_data="catalog_categories")],
    ])
    remember_screen(await message.answer(
        f"{premium_emoji('package')} <b>{html.escape(category_name)}</b>\n\n"
        f"Доступно аккаунтов: <b>{int(stock_count)}</b>\n"
        f"Цена за аккаунт: <b>{price_html}</b>\n"
        f"Уровень: <b>{buyer_level}</b> (−{buyer_discount}%)\n"
        f"Баланс: <b>{balance_cents / 100:.2f} USDT</b>\n"
        f"Сейчас хватает на: <b>{affordable_count}</b> из {int(stock_count)} аккаунтов.\n\n"
        "Сколько аккаунтов хотите купить?",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows),
    ))


@dp.message(lambda message: message.text in CATALOG_BUTTON_CATEGORIES.get(message.chat.id, {}))
async def choose_catalog_category(message: Message):
    category_id = CATALOG_BUTTON_CATEGORIES.get(message.chat.id, {}).get(message.text or "")
    if category_id is None:
        await message.answer("Список категорий устарел. Обновляю каталог.")
        await render_catalog(message)
        return
    await render_category_items(message, category_id)


@dp.message(lambda message: message.text == "Обновить каталог")
async def refresh_catalog_from_keyboard(message: Message):
    category_id = CATALOG_SELECTED_CATEGORY.get(message.chat.id)
    if category_id is not None:
        await render_category_items(message, category_id)
    else:
        await render_catalog(message, CATALOG_SELECTED_TYPE.get(message.chat.id))


@dp.message(F.text == "Сменить тип")
async def change_catalog_type(message: Message):
    await render_catalog(message)


@dp.message(lambda message: message.text == "К категориям")
async def back_to_catalog_categories(message: Message):
    CATALOG_QUANTITY_WAITING.pop(message.from_user.id, None)
    await render_catalog(message, CATALOG_SELECTED_TYPE.get(message.chat.id))


@dp.message(lambda message: message.text == "Главное меню")
async def home_from_catalog_keyboard(message: Message):
    CATALOG_QUANTITY_WAITING.pop(message.from_user.id, None)
    CATALOG_SELECTED_CATEGORY.pop(message.chat.id, None)
    CATALOG_SELECTED_TYPE.pop(message.chat.id, None)
    CATALOG_BUTTON_ITEMS.pop(message.chat.id, None)
    CATALOG_BUTTON_CATEGORIES.pop(message.chat.id, None)
    await send_main_menu(message, main_menu_caption(message.from_user))


async def begin_catalog_quantity(message: Message, category_id: int, quantity: int, user_id: int) -> None:
    await clear_previous_screen(message.chat.id)
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT c.name, c.price_cents, COUNT(i.id) FROM categories c
               JOIN items i ON i.category_id = c.id
               WHERE c.id = ? AND (i.status = 'available' OR (i.status = 'reserved' AND i.reserved_until < ?))
               GROUP BY c.id""",
            (category_id, now),
        ) as cursor:
            category = await cursor.fetchone()
        async with db.execute("SELECT balance_cents FROM users WHERE user_id = ?", (user_id,)) as cursor:
            balance_row = await cursor.fetchone()
        paid_count = await get_paid_purchase_count(db, user_id)

    if not category:
        await message.answer("В этой категории товары закончились. Откройте каталог заново.")
        await render_catalog(message)
        return

    category_name, base_price_cents, stock_count = category
    stock_count = int(stock_count)
    if quantity < 1 or quantity > stock_count:
        await message.answer(f"Введите количество от 1 до {stock_count}.")
        return

    balance_cents = int(balance_row[0] or 0) if balance_row else 0
    _, discount_percent, _ = buyer_tier(paid_count)
    unit_price_cents = discounted_price_cents(int(base_price_cents), discount_percent)
    total_cents = unit_price_cents * quantity
    affordable_count = min(stock_count, balance_cents // unit_price_cents) if unit_price_cents else stock_count
    if balance_cents < total_cents:
        remember_screen(await message.answer(
            f"{premium_emoji('warning')} Для покупки {quantity} аккаунтов нужно "
            f"<b>{total_cents / 100:.2f} USDT</b>. На балансе: <b>{balance_cents / 100:.2f} USDT</b>.\n"
            f"Сейчас хватает на <b>{affordable_count}</b> аккаунтов из этой категории.\n\n"
            "Пополните баланс или выберите меньшее количество.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [ui_button("wallet", "Пополнить баланс", callback_data="wallet_topup")],
                [ui_button("back", "Выбрать количество", callback_data=f"catalog_reqty_{category_id}")],
            ]),
        ))
        return

    token = uuid.uuid4().hex[:12]
    PENDING_CATALOG_PURCHASES[token] = (user_id, category_id, quantity)
    _, total_text, _ = format_customer_price(total_cents, 0, await get_usd_rub_rate_nonblocking())
    _, unit_text, _ = format_customer_price(int(base_price_cents), discount_percent, await get_usd_rub_rate_nonblocking())
    remember_screen(await message.answer(
        f"{premium_emoji('info')} <b>Подтвердите покупку</b>\n\n"
        f"Категория: <b>{html.escape(category_name)}</b>\n"
        f"Количество: <b>{quantity}</b>\n"
        f"Цена за аккаунт: <b>{unit_text}</b>\n"
        f"Итого: <b>{total_text}</b>\n\n"
        "После подтверждения бот случайно выберет нужное количество аккаунтов из этой категории. "
        "Нажимая кнопку ниже, вы просите начать предоставление сразу после оплаты и подтверждаете: "
        "если эта покупка подпадает под исключение для цифрового контента, право на отказ прекращается с началом предоставления.\n\n"
        "Вы точно хотите продолжить?",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("check", f"Подтвердить · {quantity} шт.", callback_data=f"catalog_batch_confirm_{token}")],
            [ui_button("back", "Отмена", callback_data=f"catalog_batch_cancel_{token}")],
        ]),
    ))


@dp.callback_query(F.data.startswith("catalog_qty_"))
async def choose_catalog_quantity(callback: CallbackQuery):
    try:
        category_id, quantity = map(int, callback.data.removeprefix("catalog_qty_").split("_", 1))
    except (TypeError, ValueError):
        await callback.answer("Некорректное количество.", show_alert=True)
        return
    await callback.answer()
    await begin_catalog_quantity(callback.message, category_id, quantity, callback.from_user.id)


@dp.callback_query(F.data.startswith("catalog_reqty_"))
async def reopen_catalog_quantity_selection(callback: CallbackQuery):
    category_id = parse_callback_id(callback.data, "catalog_reqty_")
    if category_id is None:
        await callback.answer("Категория не найдена.", show_alert=True)
        return
    await render_category_items(callback.message, category_id)
    await callback.answer()


@dp.callback_query(F.data.startswith("catalog_customqty_"))
async def ask_catalog_custom_quantity(callback: CallbackQuery):
    category_id = parse_callback_id(callback.data, "catalog_customqty_")
    if category_id is None:
        await callback.answer("Категория не найдена.", show_alert=True)
        return
    CATALOG_QUANTITY_WAITING[callback.from_user.id] = category_id
    await clear_previous_screen(callback.message.chat.id)
    remember_screen(await callback.message.answer(
        "Отправьте число аккаунтов, которое хотите купить, или нажмите «Отмена».",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="Отмена"), KeyboardButton(text="К категориям")]],
            resize_keyboard=True,
            input_field_placeholder="Количество аккаунтов",
        ),
    ))
    await callback.answer()


@dp.message(lambda message: message.from_user and message.from_user.id in CATALOG_QUANTITY_WAITING)
async def accept_catalog_custom_quantity(message: Message):
    category_id = CATALOG_QUANTITY_WAITING.get(message.from_user.id)
    raw_quantity = (message.text or "").strip()
    if raw_quantity.lower() in {"отмена", "/cancel"}:
        CATALOG_QUANTITY_WAITING.pop(message.from_user.id, None)
        await message.answer("Выбор количества отменён.", reply_markup=ReplyKeyboardRemove())
        await render_category_items(message, category_id)
        return
    if not raw_quantity.isdigit() or int(raw_quantity) < 1:
        await message.answer("Введите целое число больше нуля или нажмите «Отмена».")
        return
    CATALOG_QUANTITY_WAITING.pop(message.from_user.id, None)
    await message.answer("Проверяю наличие и баланс…", reply_markup=ReplyKeyboardRemove())
    await begin_catalog_quantity(message, category_id, int(raw_quantity), message.from_user.id)


@dp.callback_query(F.data.startswith("catalog_batch_confirm_"))
async def confirm_catalog_batch_purchase(callback: CallbackQuery):
    token = callback.data.removeprefix("catalog_batch_confirm_")
    pending = PENDING_CATALOG_PURCHASES.get(token)
    if not pending or pending[0] != callback.from_user.id:
        await callback.answer("Подтверждение устарело. Откройте каталог и выберите количество заново.", show_alert=True)
        return

    _, category_id, quantity = pending
    now = time.time()
    order_ids: list[int] = []
    category_name = ""
    total_cents = 0
    balance_cents = 0
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            """SELECT c.name, c.price_cents, u.balance_cents FROM categories c
               LEFT JOIN users u ON u.user_id = ? WHERE c.id = ?""",
            (callback.from_user.id, category_id),
        ) as cursor:
            category = await cursor.fetchone()
        async with db.execute(
            """SELECT id, title, price_cents FROM items WHERE category_id = ?
               AND (status = 'available' OR (status = 'reserved' AND reserved_until < ?))""",
            (category_id, now),
        ) as cursor:
            available_items = await cursor.fetchall()
        if not category or len(available_items) < quantity:
            await db.rollback()
            PENDING_CATALOG_PURCHASES.pop(token, None)
            await callback.answer("На складе осталось меньше аккаунтов. Обновите каталог.", show_alert=True)
            return

        category_name, category_price_cents, balance_value = category
        balance_cents = int(balance_value or 0)
        paid_count = await get_paid_purchase_count(db, callback.from_user.id)
        _, discount_percent, _ = buyer_tier(paid_count)
        selected_items = random.sample(available_items, quantity)
        total_cents = sum(
            discounted_price_cents(int(row[2]), discount_percent) for row in selected_items
        )
        if balance_cents < total_cents:
            await db.rollback()
            PENDING_CATALOG_PURCHASES.pop(token, None)
            affordable_count = min(len(available_items), balance_cents // max(
                1, discounted_price_cents(int(category_price_cents), discount_percent)
            ))
            await callback.message.edit_text(
                f"Для покупки {quantity} аккаунтов нужно <b>{total_cents / 100:.2f} USDT</b>. "
                f"Баланс: <b>{balance_cents / 100:.2f} USDT</b>.\n"
                f"Сейчас хватает на <b>{affordable_count}</b> аккаунтов из этой категории.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [ui_button("wallet", "Пополнить баланс", callback_data="wallet_topup")],
                    [ui_button("back", "Выбрать количество", callback_data=f"catalog_reqty_{category_id}")],
                ]),
            )
            remember_screen(callback.message)
            await callback.answer()
            return

        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, first_seen, balance_cents) VALUES (?, ?, 0)",
            (callback.from_user.id, now),
        )
        async with db.execute(
            "UPDATE users SET balance_cents = balance_cents - ? WHERE user_id = ? AND balance_cents >= ?",
            (total_cents, callback.from_user.id, total_cents),
        ) as cursor:
            if cursor.rowcount != 1:
                await db.rollback()
                await callback.answer("Баланс изменился. Проверьте его и попробуйте снова.", show_alert=True)
                return

        for item_id, _title, item_price_cents in selected_items:
            invoice_id = f"balance:{uuid.uuid4().hex}"
            item_total_cents = discounted_price_cents(int(item_price_cents), discount_percent)
            price_usdt = Decimal(item_total_cents) / Decimal("100")
            async with db.execute(
                """INSERT INTO orders
                   (user_id, item_id, invoice_id, status, created_at, payment_provider,
                    payment_amount, payment_currency, price_usdt, discount_percent,
                    digital_delivery_consent_at, digital_delivery_consent_version)
                   VALUES (?, ?, ?, 'paid', ?, 'balance', ?, 'USDT', ?, ?, ?, ?)""",
                (callback.from_user.id, item_id, invoice_id, now, str(price_usdt),
                 str(price_usdt), discount_percent, now, DIGITAL_DELIVERY_CONSENT_VERSION),
            ) as cursor:
                order_id = int(cursor.lastrowid)
            async with db.execute(
                """UPDATE items SET status = 'sold', reserved_until = 0,
                          reserved_by_order_id = NULL, reserved_by_user_id = NULL
                   WHERE id = ? AND (status = 'available' OR (status = 'reserved' AND reserved_until < ?))""",
                (item_id, now),
            ) as cursor:
                if cursor.rowcount != 1:
                    await db.rollback()
                    await callback.answer("Один аккаунт успели купить. Баланс не списан; попробуйте снова.", show_alert=True)
                    return
            order_ids.append(order_id)
            await db.execute(
                """INSERT INTO wallet_transactions
                   (user_id, kind, amount_cents, created_at, order_id, description)
                   VALUES (?, 'purchase', ?, ?, ?, ?)""",
                (callback.from_user.id, -item_total_cents, now, order_id, f"Заказ #{order_id}"),
            )
            await award_referral_reward(db, order_id, callback.from_user.id, item_total_cents, now)

        async with db.execute("SELECT balance_cents FROM users WHERE user_id = ?", (callback.from_user.id,)) as cursor:
            balance_row = await cursor.fetchone()
        balance_cents = int(balance_row[0] or 0) if balance_row else 0
        await db.commit()

    PENDING_CATALOG_PURCHASES.pop(token, None)
    await callback.message.edit_text(
        f"{premium_emoji('check')} <b>Покупка оплачена</b>\n\n"
        f"Категория: <b>{html.escape(str(category_name))}</b>\n"
        f"Аккаунтов: <b>{quantity}</b>\n"
        f"Списано: <b>{total_cents / 100:.2f} USDT</b>\n"
        f"Остаток: <b>{balance_cents / 100:.2f} USDT</b>\n\n"
        "Аккаунты выбраны случайно. Откройте «Мои покупки», чтобы получить коды или скачать ZIP-файлы.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("package", "Мои покупки", callback_data="purchases_page_0")],
            [ui_button("shop", "В каталог", callback_data="catalog")],
        ]),
    )
    remember_screen(callback.message)
    await callback.answer("Оплачено.")


@dp.callback_query(F.data.startswith("catalog_batch_cancel_"))
async def cancel_catalog_batch_purchase(callback: CallbackQuery):
    token = callback.data.removeprefix("catalog_batch_cancel_")
    pending = PENDING_CATALOG_PURCHASES.get(token)
    if pending and pending[0] != callback.from_user.id:
        await callback.answer("Это подтверждение создано другим пользователем.", show_alert=True)
        return
    PENDING_CATALOG_PURCHASES.pop(token, None)
    await callback.message.edit_text("Покупка отменена. Аккаунты не выбирались и деньги не списывались.")
    remember_screen(callback.message)
    await callback.answer()


@dp.callback_query(F.data.startswith("buy_"))
async def process_buy(callback: CallbackQuery):
    item_id = parse_callback_id(callback.data, "buy_")
    if item_id is None:
        await callback.answer("Некорректный ID товара.", show_alert=True)
        return

    user_id = callback.from_user.id
    now = time.time()
    reserved_until = now + RESERVATION_TIMEOUT_SEC

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """UPDATE items 
               SET status = 'reserved', reserved_until = ?, reserved_by_user_id = ?, reserved_by_order_id = NULL
               WHERE id = ? AND (status = 'available' OR (status = 'reserved' AND reserved_until < ?))""",
            (reserved_until, user_id, item_id, now)
        ) as cursor:
            if cursor.rowcount == 0:
                await callback.answer("Товар уже забронирован или куплен!", show_alert=True)
                return

        async with db.execute("SELECT title, price_cents FROM items WHERE id = ?", (item_id,)) as cursor:
            item = await cursor.fetchone()
        async with db.execute(
            "SELECT balance_cents FROM users WHERE user_id = ?", (user_id,)
        ) as cursor:
            balance_row = await cursor.fetchone()
        balance_cents = int(balance_row[0] or 0) if balance_row else 0
        paid_purchase_count = await get_paid_purchase_count(db, user_id)
        await db.commit()

    rate_info = await get_usd_rub_rate()
    buyer_level, buyer_discount, _ = buyer_tier(paid_purchase_count)
    discounted_cents, price_html, _ = format_customer_price(int(item[1]), buyer_discount, rate_info)

    payment_buttons = []
    if balance_cents >= discounted_cents:
        payment_buttons.append([ui_button(
            "wallet",
            f"Продолжить · {discounted_cents / 100:.2f} USDT",
            callback_data=f"purchase_consent_{item_id}",
        )])
    else:
        payment_buttons.append([ui_button(
            "wallet",
            f"Пополнить баланс · {balance_cents / 100:.2f} USDT",
            callback_data=f"wallet_topup_order_{item_id}",
        )])
    payment_buttons.append([ui_button("back", "Назад", callback_data="catalog")])
    payment_buttons.append([support_button()])
    await callback.message.edit_text(
        f"{premium_emoji('package')} <b>{html.escape(mask_phone_in_title(item[0]))}</b>\n\n"
        f"<u>Цена</u>  {price_html}\n"
        f"🏅 Уровень: <b>{buyer_level}</b>\n\n"
        "<blockquote>Товар зарезервирован за вами на 15 минут. Перед оплатой проверьте товар и сумму. "
        "После получения сразу проверьте доступ; о проблеме или несоответствии сообщите поддержке как можно скорее, "
        "желательно в течение 3 минут. Это не ограничивает права, предусмотренные законом. "
        "Используйте официальное приложение Telegram и не передавайте коды входа другим людям.</blockquote>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=payment_buttons)
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("purchase_consent_"))
async def show_immediate_delivery_consent(callback: CallbackQuery):
    item_id = parse_callback_id(callback.data, "purchase_consent_")
    if item_id is None:
        await callback.answer("Некорректный товар.", show_alert=True)
        return

    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT i.title, i.price_cents, u.balance_cents
               FROM items i LEFT JOIN users u ON u.user_id = ?
               WHERE i.id = ? AND i.status = 'reserved' AND i.reserved_by_user_id = ?
                 AND i.reserved_by_order_id IS NULL AND i.reserved_until >= ?""",
            (callback.from_user.id, item_id, callback.from_user.id, now),
        ) as cursor:
            item = await cursor.fetchone()
        purchase_count = await get_paid_purchase_count(db, callback.from_user.id)
    if not item:
        await callback.answer("Бронь истекла. Выберите товар заново.", show_alert=True)
        return

    _, discount_percent, _ = buyer_tier(purchase_count)
    price_cents = discounted_price_cents(int(item[1]), discount_percent)
    balance_cents = int(item[2] or 0)
    if balance_cents < price_cents:
        await callback.answer("На балансе не хватает средств. Пополните его и выберите товар заново.", show_alert=True)
        return

    consent_text = (
        f"{premium_emoji('info')} <b>Немедленная выдача цифрового товара</b>\n\n"
        f"К оплате: <b>{price_cents / 100:.2f} USDT</b>. Нажимая кнопку ниже, вы просите начать предоставление "
        "сразу после оплаты и подтверждаете: если эта покупка подпадает под исключение для цифрового контента, "
        "вы теряете право на отказ с началом предоставления контента.\n\n"
        "После получения сразу проверьте доступ. О проблеме или несоответствии сообщите поддержке как можно скорее, "
        "желательно в течение 3 минут. Это не ограничивает обязательные права по применимому закону."
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [ui_button("check", f"Согласен, оплатить {price_cents / 100:.2f} USDT", callback_data=f"confirm_purchase_{item_id}")],
        [ui_button("back", "Отказаться", callback_data=f"cancel_purchase_consent_{item_id}")],
    ])
    await callback.message.edit_text(consent_text, parse_mode="HTML", reply_markup=markup)
    await callback.answer()


@dp.callback_query(F.data.startswith("cancel_purchase_consent_"))
async def cancel_purchase_consent(callback: CallbackQuery):
    item_id = parse_callback_id(callback.data, "cancel_purchase_consent_")
    if item_id is None:
        await callback.answer("Некорректный товар.", show_alert=True)
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE items SET status = 'available', reserved_until = 0,
                      reserved_by_user_id = NULL, reserved_by_order_id = NULL
               WHERE id = ? AND status = 'reserved' AND reserved_by_user_id = ?
                 AND reserved_by_order_id IS NULL""",
            (item_id, callback.from_user.id),
        )
        await db.commit()
    await callback.message.edit_text(
        "Покупка отменена. Товар снова доступен в каталоге.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("shop", "Открыть каталог", callback_data="catalog")],
        ]),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("confirm_purchase_"))
async def pay_order_with_balance(callback: CallbackQuery):
    item_id = parse_callback_id(callback.data, "confirm_purchase_")
    if item_id is None:
        await callback.answer("Некорректный товар.", show_alert=True)
        return

    now = time.time()
    order_id = None
    item_title = ""
    balance_cents = 0
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            """SELECT title, price_cents FROM items
               WHERE id = ? AND status = 'reserved' AND reserved_by_user_id = ?
                 AND reserved_by_order_id IS NULL AND reserved_until >= ?""",
            (item_id, callback.from_user.id, now),
        ) as cursor:
            item = await cursor.fetchone()
        if not item:
            await db.rollback()
            await callback.answer("Бронь истекла. Выберите товар заново.", show_alert=True)
            return

        item_title, base_price_cents = item
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id, first_seen, balance_cents) VALUES (?, ?, 0)",
            (callback.from_user.id, now),
        )
        purchase_count = await get_paid_purchase_count(db, callback.from_user.id)
        _, discount_percent, _ = buyer_tier(purchase_count)
        price_cents = discounted_price_cents(int(base_price_cents), discount_percent)
        async with db.execute(
            "UPDATE users SET balance_cents = balance_cents - ? "
            "WHERE user_id = ? AND balance_cents >= ?",
            (price_cents, callback.from_user.id, price_cents),
        ) as cursor:
            if cursor.rowcount != 1:
                await db.rollback()
                await callback.answer("На балансе не хватает средств.", show_alert=True)
                return

        price_usdt = Decimal(price_cents) / Decimal("100")
        balance_invoice_id = f"balance:{uuid.uuid4().hex}"
        async with db.execute(
            """INSERT INTO orders
               (user_id, item_id, invoice_id, status, created_at, payment_provider,
                payment_amount, payment_currency, price_usdt, discount_percent,
                digital_delivery_consent_at, digital_delivery_consent_version)
               VALUES (?, ?, ?, 'paid', ?, 'balance', ?, 'USDT', ?, ?, ?, ?)""",
            (
                callback.from_user.id,
                item_id,
                balance_invoice_id,
                now,
                str(price_usdt),
                str(price_usdt),
                discount_percent,
                now,
                DIGITAL_DELIVERY_CONSENT_VERSION,
            ),
        ) as cursor:
            order_id = cursor.lastrowid
        async with db.execute(
            """UPDATE items SET status = 'sold', reserved_until = 0,
                      reserved_by_order_id = NULL, reserved_by_user_id = NULL
               WHERE id = ? AND status = 'reserved' AND reserved_by_user_id = ?
                 AND reserved_by_order_id IS NULL AND reserved_until >= ?""",
            (item_id, callback.from_user.id, now),
        ) as cursor:
            if cursor.rowcount != 1:
                await db.rollback()
                await callback.answer("Не удалось завершить бронь. Баланс не списан.", show_alert=True)
                return

        await db.execute(
            """INSERT INTO wallet_transactions
               (user_id, kind, amount_cents, created_at, order_id, description)
               VALUES (?, 'purchase', ?, ?, ?, ?)""",
            (callback.from_user.id, -int(price_cents), now, order_id, f"Заказ #{order_id}"),
        )
        await award_referral_reward(
            db, int(order_id), callback.from_user.id, int(price_cents), now
        )
        async with db.execute(
            "SELECT balance_cents FROM users WHERE user_id = ?", (callback.from_user.id,)
        ) as cursor:
            balance_row = await cursor.fetchone()
        balance_cents = int(balance_row[0] or 0) if balance_row else 0
        await db.commit()

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [ui_button("key", "Получить код входа", callback_data=f"getcode_{order_id}")],
        [ui_button("download", "Скачать аккаунт .zip", callback_data=f"getzip_{order_id}")],
        [support_button()],
    ])
    discount_note = f"Скидка постоянного покупателя: <b>{discount_percent}%</b>\n" if discount_percent else ""
    await callback.message.edit_text(
        f"{premium_emoji('check')} <b>Оплачено с баланса</b>  <code>#{order_id}</code>\n\n"
        f"{premium_emoji('package')} {html.escape(str(item_title or ''))}\n"
        f"Списано: <b>{Decimal(price_cents) / Decimal('100'):.2f} USDT</b>\n"
        f"{discount_note}"
        f"Остаток: <b>{balance_cents / 100:.2f} USDT</b>\n\n"
        "Подтверждение согласия: вы попросили начать предоставление сразу и подтвердили, что, "
        "если к покупке применяется исключение для цифрового контента, право на отказ прекращается с началом предоставления.\n\n"
        "Сразу проверьте доступ к покупке. Если возникла проблема или товар не соответствует описанию, "
        "напишите в поддержку как можно скорее — желательно в течение 3 минут после получения; "
        "это не ограничивает права, предусмотренные законом.\n\n"
        "Для защиты аккаунта используйте официальное приложение Telegram, не сообщайте коды входа и проверьте активные сеансы. "
        "Доступность аккаунта зависит от Telegram и не может быть гарантирована.\n\n"
        "<b>Как получить покупку</b>\n"
        "«Получить код входа» — запросите код и введите его в официальном приложении Telegram. "
        "«Скачать аккаунт .zip» — сохраните архив в надёжном месте: данные сессии дают доступ к аккаунту. "
        "Не пересылайте код или архив другим людям. Если возникла ошибка, напишите в поддержку и укажите номер заказа.\n\n"
        "Выберите, как получить покупку:",
        parse_mode="HTML",
        reply_markup=keyboard,
    )
    await callback.answer("Заказ оплачен с баланса.")


@dp.callback_query(F.data.startswith("getzip_"))
async def download_account_zip(callback: CallbackQuery):
    user_id = callback.from_user.id
    order_id = parse_callback_id(callback.data, "getzip_")
    if order_id is None:
        await callback.answer("Некорректный номер заказа.", show_alert=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT i.title, i.encrypted_session FROM orders o JOIN items i ON i.id = o.item_id
               WHERE o.id = ? AND o.user_id = ? AND o.status = 'paid' AND i.status = 'sold' LIMIT 1""",
            (order_id, user_id),
        ) as cursor:
            item = await cursor.fetchone()
    if not item:
        await callback.answer("Оплаченный товар не найден.", show_alert=True)
        return
    if not TELEGRAM_API_ID or not TELEGRAM_API_HASH:
        await callback.answer("Не настроены параметры Telegram API. Напишите в поддержку.", show_alert=True)
        return

    await callback.answer("Готовлю ZIP-архив…")
    temp_dir = Path(tempfile.mkdtemp(prefix=f"lasry_order_{order_id}_"))
    zip_path = temp_dir / f"account_{order_id}.zip"
    try:
        session_string = decrypt_bytes(item[1])
        source_session = StringSession(session_string)
        if not source_session.auth_key or not source_session.dc_id:
            await callback.message.answer("Не удалось подготовить файл сессии. Напишите в поддержку.")
            return

        session_base = temp_dir / f"account_{order_id}"
        sqlite_session = SQLiteSession(str(session_base))
        try:
            sqlite_session.set_dc(
                source_session.dc_id,
                source_session.server_address,
                source_session.port,
            )
            sqlite_session.auth_key = source_session.auth_key
            sqlite_session.save()
        finally:
            sqlite_session.close()

        session_path = session_base.with_suffix(".session")
        metadata_path = temp_dir / f"account_{order_id}.json"
        with metadata_path.open("w", encoding="utf-8") as metadata_file:
            json.dump(
                {
                    "app_id": TELEGRAM_API_ID,
                    "app_hash": TELEGRAM_API_HASH,
                    "session_file": f"account_{order_id}",
                },
                metadata_file,
                ensure_ascii=False,
                indent=2,
            )
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(session_path, arcname=session_path.name)
            archive.write(metadata_path, arcname=metadata_path.name)

        await callback.message.answer_document(
            FSInputFile(zip_path, filename=f"account_{order_id}.zip"),
            caption=f"Архив с покупкой по заказу #{order_id}.",
        )
    except Exception as error:
        logging.error("Не удалось сформировать ZIP для заказа #%s: %s", order_id, error)
        await callback.message.answer("Не удалось подготовить архив. Напишите в поддержку.")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

@dp.callback_query(F.data.startswith("getcode_"))
async def fetch_code_handler(callback: CallbackQuery):
    user_id = callback.from_user.id
    order_id = parse_callback_id(callback.data, "getcode_")
    request_timestamp = time.time()

    if order_id is None:
        return

    is_limited, time_left = check_user_cooldown(user_id)
    if is_limited:
        await callback.answer(f"Подождите {time_left} сек.", show_alert=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT i.encrypted_session FROM orders o JOIN items i ON i.id = o.item_id
               WHERE o.id = ? AND o.user_id = ? AND o.status = 'paid' AND i.status = 'sold' LIMIT 1""",
            (order_id, user_id)
        ) as cursor:
            row = await cursor.fetchone()

    if not row:
        await callback.answer("Товар не найден!", show_alert=True)
        return

    await callback.answer("Запрашиваем код в Telegram...", show_alert=False)
    code = await get_latest_login_code(row[0], request_timestamp)

    if code == "UNAUTHORIZED":
        await callback.message.answer(f"{premium_emoji('warning')} <b>Не удалось получить код</b>\nСессия недействительна. Напишите администратору.", parse_mode="HTML")
    elif code == "DECRYPTION_ERROR":
        await callback.message.answer(f"{premium_emoji('warning')} <b>Не удалось получить код</b>\nНапишите администратору.", parse_mode="HTML")
    elif code:
        await callback.message.answer(
            f"{premium_emoji('key')} <b>Код входа</b>\n\n"
            f"<tg-spoiler><code>{html.escape(code)}</code></tg-spoiler>\n\n"
            "<i>Нажмите на скрытый код, чтобы показать его.</i>",
            parse_mode="HTML",
        )
    else:
        await callback.message.answer(
            f"{premium_emoji('soon')} <b>Нового кода пока нет</b>\n\n"
            "Запросите код в Telegram и попробуйте снова через 15 секунд.",
            parse_mode="HTML",
        )

# =====================================================================
# 6. АДМИН-ПАНЕЛЬ И ОБРАБОТКА .ZIP ФАЙЛОВ
# =====================================================================
@dp.message(Command("admin"))
@dp.callback_query(F.data == "admin_panel")
async def show_admin_panel(event: Message | CallbackQuery):
    user_id = event.from_user.id
    if user_id not in ADMIN_IDS:
        return
    chat_id = event.message.chat.id if isinstance(event, CallbackQuery) else event.chat.id
    await clear_previous_screen(chat_id)

    kb = ReplyKeyboardMarkup(keyboard=[
        [reply_button("chart", "Статистика"), reply_button("announce", "Рассылка")],
        [reply_button("wallet", "Начислить баланс")],
        [reply_button("package", "Категории"), reply_button("shop", "Управление товарами")],
        [reply_button("chart", "LasryRace")],
        [reply_button("download", "Как загрузить ZIP")],
        [reply_button("back", "Главное меню")],
    ], resize_keyboard=True, input_field_placeholder="Управление ботом")

    text = (
        f"{premium_emoji('settings')} <b>Панель администратора</b>\n\n"
        "Выберите действие:\n"
        "<blockquote>Задайте цену категории, затем загружайте в неё ZIP-архивы. Цена товара будет браться из категории.</blockquote>"
    )
    
    if isinstance(event, CallbackQuery):
        remember_screen(await event.message.answer(text, parse_mode="HTML", reply_markup=kb))
        await event.answer()
    else:
        remember_screen(await event.answer(text, parse_mode="HTML", reply_markup=kb))


@dp.message(F.text == "Админ")
async def admin_menu_entry(message: Message):
    await show_admin_panel(message)


@dp.message(F.text == "Начислить баланс")
async def admin_balance_topup_start(message: Message):
    admin_id = message.from_user.id
    if admin_id not in ADMIN_IDS:
        return
    ADMIN_BALANCE_TOPUP_WAITING[admin_id] = {"stage": "user"}
    await message.answer(
        "Введите Telegram ID пользователя, которому нужно начислить баланс.\n"
        "Для отмены отправьте /cancel.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[reply_button("cancel", "Отмена")]], resize_keyboard=True
        ),
    )


@dp.message(lambda message: message.from_user and message.from_user.id in ADMIN_BALANCE_TOPUP_WAITING)
async def admin_balance_topup_input(message: Message):
    admin_id = message.from_user.id
    state = ADMIN_BALANCE_TOPUP_WAITING.get(admin_id)
    if not state:
        return
    value = (message.text or "").strip()
    if value.lower() in {"/cancel", "отмена"}:
        ADMIN_BALANCE_TOPUP_WAITING.pop(admin_id, None)
        await show_admin_panel(message)
        return

    if state.get("stage") == "user":
        if not value.isdigit() or int(value) <= 0:
            await message.answer("ID должен быть положительным числом. Введите Telegram ID или /cancel.")
            return
        target_id = int(value)
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT 1 FROM users WHERE user_id = ?", (target_id,)
            ) as cursor:
                exists = await cursor.fetchone()
        if not exists:
            await message.answer(
                "Пользователь не найден. Он должен хотя бы один раз запустить бота. "
                "Введите другой ID или /cancel."
            )
            return
        state["target_id"] = target_id
        state["stage"] = "amount"
        await message.answer(
            f"Пользователь <code>{target_id}</code> найден. Введите сумму пополнения в USDT "
            "(например, 5 или 2.50):",
            parse_mode="HTML",
        )
        return

    target_id = int(state["target_id"])
    try:
        amount = Decimal(value.replace(",", "."))
        if not amount.is_finite() or amount <= 0:
            raise InvalidOperation
        amount_cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if amount_cents <= 0:
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        await message.answer("Введите положительную сумму в USDT, например 5 или 2.50.")
        return

    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT balance_cents FROM users WHERE user_id = ?", (target_id,)
        ) as cursor:
            row = await cursor.fetchone()
        if not row:
            ADMIN_BALANCE_TOPUP_WAITING.pop(admin_id, None)
            await message.answer("Пользователь не найден. Операция отменена.")
            return
        old_balance = int(row[0] or 0)
        await db.execute(
            "UPDATE users SET balance_cents = balance_cents + ? WHERE user_id = ?",
            (amount_cents, target_id),
        )
        await db.execute(
            """INSERT INTO wallet_transactions
               (user_id, kind, amount_cents, created_at, description)
               VALUES (?, 'admin_topup', ?, ?, ?)""",
            (target_id, amount_cents, now, f"Пополнение администратором {admin_id}"),
        )
        await db.commit()
        new_balance = old_balance + amount_cents

    ADMIN_BALANCE_TOPUP_WAITING.pop(admin_id, None)
    amount_text = f"{amount_cents / 100:.2f}"
    try:
        await bot.send_message(
            target_id,
            f"💰 Администратор пополнил ваш баланс на <b>{amount_text} USDT</b>.\n"
            f"Текущий баланс: <b>{new_balance / 100:.2f} USDT</b>.",
            parse_mode="HTML",
        )
    except (TelegramForbiddenError, TelegramBadRequest, TelegramNetworkError):
        pass
    await message.answer(
        f"✅ Пользователю <code>{target_id}</code> начислено <b>{amount_text} USDT</b>.\n"
        f"Новый баланс: <b>{new_balance / 100:.2f} USDT</b>.",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(admin_id),
    )


async def start_lasryrace(admin_id: int, period_days: int | None = None) -> tuple[bool, str]:
    if admin_id not in ADMIN_IDS:
        return False, "Нет доступа."
    period_days = TOPUP_CONTEST_PERIOD_DAYS if period_days is None else period_days
    if not 1 <= period_days <= 365:
        return False, "Период должен быть от 1 до 365 дней."
    now = time.time()
    post_at = random_contest_post_time(now)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute("SELECT active FROM topup_contest_state WHERE id = 1") as cursor:
            state = await cursor.fetchone()
        if state and state[0]:
            await db.rollback()
            return False, "LasryRace уже запущен."
        await db.execute(
            "UPDATE topup_contest_state SET period_start = ?, period_end = ?, "
            "next_post_at = ?, next_post_date = ?, active = 1 WHERE id = 1",
            (now, now + period_days * 86400, post_at.timestamp(), post_at.date().isoformat()),
        )
        await db.commit()
    period_end = now + period_days * 86400
    entries = await contest_entries(now, period_end)
    announcement = await format_lasryrace_leaderboard(now, period_end, entries)
    sent = await broadcast_lasryrace(announcement)
    return True, f"{premium_emoji('check')} LasryRace запущен на {period_days} дн. Стартовый анонс отправлен: {sent} пользователям."


async def finish_lasryrace(admin_id: int) -> tuple[bool, str]:
    if admin_id not in ADMIN_IDS:
        return False, "Нет доступа."
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT period_start, active FROM topup_contest_state WHERE id = 1"
        ) as cursor:
            state = await cursor.fetchone()
        if not state or not state[1]:
            await db.rollback()
            return False, "LasryRace сейчас не запущен."
        period_start = float(state[0])
        period_end = time.time()
        await db.execute(
            "UPDATE topup_contest_state SET period_end = ? WHERE id = 1", (period_end,)
        )
        await db.commit()
    await settle_topup_contest(period_start, period_end)
    return True, f"{premium_emoji('check')} LasryRace завершён. Итоги разосланы, призы начислены победителям."


async def show_lasryrace_controls(event: Message | CallbackQuery):
    if event.from_user.id not in ADMIN_IDS:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT period_start, period_end, active FROM topup_contest_state WHERE id = 1"
        ) as cursor:
            state = await cursor.fetchone()
    active = bool(state and state[2])
    if active:
        start_label = datetime.fromtimestamp(state[0]).astimezone().strftime("%d.%m.%Y %H:%M")
        end_label = datetime.fromtimestamp(state[1]).astimezone().strftime("%d.%m.%Y %H:%M")
        rows = await contest_entries(float(state[0]), float(state[1]))
        eligible_cents = sum(int(row[1]) for row in rows)
        status = (
            f"Статус: <b>идёт</b>\nПериод: {start_label} — {end_label}\n"
            f"Участников: <b>{len(rows)}</b> · пополнено: <b>{eligible_cents / 100:.2f} USDT</b> · "
            f"фонд: <b>{eligible_cents * TOPUP_CONTEST_POOL_RATE // 100 / 100:.2f} USDT</b>"
        )
        action = ui_button("cancel", "Завершить и начислить призы", callback_data="lasryrace_finish")
    else:
        status = f"Статус: <b>остановлен</b>\nПериод по умолчанию: {TOPUP_CONTEST_PERIOD_DAYS} дн."
        action = ui_button("check", "Запустить LasryRace", callback_data="lasryrace_start")
    text = (
        f"{premium_emoji('announce')} <b>LasryRace</b>\n\n"
        f"{status}\n"
        f"{premium_emoji('target')} Учитываются пополнения от <b>{TOPUP_CONTEST_MIN_TOPUP_CENTS / 100:.2f} USDT</b>.\n"
        f"{premium_emoji('package')} Призовой фонд — <b>{TOPUP_CONTEST_POOL_RATE}%</b> от таких пополнений.\n"
        f"{premium_emoji('tag')} Распределение: 1 место — 50%, 2 место — 30%, 3 место — 20%.\n"
        "Текущий топ рассылается всем пользователям раз в день в случайное время."
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [action],
        [ui_button("back", "В админку", callback_data="admin_panel")],
    ])
    if isinstance(event, CallbackQuery):
        await event.message.answer(text, parse_mode="HTML", reply_markup=markup)
        await event.answer()
    else:
        await event.answer(text, parse_mode="HTML", reply_markup=markup)


@dp.message(Command("lasryrace"))
async def lasryrace_admin_entry(message: Message):
    await show_lasryrace_controls(message)


@dp.message(F.text == "LasryRace")
async def lasryrace_profile_entry(message: Message):
    if message.from_user.id in ADMIN_IDS:
        await show_lasryrace_controls(message)
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT period_start, period_end, active FROM topup_contest_state WHERE id = 1"
        ) as cursor:
            state = await cursor.fetchone()
    if not state or not state[2]:
        await message.answer(
            f"{premium_emoji('announce')} <b>LasryRace сейчас не идёт.</b>",
            parse_mode="HTML",
        )
        return
    period_start, period_end = float(state[0]), float(state[1])
    rows = await contest_entries(period_start, period_end)
    text = await format_lasryrace_leaderboard(period_start, period_end, rows)
    await message.answer(text, parse_mode="HTML")


@dp.callback_query(F.data == "lasryrace_start")
async def lasryrace_start_callback(callback: CallbackQuery):
    ok, text = await start_lasryrace(callback.from_user.id)
    await callback.message.answer(text, parse_mode="HTML")
    await callback.answer("Запущено" if ok else "Не запущено", show_alert=not ok)
    if ok:
        await show_lasryrace_controls(callback.message)


@dp.callback_query(F.data == "lasryrace_finish")
async def lasryrace_finish_callback(callback: CallbackQuery):
    await callback.answer("Завершаю гонку и начисляю призы…")
    ok, text = await finish_lasryrace(callback.from_user.id)
    await callback.message.answer(text, parse_mode="HTML")
    await show_lasryrace_controls(callback.message)


@dp.message(Command("lasryrace_start"))
async def lasryrace_start_command(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split(maxsplit=1)
    try:
        period_days = int(parts[1]) if len(parts) > 1 else TOPUP_CONTEST_PERIOD_DAYS
    except ValueError:
        await message.answer("Формат: /lasryrace_start или /lasryrace_start 14")
        return
    ok, text = await start_lasryrace(message.from_user.id, period_days)
    await message.answer(text, parse_mode="HTML")


@dp.message(Command("lasryrace_stop"))
async def lasryrace_stop_command(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    _, text = await finish_lasryrace(message.from_user.id)
    await message.answer(text, parse_mode="HTML")


async def category_picker_keyboard(admin_id: int) -> ReplyKeyboardMarkup:
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT c.id, c.name, COUNT(i.id)
               FROM categories c LEFT JOIN items i ON i.category_id = c.id
                 AND (i.status = 'available' OR (i.status = 'reserved' AND i.reserved_until < ?))
               GROUP BY c.id ORDER BY c.name COLLATE NOCASE""",
            (now,),
        ) as cursor:
            categories = await cursor.fetchall()
    rows: list[list[KeyboardButton]] = []
    category_buttons: dict[str, int] = {}
    for category_id, name, count in categories:
        label = f"{name} · {count} шт."
        if label in category_buttons:
            label = f"{label} · {category_id}"
        category_buttons[label] = category_id
        rows.append([reply_button("package", label)])
    if not categories:
        rows.append([reply_button("soon", "Категорий нет")])
    rows.append([reply_button("cancel", "Отменить загрузку")])
    ADMIN_UPLOAD_CATEGORY_BUTTONS[admin_id] = category_buttons
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, input_field_placeholder="Выберите категорию")


@dp.callback_query(F.data == "admin_categories")
async def show_admin_categories(event: Message | CallbackQuery):
    user_id = event.from_user.id
    if user_id not in ADMIN_IDS:
        return
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT c.id, c.name, c.price_cents, c.catalog_type,
                      SUM(CASE WHEN i.status = 'available' OR (i.status = 'reserved' AND i.reserved_until < ?) THEN 1 ELSE 0 END),
                      COUNT(i.id)
               FROM categories c LEFT JOIN items i ON i.category_id = c.id
               GROUP BY c.id ORDER BY c.name COLLATE NOCASE""",
            (now,),
        ) as cursor:
            categories = await cursor.fetchall()

    rate_info = await get_usd_rub_rate()
    rub_per_usd = rate_info[0] if rate_info else None
    lines = [f"{premium_emoji('package')} <b>Категории</b>", ""]
    rows: list[list[KeyboardButton]] = []
    category_buttons: dict[str, int] = {}
    category_type_buttons: dict[str, int] = {}
    for category_id, name, price_cents, catalog_type, available, total in categories:
        price_usdt = Decimal(price_cents or 0) / Decimal("100")
        type_label = "обычные" if catalog_type == "ordinary" else "необычные"
        rub_label = ""
        if rub_per_usd is not None:
            price_rub = int((price_usdt * rub_per_usd).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            rub_label = f" · {price_rub:,} ₽".replace(",", " ")
        lines.append(
            f"• {html.escape(name)} — ${price_usdt:.2f} USDT{rub_label}; "
            f"доступно {available or 0}, всего {total}; тип: {type_label}"
        )
        button_text = f"Цена · {name[:36]}"
        if button_text in category_buttons:
            button_text = f"{button_text} · {category_id}"
        category_buttons[button_text] = category_id
        type_button_text = f"Тип · {name[:36]}"
        if type_button_text in category_type_buttons:
            type_button_text = f"{type_button_text} · {category_id}"
        category_type_buttons[type_button_text] = category_id
        rows.append([reply_button("tag", button_text), reply_button("settings", type_button_text)])
    if not categories:
        lines.append("Категорий пока нет.")
    rows.extend([
        [reply_button("tag", "Создать категорию")],
        [reply_button("back", "Админ"), reply_button("wave", "Главное меню")],
    ])
    ADMIN_CATEGORY_PRICE_BUTTONS[user_id] = category_buttons
    ADMIN_CATEGORY_TYPE_BUTTONS[user_id] = category_type_buttons
    keyboard = ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, input_field_placeholder="Выберите категорию")
    if isinstance(event, CallbackQuery):
        await event.message.answer("\n".join(lines), parse_mode="HTML", reply_markup=keyboard)
        await event.answer()
    else:
        await event.answer("\n".join(lines), parse_mode="HTML", reply_markup=keyboard)


@dp.message(F.text == "Категории")
async def admin_categories_menu_entry(message: Message):
    await show_admin_categories(message)


@dp.message(lambda message: message.from_user and message.text in ADMIN_CATEGORY_TYPE_BUTTONS.get(message.from_user.id, {}))
async def choose_admin_category_type(message: Message):
    admin_id = message.from_user.id
    if admin_id not in ADMIN_IDS:
        return
    category_id = ADMIN_CATEGORY_TYPE_BUTTONS.get(admin_id, {}).get(message.text or "")
    if category_id is None:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT name, catalog_type FROM categories WHERE id = ?", (category_id,)) as cursor:
            category = await cursor.fetchone()
    if not category:
        await message.answer("Категория уже удалена. Обновите список.")
        return
    current_label = "обычные" if category[1] == "ordinary" else "необычные"
    await message.answer(
        f"Выберите тип для категории «{html.escape(category[0])}». Сейчас: <b>{current_label}</b>.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("package", "Обычные аккаунты", callback_data=f"admin_category_type_{category_id}_ordinary")],
            [ui_button("soon", "Необычные аккаунты", callback_data=f"admin_category_type_{category_id}_non_ordinary")],
        ]),
    )


@dp.callback_query(F.data.startswith("admin_category_type_"))
async def set_admin_category_type(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    try:
        payload = callback.data.removeprefix("admin_category_type_")
        if payload.endswith("_non_ordinary"):
            category_id_text, catalog_type = payload.removesuffix("_non_ordinary"), "non_ordinary"
        elif payload.endswith("_ordinary"):
            category_id_text, catalog_type = payload.removesuffix("_ordinary"), "ordinary"
        else:
            raise ValueError
        category_id = int(category_id_text)
    except (ValueError, AttributeError):
        await callback.answer("Некорректная категория.", show_alert=True)
        return
    if catalog_type not in {"ordinary", "non_ordinary"}:
        await callback.answer("Некорректный тип аккаунтов.", show_alert=True)
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)) as cursor:
            exists = await cursor.fetchone()
        if not exists:
            await callback.answer("Категория не найдена.", show_alert=True)
            return
        await db.execute("UPDATE categories SET catalog_type = ? WHERE id = ?", (catalog_type, category_id))
        await db.commit()
    await show_admin_categories(callback)


@dp.callback_query(F.data == "admin_category_add")
@dp.message(F.text == "Создать категорию")
async def begin_category_add(event: Message | CallbackQuery):
    admin_id = event.from_user.id
    if admin_id not in ADMIN_IDS:
        return
    CATEGORY_PRICE_WAITING.pop(admin_id, None)
    CATEGORY_NAME_DRAFTS.pop(admin_id, None)
    CATEGORY_WAITING.add(admin_id)
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [reply_button("cancel", "Отмена")],
    ], resize_keyboard=True)
    prompt = "Отправьте название новой категории (до 40 символов). После этого зададите цену в USDT."
    if isinstance(event, CallbackQuery):
        await event.message.answer(prompt, reply_markup=keyboard)
        await event.answer()
    else:
        await event.answer(prompt, reply_markup=keyboard)


@dp.callback_query(F.data == "admin_category_add_cancel")
async def cancel_category_add(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    CATEGORY_WAITING.discard(callback.from_user.id)
    CATEGORY_NAME_DRAFTS.pop(callback.from_user.id, None)
    CATEGORY_PRICE_WAITING.pop(callback.from_user.id, None)
    await show_admin_categories(callback)


@dp.callback_query(F.data.startswith("admin_category_price_"))
async def begin_category_price_edit(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    category_id = parse_callback_id(callback.data, "admin_category_price_")
    if category_id is None:
        await callback.answer("Некорректная категория.", show_alert=True)
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT name FROM categories WHERE id = ?", (category_id,)) as cursor:
            category = await cursor.fetchone()
    if not category:
        await callback.answer("Категория не найдена.", show_alert=True)
        return
    CATEGORY_WAITING.discard(callback.from_user.id)
    CATEGORY_NAME_DRAFTS.pop(callback.from_user.id, None)
    CATEGORY_PRICE_WAITING[callback.from_user.id] = category_id
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [reply_button("cancel", "Отмена")],
    ], resize_keyboard=True)
    await callback.message.answer(
        f"Отправьте новую цену категории «{html.escape(category[0])}» в USDT. Например: <code>2.50</code>.\n"
        "Цена применится ко всем непроданным товарам этой категории.",
        parse_mode="HTML",
        reply_markup=keyboard,
    )
    await callback.answer()


@dp.message(lambda message: message.from_user and message.text in ADMIN_CATEGORY_PRICE_BUTTONS.get(message.from_user.id, {}))
async def begin_category_price_edit_from_keyboard(message: Message):
    admin_id = message.from_user.id
    category_id = ADMIN_CATEGORY_PRICE_BUTTONS.get(admin_id, {}).get(message.text or "")
    if category_id is None or admin_id not in ADMIN_IDS:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT name FROM categories WHERE id = ?", (category_id,)) as cursor:
            category = await cursor.fetchone()
    if not category:
        await message.answer("Категория уже удалена. Обновите список.")
        await show_admin_categories(message)
        return
    CATEGORY_WAITING.discard(admin_id)
    CATEGORY_NAME_DRAFTS.pop(admin_id, None)
    CATEGORY_PRICE_WAITING[admin_id] = category_id
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [reply_button("cancel", "Отмена")],
    ], resize_keyboard=True)
    await message.answer(
        f"Отправьте новую цену категории «{html.escape(category[0])}» в USDT. Например: <code>2.50</code>.\n"
        "Цена применится ко всем непроданным товарам этой категории.",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


@dp.message(lambda message: message.from_user and message.from_user.id in CATEGORY_WAITING)
async def receive_category_name(message: Message):
    admin_id = message.from_user.id
    if admin_id not in CATEGORY_WAITING:
        return
    name = (message.text or "").strip()
    if name.lower() in {"/cancel", "отмена"}:
        CATEGORY_WAITING.discard(admin_id)
        CATEGORY_NAME_DRAFTS.pop(admin_id, None)
        await message.answer("Создание категории отменено.", reply_markup=main_menu_keyboard(admin_id))
        return
    if not name or len(name) > 40:
        await message.answer("Название должно быть от 1 до 40 символов. Попробуйте ещё раз или отправьте /cancel.")
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT 1 FROM categories WHERE name = ? COLLATE NOCASE", (name,)) as cursor:
            duplicate = await cursor.fetchone()
    if duplicate:
        await message.answer("Категория с таким названием уже есть. Введите другое название.")
        return
    CATEGORY_WAITING.discard(admin_id)
    CATEGORY_NAME_DRAFTS[admin_id] = name
    CATEGORY_PRICE_WAITING[admin_id] = None
    keyboard = ReplyKeyboardMarkup(keyboard=[[reply_button("cancel", "Отмена")]], resize_keyboard=True)
    await message.answer(
        f"Название: <b>{html.escape(name)}</b>\nТеперь отправьте цену категории в USDT. Например: <code>2.50</code>.",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


@dp.message(lambda message: message.from_user and message.from_user.id in CATEGORY_PRICE_WAITING)
async def receive_category_price(message: Message):
    admin_id = message.from_user.id
    if admin_id not in CATEGORY_PRICE_WAITING:
        return
    raw_price = (message.text or "").strip().replace(",", ".")
    if raw_price.lower() in {"/cancel", "отмена"}:
        CATEGORY_PRICE_WAITING.pop(admin_id, None)
        CATEGORY_NAME_DRAFTS.pop(admin_id, None)
        await message.answer("Изменение отменено.", reply_markup=main_menu_keyboard(admin_id))
        return
    try:
        price_usdt = Decimal(raw_price)
        if not price_usdt.is_finite() or price_usdt <= 0:
            raise ValueError
        price_cents = int((price_usdt * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if price_cents <= 0:
            raise ValueError
    except Exception:
        await message.answer("Цена должна быть положительным числом в USDT, например <code>2.50</code>. Отправьте /cancel для отмены.", parse_mode="HTML")
        return

    category_id = CATEGORY_PRICE_WAITING.pop(admin_id)
    catalog_notice = None
    if category_id is None:
        name = CATEGORY_NAME_DRAFTS.pop(admin_id, "").strip()
        if not name:
            await message.answer("Не нашёл название категории. Начните создание заново.")
            return
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "INSERT INTO categories (name, price_cents, created_at) VALUES (?, ?, ?)",
                    (name, price_cents, time.time()),
                )
                await db.commit()
        except sqlite3.IntegrityError:
            await message.answer("Категория с таким названием уже появилась. Начните создание заново.")
            return
        result_text = f"Категория «{html.escape(name)}» создана с ценой <b>${price_usdt:.2f} USDT</b>."
    else:
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT name, price_cents FROM categories WHERE id = ?", (category_id,)) as cursor:
                category = await cursor.fetchone()
            if not category:
                await message.answer("Категория не найдена.")
                return
            await db.execute("UPDATE categories SET price_cents = ? WHERE id = ?", (price_cents, category_id))
            await db.execute(
                """UPDATE items SET price_cents = ? WHERE category_id = ?
                   AND (status = 'available' OR status = 'reserved')""",
                (price_cents, category_id),
            )
            await db.commit()
        old_price_cents = int(category[1] or 0)
        if old_price_cents != price_cents:
            catalog_notice = (
                f"💰 <b>Изменилась цена категории</b>\n"
                f"Категория: <b>{html.escape(category[0])}</b>\n"
                f"Начальная цена: <b>{old_price_cents / 100:.2f} USDT</b>\n"
                f"Новая цена: <b>{price_cents / 100:.2f} USDT</b>"
            )
        result_text = (
            f"Цена категории «{html.escape(category[0])}» изменена на "
            f"<b>${price_usdt:.2f} USDT</b>. Обновлены непроданные товары."
        )

    pending_upload = PENDING_UPLOADS.get(admin_id)
    if pending_upload:
        await message.answer(
            result_text + " Выберите категорию для загрузки архива:",
            parse_mode="HTML",
            reply_markup=await category_picker_keyboard(admin_id),
        )
    else:
        await message.answer(
            result_text + " Теперь можно загрузить ZIP и выбрать эту категорию.",
            parse_mode="HTML",
            reply_markup=ReplyKeyboardMarkup(keyboard=[
                [reply_button("package", "Категории")],
                [reply_button("back", "Админ")],
            ], resize_keyboard=True),
        )
    if catalog_notice:
        await broadcast_catalog_notice(catalog_notice)


@dp.callback_query(F.data.startswith("upload_category_"))
async def finish_zip_upload(callback: CallbackQuery):
    category_id = parse_callback_id(callback.data, "upload_category_")
    await process_zip_for_category(callback.message, callback.from_user.id, category_id, callback)


@dp.message(lambda message: message.from_user and message.text in ADMIN_UPLOAD_CATEGORY_BUTTONS.get(message.from_user.id, {}))
async def finish_zip_upload_from_keyboard(message: Message):
    admin_id = message.from_user.id
    category_id = ADMIN_UPLOAD_CATEGORY_BUTTONS.get(admin_id, {}).get(message.text or "")
    await process_zip_for_category(message, admin_id, category_id)


async def process_single_session_file(
    session_path: Path,
    title_prefix: str,
    price_usdt: Decimal,
    category_id: int,
    progress_message: Message | None = None,
) -> tuple[bool, str | None]:
    creds = extract_session_credentials(session_path)
    if not creds:
        logging.warning("Не удалось прочитать одиночный .session файл %s", session_path.name)
        return False, "Файл повреждён или его формат .session не распознан."
    dc_id, server_address, port, auth_key_bytes = creds
    client = None
    stage = "подключение к Telegram"
    session = None
    try:
        session, client, connection_error = await connect_import_session(
            dc_id, server_address, port, auth_key_bytes, TELEGRAM_API_ID, TELEGRAM_API_HASH
        )
        if not client or not session:
            return False, connection_error or f"Не удалось подключиться к Telegram (DC {dc_id})."
        if progress_message:
            try:
                await progress_message.edit_text(f"{premium_emoji('soon')} <i>Проверяю аккаунт…</i>", parse_mode="HTML")
            except (TelegramBadRequest, TelegramNetworkError):
                pass
        stage = "проверка авторизации"
        if not await asyncio.wait_for(client.is_user_authorized(), timeout=8):
            return False, "Сессия не авторизована или уже отозвана."
        stage = "получение данных аккаунта"
        me = await asyncio.wait_for(client.get_me(), timeout=8)
        stage = "отправка проверочного сообщения в Избранное"
        verified, verify_reason = await asyncio.wait_for(
            verify_account_saved_messages_with_reason(client), timeout=10
        )
        if not verified:
            return False, f"Не удалось отправить сообщение в Избранное: {verify_reason}"
        phone = me.phone or session_path.stem
        encrypted_session = encrypt_string(session.save())
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO items (title, price_cents, encrypted_session, category_id) VALUES (?, ?, ?, ?)",
                (
                    f"{title_prefix.strip()} (+{phone})" if title_prefix.strip() else f"(+{phone})",
                    int(price_usdt * Decimal("100")),
                    encrypted_session,
                    category_id,
                ),
            )
            await db.commit()
        return True, None
    except (asyncio.TimeoutError, TimeoutError):
        reason = f"Истёк таймаут на этапе: {stage}."
        logging.warning("Проверка .session %s: %s", session_path.name, reason)
        return False, reason
    except Exception as error:
        logging.error("Ошибка проверки одиночного .session файла %s: %s", session_path.name, error)
        if client and not client.is_connected():
            reason = f"Не удалось подключиться к Telegram (DC {dc_id}, {server_address}:{port}): {type(error).__name__}: {error}"
        else:
            reason = f"Ошибка на этапе «{stage}»: {type(error).__name__}: {error}"
        return False, reason[:400]
    finally:
        if client and client.is_connected():
            try:
                await asyncio.wait_for(client.disconnect(), timeout=3)
            except Exception:
                pass


async def process_zip_for_category(
    message: Message,
    admin_id: int,
    category_id: int | None,
    callback: CallbackQuery | None = None,
):
    if admin_id not in ADMIN_IDS:
        return
    pending = PENDING_UPLOADS.pop(admin_id, None)
    ADMIN_UPLOAD_CATEGORY_BUTTONS.pop(admin_id, None)
    if category_id is None or not pending:
        if callback:
            await callback.answer("Архив не найден. Отправьте ZIP заново.", show_alert=True)
        else:
            await message.answer("Архив не найден. Отправьте ZIP заново.", reply_markup=main_menu_keyboard(admin_id))
        return

    zip_path = Path(pending["path"])
    title_prefix = ""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT name, price_cents FROM categories WHERE id = ?", (category_id,)) as cursor:
            category = await cursor.fetchone()
    if not category:
        if zip_path.exists():
            zip_path.unlink()
        if callback:
            await callback.answer("Категория не найдена. Отправьте архив заново.", show_alert=True)
        else:
            await message.answer("Категория не найдена. Отправьте архив заново.", reply_markup=main_menu_keyboard(admin_id))
        return

    if callback:
        await callback.answer("Обрабатываю архив…")
    progress_message = await message.answer("Обрабатываю архив…")
    try:
        price_usdt = Decimal(category[1]) / Decimal("100")
        if price_usdt <= 0:
            await message.answer(
                "У этой категории ещё не задана цена. Установите её в разделе «Категории» и загрузите ZIP заново.",
                reply_markup=ReplyKeyboardMarkup(keyboard=[
                    [reply_button("package", "Категории")],
                    [reply_button("back", "Админ")],
                ], resize_keyboard=True),
            )
            if zip_path.exists():
                zip_path.unlink()
            return
        if pending.get("kind") == "session":
            added, rejection_reason = await process_single_session_file(
                zip_path, title_prefix, price_usdt, category_id, progress_message
            )
            tdata_count, session_count = 0, int(added)
        else:
            tdata_count, session_count = await process_zip_archive(
                zip_path, title_prefix, price_usdt, category_id, progress_message
            )
        total = tdata_count + session_count
        if pending.get("kind") == "session":
            upload_details = f"Проверено файлов <code>.session</code>: <b>1</b>\n"
            if total == 0 and rejection_reason:
                upload_details += f"Причина: <b>{html.escape(rejection_reason)}</b>\n"
            upload_title = "Файл .session обработан"
        else:
            upload_details = (
                f"Из <code>tdata</code>: <b>{tdata_count}</b> шт.\n"
                f"Из <code>.session</code>: <b>{session_count}</b> шт.\n"
            )
            upload_title = "Архив обработан"
        result_text = (
            f"{premium_emoji('check')} <b>{upload_title}</b>\n\n"
            f"Категория: <b>{html.escape(category[0])}</b>\n"
            f"{upload_details}"
            f"Цена: <b>${price_usdt:.2f} USDT</b>\n"
            f"Всего добавлено: <b>{total}</b>"
        )
        await message.answer(
            result_text,
            parse_mode="HTML",
            reply_markup=ReplyKeyboardMarkup(keyboard=[
                [reply_button("package", "Категории")],
                [reply_button("shop", "Управление товарами"), reply_button("back", "Админ")],
            ], resize_keyboard=True),
        )
        if total > 0:
            await broadcast_catalog_notice(
                f"✅ <b>Категория пополнена</b>\n"
                f"Категория: <b>{html.escape(category[0])}</b>"
            )
    except Exception as error:
        logging.error("Ошибка распаковки ZIP: %s", error)
        await message.answer(f"{premium_emoji('cancel')} Ошибка при обработке ZIP-архива.", parse_mode="HTML")
    finally:
        if zip_path.exists():
            zip_path.unlink()


@dp.callback_query(F.data == "cancel_zip_upload")
async def cancel_zip_upload(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    pending = PENDING_UPLOADS.pop(callback.from_user.id, None)
    if pending:
        zip_path = Path(str(pending["path"]))
        if zip_path.exists():
            zip_path.unlink()
    await callback.message.edit_text(
        "Загрузка архива отменена.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ui_button("package", "Категории", callback_data="admin_categories")],
            [ui_button("back", "В админку", callback_data="admin_panel")],
        ]),
    )
    await callback.answer()


@dp.message(F.text == "Отменить загрузку")
async def cancel_zip_upload_from_keyboard(message: Message):
    admin_id = message.from_user.id
    if admin_id not in ADMIN_IDS:
        return
    pending = PENDING_UPLOADS.pop(admin_id, None)
    ADMIN_UPLOAD_CATEGORY_BUTTONS.pop(admin_id, None)
    if pending:
        zip_path = Path(str(pending["path"]))
        if zip_path.exists():
            zip_path.unlink()
    await message.answer("Загрузка архива отменена.", reply_markup=main_menu_keyboard(admin_id))

@dp.callback_query(F.data == "admin_broadcast")
@dp.message(F.text == "Рассылка")
async def admin_broadcast_handler(event: Message | CallbackQuery):
    if event.from_user.id not in ADMIN_IDS:
        return

    admin_id = event.from_user.id
    BROADCAST_WAITING.add(admin_id)
    ADMIN_BROADCAST_CONFIRM.discard(admin_id)
    BROADCAST_DRAFTS.pop(admin_id, None)
    kb = ReplyKeyboardMarkup(keyboard=[
        [reply_button("cancel", "Отмена")],
    ], resize_keyboard=True)
    text = (
        f"{premium_emoji('announce')} <b>Новая рассылка</b>\n\n"
        "Отправьте сюда текст новости или сообщение с фото, видео либо документом.\n"
        "Перед отправкой всем бот покажет предпросмотр и попросит подтверждение."
    )
    if isinstance(event, CallbackQuery):
        await event.message.answer(text, parse_mode="HTML", reply_markup=kb)
        await event.answer()
    else:
        await event.answer(text, parse_mode="HTML", reply_markup=kb)

@dp.message(lambda message: message.from_user and message.from_user.id in BROADCAST_WAITING)
async def receive_broadcast_draft(message: Message):
    admin_id = message.from_user.id
    if (message.text or "").strip().lower() in {"отмена", "/cancel"}:
        BROADCAST_WAITING.discard(admin_id)
        await show_admin_panel(message)
        return
    BROADCAST_WAITING.discard(admin_id)
    BROADCAST_DRAFTS[admin_id] = message.message_id
    ADMIN_BROADCAST_CONFIRM.add(admin_id)

    await bot.copy_message(
        chat_id=admin_id,
        from_chat_id=admin_id,
        message_id=message.message_id,
    )
    kb = ReplyKeyboardMarkup(keyboard=[
        [reply_button("check", "Отправить всем")],
        [reply_button("cancel", "Отмена")],
    ], resize_keyboard=True)
    await message.answer(
        f"{premium_emoji('info')} <b>Предпросмотр рассылки</b>\n\nОтправить это сообщение всем пользователям?",
        parse_mode="HTML",
        reply_markup=kb,
    )

@dp.callback_query(F.data == "admin_broadcast_cancel")
@dp.message(F.text == "Отмена")
async def cancel_broadcast_handler(event: Message | CallbackQuery):
    if event.from_user.id not in ADMIN_IDS:
        return

    admin_id = event.from_user.id
    if admin_id not in BROADCAST_WAITING and admin_id not in ADMIN_BROADCAST_CONFIRM:
        return
    BROADCAST_WAITING.discard(admin_id)
    ADMIN_BROADCAST_CONFIRM.discard(admin_id)
    BROADCAST_DRAFTS.pop(admin_id, None)
    if isinstance(event, CallbackQuery):
        await event.message.answer("Рассылка отменена.", reply_markup=main_menu_keyboard(admin_id))
        await event.answer()
    else:
        await event.answer("Рассылка отменена.", reply_markup=main_menu_keyboard(admin_id))

@dp.callback_query(F.data == "admin_broadcast_send")
@dp.message(F.text == "Отправить всем")
async def send_broadcast_handler(event: Message | CallbackQuery):
    if event.from_user.id not in ADMIN_IDS:
        return

    admin_id = event.from_user.id
    if isinstance(event, Message) and admin_id not in ADMIN_BROADCAST_CONFIRM:
        return
    message_id = BROADCAST_DRAFTS.pop(admin_id, None)
    if message_id is None:
        if isinstance(event, CallbackQuery):
            await event.answer("Черновик не найден. Создайте рассылку заново.", show_alert=True)
        else:
            await event.answer("Черновик не найден. Создайте рассылку заново.")
        return

    BROADCAST_WAITING.discard(admin_id)
    ADMIN_BROADCAST_CONFIRM.discard(admin_id)
    if isinstance(event, CallbackQuery):
        await event.answer("Запускаю рассылку…")
        progress_message = await event.message.answer(
            f"{premium_emoji('announce')} Рассылка: 0 из …",
            parse_mode="HTML",
        )
    else:
        progress_message = await event.answer("Запускаю рассылку…")

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT user_id FROM users UNION SELECT user_id FROM orders WHERE user_id != ?",
            (admin_id,),
        ) as cursor:
            recipients = [row[0] for row in await cursor.fetchall() if row[0] != admin_id]

    sent = 0
    failed = 0
    total = len(recipients)
    await progress_message.edit_text(f"{premium_emoji('announce')} Рассылка: 0 из {total}…", parse_mode="HTML")
    for index, user_id in enumerate(recipients, start=1):
        try:
            await bot.copy_message(
                chat_id=user_id,
                from_chat_id=admin_id,
                message_id=message_id,
            )
            sent += 1
        except Exception as error:
            failed += 1
            logging.info("Не удалось отправить рассылку пользователю %s: %s", user_id, error)

        if index % 50 == 0:
            try:
                await progress_message.edit_text(
                    f"{premium_emoji('announce')} Рассылка: {index} из {total}…",
                    parse_mode="HTML",
                )
            except TelegramBadRequest:
                pass
        await asyncio.sleep(0.05)

    result_text = (
        f"{premium_emoji('check')} <b>Рассылка завершена</b>\n\n"
        f"Доставлено: <b>{sent}</b>\n"
        f"Не доставлено: <b>{failed}</b>\n"
        f"Всего получателей: <b>{total}</b>"
    )
    if isinstance(event, CallbackQuery):
        await event.message.answer(result_text, parse_mode="HTML", reply_markup=main_menu_keyboard(admin_id))
    else:
        await event.answer(result_text, parse_mode="HTML", reply_markup=main_menu_keyboard(admin_id))

async def wallet_topup_payment_stats(now: float) -> dict[str, int]:
    """Summarize pending wallet invoices by live provider state, not DB age alone."""
    result = {"active": 0, "expired": 0, "review": 0, "paid_waiting": 0}
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT id, invoice_id, created_at, payment_provider, provider_invoice_id
               FROM wallet_topups WHERE status = 'pending'"""
        ) as cursor:
            pending = await cursor.fetchall()

    crypto_ids = [
        str(row[4]) for row in pending
        if row[3] == "crypto_pay" and row[4]
    ]
    crypto_invoices: dict[str, dict] = {}
    if crypto_ids:
        try:
            response = await asyncio.wait_for(
                crypto_pay_api("getInvoices", {"invoice_ids": ",".join(crypto_ids)}),
                timeout=5,
            )
        except (asyncio.TimeoutError, aiohttp.ClientError):
            response = None
        crypto_items = response.get("items", []) if isinstance(response, dict) else response
        if isinstance(crypto_items, list):
            crypto_invoices = {
                str(invoice.get("invoice_id")): invoice
                for invoice in crypto_items if isinstance(invoice, dict)
            }

    provider_semaphore = asyncio.Semaphore(5)

    async def fetch_provider_state(row) -> tuple[int, str]:
        topup_id, invoice_id, _, provider, provider_id = row
        try:
            async with provider_semaphore:
                if provider == "crystalpay":
                    invoice = await asyncio.wait_for(
                        crystalpay_api("info", {"id": provider_id or invoice_id}), timeout=5
                    )
                    state = invoice.get("state", "") if invoice else ""
                elif provider == "xrocket":
                    invoice = await asyncio.wait_for(check_xrocket_invoice(str(invoice_id)), timeout=5)
                    state = invoice.get("status", "") if invoice else ""
                elif provider == "platega_sbp":
                    invoice = await asyncio.wait_for(
                        check_platega_payment(str(provider_id or invoice_id)), timeout=5
                    )
                    state = invoice.get("status", "") if invoice else ""
                else:
                    return topup_id, ""
            return topup_id, str(state).lower()
        except (asyncio.TimeoutError, aiohttp.ClientError):
            return topup_id, ""

    provider_states = dict(await asyncio.gather(*(
        fetch_provider_state(row)
        for row in pending
        if row[3] in {"crystalpay", "xrocket", "platega_sbp"}
    )))

    for topup_id, invoice_id, created_at, provider, provider_id in pending:
        if provider == "telegram_stars":
            # Stars invoices have no configured expiration; successful_payment changes DB status.
            result["active"] += 1
            continue

        if provider == "crypto_pay":
            invoice = crypto_invoices.get(str(provider_id))
            state = str(invoice.get("status", "")).lower() if invoice else ""
        elif provider in {"crystalpay", "xrocket", "platega_sbp"}:
            state = provider_states.get(topup_id, "")
        else:
            invoice = None
            state = ""

        if state in {"paid", "payed", "confirmed"}:
            result["paid_waiting"] += 1
        elif state in {"expired", "cancelled", "canceled", "failed", "rejected"}:
            result["expired"] += 1
        elif state in {"active", "pending", "processing"}:
            result["active"] += 1
        elif state in {"created", "notpayed"} and provider == "crystalpay":
            # CrystalPay invoices are created with a 15-minute lifetime.
            if now - float(created_at or 0) <= 15 * 60:
                result["active"] += 1
            else:
                result["expired"] += 1
        else:
            # Provider unavailable or unknown status: keep it visible for manual reconciliation.
            result["review"] += 1

    return result


@dp.callback_query(F.data == "admin_stats")
@dp.message(F.text == "Статистика")
@dp.message(F.text == "Обновить статистику")
async def admin_stats_handler(event: Message | CallbackQuery):
    if event.from_user.id not in ADMIN_IDS:
        return

    now = time.time()
    today_start = datetime.now().astimezone().replace(
        hour=0, minute=0, second=0, microsecond=0
    ).timestamp()
    week_start = now - 7 * 24 * 60 * 60
    month_start = now - 30 * 24 * 60 * 60

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """SELECT o.id, o.user_id, o.item_id, o.status, o.created_at,
                      o.payment_provider, o.payment_amount, o.payment_currency,
                      o.price_usdt, i.price_cents, i.title
               FROM orders o LEFT JOIN items i ON i.id = o.item_id
               ORDER BY o.created_at DESC"""
        ) as c:
            orders = await c.fetchall()
        async with db.execute("SELECT status, price_cents FROM items") as c:
            inventory = await c.fetchall()
        async with db.execute("SELECT user_id, first_seen, balance_cents FROM users") as c:
            users = await c.fetchall()
        async with db.execute(
            """SELECT COALESCE(SUM(CASE WHEN status = 'paid' THEN amount_cents ELSE 0 END), 0)
               FROM wallet_topups"""
        ) as c:
            wallet_topup_stats = await c.fetchone()

    wallet_topup_payment_summary = await wallet_topup_payment_stats(now)

    def order_usdt(order) -> Decimal:
        if order[8] is not None:
            return Decimal(str(order[8]))
        currency = (order[7] or "").upper()
        if currency == "USDT" and order[6] is not None:
            return Decimal(str(order[6]))
        return Decimal(order[9] or 0) / Decimal("100")

    charged_statuses = {"paid", "conflict_paid"}
    status_counts: dict[str, int] = {}
    period_stats = {
        "Сегодня": {"orders": 0, "sales": 0, "revenue": Decimal("0")},
        "7 дней": {"orders": 0, "sales": 0, "revenue": Decimal("0")},
        "30 дней": {"orders": 0, "sales": 0, "revenue": Decimal("0")},
        "Всё время": {"orders": 0, "sales": 0, "revenue": Decimal("0")},
    }
    provider_stats: dict[str, dict[str, object]] = {}
    product_stats: dict[str, dict[str, object]] = {}
    buyer_stats: dict[int, dict[str, object]] = {}
    daily_sales: dict[object, int] = {}

    for order in orders:
        order_id, user_id, item_id, status, created_at, provider = order[:6]
        status_counts[status] = status_counts.get(status, 0) + 1
        timestamp = float(created_at or 0)
        amount_usdt = order_usdt(order)
        is_sale = status == "paid"
        is_charged = status in charged_statuses
        for period_name, start in (
            ("Сегодня", today_start),
            ("7 дней", week_start),
            ("30 дней", month_start),
            ("Всё время", 0),
        ):
            if timestamp >= start:
                stats = period_stats[period_name]
                stats["orders"] += 1
                if is_sale:
                    stats["sales"] += 1
                if is_charged:
                    stats["revenue"] += amount_usdt

        if is_charged:
            provider_key = provider or "xrocket"
            provider_row = provider_stats.setdefault(
                provider_key, {"count": 0, "revenue": Decimal("0")}
            )
            provider_row["count"] += 1
            provider_row["revenue"] += amount_usdt

        if is_sale:
            title = order[10] or f"Удалённый товар #{item_id}"
            product_row = product_stats.setdefault(
                title, {"count": 0, "revenue": Decimal("0")}
            )
            product_row["count"] += 1
            product_row["revenue"] += amount_usdt
            buyer_row = buyer_stats.setdefault(
                user_id, {"count": 0, "revenue": Decimal("0")}
            )
            buyer_row["count"] += 1
            buyer_row["revenue"] += amount_usdt
            day = datetime.fromtimestamp(timestamp).astimezone().date()
            daily_sales[day] = daily_sales.get(day, 0) + 1

    inventory_counts = {"available": 0, "reserved": 0, "sold": 0}
    inventory_value = Decimal("0")
    for item_status, price_cents in inventory:
        inventory_counts[item_status] = inventory_counts.get(item_status, 0) + 1
        if item_status in {"available", "reserved"}:
            inventory_value += Decimal(price_cents or 0) / Decimal("100")

    user_ids = {row[0] for row in users}
    paid_customers = len(buyer_stats)
    repeat_customers = sum(data["count"] > 1 for data in buyer_stats.values())
    registered_last_7d = sum(float(row[1] or 0) >= week_start for row in users)
    registered_last_30d = sum(float(row[1] or 0) >= month_start for row in users)
    wallet_liability_cents = sum(int(row[2] or 0) for row in users)
    wallet_topups_paid_cents = int(wallet_topup_stats[0] or 0)
    wallet_topups_active = wallet_topup_payment_summary["active"]
    wallet_topups_expired = wallet_topup_payment_summary["expired"]
    wallet_topups_review = wallet_topup_payment_summary["review"]
    wallet_topups_paid_waiting = wallet_topup_payment_summary["paid_waiting"]

    status_labels = {
        "paid": "оплачен",
        "pending": "ожидает оплаты",
        "conflict_paid": "оплачен, нужен разбор",
        "cancelled": "отменён",
        "failed": "ошибка",
    }
    provider_labels = {
        "xrocket": "xRocket / USDT",
        "balance": "Баланс магазина",
    }
    lines = [
        f"{premium_emoji('chart')} <b>Расширенная статистика</b>",
        f"<i>Обновлено: {datetime.now().astimezone().strftime('%d.%m.%Y %H:%M')}</i>",
        "",
        "<b>Заказы и выручка</b>",
    ]
    for period_name, stats in period_stats.items():
        lines.append(
            f"• {period_name}: {stats['orders']} заказов, {stats['sales']} покупок, "
            f"{stats['revenue']:.2f} USDT"
        )
    today = datetime.now().astimezone().date()
    trend_days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    max_daily_sales = max((daily_sales.get(day, 0) for day in trend_days), default=0)
    lines.extend(["", "<b>Продажи по дням · 7 дней</b>"])
    for day in trend_days:
        sales_count = daily_sales.get(day, 0)
        bar_length = round(sales_count * 8 / max_daily_sales) if max_daily_sales else 0
        bar = "▰" * bar_length or "·"
        lines.append(f"• {day.strftime('%d.%m')}: {bar} {sales_count}")
    lines.extend(["", "<b>Статусы заказов</b>"])
    for status, count in sorted(status_counts.items()):
        lines.append(f"• {html.escape(status_labels.get(status, status))}: {count}")
    if not status_counts:
        lines.append("• Заказов пока нет")

    lines.extend(["", "<b>Оплаты по способам</b>"])
    if provider_stats:
        for provider, stats in sorted(provider_stats.items()):
            label = provider_labels.get(provider, provider)
            lines.append(
                f"• {html.escape(label)}: {stats['count']} платежей · {stats['revenue']:.2f} USDT"
            )
    else:
        lines.append("• Подтверждённых оплат пока нет")

    lines.extend([
        "",
        "<b>Товары</b>",
        f"• В наличии: {inventory_counts.get('available', 0)}",
        f"• В резерве: {inventory_counts.get('reserved', 0)}",
        f"• Продано: {inventory_counts.get('sold', 0)}",
        f"• Стоимость доступного запаса: {inventory_value:.2f} USDT",
        f"• Балансы клиентов: {wallet_liability_cents / 100:.2f} USDT",
        f"• Пополнено на баланс: {wallet_topups_paid_cents / 100:.2f} USDT",
        f"• Счетов ожидают оплаты: {wallet_topups_active}",
        f"• Истекли: {wallet_topups_expired} · требуют сверки: {wallet_topups_review} · оплачены, ждут зачисления: {wallet_topups_paid_waiting}",
        "",
        "<b>Покупатели</b>",
        f"• Зарегистрировано: {len(user_ids)} · новых за 7 дней: {registered_last_7d} · за 30 дней: {registered_last_30d}",
        f"• Покупали: {paid_customers} · повторные покупатели: {repeat_customers}",
    ])

    top_products = sorted(product_stats.items(), key=lambda row: (-row[1]["count"], -row[1]["revenue"]))[:5]
    lines.extend(["", "<b>Топ товаров</b>"])
    if top_products:
        for title, stats in top_products:
            lines.append(
                f"• {html.escape(title)} — {stats['count']} шт. · {stats['revenue']:.2f} USDT"
            )
    else:
        lines.append("• Продаж пока нет")

    top_buyers = sorted(buyer_stats.items(), key=lambda row: (-row[1]["count"], -row[1]["revenue"]))[:5]
    lines.extend(["", "<b>Самые активные покупатели</b>"])
    if top_buyers:
        for user_id, stats in top_buyers:
            lines.append(
                f"• <code>{user_id}</code> — {stats['count']} покупок · {stats['revenue']:.2f} USDT"
            )
    else:
        lines.append("• Покупателей пока нет")

    recent_orders = orders[:8]
    lines.extend(["", "<b>Последние заказы</b>"])
    if recent_orders:
        for order in recent_orders:
            order_id, user_id, _, status, created_at = order[:5]
            date_text = datetime.fromtimestamp(float(created_at or 0)).astimezone().strftime("%d.%m %H:%M")
            amount = order_usdt(order)
            lines.append(
                f"• #{order_id} · <code>{user_id}</code> · {date_text} · "
                f"{amount:.2f} USDT · {html.escape(status_labels.get(status, status))}"
            )
    else:
        lines.append("• Заказов пока нет")

    text = "\n".join(lines)

    kb = ReplyKeyboardMarkup(keyboard=[
        [reply_button("refresh", "Обновить статистику")],
        [reply_button("back", "Админ"), reply_button("wave", "Главное меню")],
    ], resize_keyboard=True, input_field_placeholder="Статистика магазина")
    if isinstance(event, CallbackQuery):
        await event.message.answer(text, parse_mode="HTML", reply_markup=kb)
        await event.answer()
    else:
        await event.answer(text, parse_mode="HTML", reply_markup=kb)

@dp.callback_query(F.data == "admin_items")
@dp.message(F.text == "Управление товарами")
@dp.message(F.text == "Обновить список товаров")
async def admin_items_handler(event: Message | CallbackQuery):
    admin_id = event.from_user.id
    if admin_id not in ADMIN_IDS:
        return

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT id, title, price_cents FROM items WHERE status = 'available' LIMIT 20") as c:
            items = await c.fetchall()

    item_buttons: dict[str, int] = {}
    rows: list[list[KeyboardButton]] = []
    for item_id, title, price_cents in items:
        label = product_button_label(title, price_cents, mask_number=False)
        label = f"Удалить · {label}"
        if label in item_buttons:
            label = f"{label[:54]} · {item_id}"
        item_buttons[label] = item_id
        rows.append([reply_button("trash", label)])
    rows.extend([
        [reply_button("refresh", "Обновить список товаров")],
        [reply_button("back", "Админ"), reply_button("wave", "Главное меню")],
    ])
    ADMIN_ITEM_DELETE_BUTTONS[admin_id] = item_buttons
    keyboard = ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, input_field_placeholder="Управление товарами")
    if items:
        text = (
            f"{premium_emoji('package')} <b>Товары в наличии</b>\n\n"
            "Нажмите кнопку товара, чтобы удалить его. Показаны первые 20 позиций."
        )
    else:
        text = (
            f"{premium_emoji('package')} <b>Список товаров пуст</b>\n\n"
            "Сначала задайте цену категории, затем загрузите ZIP и выберите её."
        )
    if isinstance(event, CallbackQuery):
        await event.message.answer(text, parse_mode="HTML", reply_markup=keyboard)
        await event.answer()
    else:
        await event.answer(text, parse_mode="HTML", reply_markup=keyboard)


@dp.message(lambda message: message.from_user and message.text in ADMIN_ITEM_DELETE_BUTTONS.get(message.from_user.id, {}))
async def delete_item_from_keyboard(message: Message):
    admin_id = message.from_user.id
    if admin_id not in ADMIN_IDS:
        return
    item_id = ADMIN_ITEM_DELETE_BUTTONS.get(admin_id, {}).get(message.text or "")
    if item_id is None:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM items WHERE id = ? AND status = 'available'", (item_id,))
        await db.commit()
    await message.answer("Товар удалён, если он ещё был в наличии.")
    await admin_items_handler(message)

@dp.callback_query(F.data.startswith("delitem_"))
async def delete_item_handler(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return

    item_id = parse_callback_id(callback.data, "delitem_")
    if item_id:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM items WHERE id = ?", (item_id,))
            await db.commit()
        await admin_items_handler(callback)

@dp.callback_query(F.data == "admin_zip_info")
@dp.message(F.text == "Как загрузить ZIP")
async def admin_zip_info_handler(event: Message | CallbackQuery):
    if event.from_user.id not in ADMIN_IDS:
        return

    text = (
        f"{premium_emoji('download')} <b>Загрузка товаров</b>\n\n"
        "<b>1.</b> Можно отправить одиночный файл <code>.session</code> или ZIP-архив. В ZIP допускаются папки <code>tdata</code> "
        "или файлы <code>.session</code> / <code>.json</code>. "
        "Для аккаунтов с 2FA можно добавить пароль в JSON-поле <code>twofa_password</code> или отдельным файлом <code>2fa.txt</code> "
        "(для одного аккаунта) / <code>&lt;номер&gt;_2fa.txt</code> (для нескольких). Пароль сохраняется зашифрованным и не выдаётся в ZIP.\n\n"
        "<b>2.</b> Задайте цену в разделе «Категории». Она применяется ко всем товарам категории.\n\n"
        "<b>3.</b> Прикрепите файл или ZIP без подписи либо с подписью и выберите категорию. Названия и цена берутся из категории; "
        "аккаунты будут различаться замаскированными номерами."
    )
    kb = ReplyKeyboardMarkup(keyboard=[
        [reply_button("package", "Категории"), reply_button("back", "Админ")],
        [reply_button("wave", "Главное меню")],
    ], resize_keyboard=True)
    if isinstance(event, CallbackQuery):
        await event.message.answer(text, parse_mode="HTML", reply_markup=kb)
        await event.answer()
    else:
        await event.answer(text, parse_mode="HTML", reply_markup=kb)

@dp.message(lambda message: (
    message.from_user
    and message.chat.type == "private"
    and message.from_user.id in SESSION_CONVERSION_WAITING
    and message.document
))
async def handle_session_conversion_upload(message: Message):
    user_id = message.from_user.id
    direction = SESSION_CONVERSION_WAITING.get(user_id)
    doc = message.document
    file_name = (doc.file_name or "").lower()
    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        await message.answer("Файл больше 20 МБ. Отправь файл меньшего размера.")
        return
    if direction in {"session_to_tdata", "logout_session"} and not file_name.endswith(".session"):
        await message.answer("Для этого направления нужен файл <code>.session</code>.", parse_mode="HTML")
        return
    if direction == "tdata_to_session" and not file_name.endswith(".zip"):
        await message.answer("Для этого направления нужен ZIP-архив с папкой <code>tdata</code>.", parse_mode="HTML")
        return
    if not TELEGRAM_API_ID or not TELEGRAM_API_HASH:
        SESSION_CONVERSION_WAITING.pop(user_id, None)
        await message.answer("Конвертер не настроен. Напиши в поддержку.")
        return
    if direction != "logout_session" and not OPENTELE_AVAILABLE:
        SESSION_CONVERSION_WAITING.pop(user_id, None)
        await message.answer("Конвертация .session ↔ tdata недоступна: не установлена библиотека opentele2.")
        return

    SESSION_CONVERSION_WAITING.pop(user_id, None)
    temp_dir = Path(tempfile.mkdtemp(prefix="lasry_conversion_"))
    input_path = temp_dir / ("input.session" if direction in {"session_to_tdata", "logout_session"} else "input.zip")
    status = await message.answer(f"{premium_emoji('soon')} <i>Проверяю и конвертирую файл…</i>", parse_mode="HTML")
    client = None
    try:
        await bot.download(doc, destination=input_path)
        if direction in {"session_to_tdata", "logout_session"}:
            credentials = extract_session_credentials(input_path)
            if not credentials:
                raise ValueError("Не удалось прочитать .session")
            dc_id, server_address, port, auth_key_bytes = credentials
            if not await user_owns_session_key(user_id, auth_key_bytes):
                await status.edit_text("Этот файл не совпадает с аккаунтом из ваших оплаченных заказов.")
                return
            session = StringSession()
            session.set_dc(dc_id, server_address, port)
            session.auth_key = AuthKey(auth_key_bytes)
            client_class = TelegramClient if direction == "logout_session" else OpenTeleTelegramClient
            client = client_class(session, TELEGRAM_API_ID, TELEGRAM_API_HASH)
            await client.connect()
            if not await client.is_user_authorized():
                raise ValueError("Сессия недействительна")
            if direction == "logout_session":
                await client.log_out()
                await status.edit_text(
                    f"{premium_emoji('check')} <b>Выход выполнен</b>\n\n"
                    "Эта авторизация отозвана в Telegram. Все копии данной сессии больше не работают. "
                    "Другие устройства аккаунта не затронуты.",
                    parse_mode="HTML",
                )
                return
            desktop = await TDesktop.FromTelethon(client, flag=UseCurrentSession)
            tdata_dir = temp_dir / "tdata"
            tdata_dir.mkdir()
            if not desktop.SaveTData(str(tdata_dir)):
                raise ValueError("Не удалось сохранить tdata")
            output_path = temp_dir / "converted_tdata.zip"
            with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for path in tdata_dir.rglob("*"):
                    if path.is_file():
                        archive.write(path, arcname=(Path("tdata") / path.relative_to(tdata_dir)).as_posix())
            output_name = "converted_tdata.zip"
            caption = "Готово: архив tdata. Храни его как пароль от аккаунта."
        else:
            extracted_root = temp_dir / "unpacked"
            extracted_root.mkdir()
            tdata_dir = safe_extract_tdata_zip(input_path, extracted_root)
            if not tdata_dir:
                raise ValueError("В архиве нет папки tdata")
            desktop = TDesktop(str(tdata_dir))
            if not desktop.isLoaded():
                raise ValueError("Не удалось открыть tdata")
            client = await desktop.ToTelethon(session=StringSession(), flag=UseCurrentSession)
            auth_key = client.session.auth_key
            auth_key_bytes = auth_key.key if auth_key else b""
            if not auth_key_bytes or not await user_owns_session_key(user_id, auth_key_bytes):
                await status.edit_text("Этот tdata не совпадает с аккаунтом из ваших оплаченных заказов.")
                return
            await client.connect()
            if not await client.is_user_authorized():
                raise ValueError("Сессия недействительна")
            output_base = temp_dir / "converted_session"
            sqlite_session = SQLiteSession(str(output_base))
            try:
                source_session = client.session
                sqlite_session.set_dc(source_session.dc_id, source_session.server_address, source_session.port)
                sqlite_session.auth_key = source_session.auth_key
                sqlite_session.save()
            finally:
                sqlite_session.close()
            output_path = output_base.with_suffix(".session")
            output_name = "converted.session"
            caption = "Готово: файл .session. Храни его как пароль от аккаунта."

        await status.edit_text(f"{premium_emoji('check')} <b>Конвертация завершена</b>", parse_mode="HTML")
        await message.answer_document(FSInputFile(output_path, filename=output_name), caption=caption)
    except Exception as error:
        logging.warning("Не удалось преобразовать сессию для пользователя %s: %s", user_id, type(error).__name__)
        await status.edit_text(
            f"{premium_emoji('cancel')} Не удалось преобразовать файл. Проверь формат и активность сессии.",
            parse_mode="HTML",
        )
    finally:
        try:
            if client and client.is_connected():
                await client.disconnect()
        except Exception as error:
            logging.warning("Не удалось отключить клиент конвертера: %s", type(error).__name__)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


@dp.message(lambda message: (
    message.from_user
    and message.from_user.id in SESSION_CONVERSION_WAITING
    and (message.text or "").strip().lower() in {"отмена", "/cancel"}
))
async def cancel_session_conversion(message: Message):
    SESSION_CONVERSION_WAITING.pop(message.from_user.id, None)
    await message.answer("Конвертация отменена.", reply_markup=main_menu_keyboard(message.from_user.id))


# Приём ZIP-архивов и одиночных .session файлов от администратора
@dp.message(lambda message: message.document and message.from_user and message.from_user.id in ADMIN_IDS)
async def handle_zip_upload(message: Message):
    doc = message.document
    file_name = (doc.file_name or "").lower()
    if not file_name.endswith((".zip", ".session")):
        await message.answer(
            f"{premium_emoji('cancel')} Отправьте <code>.zip</code> или одиночный файл <code>.session</code>.",
            parse_mode="HTML",
        )
        return

    title_prefix = ""
    is_session_file = file_name.endswith(".session")
    suffix = ".session" if is_session_file else ".zip"
    item_label = "файл" if is_session_file else "архив"
    status_msg = await message.answer(
        f"{premium_emoji('soon')} <i>Скачиваю {item_label}…</i>",
        parse_mode="HTML",
    )

    temp_file = Path(tempfile.mktemp(suffix=suffix))
    try:
        await bot.download(doc, destination=temp_file)
        previous = PENDING_UPLOADS.pop(message.from_user.id, None)
        if previous:
            old_path = Path(str(previous["path"]))
            if old_path.exists():
                old_path.unlink()
        PENDING_UPLOADS[message.from_user.id] = {
            "path": str(temp_file),
            "title": "",
            "kind": "session" if is_session_file else "zip",
        }
        await status_msg.edit_text(
            f"{premium_emoji('package')} <b>{'Файл .session скачан' if is_session_file else 'Архив скачан'}</b>",
            parse_mode="HTML",
        )
        await message.answer(
            "Выберите категорию — её название и цена будут применены к аккаунту:" if is_session_file else
            "Выберите категорию — её название и цена будут применены к аккаунтам:",
            reply_markup=await category_picker_keyboard(message.from_user.id),
        )
    except Exception as e:
        logging.error("Ошибка приёма загружаемого файла: %s", e)
        await status_msg.edit_text(f"{premium_emoji('cancel')} Не удалось принять файл.", parse_mode="HTML")
        if temp_file.exists():
            temp_file.unlink()


@dp.message(Command("cancel"))
async def cancel_current_action(message: Message):
    user_id = message.from_user.id
    CATEGORY_WAITING.discard(user_id)
    CATEGORY_PRICE_WAITING.pop(user_id, None)
    CATEGORY_NAME_DRAFTS.pop(user_id, None)
    BROADCAST_WAITING.discard(user_id)
    ADMIN_BROADCAST_CONFIRM.discard(user_id)
    BROADCAST_DRAFTS.pop(user_id, None)
    SESSION_CONVERSION_WAITING.pop(user_id, None)
    pending = PENDING_UPLOADS.pop(user_id, None)
    ADMIN_UPLOAD_CATEGORY_BUTTONS.pop(user_id, None)
    if pending:
        zip_path = Path(str(pending.get("path", "")))
        if zip_path.exists():
            zip_path.unlink()
    await message.answer("Текущее действие отменено.", reply_markup=main_menu_keyboard(user_id))

# =====================================================================
# 7. ЗАПУСК БОТА
# =====================================================================
async def shutdown_app():
    global HTTP_SESSION
    if HTTP_SESSION and not HTTP_SESSION.closed:
        await HTTP_SESSION.close()

async def main():
    global BOT_USERNAME, USD_RUB_RATE_REFRESH_TASK
    if os.name == "posix":
        os.umask(0o077)

    IMPORT_BASE_DIR.mkdir(parents=True, exist_ok=True)
    await init_db()
    logging.basicConfig(level=logging.INFO)
    USD_RUB_RATE_REFRESH_TASK = asyncio.create_task(get_usd_rub_rate())
    await load_custom_emoji_pack()
    bot_identity = await bot.get_me()
    BOT_USERNAME = bot_identity.username
    commands = bot_commands()
    await bot.set_my_commands(commands)
    admin_commands = commands + [
        BotCommand(command="admin", description="Открыть панель управления"),
        BotCommand(command="lasryrace", description="Управление LasryRace"),
        BotCommand(command="lasryrace_start", description="Запустить LasryRace на N дней"),
        BotCommand(command="lasryrace_stop", description="Завершить LasryRace и начислить призы"),
    ]
    for admin_id in ADMIN_IDS:
        try:
            await bot.set_my_commands(
                admin_commands,
                scope=BotCommandScopeChat(chat_id=admin_id),
            )
        except Exception as error:
            logging.warning("Не удалось настроить меню команд администратора %s: %s", admin_id, type(error).__name__)
    asyncio.create_task(reservation_cleanup_loop())
    asyncio.create_task(topup_contest_loop())
    asyncio.create_task(daily_catalog_account_check_loop())
    print("Бот с клавиатурным управлением запущен...")
    try:
        await dp.start_polling(bot)
    finally:
        await shutdown_app()

if __name__ == "__main__":
    asyncio.run(main())
