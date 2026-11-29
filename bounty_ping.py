#!/usr/bin/env python3
"""Discord ping kad MU dobije aukciju bounty ugovora (status 'won').
Env: WARERA_API_KEY, DISCORD_WEBHOOK_URL, MU_IDS (zarezom odvojeno), ROLE_ID
ROLE_BY_MU="muid:roleid,muid:roleid" (rola po MU-u; MU bez role se ispise bez pinga)
WEBHOOK_BY_MU="muid|url,muid|url" (| jer URL ima :) opciono poseban kanal po MU-u (secret) (samo kao secret/env, nikad u kodu).
Opcije: --once (jedan prolaz), --loop SEK (petlja), --dry-run (ne salje), --send AUCTION_ID (rucna komanda).
"""
import os, sys, json, time, argparse, urllib.request, urllib.parse

API = "https://api2.warera.io/trpc/"
BATTLE_URL = "https://app.warera.io/battle/"
STATE = os.environ.get("STATE_FILE", "state.json")
UA = {"User-Agent": "curl/8.5.0"}  # Python-urllib dobija 403 od Cloudflare-a (vidi bazu znanja)

def env(name, default=""):
    return os.environ.get(name, default).strip()

def api(proc, inp):
    h = dict(UA); h["X-API-Key"] = env("WARERA_API_KEY")
    url = API + proc + "?input=" + urllib.parse.quote(json.dumps(inp))
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=20) as r:
                return json.load(r)["result"]["data"]
        except Exception as e:
            err = e; time.sleep(2 * (i + 1))
    code = getattr(err, "code", "")  # HTTP status ako postoji
    raise RuntimeError("API greska %s: %s %s" % (proc, type(err).__name__, code))  # nema URL-a/kljuca

def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return None

def save_state(ids):
    json.dump(sorted(ids)[-500:], open(STATE, "w"))

def role_for(mu_id):
    for pair in os.environ.get("ROLE_BY_MU", "").split(","):
        if ":" in pair and pair.split(":")[0].strip() == mu_id:
            return pair.split(":")[1].strip()
    if os.environ.get("ROLE_BY_MU"):
        return ""  # MU bez svoje role: ne pinguj tudju rolu
    return os.environ.get("ROLE_ID", "")  # stari rezim: jedan MU, jedna rola

def got_verb(name):
    """Srpski mnozina: 'Vukovi su dobili', 'Anakonde su dobile' (zenski rod na -e/-a)."""
    return "su dobile" if name.strip().lower().endswith(("e", "a")) else "su dobili"

def build_message(a, mu_name):
    role = role_for(a.get("currentWinner", ""))
    mention = "<@&%s>" % role if role else ""
    last = (a.get("bids") or [{}])[-1]
    exp = a.get("expiresAt", "")
    lines = [
        "%s **%s %s ugovor!**" % (mention, mu_name, got_verb(mu_name)),
        "Plaćanje: **%s** po 1M štete" % format(round((a.get("currentPerK") or 0) * 1000, 2), "g"),
        "Minimalna šteta: %s" % format(a.get("minimumDamage", 0), ","),
        "Budžet (za ceo ugovor): %s | Strana: %s" % (a.get("budget"), a.get("forCountrySide")),
        "Istekla aukcija: %s" % exp,
        "Bitka: %s%s" % (BATTLE_URL, a["battle"]),
    ]
    return {"content": "\n".join(lines), "flags": 4,  # 4 = SUPPRESS_EMBEDS (bez velike slike linka)
            "allowed_mentions": {"roles": [role] if role else [], "parse": []}}

def webhook_for(mu_id):
    for pair in os.environ.get("WEBHOOK_BY_MU", "").split(","):
        if "|" in pair and pair.split("|")[0].strip() == mu_id:
            return pair.split("|", 1)[1].strip()
    return env("DISCORD_WEBHOOK_URL")

def post_webhook(payload, dry, url=None):
    if dry:
        print("[dry-run]", json.dumps(payload, ensure_ascii=False)); return
    req = urllib.request.Request((url or env("DISCORD_WEBHOOK_URL")), data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", **UA}, method="POST")
    urllib.request.urlopen(req, timeout=20).read()

_names = {}
def mu_name(mu_id):
    if mu_id not in _names:
        try:
            _names[mu_id] = api("mu.getById", {"muId": mu_id}).get("name", "MU")
        except Exception as e:
            print("ime MU nije ucitano:", e, file=sys.stderr, flush=True)
            for pair in os.environ.get("MU_NAMES", "").split(","):
                if ":" in pair and pair.split(":")[0].strip() == mu_id:
                    return pair.split(":", 1)[1].strip()
            return "MU"
    return _names[mu_id]

def won_auctions():
    return api("mercenaryContractAuction.getPaginatedAuctions", {"status": "won", "limit": 50})["items"]

def run_once(dry):
    mus = {m.strip() for m in os.environ["MU_IDS"].split(",") if m.strip()}
    items = won_auctions()
    seen = load_state()
    ids = {a["_id"] for a in items}
    if seen is None:  # prvi prolaz: ne saljemo stare; SEED_WINDOW_SEC = koliko skoro zavrsene i dalje saljemo
        from datetime import datetime
        win = int(os.environ.get("SEED_WINDOW_SEC", "0"))
        now = time.time()
        recent = {a["_id"] for a in items if win and now - datetime.fromisoformat(a["expiresAt"].replace("Z", "+00:00")).timestamp() <= win}
        seen = ids - recent
        print("seed", len(seen), "novih u prozoru", len(recent), flush=True)
    else:
        seen = set(seen)
    for a in reversed(items):
        if a["_id"] in seen: continue
        if a.get("currentWinner") in mus:
            post_webhook(build_message(a, mu_name(a["currentWinner"])), dry, webhook_for(a["currentWinner"]))
        seen.add(a["_id"])
    save_state(seen)

def active_auctions():
    return api("mercenaryContractAuction.getPaginatedAuctions", {"status": "active", "limit": 50})["items"]

_users = {}
def user_name(uid):
    if uid not in _users:
        try:
            u = api("user.getUserLite", {"userId": uid})
            _users[uid] = u.get("username") or u.get("name") or "igrač"
        except Exception as e:
            print("ime igraca nije ucitano:", e, file=sys.stderr, flush=True)
            return "igrač"
    return _users[uid]

def build_bid_message(a, bid):
    role = role_for(bid["mu"])
    mention = "<@&%s>" % role if role else ""
    lead = a.get("currentWinner") == bid["mu"]
    lines = [
        "%s **%s: %s je dao bid na bounty ugovor**" % (mention, mu_name(bid["mu"]), user_name(bid["user"])),
        "Plaćanje: **%s** po 1M štete" % format(round((bid.get("perK") or 0) * 1000, 2), "g"),
        "Minimalna šteta: %s" % format(a.get("minimumDamage", 0), ","),
        "Budžet (za ceo ugovor): %s | Strana: %s" % (a.get("budget"), a.get("forCountrySide")),
        "Status: %s" % ("trenutno vodimo" if lead else "neko je već ispod nas"),
        "Aukcija ističe: %s" % a.get("expiresAt", ""),
        "Bitka: %s%s" % (BATTLE_URL, a["battle"]),
    ]
    return {"content": "\n".join(lines), "flags": 4,  # 4 = SUPPRESS_EMBEDS (bez velike slike linka)
            "allowed_mentions": {"roles": [role] if role else [], "parse": []}}

def check_bids(items, mus, dry, seen):
    """Javlja svaki NOV bid naseg MU-a. seen = skup kljuceva 'aukcija:bidAt:igrac' (u memoriji)."""
    first = seen is None
    seen = set() if first else seen
    for a in items:
        for b in a.get("bids") or []:
            if b.get("mu") not in mus: continue
            k = "%s:%s:%s" % (a["_id"], b.get("bidAt"), b.get("user"))
            if k in seen: continue
            seen.add(k)
            if not first:
                try: post_webhook(build_bid_message(a, b), dry, webhook_for(b["mu"]))
                except Exception as e: print("bid poruka nije poslata:", type(e).__name__, file=sys.stderr, flush=True)
    return seen

def active_deadlines(mus, items):
    """expiresAt (epoch) aktivnih aukcija koje trenutno vodi neki od nasih MU-ova."""
    from datetime import datetime
    out = []
    for a in items:
        if a.get("currentWinner") in mus:
            out.append(datetime.fromisoformat(a["expiresAt"].replace("Z", "+00:00")).timestamp())
    return out

def smart_loop(dry, idle=20, fast=1.0):
    """Retko proverava; 1 s oko roka isteka aukcije koju vodi nas MU (brzi ping)."""
    mus = {m.strip() for m in os.environ["MU_IDS"].split(",") if m.strip()}
    try:  # start poruka BEZ pinga (parse: [] i roles: [])
        names = ", ".join(mu_name(m) for m in sorted(mus))
        post_webhook({"content": "Bot pokrenut. Prati aukcije MU-ova: %s." % names,
                      "flags": 4, "allowed_mentions": {"parse": [], "roles": []}}, dry)
    except Exception as e:
        print("start poruka nije poslata:", type(e).__name__, file=sys.stderr, flush=True)
    bid_seen = None  # prvi prolaz samo upamti postojece bidove, ne salje
    while True:
        try:
            run_once(dry)
            now = time.time()
            items = active_auctions()
            if os.environ.get("BID_NOTIFY", "1") != "0":
                bid_seen = check_bids(items, mus, dry, bid_seen)
            soon = [d for d in active_deadlines(mus, items) if d + 15 > now]
            wait = idle
            if soon:
                nxt = min(soon)
                if nxt - now <= idle: wait = max(fast, 0) if now >= nxt - 1 else max(nxt - now - 0.5, fast)
        except Exception as e:
            print("greska:", e, file=sys.stderr); wait = idle
        time.sleep(wait)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--once", action="store_true"); p.add_argument("--loop", type=int)
    p.add_argument("--dry-run", action="store_true"); p.add_argument("--smart", action="store_true"); p.add_argument("--send")
    a = p.parse_args()
    if a.send:
        for x in won_auctions() + api("mercenaryContractAuction.getPaginatedAuctions", {"status": "active", "limit": 50})["items"]:
            if x["_id"] == a.send:
                post_webhook(build_message(x, mu_name(x.get("currentWinner", ""))), a.dry_run); return
        sys.exit("aukcija nije nađena")
    if a.smart:
        smart_loop(a.dry_run); return
    if a.loop:
        while True:
            try: run_once(a.dry_run)
            except Exception as e: print("greska:", e, file=sys.stderr)
            time.sleep(a.loop)
    else:
        run_once(a.dry_run)

if __name__ == "__main__":
    main()
