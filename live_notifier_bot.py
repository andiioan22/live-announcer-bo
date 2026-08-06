"""
Discord live notifier — Chaturbate (funcțional) + hook OnlyFans.

Trimite în canalul tău din Discord:
    🟢 Nume is live on CB     (când intră live pe Chaturbate)
    🔴 Nume off CB            (când iese)
    🟢 Nume is live on OF     (când decidem metoda pt OnlyFans)
    🔴 Nume off OF

Instalare:
    pip install "discord.py>=2.3" aiohttp python-dotenv

Configurare:
    Creezi un fișier numit  .env  în același folder cu scriptul, cu conținutul:
        DISCORD_TOKEN=tokenul_botului_aici
        CHANNEL_ID=123456789012345678

Rulare:
    python live_notifier_bot.py
"""

import os
import sys
import discord
import aiohttp
from discord.ext import tasks
from dotenv import load_dotenv

load_dotenv()  # citește fișierul .env din același folder

# ---------------- CONFIG ----------------
DISCORD_TOKEN = os.environ.get("DISCORD_TOKEN")
CHANNEL_ID = os.environ.get("CHANNEL_ID")
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "60"))  # interval verificare

if not DISCORD_TOKEN or not CHANNEL_ID:
    sys.exit("Lipsește DISCORD_TOKEN sau CHANNEL_ID. Completează fișierul .env și reîncearcă.")
CHANNEL_ID = int(CHANNEL_ID)

# username pe platformă -> nume afișat în Discord
CB_MODELS = {
    "haleystonee": "Haley Stone",
    "emilyyscottt": "Emily Scott",
    "sophiastellar": "Sophia Stellar",
}

# OF: rămâne gol până alegem metoda (vezi discuția din chat)
OF_MODELS = {
    # "username_of_1": "Nume1",
}

# Ce statusuri CB înseamnă "live". "away" = e online dar plecat de la cam.
CB_ONLINE_STATUSES = {"public", "away", "private", "hidden", "password protected", "group"}

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; live-notifier/1.0)"}

# La pornire, afișează în consolă statusul curent al tuturor (1=da, 0=nu).
STARTUP_SUMMARY = os.environ.get("STARTUP_SUMMARY", "1") == "1"

# ---------------- STATE ----------------
# (platforma, username) -> True(live) / False(offline) / lipsă(neinițializat)
state: dict[tuple[str, str], bool] = {}
started = False  # devine True după prima verificare

intents = discord.Intents.default()
client = discord.Client(intents=intents)


async def check_cb(session: aiohttp.ClientSession, username: str):
    """True=live, False=offline, None=necunoscut (nu schimbăm starea)."""
    url = f"https://chaturbate.com/api/biocontext/{username}/"
    try:
        async with session.get(url, headers=HEADERS, timeout=15) as r:
            if r.status != 200:
                print(f"[CB] {username}: HTTP {r.status} -> necunoscut")
                return None
            data = await r.json(content_type=None)
    except Exception as e:
        print(f"[CB] {username}: eroare cerere ({e}) -> necunoscut")
        return None
    status = (data.get("room_status") or "").lower()
    live = status in CB_ONLINE_STATUSES
    print(f"[CB] {username}: room_status='{status or 'lipsă'}' -> {'LIVE' if live else 'offline'}")
    if not status:
        return None
    return live


async def check_of(session: aiohttp.ClientSession, username: str):
    """Placeholder. Întoarce None cât timp nu avem metodă pt OnlyFans."""
    return None


async def notify(is_live: bool, platform: str, display_name: str, url: str = ""):
    channel = client.get_channel(CHANNEL_ID)
    if channel is None:
        print(f"[!] Canalul {CHANNEL_ID} nu a fost găsit.")
        return
    if is_live:
        link = f" — {url}" if url else ""
        await channel.send(f"🟢 {display_name} is live on {platform}{link}")
    else:
        await channel.send(f"🔴 {display_name} off {platform}")


async def process(session, platform, username, name, checker):
    live = await checker(session, username)
    if live is None:
        return  # necunoscut -> nu generăm tranziții false
    key = (platform, username)
    prev = state.get(key)
    if prev is None:
        state[key] = live  # prima rulare: memorăm, fără spam
        return
    if live != prev:
        state[key] = live
        url = f"https://chaturbate.com/{username}/" if platform == "CB" else ""
        await notify(live, platform, name, url)


def print_startup_summary():
    print("----- Current status at startup -----")
    for platform, models in (("CB", CB_MODELS), ("OF", OF_MODELS)):
        for username, name in models.items():
            st = state.get((platform, username))
            mark = "LIVE" if st else ("offline" if st is False else "unknown")
            print(f"{name} ({platform}): {mark}")
    print("-------------------------------------")


@tasks.loop(seconds=POLL_SECONDS)
async def poll():
    global started
    async with aiohttp.ClientSession() as session:
        for username, name in CB_MODELS.items():
            await process(session, "CB", username, name, check_cb)
        for username, name in OF_MODELS.items():
            await process(session, "OF", username, name, check_of)
    if STARTUP_SUMMARY and not started:
        started = True
        print_startup_summary()


@poll.before_loop
async def before():
    await client.wait_until_ready()


@client.event
async def on_ready():
    print(f"Logat ca {client.user} | verific la {POLL_SECONDS}s")
    if not poll.is_running():
        poll.start()


if __name__ == "__main__":
    client.run(DISCORD_TOKEN)
