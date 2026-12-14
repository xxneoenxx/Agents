#!/usr/bin/env python3
"""Großhalter beim Einstieg mitschreiben (Nachtrag 14.12.2026 11:20 UTC in VORAB_PHASE11.md).

Liest die offenen Positionen des Papier-Auto-Traders (ORDNER/state.json). Für jede neue Position der Quelle
"migriert" holt es einmal den Rugcheck-Bericht und schreibt nach ORDNER/holder.jsonl:
  id, mint, entry_ts, ts (Abrufzeit), top1_pct (größter Halter ohne Pool-Konten), top10_pct, holders, risks.
Am Handeln des Auto-Traders ändert das nichts; ausgewertet wird es mit `holderlog.py ORDNER auswerten`.

  python3 holderlog.py ORDNER messen --minuten 115
  python3 holderlog.py ORDNER auswerten [--ab TS]
"""
import argparse
import json
import os
import statistics
import sys
import time
import urllib.request
from typing import Any, Dict, List, Optional

GRENZE_PCT = 20.0      # vorab festgelegt: größter Einzelhalter (ohne Pool) über 20 % -> Variante kauft nicht
MAX_VERZUG_S = 90      # Abruf mehr als 90 s nach dem Einstieg zählt nicht (Stand wäre nicht mehr der beim Kauf)
START_TS = 1797247200  # 14.12.2026 11:20 UTC: ab hier zählt die Variante
API = "https://api.rugcheck.xyz/v1/tokens/{}/report"


def holder_stats(rep: Dict[str, Any]) -> Dict[str, Any]:
    """Größter Halter und Top 10 ohne die Konten der Pools (Pool-Adresse ist Eigentümer des Token-Kontos)."""
    pools = set()
    for m in rep.get("markets") or []:
        pools.add(m.get("pubkey"))
        for side in ("liquidityAAccount", "liquidityBAccount"):
            owner = (m.get(side) or {}).get("owner")
            if owner:
                pools.add(owner)
    pools.discard(None)
    hs = [h for h in rep.get("topHolders") or [] if h.get("owner") not in pools and h.get("address") not in pools]
    pcts = sorted((float(h.get("pct") or 0) for h in hs), reverse=True)
    return {"top1_pct": round(pcts[0], 2) if pcts else 0.0, "top10_pct": round(sum(pcts[:10]), 2),
            "holders": rep.get("totalHolders"), "risks": [r.get("name") for r in rep.get("risks") or []][:8]}


def fetch(mint: str) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(API.format(mint), headers={"User-Agent": "memetracker-papier/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except Exception as exc:  # Netz, Rate-Limit, unbekannter Token
        print(f"rugcheck {mint[:8]}: {exc}", file=sys.stderr)
        return None


def messen(folder: str, minuten: float) -> None:
    out_f = os.path.join(folder, "holder.jsonl")
    done = set()
    if os.path.exists(out_f):
        for line in open(out_f):
            try:
                done.add(json.loads(line)["id"])
            except (ValueError, KeyError):
                pass
    end = time.time() + minuten * 60
    n = 0
    while time.time() < end:
        try:
            st = json.load(open(os.path.join(folder, "state.json")))
        except (OSError, ValueError):
            time.sleep(5)
            continue
        neu = [p for p in st.get("open", {}).values() if p.get("src") == "migriert" and p["id"] not in done]
        for p in sorted(neu, key=lambda p: p["entry_ts"]):
            done.add(p["id"])
            now = time.time()
            if now - p["entry_ts"] > MAX_VERZUG_S:
                continue          # zu spät gesehen (z. B. beim Neustart): nicht nachholen
            rep = fetch(p["mint"])
            rec = {"id": p["id"], "mint": p["mint"], "entry_ts": p["entry_ts"], "ts": round(time.time(), 1)}
            rec.update(holder_stats(rep) if rep else {"fehler": True})
            with open(out_f, "a") as f:
                f.write(json.dumps(rec) + "\n")
            n += 1
            time.sleep(1.5)
        time.sleep(5)
    print(f"{time.strftime('%d.%m. %H:%M:%S', time.gmtime())} UTC: {n} Migriert-Käufe gemessen")


def verdaechtig(r: Dict[str, Any]) -> bool:
    ex = r["pol"]["fest50"].get("exits") or []
    return len(ex) == 1 and ex[0][3] / r["stake_sol"] - 1 - ex[0][1] > 0.5


def gruppen(trades: List[Dict[str, Any]], holder: Dict[str, Dict[str, Any]], ab: float) -> Dict[str, List[float]]:
    """Migriert-Trades (fest50, bereinigt, jeder Coin einmal je 2 h) nach Großhalter-Messung aufteilen."""
    rows = sorted((r for r in trades if r.get("src") == "migriert" and r["entry_ts"] >= ab
                   and (r.get("pol") or {}).get("fest50", {}).get("ret") is not None), key=lambda r: r["entry_ts"])
    seen: Dict[str, float] = {}
    g: Dict[str, List[float]] = {"ohne Großhalter": [], "mit Großhalter": [], "nicht gemessen": []}
    for r in rows:
        if r["mint"] in seen and r["entry_ts"] - seen[r["mint"]] < 7200:
            continue
        seen[r["mint"]] = r["entry_ts"]
        if verdaechtig(r):
            continue
        h = holder.get(r["id"])
        ret = r["pol"]["fest50"]["ret"]
        if not h or h.get("fehler") or h["ts"] - h["entry_ts"] > MAX_VERZUG_S:
            g["nicht gemessen"].append(ret)
        elif h["top1_pct"] > GRENZE_PCT:
            g["mit Großhalter"].append(ret)
        else:
            g["ohne Großhalter"].append(ret)
    return g


def ci(xs: List[float], n: int = 2000) -> str:
    import random
    if len(xs) < 2:
        return ""
    rnd = random.Random(1)
    ms = sorted(statistics.mean(rnd.choices(xs, k=len(xs))) for _ in range(n))
    return f" ({100 * ms[int(0.025 * n)]:+.0f}..{100 * ms[int(0.975 * n)]:+.0f})"


def auswerten(folder: str, ab: float) -> None:
    trades = [json.loads(l) for l in open(os.path.join(folder, "trades.jsonl"))]
    holder = {}
    hf = os.path.join(folder, "holder.jsonl")
    if os.path.exists(hf):
        for line in open(hf):
            rec = json.loads(line)
            holder[rec["id"]] = rec
    alle: List[float] = []
    for name, xs in gruppen(trades, holder, max(ab, START_TS)).items():
        alle += xs
        if xs:
            print(f"  {name:16s} {len(xs):4d} Tr. Ø {100 * statistics.mean(xs):+6.1f} %{ci(xs)}, "
                  f"im Plus {sum(x > 0 for x in xs)}, Totalverlust {sum(x <= -0.99 for x in xs)}, "
                  f"Summe {15 * sum(xs):+.0f} €")
    if alle:
        print(f"  {'alle Migriert':16s} {len(alle):4d} Tr. Ø {100 * statistics.mean(alle):+6.1f} %")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("modus", choices=["messen", "auswerten"])
    ap.add_argument("--minuten", type=float, default=115)
    ap.add_argument("--ab", type=float, default=0)
    a = ap.parse_args()
    if a.modus == "messen":
        messen(a.folder, a.minuten)
    else:
        auswerten(a.folder, a.ab)


if __name__ == "__main__":
    main()
