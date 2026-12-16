"""FairDrawSa7b settings, read from environment variables only.

Nothing secret lives in this file or anywhere else in the repo. Every value
below is set in Vercel (or in a local .env while developing).
"""
import base64
import json
import os


def _ints(raw):
    out = []
    for part in (raw or "").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            out.append(int(part))
    return out


# Telegram
BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
# Telegram sends this back in the X-Telegram-Bot-Api-Secret-Token header.
WEBHOOK_SECRET = (os.getenv("WEBHOOK_SECRET") or "").strip()

# Protects the cron/tick endpoint. Any scheduler must send it as a bearer token.
CRON_SECRET = (os.getenv("CRON_SECRET") or "").strip()

# Users allowed to open the panel in a private chat. In groups, the bot asks
# Telegram whether the person is an admin of that group instead.
OWNER_IDS = _ints(os.getenv("OWNER_IDS", ""))

# Language used when nothing else is known: "ar" or "en".
DEFAULT_LANG = (os.getenv("DEFAULT_LANG", "ar") or "ar").strip().lower()[:2]
if DEFAULT_LANG not in ("ar", "en"):
    DEFAULT_LANG = "ar"

# Optional channel everyone must join before entering a giveaway. A group can
# override this with /setchannel. Leave empty to require no subscription.
CHANNEL_ID = (os.getenv("CHANNEL_ID") or "").strip()

# Re-check that every participant is still in the channel at draw time.
# This is what stops "join then leave" cheating. Turn it off to make draws
# instant on very large giveaways.
RECHECK_ON_DRAW = (os.getenv("RECHECK_ON_DRAW", "1") or "1").strip().lower() not in ("0", "false", "no", "off")

MAX_PARTICIPANTS = int(os.getenv("MAX_PARTICIPANTS", "5000") or 5000)
# How many subscription checks one invocation may do before it hands over to
# the next tick. Keeps a draw inside the serverless time limit.
RECHECK_BATCH = int(os.getenv("RECHECK_BATCH", "250") or 250)

# Minimum seconds between two lazy ticks.
TICK_MIN_INTERVAL = int(os.getenv("TICK_MIN_INTERVAL", "20") or 20)
# A draw that stopped mid-way can be taken over by another worker after this.
DRAW_LOCK_TTL = int(os.getenv("DRAW_LOCK_TTL", "180") or 180)
# Seconds an "is this person a group admin" answer is trusted.
ADMIN_CACHE_TTL = int(os.getenv("ADMIN_CACHE_TTL", "120") or 120)
# Wall clock budget, in seconds, that a draw may spend inside one invocation.
DRAW_TIME_BUDGET = float(os.getenv("DRAW_TIME_BUDGET", "6") or 6)

FIREBASE_PROJECT_ID = (os.getenv("FIREBASE_PROJECT_ID") or "fairdrawsa7b").strip()
_SA_RAW = (os.getenv("FIREBASE_SERVICE_ACCOUNT") or "").strip()


def service_account_info():
    """Return the Firestore service account as a dict, or None if unset.

    Accepts raw JSON, JSON with escaped newlines (how Vercel usually stores
    it), or base64-encoded JSON.
    """
    raw = _SA_RAW
    if not raw:
        path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                raw = fh.read()
        else:
            return None
    if raw.lstrip().startswith("{"):
        info = json.loads(raw)
    else:
        info = json.loads(base64.b64decode(raw).decode("utf-8"))
    key = info.get("private_key")
    if isinstance(key, str) and "\\n" in key:
        info["private_key"] = key.replace("\\n", "\n")
    return info


# Public address of the site, used for the verifier links the bot posts.
PUBLIC_BASE_URL = (os.getenv("PUBLIC_BASE_URL") or "https://fairdrawsa7b.vercel.app").strip().rstrip("/")
