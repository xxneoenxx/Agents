"""Aufruf: python3 ausbruch_backtest.py DATENORDNER [-v]   (DATENORDNER = Papiertest-Ordner mit kurse.jsonl)

Backtest „Ausbruch nach Ruhephase“ auf den 30-s-Kursen des Papiertests (kurse.jsonl, nur Solana).

So sieht es ein Live-Wächter, der bekannte Coins alle 30 s abfragt: Ruhephase = die 60 min bis 5 min vor jetzt
(lückenlos beobachtet, Spanne max/min <= RANGE). Ausbruch = aktueller Kurs über dem Hoch der Ruhephase und mindestens
JUMP über deren Median. Einstieg zum aktuellen Kurs plus Kosten, je Coin höchstens ein Signal in 2 h.
"""
import bisect
import collections
import json
import os
import statistics as st
import sys
import time

D = os.path.dirname(os.path.abspath(__file__))
KURSE = os.path.join(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ".", "kurse.jsonl")
COST = 0.02


def load(min_liq=5000):
    ser = collections.defaultdict(list)
    with open(KURSE) as f:
        for line in f:
            if not line.startswith('{"ts":') or '"solana:' not in line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            p = r.get("price")
            if p and p > 0:
                ser[r["key"]].append((r["ts"], p, r.get("liq") or 0))
    out = {}
    for k, rows in ser.items():
        rows.sort()
        if len(rows) >= 150 and max(x[2] for x in rows) >= min_liq:
            out[k] = rows
    return out


def signals(rows, rng=1.35, jump=0.20, min_liq=5000, calm=3600, lag=300, cooldown=7200):
    ts = [r[0] for r in rows]
    out, last = [], -1e18
    for i, (t, p, liq) in enumerate(rows):
        if t - last < cooldown or liq < min_liq:
            continue
        a = bisect.bisect_left(ts, t - calm - lag)
        b = bisect.bisect_right(ts, t - lag)
        win = rows[a:b]
        if len(win) < 90 or win[0][0] > t - calm - lag + 120:
            continue
        if max(win[j + 1][0] - win[j][0] for j in range(len(win) - 1)) > 180:
            continue
        prices = [w[1] for w in win]
        hi, lo = max(prices), min(prices)
        if hi / lo > rng or p <= hi or p < st.median(prices) * (1 + jump):
            continue
        # nur das erste Überschreiten zählen: vor 1 min war der Kurs noch nicht so hoch
        j = bisect.bisect_left(ts, t - 60)
        if j < i and rows[j][1] >= st.median(prices) * (1 + jump):
            continue
        out.append(i)
        last = t
    return out


def exit_ret(rows, i, target, stop, max_min, trail=None):
    t0, entry, _ = rows[i]
    peak, ok = entry, False
    for t, p, _ in rows[i + 1:]:
        if t > t0 + max_min * 60:
            ok = True
            break
        s = entry * (1 + stop)
        if trail is not None and peak >= entry * (1 + trail[0]):
            s = max(s, peak * (1 - trail[1]))
        if p <= s:
            return p / entry - 1 - COST, True
        if target is not None and p >= entry * (1 + target):
            return p / entry - 1 - COST, True
        peak = max(peak, p)
        last = p
    else:
        last = rows[-1][1]
    # Zeit abgelaufen (ok) oder Kurse enden vorher (Coin nicht mehr verfolgt)
    prev = [p for t, p, _ in rows[i + 1:] if t <= t0 + max_min * 60]
    return ((prev[-1] if prev else entry) / entry - 1 - COST), ok or bool(prev)


POLICIES = {
    "Plan 10 min (+50/-25)": dict(target=0.5, stop=-0.25, max_min=10),
    "Plan 60 min (+50/-25)": dict(target=0.5, stop=-0.25, max_min=60),
    "2x-Ziel 120 min (+100/-25)": dict(target=1.0, stop=-0.25, max_min=120),
    "nachziehen 120 min": dict(target=None, stop=-0.25, max_min=120, trail=(0.3, 0.3)),
}


def run(data, **kw):
    res = {p: [] for p in POLICIES}
    hits = []
    for k, rows in data.items():
        for i in signals(rows, **kw):
            t0, p0, liq = rows[i]
            after = [p for t, p, _ in rows[i + 1:] if t <= t0 + 7200]
            peak = max(after) / p0 - 1 if after else 0.0
            hits.append((k, t0, p0, liq, peak, len(after)))
            for p, pk in POLICIES.items():
                res[p].append(exit_ret(rows, i, **pk)[0])
    return res, hits


def fmt(v):
    if not v:
        return "keine"
    return (f"{len(v):4d} Tr. Ø {100 * st.mean(v):+6.1f} %, Median {100 * st.median(v):+6.1f} %, "
            f"im Plus {sum(1 for x in v if x > 0):3d}, Summe {15 * sum(v):+8.2f} €")


if __name__ == "__main__":
    t = time.time()
    data = load()
    print(f"{len(data)} Solana-Coins mit Kursreihen (Liquidität >= 5k), geladen in {time.time() - t:.0f} s; "
          f"Kosten {COST * 100:.0f} % je Trade")
    res, hits = run(data)
    print("\nHAUPTVARIANTE (60 min Ruhe, Spanne <= 35 %, Kurs >= 20 % über Median und über dem Hoch):")
    for p, v in res.items():
        print(f"  {p:28s} {fmt(v)}")
    peaks = [h[4] for h in hits]
    if peaks:
        print(f"  Höchststand in den 2 h danach: Median {100 * st.median(peaks):+.0f} %, >= +50 %: "
              f"{sum(1 for x in peaks if x >= .5)}, >= +100 %: {sum(1 for x in peaks if x >= 1)}, "
              f"nie über +10 %: {sum(1 for x in peaks if x < .1)}")
    print("\nEMPFINDLICHKEIT (Ø je Trade: Plan 60 min | nachziehen):")
    for rng in (1.25, 1.35, 1.5):
        for jump in (0.15, 0.2, 0.3):
            r, _ = run(data, rng=rng, jump=jump)
            a, b = r["Plan 60 min (+50/-25)"], r["nachziehen 120 min"]
            if a:
                print(f"  Spanne {rng:.2f} Sprung {jump:.0%}: {len(a):3d} Tr. | {100 * st.mean(a):+6.1f} % | "
                      f"{100 * st.mean(b):+6.1f} %")
    for liq in (10000, 20000):
        r, _ = run(data, min_liq=liq)
        print(f"  nur Liquidität >= {liq // 1000}k: Plan60 {fmt(r['Plan 60 min (+50/-25)'])}")

    if "-v" in sys.argv:
        for k, t0, p0, liq, peak, n in sorted(hits, key=lambda h: h[1]):
            print(f"  {time.strftime('%d.%m. %H:%M', time.gmtime(t0 + 3600))} {k[7:17]} liq {liq / 1000:5.0f}k "
                  f"Hoch 2h {100 * peak:+5.0f} %  ({n} Kurse danach)")
