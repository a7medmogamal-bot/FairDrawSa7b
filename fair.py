"""The fairness proof: commit before the draw, reveal after.

Algorithm fairsa7b-v1
---------------------
1. When a giveaway is created the server makes a secret seed of 32 random
   bytes (64 hex characters) and publishes only its commitment:

       commit = sha256(seed + ":" + giveaway_id)

   The seed itself is stored in a collection no client can read.

2. When the draw happens the final pool of participant user ids is frozen and
   published in ascending numeric order, together with

       participants_hash = sha256(",".join(str(id) for id in sorted(ids)))

3. Winners are picked from that frozen pool:

       for i in range(winners_count):
           h = sha256(seed + ":" + participants_hash + ":" + i).hexdigest()
           index = int(h, 16) % len(pool)
           winner = pool.pop(index)

4. The seed is published with the result, so anyone can repeat steps 1 to 3 and
   get the same winners.

Why this is verifiable
----------------------
The commitment is published before anyone can enter, so the operator cannot
change the seed afterwards without breaking the published hash. The pool is
published, so the operator cannot add or remove a participant after the fact
without breaking participants_hash. Both hashes are checked by the same code
that anyone can run, and by the verifier page on the site.

What it does not prove
----------------------
The exclusion list (people who were removed for not being in the channel) is
published but is chosen by the bot at draw time, so the operator could in
principle exclude someone on purpose. Publishing the list makes that visible
rather than silent. Re-run the draw with a published exclusion list is the only
honest way to check it.
"""
import hashlib
import secrets

ALGORITHM = "fairsa7b-v1"
SEED_BYTES = 32


def new_seed():
    """A fresh secret seed, 64 hex characters."""
    return secrets.token_hex(SEED_BYTES)


def commit_for(seed, giveaway_id):
    """The public commitment published when the giveaway is created."""
    payload = "%s:%s" % (seed, giveaway_id)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def participants_hash(ids):
    """Hash of the frozen participant pool, in ascending numeric order."""
    ordered = ",".join(str(int(i)) for i in sorted(int(x) for x in ids))
    return hashlib.sha256(ordered.encode("utf-8")).hexdigest()


def pick_winners(seed, giveaway_id, ids, winners_count):
    """Return the winning user ids, in the order they were drawn."""
    pool = sorted(int(x) for x in ids)
    if not pool:
        return []
    count = max(1, int(winners_count or 1))
    phash = participants_hash(pool)
    winners = []
    for index in range(min(count, len(pool))):
        material = "%s:%s:%d" % (seed, phash, index)
        digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
        pick = int(digest, 16) % len(pool)
        winners.append(pool.pop(pick))
    return winners


def build_result(seed, giveaway_id, ids, winners_count):
    """The published result of a draw, built from the seed and the frozen pool."""
    final_ids = sorted(int(x) for x in ids)
    winners = pick_winners(seed, giveaway_id, final_ids, winners_count)
    return {
        "seed": seed,
        "seed_revealed": True,
        "participant_ids": final_ids,
        "participants_hash": participants_hash(final_ids),
        "winner_ids": winners,
        "algorithm": ALGORITHM,
    }


def verify(giveaway):
    """Check a finished giveaway the way a third party would.

    Returns a dict with one boolean per step plus a combined "ok".
    """
    result = {
        "algorithm": ALGORITHM,
        "commit_matches": False,
        "participants_hash_matches": False,
        "winners_match": False,
        "ok": False,
        "notes": [],
    }
    seed = giveaway.get("seed") or ""
    gid = giveaway.get("id") or ""
    commit = giveaway.get("commit") or ""
    ids = giveaway.get("participant_ids") or []
    phash = giveaway.get("participants_hash") or ""
    winners = [int(w.get("user_id")) for w in (giveaway.get("winners") or [])]

    if not seed:
        result["notes"].append("no seed published")
        return result
    if giveaway.get("algorithm") not in (None, ALGORITHM):
        result["notes"].append("unexpected algorithm: %s" % giveaway.get("algorithm"))

    result["commit_matches"] = commit_for(seed, gid) == commit
    if not result["commit_matches"]:
        result["notes"].append("seed does not match the published commitment")

    if ids:
        result["participants_hash_matches"] = participants_hash(ids) == phash
        if not result["participants_hash_matches"]:
            result["notes"].append("participant list does not match the published hash")

    recomputed = pick_winners(seed, gid, ids, len(winners) or 1)
    result["winners_match"] = recomputed == winners
    if not result["winners_match"]:
        result["notes"].append("recomputed winners %s do not match published %s" % (recomputed, winners))

    result["ok"] = (
        result["commit_matches"]
        and result["participants_hash_matches"]
        and result["winners_match"]
    )
    return result
