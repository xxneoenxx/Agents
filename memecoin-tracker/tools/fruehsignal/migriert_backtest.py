"""Rückblick „frisch migriert“: Kauf beim ersten Auftauchen eines Coins im Papiertest, wenn sein PumpSwap-Pool
(= gerade von pump.fun migriert) noch jung ist. Grundlage der Zusatzvariante „migriert“ (VORAB_PHASE11.md,
Nachtrag 13.12. 16:40 UTC).

Aufruf: python3 migriert_backtest.py DATENORDNER   (Papiertest-Ordner mit beobachtungen.jsonl und kurse.jsonl)
Kosten 5 % je Trade (Fomo-Gebühr und Pool-Gebühr hin und zurück). Ausstiege auf den 30-s-Kursen; fällt der Kurs
zwischen zwei Abfragen unter den Stopp, zählt der tatsächlich abgefragte Kurs.
"""
import bisect
import json
import os
import random
import statistics as st
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ausbruch_backtest as B  # noqa: E402

B.COST = 0.05
PLAN10, PLAN60 = B.POLICIES["Plan 10 min (+50/-25)"], B.POLICIES["Plan 60 min (+50/-25)"]


def first_sightings(folder):
    first = {}
    with open(os.path.join(folder, "beobachtungen.jsonl")) as f:
        for line in f:
            if '"solana:' not in line or '"market"' not in line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            m = r.get("market") or {}
            if r["key"] in first or not m.get("created_at_ms") or not m.get("price_usd"):
                continue
            first[r["key"]] = (r["ts"], m.get("dex"), (r["ts"] * 1000 - m["created_at_ms"]) / 60000,
                               m.get("liquidity_usd") or 0)
    return first


def boot(v, n=4000):
    random.seed(7)
    m = sorted(st.mean(random.choices(v, k=len(v))) for _ in range(n))
    return m[int(.025 * n)], m[int(.975 * n)]


def trades(data, first, max_age, delay=0, policy=PLAN10, min_liq=5000, min_age=0):
    out = []
    for k, (t0, dex, age, liq) in first.items():
        if dex != "pumpswap" or not min_age <= age <= max_age or liq < min_liq or k not in data:
            continue
        rows = data[k]
        i = bisect.bisect_left([r[0] for r in rows], t0 + delay)
        if i < len(rows) and rows[i][0] - t0 - delay <= 90:
            out.append((t0, B.exit_ret(rows, i, **policy)[0]))
    return out


def show(label, tr):
    v = [r for _, r in tr]
    if not v:
        print(f"  {label}: keine")
        return
    lo, hi = boot(v)
    print(f"  {label:44s} {len(v):4d} Tr. Ø {100 * st.mean(v):+6.1f} % (95 %: {100 * lo:+.1f} … {100 * hi:+.1f}), "
          f"im Plus {sum(1 for x in v if x > 0)}, Summe {15 * sum(v):+.0f} €")


if __name__ == "__main__":
    folder = sys.argv[1]
    B.KURSE = os.path.join(folder, "kurse.jsonl")
    data, first = B.load(min_liq=0), first_sightings(folder)
    print(f"Kosten {B.COST * 100:.0f} % je Trade, Einstieg beim ersten Auftauchen im Tracker")
    show("PumpSwap-Pool <= 30 min, Plan 10 min", trades(data, first, 30))
    show("PumpSwap-Pool <= 30 min, Plan 60 min", trades(data, first, 30, policy=PLAN60))
    show("PumpSwap-Pool <= 10 min, Plan 10 min (Variante)", trades(data, first, 10))
    show("PumpSwap-Pool 10–30 min, Plan 10 min", trades(data, first, 30, min_age=10.0001))
    for d in (30, 60, 120):
        show(f"<= 30 min, Einstieg {d} s später, Plan 10 min", trades(data, first, 30, delay=d))
    days = {}
    for t0, r in trades(data, first, 30):
        days.setdefault(time.strftime("%d.%m.", time.gmtime(t0 + 3600)), []).append((t0, r))
    for d, tr in sorted(days.items()):
        show(f"Tag {d}", tr)
