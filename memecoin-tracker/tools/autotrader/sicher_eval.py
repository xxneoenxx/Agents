#!/usr/bin/env python3
"""Entscheidung über neues echtes Geld (Nachtrag 14.12.2026 14:50 UTC in VORAB_PHASE11.md).

  python3 sicher_eval.py ORDNER [--ab 1797259800] [--ohne-korrektur]

Je Variante (fomo-sicher, fomo-sicher-lp; zum Vergleich fomo, fomo-konsens, fomo-neu, fomo-schnell) seit --ab,
Hauptregel "nachziehen", jeder Coin einmal in 2 h:
  1. mindestens 30 Trades
  2. Ø je Trade minus 3 Prozentpunkte > 0
  3. Summe ohne den besten Trade > 0
  4. Honeypot-Korrektur: ist das Token-Konto der kopierten Wallet für den Coin eingefroren, zählt der Trade −100 %
  5. Rechnung mit 30 € Budget, höchstens 2 Positionen, 15 € Einsatz endet über 30 €
"""
import argparse
import json
import os
import statistics
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional

START = 1797259800                       # 14.12.2026 14:50 UTC
VARIANTS = ("fomo-sicher", "fomo-sicher-lp")
COMPARE = ("fomo", "fomo-konsens", "fomo-neu", "fomo-schnell")
MIN_N, HAIRCUT, STAKE, BUDGET, MAX_OPEN = 30, 0.03, 15.0, 30.0, 2
RPC = "https://api.mainnet-beta.solana.com"


def dedupe(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Dict[str, float] = {}
    out = []
    for r in sorted(rows, key=lambda r: r["entry_ts"]):
        if r["mint"] in seen and r["entry_ts"] - seen[r["mint"]] < 7200:
            continue
        seen[r["mint"]] = r["entry_ts"]
        out.append(r)
    return out


def frozen_checker() -> Callable[[str, str], bool]:
    cache: Dict[tuple, bool] = {}

    def check(wallet: str, mint: str) -> bool:
        if (wallet, mint) not in cache:
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "getTokenAccountsByOwner",
                               "params": [wallet, {"mint": mint}, {"encoding": "jsonParsed"}]}).encode()
            res = None
            for k in range(4):
                try:
                    req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json"})
                    with urllib.request.urlopen(req, timeout=20) as r:
                        res = json.load(r).get("result")
                    if res is not None:
                        break
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(2 * (k + 1))
            vals = (res or {}).get("value") or []
            cache[(wallet, mint)] = any(v["account"]["data"]["parsed"]["info"].get("state") == "frozen" for v in vals)
            time.sleep(0.3)
        return cache[(wallet, mint)]
    return check


def budget_sim(rows: List[Dict[str, Any]], rets: Dict[str, float]) -> float:
    """30 € Budget, höchstens 2 offen, 15 € je Trade; Gewinne/Verluste kommen beim Schließen zurück."""
    cash = BUDGET
    open_: List[tuple] = []
    for r in sorted(rows, key=lambda r: r["entry_ts"]):
        for o in [o for o in open_ if o[0] <= r["entry_ts"]]:
            cash += STAKE * (1 + o[1])
            open_.remove(o)
        if len(open_) >= MAX_OPEN or cash < STAKE:
            continue
        cash -= STAKE
        open_.append((r["close_ts"], rets[r["id"]]))
    return cash + sum(STAKE * (1 + o[1]) for o in open_)


def bewerten(rows: List[Dict[str, Any]], frozen: Optional[Callable[[str, str], bool]]) -> Dict[str, Any]:
    rets = {}
    n_hp = 0
    for r in rows:
        x = r["pol"]["nachziehen"]["ret"]
        if frozen and r.get("wallet") and frozen(r["wallet"], r["mint"]):
            x, n_hp = -1.0, n_hp + 1
        rets[r["id"]] = x
    xs = [rets[r["id"]] for r in rows]
    res: Dict[str, Any] = {"n": len(xs), "honeypots": n_hp}
    if not xs:
        return res
    res.update(mean=statistics.mean(xs), sum_eur=STAKE * sum(xs), plus=sum(x > 0 for x in xs),
               sum_ohne_besten=STAKE * (sum(xs) - max(xs)), konto=budget_sim(rows, rets))
    res["bed"] = {"1 mind. 30 Trades": len(xs) >= MIN_N, "2 Ø − 3 Pp > 0": res["mean"] - HAIRCUT > 0,
                  "3 ohne besten > 0": res["sum_ohne_besten"] > 0, "5 Konto 30 € → über 30 €": res["konto"] > BUDGET}
    res["ok"] = all(res["bed"].values())
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--ab", type=float, default=START)
    ap.add_argument("--ohne-korrektur", action="store_true")
    a = ap.parse_args()
    trades = [json.loads(l) for l in open(os.path.join(a.folder, "trades.jsonl")) if l.strip()]
    trades = [t for t in trades if t.get("close_ts") and t["entry_ts"] >= a.ab
              and (t.get("pol") or {}).get("nachziehen", {}).get("ret") is not None]
    frozen = None if a.ohne_korrektur else frozen_checker()
    print(f"Fomo-Varianten seit {time.strftime('%d.%m. %H:%M', time.gmtime(a.ab + 3600))} Uhr (Papier, 15 € je Trade, "
          f"nachziehen{', ohne Honeypot-Korrektur' if a.ohne_korrektur else ', mit Honeypot-Korrektur'}):")
    for src in VARIANTS + COMPARE:
        rows = dedupe([t for t in trades if t["src"] == src])
        r = bewerten(rows, frozen)
        if not r["n"]:
            print(f"  {src:15s}    0 Trades")
            continue
        line = (f"  {src:15s} {r['n']:4d} Trades, im Plus {r['plus']}, Ø {100 * r['mean']:+.1f} %, Summe {r['sum_eur']:+.0f} €,"
                f" ohne besten {r['sum_ohne_besten']:+.0f} €, 30-€-Konto → {r['konto']:.2f} €, Honeypots {r['honeypots']}")
        if src in VARIANTS:
            fehl = [k for k, v in r["bed"].items() if not v]
            line += "  ⇒ " + ("alle Bedingungen erfüllt" if r["ok"] else "nicht erfüllt: " + "; ".join(fehl))
        print(line)


if __name__ == "__main__":
    main()
