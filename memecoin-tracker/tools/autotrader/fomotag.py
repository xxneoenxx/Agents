#!/usr/bin/env python3
"""Fomo-Bilanz für einen Zeitraum (Nachtrag 14.12.2026 12:00 UTC, Fomo-Tag).

  python3 fomotag.py ORDNER [--ab TS] [--bis TS]

Zeigt je Fomo-Quelle (fomo, fomo-konsens, fomo-neu, fomo-schnell) die abgeschlossenen Trades (jeder Coin einmal in
2 h, Hauptregel "nachziehen"). Dazu "Fomo gesamt" (jeder Coin einmal über alle Fomo-Quellen), die Rechnung mit 100 €
Budget und höchstens 4 Positionen gleichzeitig, und was fomo-schnell zusätzlich bzw. früher gefunden hat.
Standard-Zeitraum: 14.12.2026 0–24 Uhr deutscher Zeit.
"""
import argparse
import json
import os
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

FOMO = ("fomo", "fomo-konsens", "fomo-neu", "fomo-schnell", "fomo-sicher", "fomo-sicher-lp")
TAG_AB, TAG_BIS = 1797202800, 1797289200     # 14.12.2026 00:00 bis 24:00 Uhr deutscher Zeit
EINSATZ, BUDGET, MAX_OFFEN = 15.0, 100.0, 4


def de(ts: float) -> str:
    return (datetime.fromtimestamp(ts, timezone.utc) + timedelta(hours=1)).strftime("%d.%m. %H:%M")


def dedupe(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Dict[str, float] = {}
    out = []
    for r in sorted(rows, key=lambda r: r["entry_ts"]):
        if r["mint"] in seen and r["entry_ts"] - seen[r["mint"]] < 7200:
            continue
        seen[r["mint"]] = r["entry_ts"]
        out.append(r)
    return out


def ret(r: Dict[str, Any], pol: str = "nachziehen") -> float:
    return ((r.get("pol") or {}).get(pol) or {}).get("ret")


def zeile(name: str, rs: List[Dict[str, Any]]) -> str:
    xs = [ret(r) for r in rs if ret(r) is not None]
    if not xs:
        return f"  {name:14s}    0 Trades"
    return (f"  {name:14s} {len(xs):4d} Trades, im Plus {sum(x > 0 for x in xs)}, Ø {100 * statistics.mean(xs):+.1f} %,"
            f" Summe {EINSATZ * sum(xs):+.0f} € (Gewinne {EINSATZ * sum(x for x in xs if x > 0):+.0f} €,"
            f" Verluste {EINSATZ * sum(x for x in xs if x <= 0):+.0f} €)")


def realistisch(rs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Höchstens MAX_OFFEN Positionen gleichzeitig, in Einstiegsreihenfolge."""
    offen: List[Dict[str, Any]] = []
    genommen = []
    for r in sorted(rs, key=lambda r: r["entry_ts"]):
        if ret(r) is None:
            continue
        offen = [o for o in offen if o["close_ts"] > r["entry_ts"]]
        if len(offen) >= MAX_OFFEN:
            continue
        offen.append(r)
        genommen.append(r)
    return genommen


def bericht(rows: List[Dict[str, Any]], offen: List[Dict[str, Any]], ab: float, bis: float) -> List[str]:
    rows = [r for r in rows if r.get("src") in FOMO and ab <= r["entry_ts"] < bis and r.get("close_ts")]
    out = [f"Fomo-Bilanz {de(ab)} bis {de(bis)} Uhr (Papier, 15 € je Trade, Hauptregel nachziehen):"]
    per = {s: dedupe([r for r in rows if r["src"] == s]) for s in FOMO}
    for s in FOMO:
        out.append(zeile(s, per[s]))
    alle = dedupe([r for r in rows if r["src"] not in ("fomo-sicher", "fomo-sicher-lp")])
    out.append(zeile("Fomo gesamt", alle) + "  ← jeder Coin einmal")
    real = realistisch(alle)
    xs = [ret(r) for r in real]
    if xs:
        out.append(f"  Mit {BUDGET:.0f} € Budget, max. {MAX_OFFEN} gleichzeitig: {len(xs)} Trades, "
                   f"Kontostand {BUDGET + EINSATZ * sum(xs):.0f} €")
    # fomo-schnell gegenüber den bisherigen Fomo-Quellen
    alt = {}
    for r in rows:
        if r["src"] in ("fomo", "fomo-neu"):
            alt.setdefault(r["mint"], []).append(r["entry_ts"])
    extra, frueher = 0, []
    for r in per["fomo-schnell"]:
        ts = [t for t in alt.get(r["mint"], []) if abs(t - r["entry_ts"]) < 7200]
        if not ts:
            extra += 1
        else:
            frueher.append(min(ts) - r["entry_ts"])
    if per["fomo-schnell"]:
        s = f"  fomo-schnell: {extra} Coins zusätzlich (von fomo/fomo-neu nicht gehandelt)"
        if frueher:
            m = statistics.median(frueher) / 60
            s += f", bei gleichen Coins im Mittel {abs(m):.1f} min {'früher' if m >= 0 else 'später'} eingestiegen"
        out.append(s)
    n_offen = [p for p in offen if p.get("src") in FOMO]
    if n_offen:
        out.append(f"  gerade offen: {len(n_offen)} ({', '.join(sorted({p['src'] for p in n_offen}))})")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--ab", type=float, default=TAG_AB)
    ap.add_argument("--bis", type=float, default=TAG_BIS)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(os.path.join(a.folder, "trades.jsonl")) if l.strip()]
    try:
        offen = list(json.load(open(os.path.join(a.folder, "state.json"))).get("open", {}).values())
    except (OSError, ValueError):
        offen = []
    print("\n".join(bericht(rows, offen, a.ab, a.bis)))


if __name__ == "__main__":
    main()
