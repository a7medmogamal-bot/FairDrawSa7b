"""Everything the bot does, in one place.

Flow of one update: index.py verifies the request, stores it for idempotency,
then calls handle_update() here. Handlers stay short; anything that can take
longer than a moment (a draw) runs in bounded steps and can be resumed by the
next tick.
"""
import datetime
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import config
import fair
import store
import texts
import tg

PROMPTS = {
    "title": "ask_title",
    "prize": "ask_prize",
    "winners": "ask_winners",
    "maxp": "ask_max",
    "duration": "ask_duration",
}


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def lang_for(chat_id, giveaway=None):
    if giveaway and giveaway.get("lang"):
        return texts.normalize(giveaway["lang"])
    setting = store.get_setting(chat_id)
    if setting.get("lang"):
        return texts.normalize(setting["lang"])
    return config.DEFAULT_LANG


def required_channel(chat_id):
    setting = store.get_setting(chat_id)
    channel = (setting.get("channel") if setting.get("channel") is not None else config.CHANNEL_ID) or ""
    return str(channel).strip()


def channel_link(channel):
    channel = (channel or "").strip()
    if channel.startswith("@"):
        return "https://t.me/" + channel[1:]
    return channel


def user_of(obj):
    raw = (obj or {}).get("from") or {}
    name = raw.get("first_name") or raw.get("title") or ""
    if raw.get("last_name"):
        name = (name + " " + raw["last_name"]).strip()
    return {
        "id": raw.get("id"),
        "name": name[:64],
        "username": raw.get("username") or "",
        "is_bot": bool(raw.get("is_bot")),
    }


def is_admin(chat_id, user_id):
    cached = store.cached_admin(chat_id, user_id)
    if cached is not None:
        return cached
    value = tg.is_chat_admin(chat_id, user_id)
    store.cache_admin(chat_id, user_id, value)
    return value


def fmt_end(value, lang):
    moment = store.as_dt(value)
    if not moment:
        return texts.t(lang, "gv_ends_none")
    return moment.strftime("%Y-%m-%d %H:%M UTC")


def proof_url(gid):
    return "%s/verify/%s" % (config.PUBLIC_BASE_URL, gid)


def giveaway_keyboard(gid, lang):
    return {"inline_keyboard": [
        [{"text": texts.t(lang, "btn_join"), "callback_data": "g:j:%s" % gid},
         {"text": texts.t(lang, "btn_remind"), "callback_data": "g:r:%s" % gid}],
        [{"text": texts.t(lang, "btn_proof"), "callback_data": "g:p:%s" % gid}],
        [{"text": texts.t(lang, "btn_draw"), "callback_data": "g:d:%s" % gid},
         {"text": texts.t(lang, "btn_cancel"), "callback_data": "g:c:%s" % gid}],
    ]}


def giveaway_text(giveaway, lang):
    cap = int(giveaway.get("max_participants") or 0)
    return texts.t(
        lang,
        "gv_body",
        title=tg.esc(giveaway.get("title")),
        prize=tg.esc(giveaway.get("prize")),
        winners=int(giveaway.get("winners_count") or 1),
        count=int(giveaway.get("participant_count") or 0),
        maxp=(cap if cap else texts.t(lang, "value_open")),
        end=fmt_end(giveaway.get("end_time"), lang),
        commit_short=(giveaway.get("commit") or "")[:16],
    )


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------
def cmd_start(chat, user):
    lang = lang_for(chat["id"])
    if chat["type"] == "private":
        text = texts.t(lang, "start_admin" if user["id"] in config.OWNER_IDS else "start_user")
    else:
        text = texts.t(lang, "start_user")
    tg.send_message(chat["id"], text)


def cmd_panel(chat, user):
    lang = lang_for(chat["id"])
    if chat["type"] == "private":
        tg.send_message(chat["id"], texts.t(lang, "join_hint_private"))
        return
    if not is_admin(chat["id"], user["id"]):
        tg.send_message(chat["id"], texts.t(lang, "admin_only"))
        return
    store.clear_draft(chat["id"], user["id"])
    text, keyboard = render_panel(chat["id"], user["id"], lang)
    tg.send_message(chat["id"], text, keyboard)


def cmd_stats(chat, user):
    lang = lang_for(chat["id"])
    if chat["type"] != "private" and not is_admin(chat["id"], user["id"]):
        tg.send_message(chat["id"], texts.t(lang, "admin_only"))
        return
    total = store.count("giveaways")
    active = store.count("giveaways", status="active")
    ended = store.count("giveaways", status="ended")
    newest = store.newest_giveaway()
    tg.send_message(chat["id"], texts.t(
        lang, "stats", total=total, active=active, ended=ended,
        last=int((newest or {}).get("participant_count") or 0),
    ))


def cmd_setchannel(chat, user, args):
    lang = lang_for(chat["id"])
    if chat["type"] != "private" and not is_admin(chat["id"], user["id"]):
        tg.send_message(chat["id"], texts.t(lang, "admin_only"))
        return
    value = (args or "").strip()
    if not value:
        tg.send_message(chat["id"], texts.t(lang, "setchannel_usage"))
        return
    store.save_setting(chat["id"], {"channel": value})
    tg.send_message(chat["id"], texts.t(lang, "setchannel_ok", channel=tg.esc(value)))


def cmd_clearchannel(chat, user):
    lang = lang_for(chat["id"])
    if chat["type"] != "private" and not is_admin(chat["id"], user["id"]):
        tg.send_message(chat["id"], texts.t(lang, "admin_only"))
        return
    store.save_setting(chat["id"], {"channel": ""})
    tg.send_message(chat["id"], texts.t(lang, "setchannel_clear"))


def cmd_lang(chat, user, args):
    current = lang_for(chat["id"])
    wanted = (args or "").strip().lower()
    if wanted not in texts.LANGS:
        wanted = texts.other(current)
    store.save_setting(chat["id"], {"lang": wanted})
    tg.send_message(chat["id"], texts.t(wanted, "lang_switched"))


def cmd_help(chat, user):
    lang = lang_for(chat["id"])
    tg.send_message(chat["id"], texts.t(lang, "help_admin"))


def cmd_chatid(chat, user):
    tg.send_message(chat["id"], "chat id: <code>%s</code>" % chat["id"])


# --------------------------------------------------------------------------
# Admin panel
# --------------------------------------------------------------------------
def render_panel(chat_id, user_id, lang):
    draft = store.get_draft(chat_id, user_id)
    winners = int(draft.get("winners") or 1)
    cap = int(draft.get("max_participants") or 0)
    minutes = int(draft.get("duration") or 0)
    lang_value = texts.normalize(draft.get("lang") or lang)
    text = texts.t(
        lang,
        "panel_title",
        title=tg.esc(draft.get("title") or texts.t(lang, "value_unset")),
        prize=tg.esc(draft.get("prize") or texts.t(lang, "value_unset")),
        winners=winners,
        maxp=(cap if cap else texts.t(lang, "value_open")),
        duration=(texts.t(lang, "minutes", n=minutes) if minutes else texts.t(lang, "value_none")),
        langname=texts.t(lang_value, "lang_name"),
    )
    keyboard = {"inline_keyboard": [
        [{"text": texts.t(lang, "btn_set_title"), "callback_data": "p:t"},
         {"text": texts.t(lang, "btn_set_prize"), "callback_data": "p:z"}],
        [{"text": texts.t(lang, "btn_set_winners", n=winners), "callback_data": "p:w"},
         {"text": texts.t(lang, "btn_set_max", n=(cap if cap else texts.t(lang, "value_open"))), "callback_data": "p:m"}],
        [{"text": texts.t(lang, "btn_set_duration", n=(texts.t(lang, "minutes", n=minutes) if minutes else texts.t(lang, "value_none"))), "callback_data": "p:d"},
         {"text": texts.t(lang, "btn_set_lang", n=texts.t(lang_value, "lang_name")), "callback_data": "p:l"}],
        [{"text": texts.t(lang, "btn_send"), "callback_data": "p:send"}],
        [{"text": texts.t(lang, "btn_close"), "callback_data": "p:x"}],
    ]}
    return text, keyboard


def on_panel_callback(chat, user, data, message_id, callback_id):
    lang = lang_for(chat["id"])
    if not is_admin(chat["id"], user["id"]):
        tg.answer_callback(callback_id, texts.t(lang, "admin_only"), alert=True)
        return
    action = data.split(":", 1)[1] if ":" in data else ""
    draft = store.get_draft(chat["id"], user["id"])

    if action in ("t", "z", "w", "m", "d"):
        field = {"t": "title", "z": "prize", "w": "winners", "m": "maxp", "d": "duration"}[action]
        draft["waiting_for"] = field
        store.save_draft(chat["id"], user["id"], draft)
        tg.answer_callback(callback_id)
        tg.send_message(chat["id"], texts.t(lang, PROMPTS[field]), {"force_reply": True, "input_field_placeholder": texts.t(lang, PROMPTS[field])[:64]})
        return

    if action == "l":
        draft["lang"] = texts.other(texts.normalize(draft.get("lang") or lang))
        store.save_draft(chat["id"], user["id"], draft)
        tg.answer_callback(callback_id)
        text, keyboard = render_panel(chat["id"], user["id"], texts.normalize(draft["lang"]))
        tg.edit_message_text(chat["id"], message_id, text, keyboard)
        return

    if action == "x":
        store.clear_draft(chat["id"], user["id"])
        tg.answer_callback(callback_id)
        try:
            tg.call("deleteMessage", {"chat_id": chat["id"], "message_id": message_id})
        except tg.TelegramError:
            pass
        return

    if action == "send":
        send_giveaway(chat, user, draft, message_id, callback_id)
        return

    tg.answer_callback(callback_id)


def send_giveaway(chat, user, draft, message_id, callback_id):
    lang = texts.normalize(draft.get("lang") or lang_for(chat["id"]))
    title = (draft.get("title") or "").strip()
    prize = (draft.get("prize") or "").strip()
    if not title or not prize:
        tg.answer_callback(callback_id, texts.t(lang, "need_title_prize"), alert=True)
        return
    winners = max(1, int(draft.get("winners") or 1))
    cap = max(0, int(draft.get("max_participants") or 0))
    if cap and winners > cap:
        tg.answer_callback(callback_id, texts.t(lang, "too_many_winners"), alert=True)
        return
    minutes = max(0, int(draft.get("duration") or 0))
    end_time = store.now() + datetime.timedelta(minutes=minutes) if minutes else None

    gid = store.create_giveaway(chat["id"], title[:120], prize[:200], winners, cap, end_time, lang, user["id"])
    giveaway = store.get_giveaway(gid)
    tg.answer_callback(callback_id)
    try:
        sent = tg.send_message(chat["id"], giveaway_text(giveaway, lang), giveaway_keyboard(gid, lang))
        store.set_message_id(gid, sent["message_id"])
        tg.edit_message_text(chat["id"], message_id, texts.t(lang, "giveaway_sent"))
    except tg.TelegramError as exc:
        tg.edit_message_text(chat["id"], message_id, texts.t(lang, "giveaway_send_failed", err=tg.esc(exc.description)))
    store.clear_draft(chat["id"], user["id"])


def on_text(chat, user, text, message):
    # The prompts ask for a reply, so in a group only a reply can be an answer.
    # Anything else skips the Firestore read entirely.
    if chat["type"] != "private" and not message.get("reply_to_message"):
        return
    draft = store.get_draft(chat["id"], user["id"])
    field = draft.get("waiting_for")
    if not field:
        return
    lang = texts.normalize(draft.get("lang") or lang_for(chat["id"]))
    if field in ("title", "prize"):
        draft[field] = text.strip()[:200]
    else:
        try:
            value = int(text.strip())
        except ValueError:
            tg.send_message(chat["id"], texts.t(lang, "bad_number"))
            return
        if field == "winners":
            draft["winners"] = max(1, value)
        elif field == "maxp":
            draft["max_participants"] = max(0, value)
        elif field == "duration":
            draft["duration"] = max(0, min(value, 60 * 24 * 30))
    draft["waiting_for"] = None
    store.save_draft(chat["id"], user["id"], draft)
    tg.send_message(chat["id"], texts.t(lang, "saved"))
    panel_text, panel_keyboard = render_panel(chat["id"], user["id"], lang)
    tg.send_message(chat["id"], panel_text, panel_keyboard)


# --------------------------------------------------------------------------
# Giveaway buttons
# --------------------------------------------------------------------------
def on_giveaway_callback(chat, user, data, callback_id, message_id):
    parts = data.split(":")
    action, gid = parts[1], parts[2]
    giveaway = store.get_giveaway(gid)
    lang = lang_for(chat["id"], giveaway)
    if not giveaway:
        tg.answer_callback(callback_id, texts.t(lang, "not_active"), alert=True)
        return

    if action == "j":
        join_giveaway(chat, user, giveaway, callback_id, lang)
    elif action == "r":
        store.add_reminder(gid, user["id"])
        tg.answer_callback(callback_id, texts.t(lang, "remind_ack"))
    elif action == "p":
        tg.answer_callback(callback_id)
        send_proof(chat["id"], giveaway, lang)
    elif action == "d":
        if not is_admin(chat["id"], user["id"]):
            tg.answer_callback(callback_id, texts.t(lang, "admin_only"), alert=True)
            return
        tg.answer_callback(callback_id, texts.t(lang, "drawing"))
        result = run_draw(gid)
        if result.get("pending"):
            tg.send_message(chat["id"], texts.t(lang, "result_pending"))
        elif result.get("reason") == "already_ended":
            tg.send_message(chat["id"], texts.t(lang, "already_ended"))
    elif action == "c":
        if not is_admin(chat["id"], user["id"]):
            tg.answer_callback(callback_id, texts.t(lang, "admin_only"), alert=True)
            return
        store.cancel(gid)
        tg.answer_callback(callback_id, texts.t(lang, "cancelled"))
        try:
            tg.edit_message_text(chat["id"], message_id, texts.t(lang, "cancelled"))
        except tg.TelegramError:
            pass
    else:
        tg.answer_callback(callback_id)


def join_giveaway(chat, user, giveaway, callback_id, lang):
    if user["is_bot"]:
        tg.answer_callback(callback_id, texts.t(lang, "error_generic"))
        return
    channel = required_channel(chat["id"])
    if channel:
        try:
            if not tg.member_is_in_channel(channel, user["id"]):
                tg.answer_callback(callback_id, texts.t(lang, "need_channel", link=channel_link(channel)), alert=True)
                return
        except tg.TelegramError:
            tg.answer_callback(callback_id, texts.t(lang, "channel_failed"), alert=True)
            return
    result = store.join(giveaway["id"], user)
    if result["ok"]:
        tg.answer_callback(callback_id, texts.t(lang, "joined"))
        return
    reason = result.get("reason")
    key = {"already_joined": "already_joined", "full": "full", "closed": "closed"}.get(reason, "not_active")
    tg.answer_callback(callback_id, texts.t(lang, key), alert=(key != "already_joined"))


def refresh_giveaway_message(giveaway, lang):
    message_id = giveaway.get("message_id")
    if not message_id:
        return
    fresh = store.get_giveaway(giveaway["id"]) or giveaway
    try:
        tg.edit_message_text(fresh["chat_id"], message_id, giveaway_text(fresh, lang), giveaway_keyboard(fresh["id"], lang))
    except tg.TelegramError:
        pass


def send_proof(chat_id, giveaway, lang):
    seed = giveaway.get("seed") if giveaway.get("seed_revealed") else None
    if not seed:
        tg.send_message(chat_id, texts.t(lang, "no_seed_yet", commit=giveaway.get("commit") or ""))
        return
    tg.send_message(chat_id, texts.t(
        lang, "proof_text",
        commit=giveaway.get("commit") or "",
        seed=seed,
        phash=giveaway.get("participants_hash") or "",
        url=proof_url(giveaway["id"]),
    ))


# --------------------------------------------------------------------------
# The draw
# --------------------------------------------------------------------------
def check_members(channel, ids, workers=8):
    """Ask Telegram which of these users are still in the channel."""
    out = {}
    if not ids or not channel:
        return out
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(tg.member_is_in_channel, channel, uid): uid for uid in ids}
        for future in as_completed(futures):
            uid = futures[future]
            try:
                out[uid] = bool(future.result())
            except Exception:
                # A real failure is not proof that someone left.
                out[uid] = True
    return out


def run_draw(gid, owner=None):
    owner = owner or uuid.uuid4().hex
    claim = store.claim_draw(gid, owner)
    if not claim.get("ok"):
        return claim
    return continue_draw(gid, owner)


def continue_draw(gid, owner):
    deadline = time.time() + config.DRAW_TIME_BUDGET
    giveaway = store.get_giveaway(gid)
    if not giveaway:
        return {"ok": False, "reason": "missing"}
    lang = lang_for(giveaway.get("chat_id"), giveaway)
    people = store.participants(gid, limit=config.MAX_PARTICIPANTS)
    channel = required_channel(giveaway.get("chat_id"))

    excluded = []
    if people and config.RECHECK_ON_DRAW and channel:
        progress = store.load_progress(gid)
        checked = set(progress["checked"])
        excluded = [uid for uid in progress["excluded"] if uid in {p["user_id"] for p in people}]
        pending = [p["user_id"] for p in people if p["user_id"] not in checked]
        while pending and time.time() < deadline:
            batch = pending[:config.RECHECK_BATCH]
            results = check_members(channel, batch)
            for uid, still_in in results.items():
                checked.add(uid)
                if not still_in and uid not in excluded:
                    excluded.append(uid)
            pending = pending[len(batch):]
            store.save_progress(gid, owner, list(checked), excluded)
        if pending:
            store.touch_draw(gid, owner)
            return {"ok": True, "pending": True, "remaining": len(pending)}

    excluded_set = set(excluded)
    final_ids = sorted(p["user_id"] for p in people if p["user_id"] not in excluded_set)
    seed = store.seed_for(gid)
    if not seed:
        store.release_draw(gid, owner)
        return {"ok": False, "reason": "missing_seed"}

    winners_ids = fair.pick_winners(seed, gid, final_ids, giveaway.get("winners_count") or 1)
    by_id = {p["user_id"]: p for p in people}
    winners = [{
        "user_id": uid,
        "name": (by_id.get(uid) or {}).get("name") or "",
        "username": (by_id.get(uid) or {}).get("username") or "",
    } for uid in winners_ids]

    payload = {
        "seed": seed,
        "seed_revealed": True,
        "participants_hash": fair.participants_hash(final_ids),
        "participant_ids": final_ids,
        "winners": winners,
        "excluded_ids": sorted(excluded),
        "algorithm": fair.ALGORITHM,
    }
    done = store.finish_draw(gid, owner, payload)
    if not done.get("ok"):
        return done
    announce_result(giveaway, payload, lang)
    return {"ok": True, "winners": winners}


def announce_result(giveaway, payload, lang):
    chat_id = giveaway["chat_id"]
    message_id = giveaway.get("message_id")
    winners = payload.get("winners") or []
    if not winners:
        try:
            tg.send_message(chat_id, texts.t(lang, "no_participants"))
        except tg.TelegramError:
            pass
    else:
        body = texts.t(lang, "result_title", title=tg.esc(giveaway.get("title")))
        for index, winner in enumerate(winners, start=1):
            name = winner.get("name") or ("@%s" % winner["username"] if winner.get("username") else str(winner["user_id"]))
            body += texts.t(lang, "result_line", n=index, name=tg.esc(name))
        body += texts.t(
            lang, "result_footer",
            prize=tg.esc(giveaway.get("prize")),
            count=len(payload.get("participant_ids") or []),
            seed=payload.get("seed"),
            phash=payload.get("participants_hash"),
        )
        if payload.get("excluded_ids"):
            body += texts.t(lang, "result_excluded", n=len(payload["excluded_ids"]))
        body += "\n\n" + proof_url(giveaway["id"])
        try:
            tg.send_message(chat_id, body)
        except tg.TelegramError:
            pass
    if message_id:
        try:
            tg.edit_message_reply_markup(chat_id, message_id)
        except tg.TelegramError:
            pass
    for uid in store.reminders(giveaway["id"]):
        try:
            tg.send_message(uid, texts.t(lang, "remind_set"))
        except tg.TelegramError:
            pass


def tick(force=False):
    """End every giveaway whose time is up, and resume stalled draws."""
    if not force and not store.take_tick():
        return {"skipped": True}
    results = []
    refreshed = 0
    for giveaway in store.live_giveaways():
        end_time = store.as_dt(giveaway.get("end_time"))
        if end_time and end_time <= store.now():
            results.append(run_draw(giveaway["id"]))
        elif refreshed < 3:
            fresh = store.get_giveaway(giveaway["id"])
            if fresh and int(fresh.get("participant_count") or 0) != int(giveaway.get("shown_count") or 0):
                lang = lang_for(fresh.get("chat_id"), fresh)
                refresh_giveaway_message(fresh, lang)
                store.db().collection("giveaways").document(fresh["id"]).update({"shown_count": int(fresh.get("participant_count") or 0)})
                refreshed += 1
    for giveaway in store.drawing_giveaways():
        beat = store.as_dt(giveaway.get("draw_heartbeat"))
        if not beat or (store.now() - beat).total_seconds() >= config.DRAW_LOCK_TTL:
            results.append(run_draw(giveaway["id"]))
    return {"ran": len(results), "results": results}


# --------------------------------------------------------------------------
# Entry point for one update
# --------------------------------------------------------------------------
def handle_update(update):
    if "message" in update:
        return handle_message(update["message"])
    if "callback_query" in update:
        return handle_callback(update["callback_query"])
    return {"ignored": True}


def _chat_of(obj):
    chat = (obj or {}).get("chat") or {}
    return {"id": chat.get("id"), "type": chat.get("type") or "private"}


def handle_message(message):
    chat = _chat_of(message)
    user = user_of(message)
    text = (message.get("text") or "").strip()
    if not chat["id"] or not user["id"]:
        return {"ignored": True}

    if text.startswith("/"):
        command, _, args = text.partition(" ")
        command = command.split("@")[0].lower()
        routes = {
            "/start": lambda: cmd_start(chat, user),
            "/panel": lambda: cmd_panel(chat, user),
            "/admin": lambda: cmd_panel(chat, user),
            "/new": lambda: cmd_panel(chat, user),
            "/stats": lambda: cmd_stats(chat, user),
            "/setchannel": lambda: cmd_setchannel(chat, user, args),
            "/clearchannel": lambda: cmd_clearchannel(chat, user),
            "/lang": lambda: cmd_lang(chat, user, args),
            "/help": lambda: cmd_help(chat, user),
            "/chatid": lambda: cmd_chatid(chat, user),
        }
        handler = routes.get(command)
        if handler:
            handler()
        return {"command": command}

    return on_text(chat, user, text, message) or {"text": True}


def handle_callback(callback):
    data = callback.get("data") or ""
    message = callback.get("message") or {}
    chat = _chat_of(message)
    user = user_of(callback)
    callback_id = callback.get("id")
    message_id = message.get("message_id")
    if not data or not chat["id"]:
        return {"ignored": True}
    if data.startswith("p:"):
        return on_panel_callback(chat, user, data, message_id, callback_id) or {"panel": data}
    if data.startswith("g:"):
        return on_giveaway_callback(chat, user, data, callback_id, message_id) or {"giveaway": data}
    tg.answer_callback(callback_id)
    return {"unknown": data}
