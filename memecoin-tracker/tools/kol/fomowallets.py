#!/usr/bin/env python3
"""Fomo-Wallets aus gekürzten Adressen finden (z. B. "2fhP…PQXd" von FomoRadar).

Fomo-Transaktionen laufen über feste Fomo-Konten: Käufe und Verkäufe führt ein Ausführungskonto aus (9z332P…, die
Wallet des Nutzers unterschreibt dabei nicht, sie ist nur Besitzerin der Token-Konten), Ein- und Auszahlungen
unterschreibt ein Gebührenzahler zusammen mit der Wallet (AgmLJ…). Das Werkzeug liest neue Transaktionen dieser Konten
laufend mit (bei mehr Transaktionen als Abrufen als Stichprobe), sammelt die beteiligten Wallets (Mitunterzeichner und
Besitzer geänderter Token-Bestände) und vergleicht sie mit den gekürzten Adressen (erste und letzte 4 Zeichen). Nur
öffentliche On-Chain-Daten.

Aufruf: python3 fomowallets.py ORDNER --muster short.json [--minuten 115] [--rate 4] [--relayer ADR,ADR]
  short.json: {"handle": {"sol": [["2fhP", "PQXd"], ...]}, ...}
Schreibt ORDNER/fomo_gesehen.json (alle gesehenen Wallets, auch Pools) und ORDNER/fomo_treffer.json (handle -> Adresse).
"""
import argparse
import json
import os
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

RELAYER = ["9z332Pxs4xaz7CdE4sYPEHu9a9qrxcUTkbvMXVo1q1Q8", "AgmLJBMDCqWynYnQiPCuj9ewsNNsBJXyzoUhD9LJzN51",
           "HckQ93Xqjjo8mwt5pNPWvyCTZXQZ858rvzmm7ZRrZg9t", "oMcssxWxgooErb8bsRA4QN34VHhvfeEbdDjrwF6WH45"]
SIG_RPC = "https://api.mainnet-beta.solana.com"
TX_RPC = "https://solana-rpc.publicnode.com"


class Rate:
    def __init__(self, per_s: float) -> None:
        self.gap, self.next, self.lock = 1.0 / per_s, 0.0, threading.Lock()

    def wait(self) -> None:
        with self.lock:
            now = time.time()
            t = max(now, self.next)
            self.next = t + self.gap
        if t > now:
            time.sleep(t - now)


def rpc(url: str, method: str, params: List[Any], rate: Optional[Rate] = None) -> Any:
    for k in range(3):
        if rate:
            rate.wait()
        try:
            req = urllib.request.Request(url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                                                               "params": params}).encode(),
                                         headers={"Content-Type": "application/json"})
            r = json.load(urllib.request.urlopen(req, timeout=20))
            if "error" in r:
                raise RuntimeError(r["error"])
            return r.get("result")
        except Exception:
            time.sleep(2 * (k + 1))
    return None


def wallets(tx: Optional[Dict[str, Any]]) -> List[str]:
    """Mitunterzeichner und Besitzer von Token-Beständen, die sich in der Transaktion ändern."""
    if not tx:
        return []
    msg = tx["transaction"]["message"]
    out = list(msg["accountKeys"][:msg["header"]["numRequiredSignatures"]])
    meta = tx.get("meta") or {}
    amt: Dict[Any, List[Any]] = {}
    for i, key in enumerate(("preTokenBalances", "postTokenBalances")):
        for b in meta.get(key) or []:
            if b.get("owner"):
                amt.setdefault((b["owner"], b["mint"]), [None, None])[i] = (b.get("uiTokenAmount") or {}).get("amount")
    out += [o for (o, _), (a, b) in amt.items() if a != b]
    return list(dict.fromkeys(out))


def match(addr: str, muster: Dict[str, List[List[str]]]) -> Optional[str]:
    for h, pairs in muster.items():
        for a, b in pairs:
            if addr.startswith(a) and addr.endswith(b):
                return h
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--muster", required=True)
    ap.add_argument("--minuten", type=float, default=115)
    ap.add_argument("--rate", type=float, default=4.0, help="Abrufe je Sekunde für einzelne Transaktionen")
    ap.add_argument("--relayer", default=",".join(RELAYER))
    a = ap.parse_args()
    muster = {h: v.get("sol", []) for h, v in json.load(open(a.muster)).items() if v.get("sol")}
    seen_f, hit_f = os.path.join(a.folder, "fomo_gesehen.json"), os.path.join(a.folder, "fomo_treffer.json")
    seen: Dict[str, Dict[str, Any]] = json.load(open(seen_f)) if os.path.exists(seen_f) else {}
    hits: Dict[str, str] = json.load(open(hit_f)) if os.path.exists(hit_f) else {}
    relayer = [r for r in a.relayer.split(",") if r]
    last: Dict[str, Optional[str]] = {r: None for r in relayer}
    rate, lock = Rate(a.rate), threading.Lock()
    stats = {"tx": 0, "leer": 0}

    def work(sig: str, relay: str) -> None:
        tx = rpc(TX_RPC, "getTransaction", [sig, {"maxSupportedTransactionVersion": 1, "encoding": "json"}], rate)
        with lock:
            stats["tx"] += 1
            if not tx:
                stats["leer"] += 1
                return
            for w in wallets(tx):
                if w in relayer:
                    continue
                e = seen.setdefault(w, {"n": 0, "first": tx.get("blockTime")})
                e["n"] += 1
                e["last"] = tx.get("blockTime")
                h = match(w, muster)
                if h and hits.get(h) != w:
                    hits[h] = w
                    print(f"{time.strftime('%H:%M:%S', time.gmtime())} UTC Treffer: @{h} = {w}", flush=True)

    def save() -> None:
        with lock:
            for f, d in ((seen_f, seen), (hit_f, hits)):
                json.dump(d, open(f + ".tmp", "w"), indent=1)
                os.replace(f + ".tmp", f)

    end, next_save = time.time() + a.minuten * 60, time.time() + 60
    pool = ThreadPoolExecutor(max_workers=4)
    try:
        while time.time() < end and sum(1 for h in muster if h in hits) < len(muster):
            for r in relayer:
                p: Dict[str, Any] = {"limit": 200}
                if last[r]:
                    p = {"limit": 1000, "until": last[r]}
                sigs = rpc(SIG_RPC, "getSignaturesForAddress", [r, p]) or []
                if sigs:
                    last[r] = sigs[0]["signature"]
                for s in sigs:
                    if not s.get("err"):
                        pool.submit(work, s["signature"], r)
            # Rückstau begrenzen: warten, bis die Warteschlange abgearbeitet ist
            while pool._work_queue.qsize() > 50 and time.time() < end:  # noqa: SLF001
                time.sleep(1)
            time.sleep(3)
            if time.time() > next_save:
                save()
                next_save = time.time() + 60
                print(f"{time.strftime('%H:%M:%S', time.gmtime())} UTC: {stats['tx']} Transaktionen, "
                      f"{len(seen)} Fomo-Wallets, Treffer {sum(1 for h in muster if h in hits)}/{len(muster)}", flush=True)
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    save()
    print(f"Ende: {stats['tx']} Transaktionen, {len(seen)} Fomo-Wallets, "
          f"Treffer {sum(1 for h in muster if h in hits)}/{len(muster)}: "
          + ", ".join(f"@{h}" for h in hits), flush=True)


if __name__ == "__main__":
    main()
