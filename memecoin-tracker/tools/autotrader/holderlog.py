#!/usr/bin/env python3
"""Großhalter beim Einstieg mitschreiben (Nachtrag 14.12.2026 11:20 UTC in VORAB_PHASE11.md).

Liest dieselben Migriert-Kaufsignale wie der Papier-Auto-Trader (neue Zeilen in PAPIERTEST/beobachtungen.jsonl,
gleiche Auswahl `autotrader.migrated`). Für jeden Coin holt es höchstens einmal in 2 h den Rugcheck-Bericht und schreibt
nach ORDNER/holder.jsonl: mint, sig_ts, ts (Abrufzeit), top1_pct (größter Halter ohne Pool-Konten), top10_pct, holders,
risks. Zugeordnet wird beim Auswerten über Coin und Zeit (Abruf höchstens 90 s vom Einstieg entfernt).
Am Handeln des Auto-Traders ändert das nichts.

  python3 holderlog.py ORDNER messen --papiertest PAPIERTEST --minuten 115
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
MAX_VERZUG_S = 90      # Abruf mehr als 90 s vom Einstieg entfernt zählt nicht (Stand wäre nicht mehr der beim Kauf)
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


def messen(folder: str, papiertest: str, minuten: float) -> None:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from autotrader import migrated  # gleiche Auswahl wie der Auto-Trader
    out_f = os.path.join(folder, "holder.jsonl")
    obs_f = os.path.join(papiertest, "beobachtungen.jsonl")
    last: Dict[str, float] = {}
    if os.path.exists(out_f):
        for line in open(out_f):
            try:
                rec = json.loads(line)
                last[rec["mint"]] = max(last.get(rec["mint"], 0), rec["ts"])
            except (ValueError, KeyError):
                pass
    off = os.path.getsize(obs_f) if os.path.exists(obs_f) else 0
    end = time.time() + minuten * 60
    n = 0
    while time.time() < end:
        rows = []
        if os.path.exists(obs_f) and os.path.getsize(obs_f) > off:
            with open(obs_f, "rb") as f:
                f.seek(off)
                data = f.read()
            cut = data.rfind(b"\n") + 1
            off += cut
            for line in data[:cut].splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
        for r in rows:
            now = time.time()
            if not migrated(r, now):
                continue
            mint = r["key"].split(":", 1)[1]
            if now - last.get(mint, 0) < 7200:
                continue
            last[mint] = now
            rep = fetch(mint)
            rec = {"mint": mint, "sig_ts": r.get("ts"), "ts": round(time.time(), 1)}
            rec.update(holder_stats(rep) if rep else {"fehler": True})
            with open(out_f, "a") as f:
                f.write(json.dumps(rec) + "\n")
            n += 1
        time.sleep(3)
    print(f"{time.strftime('%d.%m. %H:%M:%S', time.gmtime())} UTC: {n} Migriert-Signale gemessen")


def verdaechtig(r: Dict[str, Any]) -> bool:
    ex = r["pol"]["fest50"].get("exits") or []
    return len(ex) == 1 and ex[0][3] / r["stake_sol"] - 1 - ex[0][1] > 0.5


def gruppen(trades: List[Dict[str, Any]], holder: Dict[str, List[Dict[str, Any]]], ab: float) -> Dict[str, List[float]]:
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
        hs = [h for h in holder.get(r["mint"], []) if abs(h["ts"] - r["entry_ts"]) <= MAX_VERZUG_S]
        h = min(hs, key=lambda h: abs(h["ts"] - r["entry_ts"])) if hs else None
        ret = r["pol"]["fest50"]["ret"]
        if not h or h.get("fehler"):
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
    holder: Dict[str, List[Dict[str, Any]]] = {}
    hf = os.path.join(folder, "holder.jsonl")
    if os.path.exists(hf):
        for line in open(hf):
            rec = json.loads(line)
            holder.setdefault(rec["mint"], []).append(rec)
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
    ap.add_argument("--papiertest", default="")
    ap.add_argument("--ab", type=float, default=0)
    a = ap.parse_args()
    if a.modus == "messen":
        messen(a.folder, a.papiertest, a.minuten)
    else:
        auswerten(a.folder, a.ab)


if __name__ == "__main__":
    main()
