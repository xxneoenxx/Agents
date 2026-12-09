"""Frühkäufer von Gewinner-Coins finden: Wer hat früh gekauft, bevor ein Coin ein Vielfaches wert war?

Für jeden Gewinner (Coin, der binnen 24 h mind. das 5-Fache erreichte) werden über die Blockchain die ersten
Transaktionen gelesen (Signaturen des Mints bis zum Anfang zurückblättern). Gezählt werden Käufe ab 30 s nach dem
ersten Handel (davor kaufen Sniper-Bots und Bündel des Entwicklers), mit mind. 0,1 SOL, durch eine unterschreibende
Wallet, unter den ersten `--fenster` Transaktionen. Der Ersteller des Coins zählt nicht.

Wallets, die bei mind. `--min-coins` verschiedenen Gewinnern früh gekauft haben, werden als Gruppe "fruehkaeufer" in
wallets.json aufgenommen (mit Aufnahmezeit; Bewertung wie bei den KOLs: Vorauswahl auf der Vergangenheit,
Bestätigung live).

Gewinner-Quellen: --gewinner DATEI (Liste {"mint","peak","ts"}) und/oder --gecko (GeckoTerminal-Trends Solana:
Pools jünger als 48 h mit mind. +400 % in 24 h).

Aufruf: python3 earlybuyers.py ORDNER [--gewinner winners.json] [--gecko] [--fenster 300] [--min-coins 2]
        [--add data/wallets.json] [--rate 2]
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import time
import urllib.request
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kolwatch import MAINNET, Rpc, WSOL  # noqa: E402

MIN_SOL, SKIP_S, MAX_PAGES = 0.1, 30, 60


def gecko_winners() -> List[Dict[str, Any]]:
    out = []
    for page in (1, 2, 3):
        url = f"https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page={page}"
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
            d = json.load(urllib.request.urlopen(req, timeout=30))
        except Exception:  # noqa: BLE001
            continue
        for p in d.get("data") or []:
            a = p.get("attributes") or {}
            ch = float((a.get("price_change_percentage") or {}).get("h24") or 0)
            created = a.get("pool_created_at") or ""
            try:
                age_h = (time.time() - time.mktime(time.strptime(created[:19], "%Y-%m-%dT%H:%M:%S")) + time.timezone) / 3600
            except ValueError:
                age_h = 999
            base = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id", "")
            if ch >= 400 and age_h <= 48 and base.startswith("solana_"):
                out.append({"mint": base.split("_", 1)[1], "peak": 1 + ch / 100, "ts": time.time(), "src": "gecko"})
        time.sleep(3)
    return out


def earliest_signatures(rpc: Rpc, mint: str, keep: int = 10) -> Optional[List[Dict[str, Any]]]:
    """Die ältesten Signaturen (bis zu `keep` Seiten à 1.000; frühe Sniper-Wellen füllen schnell mehrere Seiten), älteste zuerst; None, wenn der Anfang zu weit zurückliegt."""
    before, pages = None, []
    for _ in range(MAX_PAGES):
        opts: Dict[str, Any] = {"limit": 1000}
        if before:
            opts["before"] = before
        page = rpc.call("getSignaturesForAddress", [mint, opts], url=MAINNET) or []
        if not page:
            break
        pages = (pages + [page])[-keep:]
        if len(page) < 1000:
            return [s for p in reversed(pages) for s in reversed(p)]
        before = page[-1]["signature"]
    return None   # Anfang nicht erreicht (zu viel Handel)


def buyers_of(rpc: Rpc, mint: str, window: int) -> Dict[str, Any]:
    sigs = earliest_signatures(rpc, mint)
    if not sigs:
        return {"status": "anfang nicht erreicht"}
    sigs = [s for s in sigs if not s.get("err")]
    if not sigs:
        return {"status": "keine Transaktionen"}
    t_first = sigs[0].get("blockTime") or 0
    creator, buys = None, []
    first_tx = rpc.call("getTransaction", [sigs[0]["signature"], {"encoding": "jsonParsed",
                                                                   "maxSupportedTransactionVersion": 1}], url=MAINNET)
    if first_tx:
        signers0 = [k["pubkey"] for k in first_tx["transaction"]["message"]["accountKeys"]
                    if isinstance(k, dict) and k.get("signer")]
        creator = signers0[0] if signers0 else None
    # Fenster: ab 30 s nach dem ersten Handel bis 60 min danach, die ersten `window` erfolgreichen Transaktionen
    pick = [s for s in sigs if SKIP_S <= (s.get("blockTime") or 0) - t_first <= 3600][:window]
    for s in pick:
        tx = rpc.call("getTransaction", [s["signature"], {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}],
                      url=MAINNET)   # ältere Transaktionen kennt nur MAINNET
        if not tx or (tx.get("meta") or {}).get("err"):
            continue
        acc = tx["transaction"]["message"]["accountKeys"]
        signers = [k["pubkey"] for k in acc if isinstance(k, dict) and k.get("signer")]
        keys = [k["pubkey"] if isinstance(k, dict) else k for k in acc]
        meta = tx["meta"]
        for w in signers:
            i = keys.index(w)
            sol = (meta["postBalances"][i] - meta["preBalances"][i]) / 1e9
            pre = sum(float((b.get("uiTokenAmount") or {}).get("uiAmount") or 0) for b in meta.get("preTokenBalances") or []
                      if b.get("owner") == w and b.get("mint") == mint)
            post = sum(float((b.get("uiTokenAmount") or {}).get("uiAmount") or 0) for b in meta.get("postTokenBalances") or []
                       if b.get("owner") == w and b.get("mint") == mint)
            wsol = sum(float((b.get("uiTokenAmount") or {}).get("uiAmount") or 0) * (1 if k == "post" else -1)
                       for k, rows in (("pre", meta.get("preTokenBalances")), ("post", meta.get("postTokenBalances")))
                       for b in rows or [] if b.get("owner") == w and b.get("mint") == WSOL)
            sol += wsol
            if post > pre and sol <= -MIN_SOL and (tx.get("blockTime") or 0) - t_first >= SKIP_S:
                buys.append({"wallet": w, "ts": tx.get("blockTime"), "sol": round(-sol, 3),
                             "sec_after_start": (tx.get("blockTime") or 0) - t_first})
    return {"status": "ok", "creator": creator, "start": t_first, "n_sigs": len(sigs), "n_window": len(pick), "buys": buys}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--gewinner")
    ap.add_argument("--gecko", action="store_true")
    ap.add_argument("--fenster", type=int, default=300)
    ap.add_argument("--min-coins", type=int, default=2)
    ap.add_argument("--max-gleich", type=int, default=4)
    ap.add_argument("--add")
    ap.add_argument("--rate", type=float, default=2.0)
    a = ap.parse_args()
    cache_f = os.path.join(a.folder, "earlybuyers.json")
    cache = json.load(open(cache_f)) if os.path.exists(cache_f) else {}
    winners = []
    if a.gewinner:
        winners += json.load(open(a.gewinner))
    if a.gecko:
        winners += gecko_winners()
    rpc = Rpc(a.rate)
    todo = [w for w in winners if w["mint"] not in cache]
    print(f"{len(winners)} Gewinner, {len(todo)} neu zu lesen", flush=True)
    for i, w in enumerate(todo, 1):
        r = buyers_of(rpc, w["mint"], a.fenster)
        cache[w["mint"]] = {**r, "peak": w.get("peak"), "src": w.get("src", "datei")}
        print(f"{i}/{len(todo)} {w['mint'][:8]} {r['status']}, frühe Käufe: {len(r.get('buys') or [])}", flush=True)
        tmp = cache_f + ".tmp"
        json.dump(cache, open(tmp, "w"))
        os.replace(tmp, cache_f)
    # Wallets über alle Gewinner zählen (Ersteller ausgenommen)
    seen = collections.defaultdict(dict)
    for mint, r in cache.items():
        for b in r.get("buys") or []:
            if b["wallet"] != r.get("creator"):
                seen[b["wallet"]].setdefault(mint, b)
    # Bündel-/Sybil-Gruppen aussortieren: Dutzende Wallets mit exakt denselben Gewinnern gehören fast immer einem
    # Betreiber (Bundle des Entwicklers, Volumen-Bots) – am 9.12. z. B. 85, 72 und 64 Wallets mit je denselben 3 Coins
    sets = collections.Counter(frozenset(m) for m in seen.values() if len(m) >= a.min_coins)
    multi = {w: m for w, m in seen.items() if len(m) >= a.min_coins}
    cand = {w: m for w, m in multi.items() if sets[frozenset(m)] <= a.max_gleich}
    print(f"Wallets mit frühen Käufen: {len(seen)}, bei mind. {a.min_coins} Gewinnern: {len(multi)}, "
          f"ohne Bündel-Gruppen (> {a.max_gleich} Wallets mit denselben Coins): {len(cand)}")
    for w, m in sorted(cand.items(), key=lambda kv: -len(kv[1]))[:15]:
        print(f"  {w} {len(m)} Gewinner, Ø {sum(b['sol'] for b in m.values()) / len(m):.2f} SOL, "
              f"Ø {sum(b['sec_after_start'] for b in m.values()) / len(m) / 60:.0f} min nach Start")
    if a.add and cand:
        wallets = json.load(open(a.add))
        now, new = round(time.time()), 0
        for w, m in cand.items():
            if w not in wallets:
                wallets[w] = {"name": f"Früh {w[:4]}", "group": "fruehkaeufer", "added": now,
                              "fruehkaeufer": {"gewinner": len(m), "coins": list(m)[:10]}}
                new += 1
        tmp = a.add + ".tmp"
        json.dump(wallets, open(tmp, "w"), indent=1)
        os.replace(tmp, a.add)
        print(f"{new} neue Wallets aufgenommen ({len(wallets)} insgesamt)")


if __name__ == "__main__":
    main()
