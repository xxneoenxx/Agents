"""Mehrtägige Beobachtung von Telegram-Call-Kanälen (öffentliche Web-Ansicht t.me/s/KANAL).
Jeder Lauf: (1) alle Posts seit dem letzten Lauf (mit 3 h Überlappung) lesen, (2) gelöschte Posts erkennen
(früher gesehen, im selben Zeitraum jetzt nicht mehr da), (3) neue Calls registrieren (erster Post je Adresse; beim
Trend-Kanal nur „New Trending“), (4) Calls bewerten: ab 62 min alt Plan + 1 h, ab 25 h alt 24 h + Hoch.
Zustand in obs/state.json. Aufruf: observe.py run | observe.py report"""
import hashlib, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "obs", "state.json")
CHANNELS = ["solearlytrending", "SolanaScanner", "SIGNALCALLS"]
START = 1796544000  # 6.12.2026 08:00 UTC: Beginn der Beobachtung
ns = {}
src = open(os.path.join(HERE, "scrape.py")).read()
exec(src[:src.index("posts, before, cutoff")].replace("ch, hours = sys.argv[1], float(sys.argv[2])", "ch, hours = '', 0"), ns)
ev = {}
esrc = open(os.path.join(HERE, "evaluate.py")).read()
exec(esrc[:esrc.index("calls, seen = [], set()")].replace("step = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 1", "step = 1"), ev)

def load():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"last_run": START, "posts": {}, "deleted": [], "calls": {}, "runs": []}

def save(st):
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w"), ensure_ascii=False)
    os.replace(tmp, STATE)

def scrape(ch, since):
    posts, before = {}, None
    for _ in range(300):
        url = f"https://t.me/s/{ch}" + (f"?before={before}" if before else "")
        try:
            got = ns["parse"](ns["get"](url))
        except Exception as exc:
            print("Fehler", url, exc, file=sys.stderr); time.sleep(5); continue
        if not got:
            break
        for p in got:
            posts[p["id"]] = p
        oldest = min(p["id"] for p in got)
        if min(p["ts"] for p in got) < since or oldest <= 1 or oldest == before:
            break
        before = oldest
        time.sleep(1.5)
    return {pid: p for pid, p in posts.items() if p["ts"] >= since}

def is_call(ch, p):
    return bool(p["cas"]) and ("New Trending" in p["text"] if ch == "solearlytrending" else True)

def evaluate(c, stage):
    """stage 1: Plan + 1 h (+ Hoch 1 h); stage 2: 24 h + Hoch 24 h."""
    get, candles, path, at = ev["get"], ev["candles"], ev["path"], ev["at"]
    trade_cost, EUR_USD, GT = ev["trade_cost"], ev["EUR_USD"], ev["GT"]
    if "pool" not in c:
        d = get(f"{GT}/tokens/{c['ca']}/pools?page=1")
        pools = []
        for p in (d or {}).get("data") or []:
            a = p["attributes"]
            try:
                created = time.mktime(time.strptime(a["pool_created_at"][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
            except Exception:
                created = 0
            pools.append((a["address"], created, float(a.get("reserve_in_usd") or 0), a.get("name")))
        if not pools:
            c["status"] = "kein Pool"; return
        before = [p for p in pools if p[1] <= c["ts"] + 60]
        if not before:
            c["status"] = "Bonding-Curve"; return
        pool = max(before, key=lambda p: p[2])
        c.update({"pool": pool[0], "name": pool[3], "liq": pool[2]})
    cost = trade_cost(15 * EUR_USD, c.get("liq") or None)
    if stage == 1:
        m1 = candles(c["pool"], c["ts"] + 3720, 1, 80)
        pts = path(m1, 60)
        entry = at(pts, c["ts"] + 60) if pts and m1[0][0] <= c["ts"] + 60 else None
        if not entry:
            c["status"] = "keine Kurse"; return
        trig, kind, u = c["ts"] + 660, "zeit", c["ts"] + 90
        while u <= c["ts"] + 660:
            p = at(pts, u)
            if p >= entry * 1.5:
                trig, kind = u, "ziel"; break
            if p <= entry * 0.75:
                trig, kind = u, "notbremse"; break
            u += 30
        lows = [x[3] for x in m1 if c["ts"] < x[0] <= trig + 30]
        plan = -0.9 if lows and min(lows) <= entry * 0.2 else at(pts, trig + 30) / entry - 1
        p1 = at(pts, c["ts"] + 3660) if m1[-1][0] >= c["ts"] + 3600 else m1[-1][4]
        hs = [x[2] for x in m1 if x[0] >= c["ts"]]
        c.update({"entry": entry, "plan": max(-1.0, plan - cost), "plan_exit": kind, "h1": max(-1.0, p1 / entry - 1 - cost),
                  "dead1h": m1[-1][0] < c["ts"] + 3600, "peak1h": max(hs) / entry if hs else None, "status": "1h"})
    else:
        m15 = candles(c["pool"], c["ts"] + 86400 + 900, 15, 100)
        if not m15 or "entry" not in c:
            c["status"] = "24h ohne Kurse"; return
        p15 = path(m15, 900)
        p24 = at(p15, c["ts"] + 86460) if m15[-1][0] >= c["ts"] + 86400 - 3600 else m15[-1][4]
        highs = [x[2] for x in m15 if c["ts"] + 60 <= x[0] + 900 and x[0] <= c["ts"] + 86460]
        c.update({"h24": max(-1.0, p24 / c["entry"] - 1 - cost), "dead24h": m15[-1][0] < c["ts"] + 86400 - 3600,
                  "peak24": max(highs) / c["entry"] if highs else None, "status": "24h"})

def run():
    st, now = load(), time.time()
    since = max(START, st["last_run"] - 3 * 3600)
    new_calls, deleted_now = 0, []
    for ch in CHANNELS:
        got = scrape(ch, since)
        known = st["posts"].setdefault(ch, {})
        # gelöschte Posts: früher gesehen, Zeit im gelesenen Fenster, jetzt nicht mehr da
        for pid, info in list(known.items()):
            if info["ts"] >= since + 600 and int(pid) not in got and not info.get("deleted"):
                info["deleted"] = now
                deleted_now.append({"channel": ch, "id": pid, **info})
        for pid, p in got.items():
            if str(pid) not in known:
                known[str(pid)] = {"ts": p["ts"], "ca": (p["cas"] or [None])[0], "text": p["text"][:200],
                                   "h": hashlib.md5(p["text"].encode()).hexdigest()[:10]}
            if is_call(ch, p):
                ca = p["cas"][0]
                key = f"{ch}:{ca.lower()}"
                if key not in st["calls"]:
                    st["calls"][key] = {"channel": ch, "ca": ca, "ts": p["ts"], "post": pid, "text": p["text"][:200], "status": "neu"}
                    new_calls += 1
    st["deleted"] += deleted_now
    evaluated = 0
    for key, c in sorted(st["calls"].items(), key=lambda kv: kv[1]["ts"]):
        try:
            if c["status"] == "neu" and now > c["ts"] + 3720:
                evaluate(c, 1); evaluated += 1
            if c["status"] == "1h" and now > c["ts"] + 86400 + 900:
                evaluate(c, 2); evaluated += 1
        except Exception as exc:
            print("Bewertung fehlgeschlagen", key, exc, file=sys.stderr)
        if evaluated and evaluated % 20 == 0:
            save(st)
    st["last_run"] = now
    st["runs"].append({"ts": now, "new_calls": new_calls, "deleted": len(deleted_now), "evaluated": evaluated})
    save(st)
    print(f"Lauf {time.strftime('%d.%m %H:%M', time.gmtime(now))} UTC: {new_calls} neue Calls, {evaluated} Bewertungen, "
          f"{len(deleted_now)} gelöschte Posts entdeckt")
    report(st)

def report(st=None):
    import statistics
    st = st or load()
    def pf(xs):
        g = sum(x for x in xs if x > 0); l = -sum(x for x in xs if x < 0)
        return g / l if l else float("inf")
    for ch in CHANNELS:
        cs = [c for c in st["calls"].values() if c["channel"] == ch]
        line = f"{ch}: {len(cs)} Calls"
        for k, lab in (("plan", "Plan"), ("h1", "1 h"), ("h24", "24 h")):
            xs = [c[k] * 100 for c in cs if c.get(k) is not None]
            if xs:
                line += f" | {lab}: n={len(xs)} Ø {statistics.mean(xs):+.1f} % Median {statistics.median(xs):+.1f} % im Plus {sum(x > 0 for x in xs)}/{len(xs)} PF {pf(xs):.2f}"
        pk = [c["peak24"] for c in cs if c.get("peak24")]
        if pk:
            line += f" | Hoch 24 h Median {statistics.median(pk):.1f}x, ≥ 5x {sum(p >= 5 for p in pk)}/{len(pk)}"
        dels = [d for d in st["deleted"] if d["channel"] == ch]
        line += f" | gelöscht: {len(dels)} (mit Adresse {sum(1 for d in dels if d.get('ca'))})"
        print(line)

if __name__ == "__main__":
    {"run": run, "report": report}[sys.argv[1]]()
