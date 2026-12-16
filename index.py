"""FairDrawSa7b: webhook, cron tick, public API and the pages.

Vercel runs this as one Python function. Every route answers fast, and nothing
slow happens inside the webhook: a draw that needs more time is resumed by the
next tick.
"""
import hmac
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, Response, jsonify, request

import config
import fair
import handlers
import store
import tg

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)


def _log(message):
    try:
        app.logger.warning(message)
    except Exception:
        pass


def _bearer_ok():
    expected = config.CRON_SECRET
    if not expected:
        return False
    header = request.headers.get("Authorization", "")
    token = header[7:] if header.lower().startswith("bearer ") else header
    return hmac.compare_digest(token.strip(), expected)


def _webhook_ok():
    if not config.WEBHOOK_SECRET:
        return False
    got = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    return hmac.compare_digest(got.strip(), config.WEBHOOK_SECRET)


# --------------------------------------------------------------------------
# Telegram webhook
# --------------------------------------------------------------------------
def _handle_webhook():
    if not _webhook_ok():
        return Response("forbidden", status=403)
    update = request.get_json(silent=True) or {}
    if not update:
        return Response("ok", status=200)
    if not store.claim_update(update.get("update_id")):
        return Response("duplicate", status=200)
    try:
        handlers.handle_update(update)
    except Exception:
        # Answer Telegram anyway: a 5xx makes it redeliver the same update,
        # which is how a half-finished draw used to run twice.
        _log("handler failed: %s" % traceback.format_exc())
    try:
        handlers.tick()
    except Exception:
        _log("tick failed: %s" % traceback.format_exc())
    return Response("ok", status=200)


@app.route("/webhook", methods=["POST"])
def webhook_legacy():
    return _handle_webhook()


@app.route("/api/telegram/webhook", methods=["POST"])
def webhook():
    return _handle_webhook()


# --------------------------------------------------------------------------
# Cron / tick
# --------------------------------------------------------------------------
@app.route("/api/cron/tick", methods=["GET", "POST"])
def cron_tick():
    if not _bearer_ok():
        return Response("forbidden", status=403)
    try:
        result = handlers.tick(force=True)
        return jsonify({"ok": True, "result": result})
    except Exception:
        _log("cron failed: %s" % traceback.format_exc())
        return jsonify({"ok": False}), 500


@app.route("/setup", methods=["POST", "GET"])
def setup():
    if not _bearer_ok():
        return Response("forbidden", status=403)
    url = config.PUBLIC_BASE_URL + "/webhook"
    try:
        result = tg.set_webhook(url, config.WEBHOOK_SECRET)
    except tg.TelegramError as exc:
        return jsonify({"ok": False, "error": exc.description}), 400
    return jsonify({"ok": True, "webhook": url, "telegram": result})


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "ok": True,
        "bot_token": bool(config.BOT_TOKEN),
        "webhook_secret": bool(config.WEBHOOK_SECRET),
        "cron_secret": bool(config.CRON_SECRET),
        "service_account": config.service_account_info() is not None,
        "project": config.FIREBASE_PROJECT_ID,
        "algorithm": fair.ALGORITHM,
    })


# --------------------------------------------------------------------------
# Public read-only API for the mini app and the verifier
# --------------------------------------------------------------------------
def _public(giveaway):
    if not giveaway:
        return None
    revealed = bool(giveaway.get("seed_revealed"))
    cap = int(giveaway.get("max_participants") or 0)
    return {
        "id": giveaway.get("id"),
        "title": giveaway.get("title") or "",
        "prize": giveaway.get("prize") or "",
        "status": giveaway.get("status") or "unknown",
        "lang": giveaway.get("lang") or config.DEFAULT_LANG,
        "participant_count": int(giveaway.get("participant_count") or 0),
        "max_participants": cap,
        "winners_count": int(giveaway.get("winners_count") or 1),
        "created_at": store.as_dt(giveaway.get("created_at")).isoformat() if store.as_dt(giveaway.get("created_at")) else None,
        "end_time": store.as_dt(giveaway.get("end_time")).isoformat() if store.as_dt(giveaway.get("end_time")) else None,
        "algorithm": giveaway.get("algorithm") or fair.ALGORITHM,
        "commit": giveaway.get("commit") or "",
        "seed": (giveaway.get("seed") or "") if revealed else None,
        "participants_hash": (giveaway.get("participants_hash") or "") if revealed else None,
        "participant_ids": list(giveaway.get("participant_ids") or []) if revealed else None,
        "winners": [{"name": w.get("name") or "", "username": w.get("username") or ""}
                    for w in (giveaway.get("winners") or [])] if revealed else None,
        "excluded_count": len(giveaway.get("excluded_ids") or []) if revealed else None,
        "drawn_at": store.as_dt(giveaway.get("drawn_at")).isoformat() if store.as_dt(giveaway.get("drawn_at")) else None,
    }


def _lookup():
    gid = (request.args.get("gid") or "").strip()
    if gid:
        return store.get_giveaway(gid)
    chat_id = (request.args.get("chat_id") or "").strip()
    if chat_id.lstrip("-").isdigit():
        found = store.active_giveaway(int(chat_id))
        if found:
            return found
        return store.newest_giveaway_for_chat(int(chat_id))
    return store.newest_giveaway()


@app.route("/api/public/state", methods=["GET"])
def public_state():
    try:
        giveaway = _lookup()
        body = {"ok": True, "giveaway": _public(giveaway), "server_time": store.now().isoformat()}
        response = jsonify(body)
        response.headers["Cache-Control"] = "public, max-age=2"
        return response
    except Exception:
        _log("public state failed: %s" % traceback.format_exc())
        return jsonify({"ok": False, "giveaway": None}), 200


@app.route("/api/public/giveaway/<gid>", methods=["GET"])
def public_giveaway(gid):
    try:
        giveaway = store.get_giveaway(gid)
        response = jsonify({"ok": True, "giveaway": _public(giveaway)})
        response.headers["Cache-Control"] = "public, max-age=5"
        return response
    except Exception:
        _log("public giveaway failed: %s" % traceback.format_exc())
        return jsonify({"ok": False, "giveaway": None}), 200


@app.route("/api/public/entrants/<gid>", methods=["GET"])
def public_entrants(gid):
    """First names only, for the wheel. Read once when the list changes."""
    try:
        giveaway = store.get_giveaway(gid)
        if not giveaway:
            return jsonify({"ok": False, "names": []})
        people = store.participants(gid, limit=120)
        names = [((p["name"] or p["username"] or str(p["user_id"]))[:20]) for p in people]
        response = jsonify({"ok": True, "names": names,
                            "total": int(giveaway.get("participant_count") or len(names))})
        response.headers["Cache-Control"] = "public, max-age=5"
        return response
    except Exception:
        _log("public entrants failed: %s" % traceback.format_exc())
        return jsonify({"ok": False, "names": []}), 200






# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def _read(name):
    path = os.path.join(HERE, name)
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


@app.route("/", methods=["GET"])
def mini_app():
    try:
        return Response(_read("app.html"), mimetype="text/html")
    except OSError:
        return Response("mini app is missing", status=500)


VERIFY_PAGE = """<!DOCTYPE html>
<html lang="{lang}" dir="{dir}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FairDrawSa7b - {title}</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin:0; padding:24px; font-family:system-ui,-apple-system,"Segoe UI",sans-serif;
         background:#0f1117; color:#e8eaf0; line-height:1.6; }}
  main {{ max-width:760px; margin:0 auto; }}
  h1 {{ font-size:1.35rem; color:#ffcc4d; margin:0 0 4px; }}
  p.sub {{ color:#9aa3b2; margin:0 0 20px; }}
  .card {{ background:#171a23; border:1px solid #232838; border-radius:14px; padding:16px 18px; margin-bottom:14px; }}
  .row {{ display:flex; gap:10px; justify-content:space-between; align-items:flex-start; padding:6px 0; border-bottom:1px dashed #232838; }}
  .row:last-child {{ border-bottom:none; }}
  .k {{ color:#9aa3b2; font-size:.85rem; }}
  .v {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.82rem; word-break:break-all;
        direction:ltr; text-align:left; unicode-bidi:embed; }}
  .ok {{ color:#4ade80; font-weight:700; }}
  .bad {{ color:#f87171; font-weight:700; }}
  #verdict {{ font-family:system-ui,sans-serif; font-size:.95rem; text-align:start;
             padding:0 0 12px; }}
  #verdict {{ font-family:system-ui,sans-serif; font-size:.95rem; direction:inherit; text-align:start;
             padding:0 0 12px; }}
  h2 {{ font-size:1rem; margin:0 0 10px; color:#cfd5e2; }}
  ol {{ margin:0; padding-inline-start:20px; }}
  li {{ margin-bottom:8px; }}
  code {{ background:#0b0d13; padding:2px 5px; border-radius:5px; font-size:.85em; }}
  .pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-size:.78rem; background:#232838; }}
  .big {{ font-size:1.05rem; }}
</style>
</head>
<body>
<main>
  <h1>🔍 {heading}</h1>
  <p class="sub">{subtitle}</p>

  <div class="card">
    <div class="row"><span class="k">{k_title}</span><span class="v">{title}</span></div>
    <div class="row"><span class="k">{k_prize}</span><span class="v">{prize}</span></div>
    <div class="row"><span class="k">{k_status}</span><span class="v">{status}</span></div>
    <div class="row"><span class="k">{k_count}</span><span class="v">{count}</span></div>
    <div class="row"><span class="k">{k_winners}</span><span class="v big">{winners}</span></div>
  </div>

  <div class="card">
    <h2>{h_verify}</h2>
    <div id="verdict">{checking}</div>
    <div class="row"><span class="k">{k_commit}</span><span class="v">{commit}</span></div>
    <div class="row"><span class="k">{k_seed}</span><span class="v">{seed}</span></div>
    <div class="row"><span class="k">{k_phash}</span><span class="v">{phash}</span></div>
    <div class="row"><span class="k">{k_algorithm}</span><span class="v">{algorithm}</span></div>
    <div class="row"><span class="k">{k_excluded}</span><span class="v">{excluded}</span></div>
  </div>

  <div class="card">
    <h2>{h_how}</h2>
    <ol>{steps}</ol>
  </div>
</main>
<script>
const data = {payload};
async function sha256(text) {{
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest)).map(b => b.toString(16).padStart(2, '0')).join('');
}}
async function verify() {{
  const box = document.getElementById('verdict');
  if (!data.seed || !data.participant_ids) {{
    box.textContent = data.pending_text;
    return;
  }}
  const commit = await sha256(data.seed + ':' + data.id);
  const ids = data.participant_ids.slice().sort((a, b) => a - b);
  const phash = await sha256(ids.join(','));
  const pool = ids.slice();
  const picked = [];
  for (let i = 0; i < data.winners.length; i++) {{
    const h = await sha256(data.seed + ':' + phash + ':' + i);
    let index = 0n;
    for (const ch of h) index = (index * 16n + BigInt(parseInt(ch, 16))) % BigInt(pool.length);
    picked.push(pool.splice(Number(index), 1)[0]);
  }}
  const expected = data.winner_ids.join(',');
  const got = picked.join(',');
  const allGood = commit === data.commit && phash === data.participants_hash && expected === got;
  box.innerHTML = allGood
    ? '<span class="ok">' + data.text_ok + '</span>'
    : '<span class="bad">' + data.text_bad + '</span>';
}}
verify();
</script>
</body>
</html>
"""

VERIFY_COPY = {
    "ar": {
        "heading": "إثبات العدالة",
        "subtitle": "كل الأرقام اللي محتاجها عشان تتأكد من نتيجة السحب بنفسك.",
        "k_title": "السحب",
        "k_prize": "الجايزة",
        "k_status": "الحالة",
        "k_count": "المشاركين",
        "k_winners": "الفائزين",
        "h_verify": "التحقق",
        "checking": "جاري التحقق...",
        "k_commit": "الهاش المنشور قبل السحب",
        "k_seed": "البذرة بعد السحب",
        "k_phash": "هاش قائمة المشاركين",
        "k_algorithm": "الخوارزمية",
        "k_excluded": "اتشالوا لخروجهم من القناة",
        "h_how": "خطوات التحقق",
        "steps": [
            "خد البذرة والـ id، واعمل sha256 للاتنين بالشكل ده: <code>seed:id</code>. الناتج لازم يساوي الهاش المنشور قبل السحب.",
            "رتب أرقام المشاركين تصاعدي، ووصلهم بفاصلة، واعملهم sha256. الناتج لازم يساوي هاش القائمة.",
            "لكل فائز رقم i: اعمل sha256 للنص <code>seed:phash:i</code>، حوّله لرقم، خد الباقي على عدد المتبقي في القائمة، وده اختياره. شيله من القائمة وكرر.",
            "النتيجة لازم تطلع نفس الفائزين اللي فوق. الصفحة دي بتعمل الحساب ده بنفسها فوق.",
        ],
        "pending_text": "السحب لسه ما اتنفذش، البذرة تتنشر بعد السحب.",
        "text_ok": "✅ كل حاجة مطابقة: الهاش، قائمة المشاركين، والفائزين.",
        "text_bad": "❌ في حاجة مش مطابقة. البيانات اللي فوق مش بتتطابق مع الخوارزمية.",
        "status": {"active": "شغال", "drawing": "جاري السحب", "ended": "خلص", "cancelled": "اتلغى"},
    },
    "en": {
        "heading": "Fairness proof",
        "subtitle": "Everything you need to check this draw yourself.",
        "k_title": "Giveaway",
        "k_prize": "Prize",
        "k_status": "Status",
        "k_count": "Entries",
        "k_winners": "Winners",
        "h_verify": "Verification",
        "checking": "Checking...",
        "k_commit": "Hash published before the draw",
        "k_seed": "Seed revealed after the draw",
        "k_phash": "Participants hash",
        "k_algorithm": "Algorithm",
        "k_excluded": "Removed for leaving the channel",
        "h_how": "How to check it",
        "steps": [
            "Take the seed and the giveaway id and hash <code>seed:id</code> with sha256. It must equal the hash published before the draw.",
            "Sort the participant ids ascending, join them with commas, hash that with sha256. It must equal the participants hash.",
            "For each winner i: hash <code>seed:phash:i</code> with sha256, turn it into a number, take it modulo the number of people left in the pool, and that is the pick. Remove the pick and repeat.",
            "You must end up with the winners shown above. This page does the same arithmetic below and tells you if it agrees.",
        ],
        "pending_text": "This draw has not run yet. The seed is published when it does.",
        "text_ok": "✅ Everything matches: the commitment, the participant list and the winners.",
        "text_bad": "❌ Something does not match. The data above does not agree with the algorithm.",
        "status": {"active": "live", "drawing": "drawing", "ended": "finished", "cancelled": "cancelled"},
    },
}


def render_verify_page(giveaway):
    """The verifier page, built from a giveaway document. Pure, so it is testable."""
    lang = (giveaway.get("lang") or config.DEFAULT_LANG).lower()[:2]
    if lang not in ("ar", "en"):
        lang = config.DEFAULT_LANG
    copy = VERIFY_COPY.get(lang) or VERIFY_COPY["ar"]
    revealed = bool(giveaway.get("seed_revealed"))
    winners = giveaway.get("winners") or []
    winner_names = " \u00b7 ".join(
        '<span dir="auto">%s</span>' % tg.esc(w.get("name") or w.get("user_id")) for w in winners
    )
    payload = {
        "id": giveaway.get("id"),
        "seed": giveaway.get("seed") if revealed else None,
        "commit": giveaway.get("commit") or "",
        "participants_hash": giveaway.get("participants_hash") if revealed else "",
        "participant_ids": list(giveaway.get("participant_ids") or []) if revealed else None,
        "winner_ids": [int(w.get("user_id")) for w in winners] if revealed else [],
        "winners": [{"name": w.get("name") or "", "user_id": w.get("user_id")} for w in winners],
        "pending_text": copy["pending_text"],
        "text_ok": copy["text_ok"],
        "text_bad": copy["text_bad"],
    }
    status = giveaway.get("status") or "unknown"
    return VERIFY_PAGE.format(
        lang=lang,
        dir=("rtl" if lang == "ar" else "ltr"),
        title=tg.esc(giveaway.get("title") or "FairDrawSa7b"),
        heading=copy["heading"],
        subtitle=copy["subtitle"],
        k_title=copy["k_title"],
        k_prize=copy["k_prize"],
        k_status=copy["k_status"],
        k_count=copy["k_count"],
        k_winners=copy["k_winners"],
        h_verify=copy["h_verify"],
        checking=copy["checking"],
        k_commit=copy["k_commit"],
        k_seed=copy["k_seed"],
        k_phash=copy["k_phash"],
        k_algorithm=copy["k_algorithm"],
        k_excluded=copy["k_excluded"],
        h_how=copy["h_how"],
        steps="".join("<li>%s</li>" % step for step in copy["steps"]),
        prize=tg.esc(giveaway.get("prize") or ""),
        status=copy["status"].get(status, status),
        count=int(giveaway.get("participant_count") or 0),
        winners=winner_names or "-",
        commit=giveaway.get("commit") or "",
        seed=(giveaway.get("seed") or "") if revealed else "-",
        phash=(giveaway.get("participants_hash") or "") if revealed else "-",
        algorithm=giveaway.get("algorithm") or fair.ALGORITHM,
        excluded=len(giveaway.get("excluded_ids") or []),
        payload=json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"),
    )


@app.route("/verify/<gid>", methods=["GET"])
def verify_page(gid):
    try:
        giveaway = store.get_giveaway(gid)
    except Exception:
        giveaway = None
    if not giveaway:
        return Response("not found", status=404)
    return Response(render_verify_page(giveaway), mimetype="text/html")


@app.errorhandler(404)
def not_found(_):
    return Response("not found", status=404)


@app.errorhandler(500)
def server_error(_):
    return Response("server error", status=500)


if __name__ == "__main__":
    app.run(port=int(os.getenv("PORT", "8000")), debug=True)
