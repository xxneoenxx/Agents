"""Calls eines Kanals mit Blockchain-Kursen (GeckoTerminal) nachrechnen: Kauf 60 s nach dem Post zum echten Kurs,
dann (a) unser Plan (Ziel +50 %, Notbremse −25 %, 10 min, Verkauf 30 s nach dem Auslöser), (b) 1 h halten,
(c) 24 h halten; dazu das Hoch binnen 24 h (das, was Kanäle als „Xx“ bewerben). Kosten wie bei Fomo mit 15 €.
Nur der erste Post je Vertragsadresse zählt als Call. Aufruf: evaluate.py calls_KANAL.jsonl [jeder_n] > ergebnis.jsonl"""
import bisect, json, sys, time, urllib.request
sys.path.insert(0, "/home/user/Agents/memecoin-tracker")
from memetracker.analysis import trade_cost
from memetracker.fees import EUR_USD
GT = "https://api.geckoterminal.com/api/v2/networks/solana"
step = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 1
def get(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                time.sleep(2.6)            # unter 25 Abfragen pro Minute
                return json.load(r)
        except Exception as exc:
            if "404" in str(exc):
                return None
            time.sleep(8 * (attempt + 1))
    return None
def candles(pool, before, agg, limit, tf="minute"):
    d = get(f"{GT}/pools/{pool}/ohlcv/{tf}?aggregate={agg}&before_timestamp={int(before)}&limit={limit}&currency=usd")
    rows = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    return sorted([float(x) for x in r[:6]] for r in rows if r[4])
def path(cs, span):
    pts = []
    for ts, o, h, lo, c, v in cs:
        pts.append((ts, o)); pts.append((ts + span - 0.1, c))
    return pts
def at(pts, t):
    xs = [p[0] for p in pts]
    i = bisect.bisect_right(xs, t) - 1
    if i < 0:
        return None
    if i + 1 >= len(pts):
        return pts[-1][1]
    (t0, p0), (t1, p1) = pts[i], pts[i + 1]
    if t1 - t0 > 61 and t1 - t0 < 899 or t1 - t0 > 901:
        return p0
    return p0 + (p1 - p0) * (t - t0) / (t1 - t0) if t1 > t0 else p0
calls, seen = [], set()
for line in open(sys.argv[1]):
    r = json.loads(line)
    for ca in r["cas"][:1]:
        if ca.lower() in seen:
            continue
        seen.add(ca.lower())
        calls.append({"channel": r["channel"], "ts": r["ts"], "ca": ca, "text": r["text"][:160]})
calls = calls[::step]
print(f"{len(calls)} Calls (erster Post je Adresse)", file=sys.stderr)
now = time.time()
for c in calls:
    out = dict(c)
    d = get(f"{GT}/tokens/{c['ca']}/pools?page=1")
    pools = []
    for p in (d or {}).get("data") or []:
        a = p["attributes"]
        try:
            created = time.mktime(time.strptime(a["pool_created_at"][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
        except Exception:
            created = 0
        pools.append((a["address"], created, float(a.get("reserve_in_usd") or 0), a.get("name"), (p.get("relationships") or {}).get("dex", {}).get("data", {}).get("id")))
    before = [p for p in pools if p[1] <= c["ts"] + 60]
    if not pools:
        out["status"] = "kein Pool bei GeckoTerminal"; print(json.dumps(out, ensure_ascii=False)); continue
    if not before:
        out["status"] = "beim Call noch auf der Bonding-Curve (keine Kurse)"; print(json.dumps(out, ensure_ascii=False)); continue
    pool = max(before, key=lambda p: p[2])
    out.update({"pool": pool[0], "name": pool[3], "dex": pool[4], "liq_now": pool[2]})
    m1 = candles(pool[0], c["ts"] + 3720, 1, 80)
    pts = path(m1, 60)
    entry = at(pts, c["ts"] + 60) if pts and m1[0][0] <= c["ts"] + 60 else None
    if not entry:
        out["status"] = "keine Minutenkurse zum Call-Zeitpunkt"; print(json.dumps(out, ensure_ascii=False)); continue
    cost = trade_cost(15 * EUR_USD, pool[2] or None)
    # (a) Plan
    trig, kind = c["ts"] + 660, "zeit"
    u = c["ts"] + 90
    while u <= c["ts"] + 660:
        p = at(pts, u)
        if p >= entry * 1.5:
            trig, kind = u, "ziel"; break
        if p <= entry * 0.75:
            trig, kind = u, "notbremse"; break
        u += 30
    lows = [x[3] for x in m1 if c["ts"] < x[0] <= trig + 30]
    plan = -0.9 if lows and min(lows) <= entry * 0.2 else at(pts, trig + 30) / entry - 1
    out.update({"entry": entry, "plan": max(-1.0, plan - cost), "plan_exit": kind})
    if now > c["ts"] + 3720:
        # Kein Handel mehr bis zur vollen Stunde heißt: Kurs unverändert (toter Coin) – nicht weglassen
        p1 = at(pts, c["ts"] + 3660) if m1[-1][0] >= c["ts"] + 3600 else m1[-1][4]
        out["h1"] = max(-1.0, p1 / entry - 1 - cost)
        out["h1_dead"] = m1[-1][0] < c["ts"] + 3600
    m15 = []
    if now > c["ts"] + 86400 + 900:
        m15 = candles(pool[0], c["ts"] + 86400 + 900, 15, 100)
        p15 = path(m15, 900)
        if m15:
            p24 = at(p15, c["ts"] + 86460) if m15[-1][0] >= c["ts"] + 86400 - 3600 else m15[-1][4]
            out["h24"] = max(-1.0, p24 / entry - 1 - cost)
            out["h24_dead"] = m15[-1][0] < c["ts"] + 86400 - 3600
            highs = [x[2] for x in m15 if c["ts"] + 60 <= x[0] + 900 and x[0] <= c["ts"] + 86460]
            out["peak24"] = max(highs) / entry if highs else None
    elif m1:
        hs = [x[2] for x in m1 if x[0] >= c["ts"]]
        out["peak1h"] = max(hs) / entry if hs else None
    out["status"] = "ok"
    if "--kerzen" in sys.argv:
        out["m1"] = m1
        out["m15"] = m15 if now > c["ts"] + 86400 + 900 else []
    print(json.dumps(out, ensure_ascii=False))
