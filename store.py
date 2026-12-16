"""Everything that touches Firestore, through the Admin SDK.

The client side never talks to Firestore: the mini app and the verifier page
read a small JSON API instead. That means Firestore rules can deny every
client read and write, so a leaked key cannot touch the data.

Collections
-----------
giveaways/{id}                     one document per giveaway
giveaways/{id}/participants/{uid}  one document per entry, id is the user id
giveaways/{id}/reminders/{uid}     people who asked to be pinged
giveaway_secrets/{id}              the seed, until it is revealed
drafts/{chat}_{user}               the admin panel state while it is being filled
settings/{chat}                    per-group settings
tg_updates/{update_id}             webhook idempotency
admin_cache/{chat}_{user}          "is this person an admin" answers, short lived
meta/tick                          last lazy tick
"""
import datetime
import uuid

try:  # installed in production, optional for the local tests
    import firebase_admin
    from firebase_admin import credentials, firestore
    from google.api_core.exceptions import AlreadyExists
except ImportError:  # pragma: no cover
    firebase_admin = None
    credentials = None
    firestore = None
    AlreadyExists = Exception

import config
import fair

if firestore is not None:
    transactional = firestore.transactional
else:
    def transactional(func):
        """Stand-in so this module still imports without firebase-admin."""
        def wrapper(transaction, *args, **kwargs):
            return func(transaction, *args, **kwargs)
        return wrapper

_app = None
_client = None


def db():
    global _app, _client
    if _client is not None:
        return _client
    if firebase_admin is None:
        raise RuntimeError("firebase-admin is not installed")
    info = config.service_account_info()
    if info is None:
        raise RuntimeError("FIREBASE_SERVICE_ACCOUNT is not set")
    if _app is None:
        _app = firebase_admin.initialize_app(credentials.Certificate(info), {"projectId": config.FIREBASE_PROJECT_ID})
    _client = firestore.client(app=_app)
    return _client


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def as_dt(value):
    """Firestore timestamps, strings and None all become an aware datetime."""
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=datetime.timezone.utc)
        return value
    if isinstance(value, str):
        try:
            return as_dt(datetime.datetime.fromisoformat(value.replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def _giveaway(doc):
    if not doc.exists:
        return None
    data = doc.to_dict() or {}
    data["id"] = doc.id
    return data


# --------------------------------------------------------------------------
# Giveaways
# --------------------------------------------------------------------------
def create_giveaway(chat_id, title, prize, winners_count, max_participants, end_time, lang, creator_id):
    client = db()
    gid = client.collection("giveaways").document().id
    seed = fair.new_seed()
    doc = {
        "chat_id": int(chat_id),
        "title": title,
        "prize": prize,
        "winners_count": int(winners_count),
        "max_participants": int(max_participants),
        "participant_count": 0,
        "status": "active",
        "lang": lang,
        "creator_id": int(creator_id),
        "created_at": now(),
        "end_time": end_time,
        "message_id": None,
        "algorithm": fair.ALGORITHM,
        "commit": fair.commit_for(seed, gid),
        "seed_revealed": False,
    }
    batch = client.batch()
    batch.set(client.collection("giveaways").document(gid), doc)
    batch.set(client.collection("giveaway_secrets").document(gid), {"seed": seed, "created_at": now()})
    batch.commit()
    return gid


def get_giveaway(gid):
    if not gid:
        return None
    return _giveaway(db().collection("giveaways").document(gid).get())


def set_message_id(gid, message_id):
    db().collection("giveaways").document(gid).update({"message_id": int(message_id)})


def active_giveaway(chat_id):
    """The live giveaway for a chat, newest first.

    One equality filter only, so no composite index is needed.
    """
    client = db()
    query = client.collection("giveaways").where("chat_id", "==", int(chat_id)).limit(20)
    best = None
    for doc in query.stream():
        data = _giveaway(doc)
        if not data or data.get("status") != "active":
            continue
        created = as_dt(data.get("created_at"))
        if best is None or (created and created > as_dt(best.get("created_at"))):
            best = data
    return best


def live_giveaways(limit=50):
    query = db().collection("giveaways").where("status", "==", "active").limit(limit)
    return [_giveaway(doc) for doc in query.stream()]


def drawing_giveaways(limit=20):
    query = db().collection("giveaways").where("status", "==", "drawing").limit(limit)
    return [_giveaway(doc) for doc in query.stream()]


def newest_giveaway():
    query = db().collection("giveaways").order_by("created_at", direction="DESCENDING").limit(1)
    for doc in query.stream():
        return _giveaway(doc)
    return None


def newest_giveaway_for_chat(chat_id):
    query = db().collection("giveaways").where("chat_id", "==", int(chat_id)).limit(20)
    best = None
    for doc in query.stream():
        data = _giveaway(doc)
        if not data:
            continue
        created = as_dt(data.get("created_at"))
        if best is None or (created and created > as_dt(best.get("created_at"))):
            best = data
    return best


def seed_for(gid):
    doc = db().collection("giveaway_secrets").document(gid).get()
    if not doc.exists:
        return None
    return (doc.to_dict() or {}).get("seed")


def count(collection, **filters):
    query = db().collection(collection)
    for key, value in filters.items():
        query = query.where(key, "==", value)
    try:
        return int(query.count().get()[0][0].value)
    except Exception:
        return len(list(query.limit(1000).stream()))


# --------------------------------------------------------------------------
# Participants
# --------------------------------------------------------------------------
def participants(gid, limit=None):
    client = db()
    query = client.collection("giveaways").document(gid).collection("participants")
    out = []
    for doc in query.stream():
        data = doc.to_dict() or {}
        try:
            uid = int(data.get("user_id") or doc.id)
        except (TypeError, ValueError):
            continue
        out.append({
            "user_id": uid,
            "name": data.get("name") or "",
            "username": data.get("username") or "",
        })
        if limit and len(out) >= limit:
            break
    return out


@transactional
def _join_tx(transaction, client, gid, user, end_time):
    g_ref = client.collection("giveaways").document(gid)
    p_ref = g_ref.collection("participants").document(str(user["id"]))
    g_snap = g_ref.get(transaction=transaction)
    if not g_snap.exists:
        return {"ok": False, "reason": "not_active"}
    g = g_snap.to_dict() or {}
    if g.get("status") != "active":
        return {"ok": False, "reason": "closed"}
    deadline = as_dt(g.get("end_time"))
    if deadline and deadline <= now():
        return {"ok": False, "reason": "closed"}
    p_snap = p_ref.get(transaction=transaction)
    if p_snap.exists:
        return {"ok": False, "reason": "already_joined"}
    cap = int(g.get("max_participants") or 0)
    current = int(g.get("participant_count") or 0)
    if cap and current >= cap:
        return {"ok": False, "reason": "full"}
    transaction.set(p_ref, {
        "user_id": int(user["id"]),
        "name": (user.get("name") or "")[:64],
        "username": (user.get("username") or "")[:64],
        "joined_at": now(),
    })
    transaction.update(g_ref, {"participant_count": current + 1})
    return {"ok": True, "count": current + 1}


def join(gid, user):
    client = db()
    return _join_tx(client.transaction(), client, gid, user, None)


def add_reminder(gid, user_id):
    db().collection("giveaways").document(gid).collection("reminders").document(str(user_id)).set(
        {"user_id": int(user_id), "at": now()}
    )


def reminders(gid, limit=50):
    query = db().collection("giveaways").document(gid).collection("reminders").limit(limit)
    out = []
    for doc in query.stream():
        try:
            out.append(int((doc.to_dict() or {}).get("user_id") or doc.id))
        except (TypeError, ValueError):
            continue
    return out


# --------------------------------------------------------------------------
# Draw lock and result
# --------------------------------------------------------------------------
@transactional
def _claim_tx(transaction, client, gid, owner):
    ref = client.collection("giveaways").document(gid)
    snap = ref.get(transaction=transaction)
    if not snap.exists:
        return {"ok": False, "reason": "missing"}
    g = snap.to_dict() or {}
    status = g.get("status")
    if status == "ended":
        return {"ok": False, "reason": "already_ended"}
    if status == "cancelled":
        return {"ok": False, "reason": "cancelled"}
    if status == "drawing":
        beat = as_dt(g.get("draw_heartbeat"))
        if beat and (now() - beat).total_seconds() < config.DRAW_LOCK_TTL:
            return {"ok": False, "reason": "busy"}
    transaction.update(ref, {
        "status": "drawing",
        "draw_owner": owner,
        "draw_heartbeat": now(),
        "draw_started_at": g.get("draw_started_at") or now(),
    })
    return {"ok": True}


def claim_draw(gid, owner=None):
    client = db()
    return _claim_tx(client.transaction(), client, gid, owner or uuid.uuid4().hex)


def save_progress(gid, owner, checked, excluded):
    db().collection("giveaways").document(gid).collection("draw_progress").document("state").set({
        "owner": owner,
        "checked": [int(x) for x in checked],
        "excluded": [int(x) for x in excluded],
        "updated_at": now(),
    }, merge=True)


def load_progress(gid):
    doc = db().collection("giveaways").document(gid).collection("draw_progress").document("state").get()
    if not doc.exists:
        return {"checked": [], "excluded": []}
    data = doc.to_dict() or {}
    return {"checked": [int(x) for x in (data.get("checked") or [])],
            "excluded": [int(x) for x in (data.get("excluded") or [])]}


def touch_draw(gid, owner):
    db().collection("giveaways").document(gid).update({"draw_heartbeat": now(), "draw_owner": owner})


@transactional
def _finish_tx(transaction, client, gid, owner, payload):
    ref = client.collection("giveaways").document(gid)
    snap = ref.get(transaction=transaction)
    if not snap.exists:
        return {"ok": False, "reason": "missing"}
    g = snap.to_dict() or {}
    if g.get("status") != "drawing":
        return {"ok": False, "reason": "not_drawing"}
    if owner and g.get("draw_owner") != owner:
        return {"ok": False, "reason": "lost_lock"}
    payload = dict(payload)
    payload["status"] = "ended"
    payload["drawn_at"] = now()
    transaction.update(ref, payload)
    return {"ok": True}


def finish_draw(gid, owner, payload):
    client = db()
    return _finish_tx(client.transaction(), client, gid, owner, payload)


@transactional
def _release_tx(transaction, client, gid, owner, reason):
    ref = client.collection("giveaways").document(gid)
    snap = ref.get(transaction=transaction)
    if not snap.exists:
        return False
    g = snap.to_dict() or {}
    if g.get("status") != "drawing" or g.get("draw_owner") != owner:
        return False
    if reason == "cancel":
        transaction.update(ref, {"status": "cancelled"})
    else:
        transaction.update(ref, {"status": "active", "draw_owner": None, "draw_heartbeat": None})
    return True


def release_draw(gid, owner, reason="retry"):
    client = db()
    return _release_tx(client.transaction(), client, gid, owner, reason)


def cancel(gid):
    db().collection("giveaways").document(gid).update({"status": "cancelled"})


# --------------------------------------------------------------------------
# Drafts (the admin panel), settings, idempotency, admin cache, tick lock
# --------------------------------------------------------------------------
def _key(chat_id, user_id):
    return "%s_%s" % (chat_id, user_id)


def get_draft(chat_id, user_id):
    doc = db().collection("drafts").document(_key(chat_id, user_id)).get()
    if not doc.exists:
        return {}
    return doc.to_dict() or {}


def save_draft(chat_id, user_id, data):
    payload = dict(data)
    payload["updated_at"] = now()
    db().collection("drafts").document(_key(chat_id, user_id)).set(payload, merge=True)


def clear_draft(chat_id, user_id):
    db().collection("drafts").document(_key(chat_id, user_id)).delete()


def get_setting(chat_id):
    doc = db().collection("settings").document(str(chat_id)).get()
    return (doc.to_dict() or {}) if doc.exists else {}


def save_setting(chat_id, data):
    db().collection("settings").document(str(chat_id)).set(data, merge=True)


def claim_update(update_id):
    """True the first time this Telegram update is seen, False on a redelivery."""
    if update_id is None:
        return True
    ref = db().collection("tg_updates").document(str(update_id))
    try:
        ref.create({"at": now()})
        return True
    except AlreadyExists:
        return False
    except Exception:
        # Never drop an update because the guard itself failed.
        return True


def cached_admin(chat_id, user_id):
    doc = db().collection("admin_cache").document(_key(chat_id, user_id)).get()
    if not doc.exists:
        return None
    data = doc.to_dict() or {}
    expires = as_dt(data.get("expires_at"))
    if not expires or expires <= now():
        return None
    return bool(data.get("is_admin"))


def cache_admin(chat_id, user_id, value):
    db().collection("admin_cache").document(_key(chat_id, user_id)).set({
        "is_admin": bool(value),
        "expires_at": now() + datetime.timedelta(seconds=config.ADMIN_CACHE_TTL),
    })


@transactional
def _tick_tx(transaction, client, interval):
    ref = client.collection("meta").document("tick")
    snap = ref.get(transaction=transaction)
    current = now()
    if snap.exists:
        last = as_dt((snap.to_dict() or {}).get("at"))
        if last and (current - last).total_seconds() < interval:
            return False
    transaction.set(ref, {"at": current})
    return True


def take_tick(interval=None):
    client = db()
    return _tick_tx(client.transaction(), client, interval or config.TICK_MIN_INTERVAL)
