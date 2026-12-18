"""Neue Wallets für die KOL-Beobachtung finden und in wallets.json aufnehmen (bestehende bleiben unverändert).

Quellen (alle öffentlich):
  kolscan   kolscan.io/leaderboard (Pump.fun): Top 50 je 1 / 7 / 30 Tage, mit Name und Gewinn in SOL
  fomo      fomoradar.io: Ranglisten der Fomo-App (24 h / 7 Tage / 30 Tage), Solana-Wallet von der Trader-Seite
  radar     eigener Wallet-Radar des Papiertests: Smart-Money-Wallets (Solana) mit den meisten bewerteten Käufen

Jede neue Wallet bekommt "added" (Zeitpunkt der Aufnahme): Live-Ergebnisse zählen erst ab dann, die Vorauswahl
nutzt nur Trades davor (VORAB_PHASE11.md).

Aufruf: python3 discover.py ORDNER [--quellen kolscan,fomo,radar] [--radar-config CFG --radar-wallets JSON]
        [--fomo-max 150]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

B58 = r"[1-9A-HJ-NP-Za-km-z]{32,44}"
UA = {"User-Agent": "Mozilla/5.0", "Accept": "text/html,application/json"}


def fetch(url: str, tries: int = 3) -> Optional[str]:
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001 – Netzfehler: erneut versuchen
            if "404" in str(exc):
                return None
            time.sleep(5 * (k + 1))
    return None


def from_kolscan() -> Dict[str, Dict[str, Any]]:
    s = fetch("https://kolscan.io/leaderboard") or ""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', s, re.S)
    allc = "".join(chunks).replace('\\"', '"').replace("\\\\", "\\")
    out: Dict[str, Dict[str, Any]] = {}
    for o in re.findall(r'\{"wallet_address":"' + B58 + r'".*?"currency":"[A-Z]+"\}', allc):
        try:
            r = json.loads(o)
        except ValueError:
            continue
        e = out.setdefault(r["wallet_address"], {"name": r.get("name"), "group": "kolscan", "kolscan": {}})
        e["kolscan"][f"tf{r['timeframe']}"] = [round(r.get("profit") or 0, 1), r.get("wins"), r.get("losses")]
    return out


def from_fomoradar(max_traders: int, snap_file: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """Trader-Seiten nur abrufen, wenn FomoRadar einen neuen Stand hat (spart unnötige Abrufe)."""
    head = fetch("https://fomoradar.io/leaderboard/24h") or ""
    m = re.search(r"Snapshot:\s*([^.<|]+)", head)
    snap = m.group(1).strip() if m else ""
    if snap_file and snap and os.path.exists(snap_file) and open(snap_file).read().strip() == snap:
        print(f"FomoRadar: Stand unverändert ({snap}), übersprungen")
        return {}
    if snap_file and snap:
        open(snap_file, "w").write(snap)
    handles: Dict[str, Dict[str, Any]] = {}
    for board in ("24h", "7d", "30d"):
        s = fetch(f"https://fomoradar.io/leaderboard/{board}") or ""
        snap = re.search(r"Snapshot:\s*([^.<|]+)", s)
        for rank, h in enumerate(dict.fromkeys(re.findall(r'href="/traders/([A-Za-z0-9_]+)"', s)), 1):
            e = handles.setdefault(h, {"boards": {}, "snapshot": snap.group(1).strip() if snap else None})
            e["boards"][board] = rank
        time.sleep(2)
    out: Dict[str, Dict[str, Any]] = {}
    ranked = sorted(handles.items(), key=lambda kv: min(kv[1]["boards"].values()))
    for h, info in ranked[:max_traders]:
        s = fetch(f"https://fomoradar.io/traders/{h}")
        time.sleep(2)
        if not s:
            continue
        txt = re.sub(r"<[^>]+>", "|", s)
        txt = re.sub(r"\s*\|[\s|]*", " | ", txt)
        # Wallet-Tabelle: "<adresse> | Copy | Solana | Verified"
        for addr in re.findall(r"(" + B58 + r") \| Copy \| Solana", txt):
            pnl = re.search(r"PnL 30d \| ([^|]+) \|", txt)
            out[addr] = {"name": f"fomo @{h}", "group": "fomo",
                         "fomo": {"handle": h, "boards": info["boards"], "pnl30d": pnl.group(1).strip() if pnl else None,
                                  "snapshot": info["snapshot"]}}
    return out


def from_radar(cfg_path: str, wallets_path: str, top: int = 30) -> Dict[str, Dict[str, Any]]:
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
    from memetracker.wallets import WalletBook  # noqa: E402
    book = WalletBook(json.load(open(cfg_path)), wallets_path)
    cand: List[Tuple[float, str, Dict[str, Any]]] = []
    for w in book.stats:
        if not re.fullmatch(B58, w):
            continue
        sc = book.score(w)
        if sc and not sc["bot"] and sc["n"] >= 5 and book.is_smart(w):
            cand.append((sc["win_rate"] * min(sc["n"], 20), w, sc))
    cand.sort(key=lambda x: -x[0])
    return {w: {"name": f"Radar {w[:4]}", "group": "radar", "radar": {"n": sc["n"], "wr": sc["win_rate"],
                                                                       "avg": sc["avg"]}} for _, w, sc in cand[:top]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--quellen", default="kolscan,fomo,radar")
    ap.add_argument("--radar-config")
    ap.add_argument("--radar-wallets")
    ap.add_argument("--fomo-max", type=int, default=150)
    a = ap.parse_args()
    path = os.path.join(a.folder, "wallets.json")
    wallets = json.load(open(path)) if os.path.exists(path) else {}
    now = round(time.time())
    found: Dict[str, Dict[str, Any]] = {}
    src = a.quellen.split(",")
    if "kolscan" in src:
        found.update({k: v for k, v in from_kolscan().items() if k not in found})
    if "fomo" in src:
        found.update({k: v for k, v in from_fomoradar(a.fomo_max, os.path.join(a.folder, "fomo_snapshot.txt")).items()
                      if k not in found})
    if "radar" in src and a.radar_config and a.radar_wallets:
        found.update({k: v for k, v in from_radar(a.radar_config, a.radar_wallets).items() if k not in found})
    new = 0
    for w, v in found.items():
        if w in wallets:
            # Ranglisten-Stand auffrischen, Aufnahmezeit bleibt
            for key in ("kolscan", "fomo", "radar"):
                if key in v:
                    wallets[w][key] = v[key]
            continue
        wallets[w] = {**v, "added": now}
        new += 1
    tmp = path + ".tmp"
    json.dump(wallets, open(tmp, "w"), indent=1)
    os.replace(tmp, path)
    by = {}
    for v in wallets.values():
        by[v.get("group")] = by.get(v.get("group"), 0) + 1
    print(f"{time.strftime('%d.%m. %H:%M', time.gmtime())} UTC: {len(found)} gefunden, {new} neu, "
          f"{len(wallets)} insgesamt {by}")


if __name__ == "__main__":
    main()
