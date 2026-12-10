"""Auswertung der KOL-Wallets: Was hätte es gebracht, ihren Käufen zu folgen?

Für jeden Kauf einer beobachteten Wallet (je Wallet und Coin höchstens einer pro 2 h) werden Minutenkerzen des
größten Pools von GeckoTerminal geholt und vier Varianten nachgerechnet:
  Hand/Plan       Kauf 135 s nach der Wallet (Erkennung ~75 s + 60 s bis zum Kauf in Fomo), Plan +50 % / −25 % /
                  10 min mit Meldungen wie heute (Kurs mit 45 s Verzug alle 30 s, Verkauf 30 s danach), Fomo-Kosten
  Hand/Spiegeln   Kauf wie oben, Verkauf 135 s nachdem die Wallet selbst verkauft (spätestens nach 6 h), Fomo-Kosten
  Auto/Plan       Kauf 20 s nach der Wallet, Ausstieg direkt nach Blockchain-Kurs, 0,1 % Gebühr je Seite (eigene Wallet)
  Auto/Spiegeln   Kauf 20 s nach der Wallet, Verkauf 20 s nach ihrem Verkauf, 0,1 % Gebühr je Seite
Alle Varianten mit Pool-Gebühr und Preis-Impact (wie die Bilanz des Bots); fällt der Kurs auf ≤ 20 % des Einstiegs,
zählt der Trade als −90 % (Rug). Dazu: das eigene Ergebnis der Wallet (SOL rein/raus je Coin) und der Kursanstieg
zwischen ihrem Kauf und unserem Einstieg.

Aufruf: python3 koleval.py ORDNER [--ab TS] [--bis TS] [--max-je-wallet 40] [--min 5] [--json out.json]
"""
from __future__ import annotations

import argparse
import bisect
import collections
import json
import os
import random
import statistics
import sys
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
from memetracker.analysis import trade_cost  # noqa: E402
from memetracker.fees import EUR_USD  # noqa: E402

GT = "https://api.geckoterminal.com/api/v2/networks/solana"
STAKE_USD = 15 * EUR_USD
SC = {"Hand/Plan": dict(delay=135, mode="plan", lag=45, poll=30, exit_delay=30, fee=None),
      "Hand/Spiegeln": dict(delay=135, mode="mirror", lag=45, poll=30, exit_delay=135, fee=None),
      "Auto/Plan": dict(delay=20, mode="plan", lag=5, poll=10, exit_delay=5, fee=0.001),
      "Auto/Spiegeln": dict(delay=20, mode="mirror", lag=5, poll=10, exit_delay=20, fee=0.001)}
# Live über Bestände (holdings.jsonl): Zeitpunkt = Erkennung durch die Abfrage, nicht der Kauf der Wallet selbst
SC_LIVE = {"Hand/Plan": dict(delay=60, mode="plan", lag=45, poll=30, exit_delay=30, fee=None),
           "Hand/Spiegeln": dict(delay=60, mode="mirror", lag=45, poll=30, exit_delay=60, fee=None),
           "Auto/Plan": dict(delay=5, mode="plan", lag=5, poll=10, exit_delay=5, fee=0.001),
           "Auto/Spiegeln": dict(delay=5, mode="mirror", lag=5, poll=10, exit_delay=5, fee=0.001)}
MIN_USD, MIN_LIQ = 50.0, 10_000.0


class Gecko:
    def __init__(self, cache_file: str, gap: float = 3.0) -> None:
        self.cache_file = cache_file
        try:
            self.cache = json.load(open(cache_file))
        except (OSError, ValueError):
            self.cache = {"pools": {}, "series": {}}
        self.gap, self.last, self.calls = gap, 0.0, 0

    def get(self, url: str) -> Optional[Dict[str, Any]]:
        for k in range(4):
            wait = self.last + self.gap - time.time()
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            self.calls += 1
            try:
                req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return json.load(resp)
            except Exception as exc:  # noqa: BLE001 – Netz: erneut versuchen, 404 = gibt es nicht
                if "404" in str(exc):
                    return None
                time.sleep(10 * (k + 1))
        return None

    def save(self) -> None:
        tmp = self.cache_file + ".tmp"
        json.dump(self.cache, open(tmp, "w"))
        os.replace(tmp, self.cache_file)

    def pool(self, mint: str) -> Optional[Dict[str, Any]]:
        if mint in self.cache["pools"]:
            return self.cache["pools"][mint]
        d = self.get(f"{GT}/tokens/{mint}/pools?page=1")
        best = None
        for p in (d or {}).get("data") or []:
            a = p.get("attributes") or {}
            liq = float(a.get("reserve_in_usd") or 0)
            if best is None or liq > best["liq"]:
                best = {"pool": a.get("address"), "liq": liq, "dex": ((p.get("relationships") or {}).get("dex") or {})
                        .get("data", {}).get("id")}
        self.cache["pools"][mint] = best
        return best

    def candles(self, mint: str, pool: str, t0: float, t1: float) -> List[List[float]]:
        """Minutenkerzen [ts, o, h, l, c, v] für [t0, t1], aus dem Zwischenspeicher, wenn sie ihn abdecken."""
        for s in self.cache["series"].get(mint, []):
            if s["t0"] <= t0 and s["t1"] >= t1:
                return s["c"]
        now = time.time()
        before = int(min(t1 + 120, now))
        limit = int(min(1000, (before - t0) / 60 + 5))
        d = self.get(f"{GT}/pools/{pool}/ohlcv/minute?aggregate=1&before_timestamp={before}&limit={limit}"
                     f"&currency=usd&token={mint}")
        ohl = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
        cs = sorted([float(x) for x in r[:6]] for r in ohl if r[4])
        self.cache["series"].setdefault(mint, []).append({"t0": t0, "t1": min(t1, before - 60), "c": cs})
        return cs


def path(cs):
    pts = []
    for ts, o, h, lo, c, v in cs:
        pts.append((ts, o))
        pts.append((ts + 59.9, c))
    return pts


def at(pts, xs, t):
    i = bisect.bisect_right(xs, t) - 1
    if i < 0:
        return pts[0][1]
    if i + 1 >= len(pts):
        return pts[-1][1]
    (t0, p0), (t1, p1) = pts[i], pts[i + 1]
    if t1 - t0 > 61:
        return p0
    return p0 + (p1 - p0) * (t - t0) / (t1 - t0) if t1 > t0 else p0


def simulate(cs, t, liq, sell_ts, delay, mode, lag, poll, exit_delay, fee, hold=600, tp=0.5, sl=0.25):
    if not cs:
        return None
    pts = path(cs)
    xs = [p[0] for p in pts]
    entry_t = t + delay
    if xs[0] > entry_t + 60:   # keine Kerzen um den Einstieg
        return None
    entry = at(pts, xs, entry_t)
    if mode == "plan":
        if xs[-1] < t + hold:
            return None
        sell, u = None, entry_t + poll
        while u <= t + hold:
            seen = at(pts, xs, u - lag) / entry - 1
            if seen >= tp or seen <= -sl:
                sell = u + exit_delay
                break
            u += poll
        sell = sell or t + hold + exit_delay
    else:
        sell = (sell_ts + exit_delay) if sell_ts else t + 6 * 3600
        sell = max(sell, entry_t + 30)
        if xs[-1] < min(sell, time.time() - 120) - 60:
            return None
        sell = min(sell, xs[-1])
    lows = [c[3] for c in cs if entry_t < c[0] <= sell]
    gross = -0.9 if lows and min(lows) <= entry * 0.2 else at(pts, xs, sell) / entry - 1
    return gross - trade_cost(STAKE_USD, liq, fee=fee), at(pts, xs, t), entry


def ci(xs, n=3000):
    r = random.Random(7)
    ms = sorted(statistics.mean(r.choices(xs, k=len(xs))) for _ in range(n))
    return ms[int(.025 * n)], ms[int(.975 * n) - 1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--ab", type=float, default=0)
    ap.add_argument("--bis", type=float, default=9e12)
    ap.add_argument("--max-je-wallet", type=int, default=40)
    ap.add_argument("--min", type=int, default=5)
    ap.add_argument("--json")
    ap.add_argument("--quelle", choices=["trades", "holdings"], default="trades")
    a = ap.parse_args()
    global SC
    if a.quelle == "holdings":
        SC = SC_LIVE
    wallets = json.load(open(os.path.join(a.folder, "wallets.json")))
    trades = []
    src = "trades.jsonl" if a.quelle == "trades" else "holdings.jsonl"
    with open(os.path.join(a.folder, src), encoding="utf-8") as fh:
        for line in fh:
            try:
                t = json.loads(line)
            except ValueError:
                continue
            if a.quelle == "holdings":
                t = {"ts": t["ts"], "wallet": t["wallet"], "mint": t["mint"], "kind": "buy" if t["kind"] == "up" else "sell",
                     "tokens": t["now"] - t["prev"], "sol": 0.0, "new": t.get("new")}
            trades.append(t)
    trades.sort(key=lambda t: t["ts"] or 0)
    sells = collections.defaultdict(list)       # (wallet, mint) -> [ts]
    own = collections.defaultdict(lambda: [0.0, 0.0])   # (wallet, mint) -> [SOL raus beim Kauf, SOL rein beim Verkauf]
    for t in trades:
        k = (t["wallet"], t["mint"])
        val = t["quote_usd"] if "quote_usd" in t else t["sol"]   # neuere Aufzeichnungen: Gegenwert in USD (auch USDC)
        if t["kind"] == "sell":
            sells[k].append(t["ts"])
            own[k][1] += val
        elif t["kind"] == "buy":
            own[k][0] += -val
    # Käufe: je Wallet und Coin höchstens einer pro 2 h, im Zeitfenster, je Wallet die jüngsten N
    busy, buys = {}, collections.defaultdict(list)
    # Frühkäufer wurden über ihre Käufe in bestimmten Gewinner-Coins ausgewählt: diese Käufe nicht mitwerten
    # (sonst wäre das Ergebnis durch die Auswahl selbst geschönt)
    chosen_on = {w: set((v.get("fruehkaeufer") or {}).get("coins") or []) for w, v in wallets.items()}
    for t in trades:
        if t["kind"] != "buy" or not (a.ab <= (t["ts"] or 0) < a.bis):
            continue
        if t["mint"] in chosen_on.get(t["wallet"], ()):
            continue
        k = (t["wallet"], t["mint"])
        if t["ts"] < busy.get(k, 0):
            continue
        busy[k] = t["ts"] + 7200
        buys[t["wallet"]].append(t)
    gk = Gecko(os.path.join(a.folder, "candles_kol.json"))
    res = collections.defaultdict(list)
    done = 0
    for w, bl in buys.items():
        for b in bl[-a.max_je_wallet:]:
            p = gk.pool(b["mint"])
            if not p or not p.get("pool"):
                continue
            later = [s for s in sells[(w, b["mint"])] if s > b["ts"]]
            sell_ts = later[0] if later and later[0] - b["ts"] <= 6 * 3600 else None
            t1 = max(b["ts"] + 900, (sell_ts or b["ts"] + 6 * 3600) + 300)
            if a.quelle == "holdings" and p["liq"] < MIN_LIQ:
                continue
            cs = gk.candles(b["mint"], p["pool"], b["ts"] - 180, t1)
            if a.quelle == "holdings":
                px = [c[4] for c in cs if c[0] <= b["ts"]]
                if not px or abs(b["tokens"]) * px[-1] < MIN_USD:
                    continue
            row = {"ts": b["ts"], "mint": b["mint"], "liq": p["liq"], "sol": -b["sol"],
                   "hold_min": (sell_ts - b["ts"]) / 60 if sell_ts else None}
            for name, kw in SC.items():
                o = simulate(cs, b["ts"], p["liq"], sell_ts, **kw)
                row[name] = o[0] if o else None
                if o and name == "Hand/Plan" and o[1]:
                    row["vorlauf"] = o[2] / o[1] - 1   # Anstieg zwischen ihrem Kauf und unserem Einstieg
            spent, back = own[(w, b["mint"])]
            row["own"] = back / spent - 1 if spent > 0 and back > 0 else None
            res[w].append(row)
            done += 1
            if done % 25 == 0:
                gk.save()
                print(f"{done} Käufe bewertet, {gk.calls} Abrufe", file=sys.stderr, flush=True)
    gk.save()

    def stat(xs):
        xs = [x * 100 for x in xs if x is not None]
        if len(xs) < 3:
            return f"{len(xs)} Tr.", None
        lo, hi = ci(xs)
        return f"{statistics.mean(xs):+.1f} % ({lo:+.0f}..{hi:+.0f})", statistics.mean(xs)

    table, summary = [], {}
    for w, rows in res.items():
        hp = [r["Hand/Plan"] for r in rows if r["Hand/Plan"] is not None]
        if len(hp) < a.min:
            continue
        cells = {n: stat([r[n] for r in rows]) for n in SC}
        own_x = [r["own"] for r in rows if r["own"] is not None]
        hold = [r["hold_min"] for r in rows if r["hold_min"] is not None]
        vl = [r["vorlauf"] for r in rows if r.get("vorlauf") is not None]
        table.append((cells["Hand/Plan"][1], w, len(hp), cells, sum(x > 0 for x in hp),
                      statistics.median(own_x) * 100 if own_x else None,
                      statistics.median(hold) if hold else None, statistics.median(vl) * 100 if vl else None))
        summary[w] = {"name": wallets.get(w, {}).get("name"), "group": wallets.get(w, {}).get("group"), "n": len(hp),
                      **{n: cells[n][1] for n in SC}, "rows": rows}
    table.sort(key=lambda x: -(x[0] if x[0] is not None else -999))
    print(f"| # | Wallet | Gruppe | Käufe | Hand/Plan | Hand/Spiegeln | Auto/Plan | Auto/Spiegeln | im Plus (Hand/Plan) | "
          f"eigenes Ergebnis (Median) | hält (Median) | Vorlauf bis Einstieg |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for i, (_, w, n, cells, plus, ownm, hold, vl) in enumerate(table, 1):
        info = wallets.get(w, {})
        print(f"| {i} | {info.get('name')} ({w[:4]}…) | {info.get('group')} | {n} | " +
              " | ".join(cells[k][0] for k in SC) +
              f" | {plus}/{n} | {'–' if ownm is None else f'{ownm:+.0f} %'} | "
              f"{'–' if hold is None else f'{hold:.0f} min'} | {'–' if vl is None else f'{vl:+.1f} %'} |")
    allrows = [r for rows in res.values() for r in rows]
    print("\nAlle Käufe zusammen: " + " | ".join(f"{n} {stat([r[n] for r in allrows])[0]}" for n in SC) +
          f" | n={len(allrows)}")
    for g in sorted({v.get("group") for v in wallets.values()}):
        rows = [r for w, rr in res.items() if wallets.get(w, {}).get("group") == g for r in rr]
        if rows:
            print(f"Gruppe {g}: " + " | ".join(f"{n} {stat([r[n] for r in rows])[0]}" for n in SC) + f" | n={len(rows)}")
    if a.json:
        json.dump(summary, open(a.json, "w"))


if __name__ == "__main__":
    main()
