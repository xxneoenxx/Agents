"""Zwischenstand des Auto-Traders (Papier): je Quelle und Ausstiegsregel.

Aufruf: python3 autoeval.py ORDNER [--ab TS] [--kurz]
  --kurz  nur die Hauptregel "nachziehen" je Quelle plus Gesamtsumme (für die regelmäßigen Kurzberichte)
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import time

STAKE_EUR = 15.0
NOT_IN_ALL = {"fomo-roh", "migriert", "fomo-schnell", "fomo-sicher", "fomo-sicher-lp"}   # Zusatzvarianten, die nicht in "alle" zählen (Nachträge 12.12. 14:15 und 13.12. 16:40 UTC)


def ci(xs, n=3000):
    if len(xs) < 3:
        return None, None
    r = random.Random(7)
    ms = sorted(statistics.mean(r.choices(xs, k=len(xs))) for _ in range(n))
    return ms[int(.025 * n)], ms[int(.975 * n) - 1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--ab", type=float, default=0)
    ap.add_argument("--kurz", action="store_true")
    a = ap.parse_args()
    trades = []
    path = os.path.join(a.folder, "trades.jsonl")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                t = json.loads(line)
            except ValueError:
                continue
            if t.get("entry_ts", 0) >= a.ab:
                trades.append(t)
    try:
        st = json.load(open(os.path.join(a.folder, "state.json")))
        n_open = len(st.get("open", {}))
    except (OSError, ValueError):
        n_open = 0
    if not trades:
        print(f"Noch keine abgeschlossenen Papier-Trades (offen: {n_open}).")
        return
    t0 = min(t["entry_ts"] for t in trades)
    print(f"Auto-Trader (Papier) seit {time.strftime('%d.%m. %H:%M', time.gmtime(t0 + 3600))} Uhr: "
          f"{len(trades)} abgeschlossene Trades, {n_open} offen")
    pols = ["nachziehen"] if a.kurz else ["fest50", "nachziehen", "halb+nachziehen", "schwung"]
    srcs = sorted({t["src"] for t in trades})
    for p in pols:
        if not a.kurz:
            print(f"\n{p}:")
        allx = []
        # "alle": jeder Coin nur einmal (erster Einstieg je Coin und 2 h), auch wenn ihn mehrere Quellen meldeten
        firsts, seen = set(), {}
        for t in sorted(trades, key=lambda t: t["entry_ts"]):
            if t["src"] in NOT_IN_ALL:      # Zusatzvarianten (z. B. fomo-roh) zählen nicht in "alle"
                continue
            if t["entry_ts"] >= seen.get(t["mint"], 0):
                seen[t["mint"]] = t["entry_ts"] + 7200
                firsts.add(t["id"])
        for s in srcs + ["alle"]:
            xs = [t["pol"][p]["ret"] * 100 for t in trades if (t["src"] == s or (s == "alle" and t["id"] in firsts))
                  and t["pol"].get(p, {}).get("ret") is not None]
            if s != "alle":
                allx += xs
            if not xs:
                continue
            lo, hi = ci(xs)
            best = max(xs)
            rest = [x for x in xs if x != best] or [0]
            span = f" ({lo:+.0f}..{hi:+.0f})" if lo is not None else ""
            liq10 = [t["pol"][p]["ret"] * 100 for t in trades if (t["src"] == s or (s == "alle" and t["id"] in firsts))
                     and t["pol"].get(p, {}).get("ret") is not None and (t.get("liq") or 0) >= 10_000]
            l10 = f" | Pools ab 10k $: {len(liq10)} Tr. Ø {statistics.mean(liq10):+.1f} %" if liq10 else ""
            print(f"  {s:11s} {len(xs):4d} Tr. Ø {statistics.mean(xs):+6.1f} %{span}, im Plus {sum(x > 0 for x in xs)}, "
                  f"Summe {sum(xs) * STAKE_EUR / 100:+7.2f} €, bester {best:+.0f} %, ohne ihn Ø {statistics.mean(rest):+.1f} %"
                  f"{l10}")
    # Verzögerungstest: Verkaufsangebot 10 s nach der Entscheidung (ab Nachtrag 10.12.)
    dpath = os.path.join(a.folder, "delay.jsonl")
    if os.path.exists(dpath):
        per = {}
        for line in open(dpath, encoding="utf-8"):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            key = (d["pol"], d["id"])
            e = per.setdefault(key, [0.0, d["stake_sol"]])
            e[0] += d.get("sol_10s", 0.0) - d["sol"]
        for p in (["nachziehen"] if a.kurz else ["fest50", "nachziehen", "halb+nachziehen", "schwung"]):
            xs = [v[0] / v[1] * 100 for (pp, _), v in per.items() if pp == p and v[1]]
            if xs:
                print(f"Verzögerungstest ({p}): Verkauf 10 s später ändert das Ergebnis im Schnitt um {statistics.mean(xs):+.1f} "
                      f"Prozentpunkte je Trade (positiv = später wäre besser gewesen; {len(xs)} Trades)")
    if not a.kurz:
        big = sorted(trades, key=lambda t: -(t["pol"]["nachziehen"]["ret"] or -9))[:5]
        print("\nBeste Trades (nachziehen):")
        for t in big:
            ex = t["pol"]["nachziehen"]["exits"]
            print(f"  {time.strftime('%d.%m. %H:%M', time.gmtime(t['entry_ts'] + 3600))} {t['src']:10s} "
                  f"{str(t.get('name'))[:14]:14s} {t['pol']['nachziehen']['ret'] * 100:+6.1f} % (Hoch {t['peak_r'] * 100:+.0f} %, "
                  f"raus nach {ex[-1][0] // 60 if ex else '?'} min)")


if __name__ == "__main__":
    main()
