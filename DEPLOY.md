# Deploying FairDrawSa7b

The code on this branch is finished and tested. Three things are left, and all
three need the account owner.

## 1. Firestore service account (the one real blocker)

The app talks to Firestore with the Admin SDK, because the client key cannot be
trusted with giveaway data. That needs a service account key. Creating the key
was refused earlier, and the reason is a Google Cloud **organization policy**,
not Firebase itself. Fix the policy first, then the key:

1. Open <https://console.cloud.google.com/iam-admin/orgpolicies?project=fairdrawsa7b>
   (signed in as the project owner).
2. Filter the list to the project, and find **Disable service account key creation**.
3. Open it, choose **Manage policy** → **Override parent's policy** →
   Enforcement **Off** → **Set policy**.
4. Open <https://console.cloud.google.com/iam-admin/serviceaccounts?project=fairdrawsa7b>
   → **Create service account** → name `fairdraw` → **Create and continue** →
   role **Cloud Datastore User** → **Done**.
5. Open the new account → **Keys** → **Add key** → **Create new key** → **JSON**.
   The file downloads once. Keep it; it cannot be downloaded again.
6. Paste the whole JSON file as the value of `FIREBASE_SERVICE_ACCOUNT` in Vercel
   (Settings → Environment Variables → Production and Preview).

If step 3 is not allowed (the policy is owned by an organization you do not
administer), stop here and say so: the fallback is to move the data layer to a
Postgres database (Supabase, or the Vercel marketplace integration), which means
rewriting `store.py`. That is a code change, not a click.

## 2. Environment variables (Vercel → Settings → Environment Variables)

| Name | Value |
| --- | --- |
| `BOT_TOKEN` | already set (from @BotFather) |
| `FIREBASE_PROJECT_ID` | `fairdrawsa7b` (already set) |
| `FIREBASE_SERVICE_ACCOUNT` | the JSON from step 1 |
| `WEBHOOK_SECRET` | new: `openssl rand -hex 32` |
| `CRON_SECRET` | new: `openssl rand -hex 32` |
| `PUBLIC_BASE_URL` | `https://fairdrawsa7b.vercel.app` |
| `OWNER_IDS` | optional, your numeric Telegram id (get it from @userinfobot) |

`WEBHOOK_SECRET` and `CRON_SECRET` must be different from each other. Nothing
else is required; `DEFAULT_LANG`, `CHANNEL_ID` and the draw limits have
defaults.

## 3. Point Telegram at the new webhook

After the deploy is green:

```bash
curl -X POST https://fairdrawsa7b.vercel.app/setup \
  -H "Authorization: Bearer $CRON_SECRET"
```

This registers the webhook with the secret token, so forged updates are
rejected. Run it again any time the URL changes.

## 4. Check

```bash
curl https://fairdrawsa7b.vercel.app/health
```

Every flag must be `true`. `service_account: false` means step 1 did not land.

## What was wrong with the old deployment

`main` has no `requirements.txt`, and `index.py` imports Flask and
python-telegram-bot. Vercel installs nothing, so the function crashes on import
and every route returns 500. The Firestore rules also reject unauthenticated
writes, so the old REST code could never have stored a giveaway either. This
branch fixes both: `requirements.txt` is here, and all database access goes
through the Admin SDK.

## After it is green

Merge this branch into `main`. Vercel builds on push, and the check in step 4
is the acceptance test.
