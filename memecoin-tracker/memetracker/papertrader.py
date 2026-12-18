"""Auto-Trader (Papier) im Server: startet die KOL-Wallet-Beobachtung und den Auto-Trader als Hintergrundprozesse,
startet sie neu, falls sie enden, und fasst ihre Ergebnisse für die App zusammen.

Kein echtes Geld: Der Auto-Trader rechnet jeden Kauf und Verkauf mit echten Jupiter-Kursen nach, handelt aber nicht.
Läuft nur, solange der Server läuft (Laptop an und online).
"""
from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KOLWATCH = os.path.join(ROOT, "tools", "kol", "kolwatch.py")
AUTOTRADER = os.path.join(ROOT, "tools", "autotrader", "autotrader.py")
SEED = os.path.join(ROOT, "tools", "kol", "wallets_seed.json")
VORAUSWAHL = os.path.join(ROOT, "tools", "kol", "vorauswahl_10-12.json")
POLICIES = ("nachziehen", "schwung")       # Hauptregel und beste andere Ausstiegsregel (Stand 12.12.)
STAKE_EUR = 15.0
DEDUPE_S = 7200                            # "alle": jeder Coin höchstens einmal in 2 Stunden
NOT_IN_ALL = {"fomo-roh", "migriert", "fomo-schnell", "fomo-sicher", "fomo-sicher-lp"}      # Zusatzvarianten, die nicht in die Gesamtwertung zählen


def read_jsonl(path: str, limit_bytes: int = 20_000_000) -> List[Dict[str, Any]]:
    """Liest eine JSONL-Datei (bei sehr großen Dateien nur das Ende)."""
    if not os.path.exists(path):
        return []
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        if size > limit_bytes:
            fh.seek(size - limit_bytes)
            fh.readline()
        data = fh.read().decode("utf-8", "replace")
    out = []
    for line in data.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def dedupe(trades: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    trades = [t for t in trades if t.get("src") not in NOT_IN_ALL]
    last: Dict[str, float] = {}
    out = []
    for t in sorted(trades, key=lambda t: t.get("entry_ts", 0)):
        if t["mint"] in last and t["entry_ts"] - last[t["mint"]] < DEDUPE_S:
            continue
        last[t["mint"]] = t["entry_ts"]
        out.append(t)
    return out


def stats(trades: List[Dict[str, Any]], policy: str) -> Dict[str, Any]:
    r = [t["pol"][policy]["ret"] * 100 for t in trades if policy in (t.get("pol") or {})]
    if not r:
        return {"n": 0, "avg": None, "sum_eur": 0.0, "wins": 0}
    return {"n": len(r), "avg": round(statistics.mean(r), 1), "sum_eur": round(sum(r) * STAKE_EUR / 100, 2),
            "wins": sum(1 for x in r if x > 0)}


def summarize(folder: str, now: Optional[float] = None) -> Dict[str, Any]:
    """Zusammenfassung für die App: Ergebnis je Quelle, offene Positionen, letzte Trades, beobachtete Wallets."""
    now = now or time.time()
    auto, kol = os.path.join(folder, "auto"), os.path.join(folder, "kol")
    trades = [t for t in read_jsonl(os.path.join(auto, "trades.jsonl")) if t.get("pol") and t.get("mint")]
    try:
        state = json.load(open(os.path.join(auto, "state.json"), encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    try:
        wallets = json.load(open(os.path.join(kol, "wallets.json"), encoding="utf-8"))
    except (OSError, ValueError):
        wallets = {}
    groups: Dict[str, int] = {}
    for w in wallets.values():
        groups[w.get("group") or "?"] = groups.get(w.get("group") or "?", 0) + 1
    pols = {}
    for p in POLICIES:
        by_src: Dict[str, List[Dict[str, Any]]] = {}
        for t in trades:
            by_src.setdefault(t["src"], []).append(t)
        rows = [{"src": s, **stats(v, p)} for s, v in by_src.items()]
        rows.sort(key=lambda r: -r["sum_eur"])
        pols[p] = {"total": stats(dedupe(trades), p), "sources": rows}
    last_day = [t for t in trades if t.get("close_ts", 0) >= now - 86400]
    open_pos = sorted(({"src": o.get("src"), "name": o.get("name"), "mint": o.get("mint"), "entry_ts": o.get("entry_ts"),
                        "liq": o.get("liq")} for o in (state.get("open") or {}).values()),
                      key=lambda o: -(o["entry_ts"] or 0))
    recent = sorted(trades, key=lambda t: -t.get("close_ts", 0))[:30]
    return {
        "enabled": True,
        "since": min((t["entry_ts"] for t in trades), default=None),
        "stake_eur": STAKE_EUR,
        "policies": pols,
        "day": {p: stats(dedupe(last_day), p) for p in POLICIES},
        "open": open_pos[:20],
        "recent": [{"src": t["src"], "name": t.get("name"), "mint": t["mint"], "entry_ts": t["entry_ts"],
                    "close_ts": t.get("close_ts"), "liq": t.get("liq"), "peak": t.get("peak_r"),
                    **{p: round(t["pol"][p]["ret"] * 100, 1) for p in POLICIES if p in t["pol"]}} for t in recent],
        "wallets": {"total": len(wallets), "groups": groups},
    }


class PaperTrader:
    def __init__(self, cfg: Dict[str, Any]) -> None:
        c = cfg.get("autotrader") or {}
        self.enabled = bool(c.get("enabled", True)) and os.path.exists(AUTOTRADER) and os.path.exists(KOLWATCH)
        self.folder = os.path.abspath(c.get("folder") or "autotrader_daten")
        self.kol, self.auto, self.bot = (os.path.join(self.folder, x) for x in ("kol", "auto", "bot"))
        self.procs: Dict[str, subprocess.Popen] = {}
        self.started: Dict[str, float] = {}
        self.restarts = 0
        self.stop_ev = threading.Event()
        self.lock = threading.Lock()

    # ------------------------------------------------------------------ Prozesse
    def seed_wallets(self) -> None:
        """Wallet-Liste aus dem Repository übernehmen; eigene, später gefundene Wallets bleiben erhalten."""
        target = os.path.join(self.kol, "wallets.json")
        if not os.path.exists(SEED):
            return
        if not os.path.exists(target):
            shutil.copyfile(SEED, target)
            return
        try:
            have = json.load(open(target, encoding="utf-8"))
            seed = json.load(open(SEED, encoding="utf-8"))
        except (OSError, ValueError):
            return
        new = {k: v for k, v in seed.items() if k not in have}
        if new:
            have.update(new)
            with open(target + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(have, fh, ensure_ascii=False, indent=1)
            os.replace(target + ".tmp", target)

    def commands(self) -> Dict[str, List[str]]:
        py = sys.executable
        auto = [py, AUTOTRADER, self.auto, "--kol", self.kol, "--papiertest", self.bot,
                "--minuten", "240", "--takt", "5", "--alle"]
        if os.path.exists(VORAUSWAHL):
            auto[auto.index("--minuten"):auto.index("--minuten")] = ["--vorauswahl", VORAUSWAHL]
        return {"kol": [py, KOLWATCH, "watch", self.kol, "--minuten", "240", "--intervall", "120", "--rate", "6"],
                "auto": auto}

    def _spawn(self, name: str, cmd: List[str]) -> None:
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")  # Windows: Umlaute/Emojis in Dateien
        log = open(os.path.join(self.folder, f"{name}.log"), "a", encoding="utf-8")
        kw: Dict[str, Any] = {}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.procs[name] = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=log, stderr=log,
                                            stdin=subprocess.DEVNULL, **kw)
        self.started[name] = time.time()

    def supervise(self) -> None:
        while not self.stop_ev.is_set():
            with self.lock:
                for name, cmd in self.commands().items():
                    p = self.procs.get(name)
                    if p is None or p.poll() is not None:
                        if p is not None:
                            self.restarts += 1
                        if name == "kol":
                            self.seed_wallets()
                        try:
                            self._spawn(name, cmd)
                        except OSError as exc:
                            print(f"Auto-Trader: {name} konnte nicht starten: {exc}", flush=True)
            self.stop_ev.wait(30)

    def start(self) -> bool:
        if not self.enabled:
            return False
        for d in (self.kol, self.auto, self.bot):
            os.makedirs(d, exist_ok=True)
        self.seed_wallets()
        threading.Thread(target=self.supervise, daemon=True).start()
        return True

    def stop(self) -> None:
        self.stop_ev.set()
        with self.lock:
            for p in self.procs.values():
                if p.poll() is None:
                    p.terminate()

    # ------------------------------------------------------------------ Daten
    def record_signals(self, evaluations: List[Any], now: Optional[float] = None) -> None:
        """Kaufsignale des Bots für die Quelle „bot“ des Auto-Traders mitschreiben."""
        if not self.enabled:
            return
        rows = []
        for ev in evaluations:
            m = getattr(ev, "market", None)
            if getattr(ev, "signal", "") in ("BUY", "STRONG_BUY") and m is not None and getattr(m, "chain", "") == "solana":
                rows.append({"ts": now or time.time(), "key": f"solana:{m.address}", "signal": ev.signal,
                             "market": {"symbol": getattr(m, "symbol", None)}})
        if rows:
            with open(os.path.join(self.bot, "beobachtungen.jsonl"), "a", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    def summary(self) -> Dict[str, Any]:
        if not self.enabled:
            return {"enabled": False}
        out = summarize(self.folder)
        with self.lock:
            out["running"] = {n: p.poll() is None for n, p in self.procs.items()}
            out["started"] = min(self.started.values(), default=None)
            out["restarts"] = self.restarts
        return out
