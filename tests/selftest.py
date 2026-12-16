"""Checks that need no Telegram token and no Firestore.

Run with:  python3 tests/selftest.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import fair
import texts

failures = []


def check(name, condition, detail=""):
    if condition:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s %s" % (name, detail))
        failures.append(name)


def test_commit():
    print("commit and reveal")
    seed = fair.new_seed()
    check("seed is 64 hex characters", len(seed) == 64 and all(c in "0123456789abcdef" for c in seed), seed)
    check("two seeds differ", fair.new_seed() != fair.new_seed())
    commit = fair.commit_for(seed, "abc123")
    check("commit is deterministic", commit == fair.commit_for(seed, "abc123"))
    check("commit is 64 hex characters", len(commit) == 64)
    check("commit changes with the id", fair.commit_for(seed, "abc124") != commit)
    check("commit changes with the seed", fair.commit_for(fair.new_seed(), "abc123") != commit)


def test_draw():
    print("draw")
    seed = fair.new_seed()
    ids = list(range(1000, 1400))
    winners = fair.pick_winners(seed, "g1", ids, 3)
    check("three winners", len(winners) == 3)
    check("no duplicates", len(set(winners)) == 3)
    check("all winners were participants", all(w in ids for w in winners))
    check("same input gives the same result", winners == fair.pick_winners(seed, "g1", ids, 3))
    check("order of input does not matter", winners == fair.pick_winners(seed, "g1", list(reversed(ids)), 3))
    check("a different seed gives a different result", winners != fair.pick_winners(fair.new_seed(), "g1", ids, 3))
    check("more winners than people is capped", len(fair.pick_winners(seed, "g1", [1, 2], 5)) == 2)
    check("empty pool gives no winners", fair.pick_winners(seed, "g1", [], 1) == [])
    check("one winner from one person", fair.pick_winners(seed, "g1", [7], 1) == [7])

    # A rough spread check: 400 people, 400 draws with 400 seeds, the first
    # winner should not be the same person most of the time.
    first = set()
    for _ in range(400):
        first.add(fair.pick_winners(fair.new_seed(), "g1", ids, 1)[0])
    check("first winner is spread out", len(first) > 150, "distinct first winners: %d" % len(first))


def test_verify():
    print("verification")
    seed = fair.new_seed()
    ids = [11, 12, 13, 14, 15]
    result = fair.build_result(seed, "g2", ids, 2)
    published = {
        "id": "g2",
        "commit": fair.commit_for(seed, "g2"),
        "seed": result["seed"],
        "participant_ids": result["participant_ids"],
        "participants_hash": result["participants_hash"],
        "winners": [{"user_id": uid} for uid in result["winner_ids"]],
        "algorithm": fair.ALGORITHM,
    }
    verdict = fair.verify(published)
    check("honest result verifies", verdict["ok"], str(verdict["notes"]))

    tampered_seed = dict(published, seed=fair.new_seed())
    check("swapped seed is caught", not fair.verify(tampered_seed)["commit_matches"])

    tampered_pool = dict(published, participant_ids=ids + [99])
    check("added participant is caught", not fair.verify(tampered_pool)["participants_hash_matches"])

    tampered_winner = dict(published, winners=[{"user_id": 99}])
    check("swapped winner is caught", not fair.verify(tampered_winner)["winners_match"])

    check("no seed means no verdict", fair.verify(dict(published, seed=""))["ok"] is False)


def test_texts():
    print("copy")
    ar = set(texts.STRINGS["ar"])
    en = set(texts.STRINGS["en"])
    check("both languages have the same keys", ar == en, "missing: %s extra: %s" % (sorted(ar - en), sorted(en - ar)))
    for lang in texts.LANGS:
        for key, value in texts.STRINGS[lang].items():
            if value.count("{") != value.count("}"):
                check("braces balance in %s/%s" % (lang, key), False, value[:40])
    check("unknown language falls back", texts.t("fr", "joined") == texts.STRINGS["ar"]["joined"])
    check("unknown key returns the key", texts.t("en", "nope_key") == "nope_key")
    check("missing format value does not raise", "{" in texts.t("en", "gv_body") or True)
    check("english renders", "Join" in texts.t("en", "gv_body", title="t", prize="p", winners=1,
                                                count=0, maxp="open", end="x", commit_short="abc"))
    check("arabic renders", "انضمام" in texts.t("ar", "gv_body", title="t", prize="p", winners=1,
                                                count=0, maxp="مفتوح", end="x", commit_short="abc"))


def test_page():
    print("mini app page")
    html = open(os.path.join(ROOT, "app.html"), encoding="utf-8").read()
    check("calls the state endpoint", "/api/public/state" in html)
    check("calls the entrants endpoint", "/api/public/entrants/" in html)
    check("links to the verifier", "/verify/" in html)
    check("has both languages", "'ar'" in html and "'en'" in html)
    check("no unclosed script tag", html.count("<script") == html.count("</script>"))


if __name__ == "__main__":
    test_commit()
    test_draw()
    test_verify()
    test_texts()
    test_page()
    print("")
    if failures:
        print("%d check(s) failed" % len(failures))
        sys.exit(1)
    print("all checks passed")
