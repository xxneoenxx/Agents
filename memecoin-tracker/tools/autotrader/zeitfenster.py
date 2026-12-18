"""Zeitfenster je Quelle für den Auto-Trader (Papier), Nachtrag 14.12.2026 in VORAB_PHASE11.md.

Lernen:  python3 zeitfenster.py ORDNER lernen [--bis TS] [--aus fenster.json]
         Ergebnis je Quelle und 4-Stunden-Block (deutsche Zeit) aus allen Trades vor --bis; mit --aus werden die
         gewählten Blöcke gespeichert (Regel siehe waehle()).
Prüfen:  python3 zeitfenster.py ORDNER pruefen --fenster fenster.json [--ab TS]
         nur Trades ab --ab: je Quelle alle Trades, im Fenster, außerhalb und Unterschied mit 95-%-Spanne.

Gezählt wird je Quelle jeder Coin einmal in 2 h, ohne „verdächtige“ Trades (Nachtrag 14.12. 04:00 UTC).
Hauptregel: „fest50“ für migriert, sonst „nachziehen“.

Mit --honeypot-cache DATEI (Überprüfung 15.12.2026, Cache von ehrlich.py) zählen Trades, bei denen das Token-Konto der
kopierten Wallet eingefroren ist, als −100 %. Sonst würden Fenster nach Honeypot-„Gewinnen“ gewählt.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
BLOCK_H = 4
BLOCKS = list(range(24 // BLOCK_H))
MIN_N = 15                      # so viele Trades braucht ein Block, damit er selbst entscheidet
MIGRIERT_START = 1797183000     # 13.12.2026 17:30 UTC (Nachtrag 13.12. 16:40 UTC)
STAKE_EUR = 15.0
NOT_IN_ALL = {"fomo-roh", "migriert", "fomo-schnell", "fomo-sicher", "fomo-sicher-lp"}


def main_policy(src: str) -> str:
    return "fest50" if src == "migriert" else "nachziehen"


def block_of(ts: float) -> int:
    return datetime.fromtimestamp(ts, timezone.utc).astimezone(BERLIN).hour // BLOCK_H


def block_name(b: int) -> str:
    return f"{b * BLOCK_H:02d}–{(b + 1) * BLOCK_H:02d} Uhr"


def suspicious(t: dict) -> bool:
    p = (t.get("pol") or {}).get("fest50") or {}
    ex = p.get("exits") or []
    if len(ex) != 1 or ex[0][2] < 0.999 or not t.get("stake_sol"):
        return False
    _secs, mid, _frac, sol = ex[0]
    return sol / t["stake_sol"] - 1 - mid > 0.5


def load(folder: str) -> list:
    out = []
    path = os.path.join(folder, "trades.jsonl")
    for line in open(path, encoding="utf-8"):
        try:
            t = json.loads(line)
        except ValueError:
            continue
        if not t.get("pol") or suspicious(t):
            continue
        if t["src"] == "migriert" and t["entry_ts"] < MIGRIERT_START:
            continue
        out.append(t)
    return out


def mark_honeypots(trades: list, cache: dict) -> int:
    """Trades mit eingefrorenem Konto der kopierten Wallet markieren (zählen dann −100 %). Gibt die Anzahl zurück."""
    n = 0
    for t in trades:
        if t.get("wallet") and cache.get(f"{t['wallet']}|{t['mint']}"):
            t["_honeypot"] = True
            n += 1
    return n


def per_source(trades: list) -> dict:
    """Quelle → Trades (je Coin einmal in 2 h) mit Ergebnis der Hauptregel; dazu „alle“ (jeder Coin einmal)."""
    res: dict = {}
    seen: dict = {}
    seen_all: dict = {}
    for t in sorted(trades, key=lambda t: t["entry_ts"]):
        r = t["pol"].get(main_policy(t["src"]), {}).get("ret")
        if r is None:
            continue
        if t.get("_honeypot"):
            r = -1.0
        key = (t["src"], t["mint"])
        if t["entry_ts"] >= seen.get(key, 0):
            seen[key] = t["entry_ts"] + 7200
            res.setdefault(t["src"], []).append((t["entry_ts"], r * 100, t["src"]))
        if t["src"] not in NOT_IN_ALL and t["entry_ts"] >= seen_all.get(t["mint"], 0):
            seen_all[t["mint"]] = t["entry_ts"] + 7200
            res.setdefault("alle", []).append((t["entry_ts"], r * 100, t["src"]))
    return res


def waehle(rows: list) -> list:
    """Gewählte Blöcke einer Quelle: Block mit ≥ MIN_N Trades an, wenn sein Ø > 0; Block mit weniger Trades an,
    wenn die Quelle insgesamt Ø > 0 hat."""
    if not rows:
        return []
    total = statistics.mean(r for _, r, _ in rows)
    on = []
    for b in BLOCKS:
        xs = [r for ts, r, _ in rows if block_of(ts) == b]
        if (len(xs) >= MIN_N and statistics.mean(xs) > 0) or (len(xs) < MIN_N and total > 0):
            on.append(b)
    return on


def ci(xs: list, n: int = 3000):
    if len(xs) < 3:
        return None, None
    rnd = random.Random(7)
    ms = sorted(statistics.mean(rnd.choices(xs, k=len(xs))) for _ in range(n))
    return ms[int(.025 * n)], ms[int(.975 * n) - 1]


def diff_ci(a: list, b: list, n: int = 3000):
    if len(a) < 3 or len(b) < 3:
        return None, None
    rnd = random.Random(11)
    ds = sorted(statistics.mean(rnd.choices(a, k=len(a))) - statistics.mean(rnd.choices(b, k=len(b)))
                for _ in range(n))
    return ds[int(.025 * n)], ds[int(.975 * n) - 1]


def fmt(xs: list) -> str:
    if not xs:
        return "–"
    lo, hi = ci(xs)
    span = f" ({lo:+.0f}..{hi:+.0f})" if lo is not None else ""
    return (f"{len(xs)} Tr. Ø {statistics.mean(xs):+.1f} %{span}, im Plus {sum(x > 0 for x in xs)}, "
            f"Summe {sum(xs) * STAKE_EUR / 100:+.0f} €")


def lernen(trades: list, bis: float, aus: str | None) -> dict:
    src = per_source([t for t in trades if t["entry_ts"] < bis])
    chosen = {}
    for s in sorted(src):
        if s == "alle":
            continue
        rows = src[s]
        chosen[s] = waehle(rows)
        print(f"\n{s} ({main_policy(s)}), gesamt {fmt([r for _, r, _ in rows])}")
        for b in BLOCKS:
            xs = [r for ts, r, _ in rows if block_of(ts) == b]
            mark = "AN " if b in chosen[s] else "aus"
            print(f"  {mark} {block_name(b)}: {fmt(xs)}")
    if aus:
        json.dump({"bis": bis, "block_h": BLOCK_H, "min_n": MIN_N, "fenster": chosen}, open(aus, "w"), indent=1)
        print(f"\ngespeichert: {aus}")
    return chosen


def pruefen(trades: list, fenster: dict, ab: float) -> None:
    src = per_source([t for t in trades if t["entry_ts"] >= ab])
    for s in sorted(src):
        rows = src[s]
        if s == "alle":
            inn = [r for ts, r, q in rows if block_of(ts) in fenster.get(q, BLOCKS)]
            out = [r for ts, r, q in rows if block_of(ts) not in fenster.get(q, BLOCKS)]
        else:
            on = fenster.get(s, BLOCKS)
            inn = [r for ts, r, _ in rows if block_of(ts) in on]
            out = [r for ts, r, _ in rows if block_of(ts) not in on]
        lo, hi = diff_ci(inn, out)
        d = (f"Unterschied {statistics.mean(inn) - statistics.mean(out):+.1f} Pp. ({lo:+.1f}..{hi:+.1f})"
             if lo is not None else "Unterschied: zu wenig Daten")
        print(f"\n{s} ({main_policy(s) if s != 'alle' else 'je Quelle'}):")
        print(f"  ohne Zeitfenster: {fmt([r for _, r, _ in rows])}")
        print(f"  im Zeitfenster:   {fmt(inn)}")
        print(f"  außerhalb:        {fmt(out)}")
        print(f"  {d}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("modus", choices=["lernen", "pruefen"])
    ap.add_argument("--bis", type=float, default=float("inf"))
    ap.add_argument("--ab", type=float, default=0)
    ap.add_argument("--aus")
    ap.add_argument("--fenster")
    ap.add_argument("--honeypot-cache", help="Cache von ehrlich.py: eingefrorene Wallet/Coin-Paare zählen −100 %%")
    a = ap.parse_args()
    trades = load(a.folder)
    if a.honeypot_cache:
        with open(a.honeypot_cache, encoding="utf-8") as fh:
            n = mark_honeypots(trades, json.load(fh))
        print(f"Honeypot-Korrektur: {n} Trades mit eingefrorenem Konto der kopierten Wallet zählen −100 %")
    if a.modus == "lernen":
        lernen(trades, a.bis, a.aus)
    else:
        f = json.load(open(a.fenster))
        pruefen(trades, f["fenster"], max(a.ab, f["bis"]))


if __name__ == "__main__":
    main()
