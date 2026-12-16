"""A small Telegram Bot API client.

Only the methods this bot uses, every one with a timeout, so a slow Telegram
answer can never hold a serverless invocation open until it is killed.
"""
import html
import time

import requests

import config

API_BASE = "https://api.telegram.org"
TIMEOUT = (3.05, 8)


class TelegramError(Exception):
    def __init__(self, method, description, code=None):
        super().__init__("%s: %s" % (method, description))
        self.method = method
        self.description = description
        self.code = code


def esc(value):
    """Escape user text before it goes into an HTML message."""
    return html.escape(str(value or ""), quote=False)


def call(method, payload=None, retry_on_flood=True):
    if not config.BOT_TOKEN:
        raise TelegramError(method, "BOT_TOKEN is not set")
    url = "%s/bot%s/%s" % (API_BASE, config.BOT_TOKEN, method)
    try:
        res = requests.post(url, json=payload or {}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise TelegramError(method, "network error: %s" % exc) from exc
    try:
        body = res.json()
    except ValueError:
        raise TelegramError(method, "non-JSON reply (HTTP %s)" % res.status_code, res.status_code)
    if body.get("ok"):
        return body.get("result")
    code = body.get("error_code") or res.status_code
    desc = body.get("description") or "unknown error"
    if code == 429 and retry_on_flood:
        wait = (body.get("parameters") or {}).get("retry_after") or 1
        if wait <= 2:
            time.sleep(wait)
            return call(method, payload, retry_on_flood=False)
    raise TelegramError(method, desc, code)


def send_message(chat_id, text, reply_markup=None, parse_mode="HTML"):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    return call("sendMessage", payload)


def edit_message_text(chat_id, message_id, text, reply_markup=None, parse_mode="HTML"):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    try:
        return call("editMessageText", payload)
    except TelegramError as exc:
        # Editing a message with identical text is not an error worth raising.
        if "not modified" in (exc.description or "").lower():
            return None
        raise


def edit_message_reply_markup(chat_id, message_id, reply_markup=None):
    payload = {"chat_id": chat_id, "message_id": message_id, "reply_markup": reply_markup or {"inline_keyboard": []}}
    try:
        return call("editMessageReplyMarkup", payload)
    except TelegramError as exc:
        if "not modified" in (exc.description or "").lower():
            return None
        raise


def answer_callback(callback_id, text=None, alert=False):
    payload = {"callback_query_id": callback_id}
    if text:
        payload["text"] = text[:200]
        payload["show_alert"] = bool(alert)
    try:
        return call("answerCallbackQuery", payload)
    except TelegramError:
        # A stale callback id is harmless.
        return None


def get_chat_member(chat_id, user_id):
    return call("getChatMember", {"chat_id": chat_id, "user_id": user_id})


def member_is_in_channel(chat_id, user_id):
    """True when the user counts as a member of the channel right now."""
    try:
        member = get_chat_member(chat_id, user_id)
    except TelegramError as exc:
        # "user not found" and "chat not found" mean not a member. Anything
        # else is a real failure and should not silently exclude the person.
        if exc.code == 400:
            return False
        raise
    return (member or {}).get("status") in ("member", "administrator", "creator")


def is_chat_admin(chat_id, user_id):
    """True when the user administers this chat (or is a configured owner)."""
    if user_id in config.OWNER_IDS:
        return True
    try:
        member = get_chat_member(chat_id, user_id)
    except TelegramError:
        return False
    return (member or {}).get("status") in ("administrator", "creator")


def set_my_commands(commands):
    return call("setMyCommands", {"commands": commands})


def set_webhook(url, secret):
    return call("setWebhook", {
        "url": url,
        "secret_token": secret,
        "allowed_updates": ["message", "callback_query"],
        "drop_pending_updates": False,
    })
