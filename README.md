# FairDrawSa7b

A Telegram giveaway bot for groups and channels: an admin sets up a draw from an
inline panel, members enter with one button, the bot checks that they are still in
the channel, and the winner is picked with a proof anyone can check.

Runs on Vercel (one Python function) and Firestore. No server to keep alive.

---

## What changed from the first version

The first version was a sketch. It could not create a giveaway (the panel state
lived in memory that a new serverless invocation never sees), the entry cap was
never enforced, no cron was scheduled, the webhook had no secret, and the
"seed" was computed from the participant list at draw time, so it proved
nothing. The mini app picked its own winner with `Math.random()`.

This version keeps the idea and the stack, and replaces the parts that could
not work:

| Area | Before | Now |
| --- | --- | --- |
| Firestore access | REST calls with a public web key | Admin SDK with a service account from an env var |
| Firestore rules | had to allow anonymous read/write | deny everything; only the server touches data |
| Panel state | `context.user_data` (lost every request) | a Firestore draft document |
| Webhook | no auth, 500 on error, no dedupe | secret token, `update_id` dedupe, always 200 |
| Draw | inline, unlocked, slow | locked transaction, resumable, bounded |
| Fairness | seed derived from entries, revealed truncated | commit before, reveal after, full proof |
| Mini app | fake winner, direct DB reads | real winner, reads a small JSON API |
| Copy | Arabic only, inline | `texts.py`, Arabic and English, one place |

---

## How it works

```
Telegram ──POST──> /webhook  ──> handlers.py ──> store.py ──> Firestore
                     │                              ▲
                     └─ lazy tick ──────────────────┘
Vercel cron / pinger ──> /api/cron/tick ──> handlers.tick()

Mini app ──> /api/public/state   (small JSON, no database credentials)
Verifier ──> /verify/<id>        (recomputes the draw in the browser)
```

* **One function.** `index.py` holds every route. Nothing slow happens inside
  the webhook: the draw runs in bounded steps and the next tick resumes it.
* **The draw is a state machine.** `active` → `drawing` (locked, with a
  heartbeat) → `ended`. The lock is a Firestore transaction, so two workers can
  never draw the same giveaway. A worker that runs out of time leaves the
  heartbeat, and another worker takes over after `DRAW_LOCK_TTL`.
* **Timed giveaways** end on the next tick. On Vercel Hobby a cron can only run
  once a day, so the tick also runs on every bot update and on every mini app
  poll, and `/api/cron/tick` is there for any free external pinger (every 5
  minutes is plenty). On Vercel Pro you can add the cron back:

  ```json
  "crons": [{ "path": "/api/cron/tick", "schedule": "*/5 * * * *" }]
  ```

---

## Setup

### 1. Firestore service account

1. Firebase console, project `fairdrawsa7b`, Project settings, Service accounts,
   Generate new private key.
2. Take the whole JSON file and paste it as the value of `FIREBASE_SERVICE_ACCOUNT`.
   Raw JSON, JSON with `\n` escapes, and base64 all work.

### 2. Environment variables (Vercel, Production and Preview)

| Name | Required | What it is |
| --- | --- | --- |
| `BOT_TOKEN` | yes | from @BotFather |
| `WEBHOOK_SECRET` | yes | random string, 32+ chars. Telegram sends it back on every update |
| `CRON_SECRET` | yes | random string. Protects `/api/cron/tick` and `/setup` |
| `FIREBASE_SERVICE_ACCOUNT` | yes | the service account JSON |
| `FIREBASE_PROJECT_ID` | yes | `fairdrawsa7b` |
| `PUBLIC_BASE_URL` | yes | `https://fairdrawsa7b.vercel.app`, used for verifier links |
| `OWNER_IDS` | recommended | your numeric Telegram id, comma separated |
| `DEFAULT_LANG` | no | `ar` or `en`, default `ar` |
| `CHANNEL_ID` | no | default channel people must join, `@name` |
| `RECHECK_ON_DRAW` | no | `1` (default) removes people who left the channel |
| `MAX_PARTICIPANTS` | no | hard ceiling, default 5000 |

Generate the two secrets with `openssl rand -hex 32`.

### 3. Deploy

Push to `main`. Vercel builds `index.py` with `@vercel/python` and installs
`requirements.txt`.

### 4. Point Telegram at it

```bash
curl -X POST https://fairdrawsa7b.vercel.app/setup \
  -H "Authorization: Bearer $CRON_SECRET"
```

That calls `setWebhook` with the secret token, so forged updates are rejected.

### 5. Lock the database

Publish `firestore.rules` (Firebase console, Firestore, Rules, paste, Publish).
Every client read and write is denied. The old mini app's web key stops being
useful, which is the point.

### 6. Check

```
GET /health
```
reports which of the required settings are present, without printing any of them.

---

## Using it

| Where | Command | What it does |
| --- | --- | --- |
| group | `/panel` | the setup panel (group admins only) |
| group | `/stats` | counts for this bot |
| group | `/setchannel @name` | require a channel before entering |
| group | `/clearchannel` | drop that requirement |
| group | `/lang` | switch the bot language for this chat |
| any | `/chatid` | prints the chat id |
| any | `/help` | command list |

The panel collects title, prize, winner count, entry cap, duration and language,
then posts the giveaway. The prompts ask for a reply, so group privacy mode can
stay on.

Members tap Join. The bot checks the channel, records the entry once, and
respects the cap. Admins tap Draw, or wait for the timer.

---

## The fairness proof

### What is published

* At creation: `commit = sha256(seed + ":" + giveaway_id)`, where `seed` is 32
  random bytes from the server. The seed itself is stored where no client can
  read it.
* At the draw: the frozen participant ids in ascending order, their
  `participants_hash = sha256("id1,id2,id3,...")`, the seed, and the winners.

### How the winners are picked (`fairsa7b-v1`)

```
pool = sorted participant ids
for i in 0 .. winners_count-1:
    h     = sha256(seed + ":" + participants_hash + ":" + i)
    index = int(h, 16) % len(pool)
    winner = pool.pop(index)
```

The modulo bias is about 2^-250 for any realistic pool size, so it is not a
factor.

### Checking it yourself

The site does it for you at `/verify/<giveaway_id>`, in the browser, with
WebCrypto. It shows a green line only when all three checks pass. To do it by
hand, see the four steps printed on that page, or run `fair.verify()` in Python.

### بالعربي

السحبة بتعلن هاش البذرة **قبل** ما حد يشترك، والبذرة نفسها تتنشر بعد السحب مع
قائمة المشاركين المجمّدة. أي حد يقدر يعيد الحساب ويتأكد إن الفائزين هم نفس
الناتج، من غير ما يثق في حد. صفحة `/verify/<id>` بتعمل الحساب ده بنفسها في
المتصفح وبتقولك لو فيه أي حاجة مش مطابقة.

### What the proof does not cover

People removed for leaving the channel are listed in `excluded_ids` and their
number is published with the result. The list is chosen by the bot at draw time,
so it is visible rather than silent, but it is the one part a reader has to
trust. Turning `RECHECK_ON_DRAW` off removes the question entirely, at the cost
of letting people join and leave.

---

## Tests

No token, no database, no network:

```bash
python3 tests/selftest.py    # commit/reveal, draw spread, copy parity, page sanity
python3 tests/test_app.py    # routes with a fake Firestore and a fake Telegram
```

`test_app.py` needs Flask (`pip install flask`).

---

## Files

| File | What is in it |
| --- | --- |
| `index.py` | Flask routes: webhook, cron tick, public API, mini app, verifier page |
| `handlers.py` | every command, the panel, join, the draw state machine |
| `store.py` | all Firestore access, transactions, locks |
| `fair.py` | commit, reveal, winner selection, verification |
| `texts.py` | every user-facing string, Arabic and English |
| `tg.py` | Telegram Bot API client with timeouts |
| `config.py` | environment variables |
| `app.html` | the mini app (wheel, countdown, proof) |
| `firestore.rules` | deny all client access |

To change copy, edit `texts.py`. Both languages must keep the same keys, and
`tests/selftest.py` fails if they drift.

---

## Limits worth knowing

* **Serverless time.** One invocation may spend `DRAW_TIME_BUDGET` (6s by
  default) on a draw. A 5000-entry giveaway with subscription re-checks takes a
  few ticks to finish. It never produces a partial result: the result is written
  once, in a transaction.
* **Telegram rate limits.** Subscription checks run 8 at a time. Joining is one
  API call, one Firestore transaction.
* **Timed draws on Hobby.** They fire on the next bot update, mini app poll, or
  cron hit. Add an external pinger if a draw must land on the minute.
* **Account age.** Telegram does not expose account age, so "fake account"
  filtering is limited to the channel-subscription check.
