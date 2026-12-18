"""Live-Papiertest: scannt regelmäßig, speichert ALLE Kennzahlen und verfolgt danach die Kurse.

Ohne echtes Geld. Es entstehen zwei Dateien im Ausgabeordner:
  beobachtungen.jsonl  – pro Scan und Coin: Marktdaten, Sicherheitsbericht, Signal (Rohdaten zum Nachrechnen)
  kurse.jsonl          – alle ~30 s: Preis/Liquidität jedes verfolgten Coins

Weil die Rohdaten gespeichert werden, lässt sich später jede Strategie-Variante auf denselben Daten
nachrechnen (siehe analysis.py / Befehl `auswertung`).
"""
from __future__ import annotations

import dataclasses
import gzip
import json
import os
import shutil
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from .models import Flag, Market, SafetyReport
from .news import NewsTracker
from .wallets import WalletRadar
from .scanner import ScanResult, Scanner

TRACK_SECONDS_AFTER_LAST_SEEN = 40 * 60


def market_to_dict(m: Market) -> Dict[str, Any]:
    return dataclasses.asdict(m)


def market_from_dict(d: Dict[str, Any]) -> Market:
    fields = {f.name for f in dataclasses.fields(Market)}
    return Market(**{k: v for k, v in d.items() if k in fields})


def safety_to_dict(rep: Optional[SafetyReport]) -> Optional[Dict[str, Any]]:
    if rep is None:
        return None
    return {"checked": rep.checked, "partial": rep.partial, "flags": [f.to_dict() for f in rep.flags],
            "details": rep.details, "sources": rep.sources, "errors": rep.errors[:3]}


def safety_from_dict(d: Optional[Dict[str, Any]]) -> Optional[SafetyReport]:
    if not d:
        return None
    rep = SafetyReport(checked=d.get("checked", False), partial=d.get("partial", False),
                       details=dict(d.get("details") or {}), sources=list(d.get("sources") or []),
                       errors=list(d.get("errors") or []))
    rep.flags = [Flag(**f) for f in d.get("flags") or []]
    return rep


class Collector:
    def __init__(self, cfg: Dict[str, Any], outdir: str, scan_interval: int = 120, poll_interval: int = 30,
                 say: Callable[[str], None] = print) -> None:
        self.cfg = cfg
        self.scanner = Scanner(cfg)
        self.news = NewsTracker(cfg, self.scanner.http)
        self.wallets = WalletRadar(cfg, self.scanner.http, self.scanner.dex)
        self.outdir = outdir
        self.scan_interval = scan_interval
        self.poll_interval = poll_interval
        self.say = say
        os.makedirs(outdir, exist_ok=True)
        self.obs_path = os.path.join(outdir, "beobachtungen.jsonl")
        self.price_path = os.path.join(outdir, "kurse.jsonl")
        self.status_path = os.path.join(outdir, "status.json")
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.tracked: Dict[str, Dict[str, Any]] = {}
        self.scans = 0
        self.price_polls = 0
        self.signal_counts: Dict[str, int] = {}
        self._resume()

    # Weiterverfolgen, was ein früherer Lauf beobachtet hat (Phase 2 setzt Phase 1 fort)
    def _resume(self) -> None:
        if not os.path.exists(self.obs_path):
            return
        cutoff = time.time() - TRACK_SECONDS_AFTER_LAST_SEEN
        with open(self.obs_path, "r", encoding="utf-8") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row["ts"] >= cutoff:
                    m = row["market"]
                    self.tracked[row["key"]] = {"chain": m["chain"], "address": m["address"], "last_seen": row["ts"]}
        if self.tracked:
            self.say(f"Setze Kursverfolgung für {len(self.tracked)} Coins aus dem letzten Lauf fort.")

    def _append(self, path: str, rows: List[Dict[str, Any]]) -> None:
        if not rows:
            return
        with open(path, "a", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    def record_scan(self, result: ScanResult) -> None:
        ts = time.time()
        self.scans += 1
        rows: List[Dict[str, Any]] = []
        market_h1 = (result.regime or {}).get("h1_median")
        for ev in result.evaluations:
            rows.append({
                "ts": ts, "scan": self.scans, "key": ev.market.key, "stage": "deep" if ev.safety else "momentum",
                "market_h1": market_h1,
                "signal": ev.signal, "chance": ev.chance, "momentum": ev.momentum, "attention": ev.attention,
                "safety_score": ev.safety_score, "note": ev.signal_note,
                "failed": [c["key"] for c in ev.checklist if not c["ok"]],
                "market": market_to_dict(ev.market), "safety": safety_to_dict(ev.safety),
                "news": ({k: ev.news[k] for k in ("term", "score", "headlines", "fresh", "meme_coins")}
                         if ev.news else None),
                "smart": ev.smart_money,
            })
            self.signal_counts[ev.signal] = self.signal_counts.get(ev.signal, 0) + 1
        for m, reason in result.rejected:
            if reason == "excluded":
                continue  # Stablecoins/Majors/Aktien-Token interessieren nicht
            rows.append({"ts": ts, "scan": self.scans, "key": m.key, "stage": "rejected", "reason": reason,
                         "market_h1": market_h1, "market": market_to_dict(m), "safety": None})
        self._append(self.obs_path, rows)
        with self.lock:
            for row in rows:
                m = row["market"]
                self.tracked[row["key"]] = {"chain": m["chain"], "address": m["address"], "last_seen": ts}

    def _update_news(self, result: ScanResult) -> None:
        """News-Themen mitloggen, damit spätere Auswertungen prüfen können, ob Coins mit News-Thema besser laufen."""
        if not self.news.enabled:
            return
        self.news.observe_coins(list(result.evaluations) + [m for m, _r in result.rejected])
        if self.news.due():
            try:
                self.news.refresh()
            except Exception as exc:  # News dürfen den Papiertest nicht aufhalten
                self.news.updated = time.time()
                self.say(f"News-Abruf fehlgeschlagen: {exc}")
        self.news.annotate(result.evaluations)

    def poll_prices(self) -> int:
        now = time.time()
        with self.lock:
            active = {k: v for k, v in self.tracked.items() if v["last_seen"] >= now - TRACK_SECONDS_AFTER_LAST_SEEN}
            self.tracked = active
        by_chain: Dict[str, List[str]] = {}
        for info in active.values():
            by_chain.setdefault(info["chain"], []).append(info["address"])
        rows: List[Dict[str, Any]] = []
        seen = set()
        for chain, addrs in by_chain.items():
            for market in self.scanner.dex.best_markets(chain, addrs).values():
                seen.add(market.key.lower())
                rows.append({"ts": now, "key": market.key, "price": market.price_usd, "liq": market.liquidity_usd,
                             "mcap": market.market_cap, "dex": market.dex})
        for key in active:
            if key.lower() not in seen:
                rows.append({"ts": now, "key": key, "price": None, "liq": None, "mcap": None, "dex": None})
        self._append(self.price_path, rows)
        self.price_polls += 1
        return len(rows)

    def _price_loop(self) -> None:
        while not self.stop.is_set():
            started = time.time()
            try:
                self.poll_prices()
            except Exception as exc:  # Netzfehler dürfen den Test nicht beenden
                self.say(f"Kursabfrage fehlgeschlagen: {exc}")
            self.stop.wait(max(1.0, self.poll_interval - (time.time() - started)))

    def _write_status(self, end: float) -> None:
        status = {"scans": self.scans, "price_polls": self.price_polls, "tracked": len(self.tracked),
                  "signals": self.signal_counts, "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                  "ends": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(end))}
        with open(self.status_path, "w", encoding="utf-8") as fh:
            json.dump(status, fh, indent=1)

    def run(self, duration_s: float) -> None:
        end = time.time() + duration_s
        poller = threading.Thread(target=self._price_loop, daemon=True)
        poller.start()
        try:
            while time.time() < end:
                started = time.time()
                try:
                    result = self.scanner.scan()
                    self._update_news(result)
                    self.wallets.update(result.evaluations, say=lambda m, e: self.say(m))
                    self.record_scan(result)
                    sig = {k: v for k, v in result.stats.get("signals", {}).items() if k in ("STRONG_BUY", "BUY", "WATCH")}
                    self.say(f"[{time.strftime('%H:%M:%S')}] Scan {self.scans}: {result.stats.get('with_market_data')} "
                             f"Coins, {result.stats.get('safety_checked')} tief geprüft, Signale {sig or '–'}, "
                             f"verfolge {len(self.tracked)} Coins")
                except Exception as exc:
                    self.say(f"[{time.strftime('%H:%M:%S')}] Scan fehlgeschlagen: {exc}")
                self._write_status(end)
                wait = min(end - time.time(), self.scan_interval - (time.time() - started))
                if wait > 0:
                    self.stop.wait(wait)
        finally:
            self.stop.set()
            poller.join(timeout=60)
            self._write_status(end)
            self.say(f"Papiertest beendet: {self.scans} Scans, {self.price_polls} Kursabfragen.")


# Felder, die die Auswertung braucht (kompakt, damit der Dauerbetrieb nicht zu viel Platz belegt)
COMPACT_MARKET = ("chain", "address", "symbol", "name", "pair_address", "dex", "price_usd", "mcap", "fdv",
                  "liquidity_usd", "created_at_ms", "price_change", "volume", "buys", "sells", "buyers", "sellers",
                  "boosts", "sources", "quote_symbol", "is_bonding_curve")


def compact_market(m: Market) -> Dict[str, Any]:
    d = dataclasses.asdict(m)
    return {k: d.get(k) for k in COMPACT_MARKET if k in d}


def compact_safety(rep: Optional[SafetyReport]) -> Optional[Dict[str, Any]]:
    if rep is None:
        return None
    return {"checked": rep.checked, "score": rep.score, "details": rep.details,
            "flags": [{"code": f.code, "level": f.level} for f in rep.flags if f.level != "ok"]}


class LiveRecorder:
    """Dauer-Lernen im Server: schreibt tief geprüfte Coins (je Coin höchstens alle ``sample_seconds``) und alle
    30 s ihre Kurse in einen Tagesordner – dasselbe Format wie der Papiertest, auswertbar mit
    ``python3 -m memetracker auswertung --ordner lerndaten`` (alle Tage zusammen) oder einem einzelnen Tag.
    Abgeschlossene Tage werden komprimiert (gzip, etwa 7× kleiner), Tagesordner nach ``keep_days`` gelöscht – beides
    stündlich, damit der Server auch über Wochen ohne Neustart nicht volläuft."""

    FILES = ("beobachtungen.jsonl", "kurse.jsonl")

    def __init__(self, cfg: Dict[str, Any], dex: Any, say: Callable[[str], None] = print) -> None:
        c = cfg.get("learning") or {}
        self.enabled = bool(c.get("enabled", True))
        self.root = c.get("dir") or "lerndaten"
        self.sample = float(c.get("sample_seconds", 120))
        self.poll_interval = float(c.get("poll_seconds", 30))
        self.keep_days = int(c.get("keep_days", 60))
        self.dex = dex
        self.say = say
        self.lock = threading.Lock()
        self.tracked: Dict[str, Dict[str, Any]] = {}
        self._last: Dict[str, float] = {}
        self.stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.scans = 0

    def _day_dir(self, ts: float) -> str:
        path = os.path.join(self.root, time.strftime("%Y-%m-%d", time.localtime(ts)))
        os.makedirs(path, exist_ok=True)
        return path

    def _append(self, name: str, rows: List[Dict[str, Any]], ts: float) -> None:
        if not rows:
            return
        with open(os.path.join(self._day_dir(ts), name), "a", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    def record(self, result: ScanResult, now: Optional[float] = None) -> int:
        """Tief geprüfte Coins eines Scans mitschreiben (gedrosselt je Coin). Gibt die Zahl geschriebener Zeilen zurück."""
        if not self.enabled:
            return 0
        ts = time.time() if now is None else now
        self.scans += 1
        market_h1 = (result.regime or {}).get("h1_median")
        rows: List[Dict[str, Any]] = []
        for ev in result.evaluations:
            if ev.safety is None:
                continue
            key = ev.market.key
            with self.lock:
                self.tracked[key] = {"chain": ev.market.chain, "address": ev.market.address, "last_seen": ts}
            if ts - self._last.get(key, 0) < self.sample and ev.signal not in ("BUY", "STRONG_BUY"):
                continue
            self._last[key] = ts
            rows.append({
                "ts": ts, "scan": self.scans, "key": key, "stage": "deep", "market_h1": market_h1,
                "signal": ev.signal, "chance": ev.chance, "momentum": ev.momentum, "attention": ev.attention,
                "safety_score": ev.safety_score, "failed": [c["key"] for c in ev.checklist if not c["ok"]],
                "market": compact_market(ev.market), "safety": compact_safety(ev.safety),
                "news": ({k: ev.news[k] for k in ("term", "score", "fresh")} if ev.news else None),
                "smart": ev.smart_money,
            })
        if self.scans % 200 == 0:  # Drossel-Gedächtnis klein halten (sonst wächst es mit jedem je gesehenen Coin)
            self._last = {k: t for k, t in self._last.items() if ts - t < 2 * self.sample}
        try:
            self._append("beobachtungen.jsonl", rows, ts)
        except OSError as exc:
            self.say(f"Lerndaten nicht gespeichert: {exc}")
            return 0
        return len(rows)

    def poll_prices(self, now: Optional[float] = None) -> int:
        now = time.time() if now is None else now
        with self.lock:
            active = {k: v for k, v in self.tracked.items() if v["last_seen"] >= now - TRACK_SECONDS_AFTER_LAST_SEEN}
            self.tracked = active
        by_chain: Dict[str, List[str]] = {}
        for info in active.values():
            by_chain.setdefault(info["chain"], []).append(info["address"])
        rows: List[Dict[str, Any]] = []
        for chain, addrs in by_chain.items():
            try:
                markets = self.dex.best_markets(chain, addrs)
            except Exception:  # Netzwerk: nächster Versuch in 30 s
                continue
            for market in markets.values():
                rows.append({"ts": now, "key": market.key, "price": market.price_usd, "liq": market.liquidity_usd})
        try:
            self._append("kurse.jsonl", rows, now)
        except OSError:
            return 0
        return len(rows)

    def cleanup(self, now: Optional[float] = None) -> int:
        """Tagesordner älter als ``keep_days`` löschen, abgeschlossene Tage komprimieren (nur Ordner mit Datumsnamen
        und Lerndaten-Dateien). Gibt die Zahl gelöschter Tage zurück."""
        now = time.time() if now is None else now
        if not os.path.isdir(self.root):
            return 0
        cutoff = time.strftime("%Y-%m-%d", time.localtime(now - self.keep_days * 86400))
        today = time.strftime("%Y-%m-%d", time.localtime(now))
        removed = 0
        for name in sorted(os.listdir(self.root)):
            path = os.path.join(self.root, name)
            if not (len(name) == 10 and name[4] == "-" and name[7] == "-" and os.path.isdir(path)):
                continue
            if name < cutoff:
                for fname in self.FILES:
                    for fpath in (os.path.join(path, fname), os.path.join(path, fname + ".gz")):
                        if os.path.exists(fpath):
                            os.remove(fpath)
                try:
                    os.rmdir(path)
                    removed += 1
                except OSError:
                    pass
            elif name < today:
                for fname in self.FILES:
                    self._compress(os.path.join(path, fname))
        return removed

    def _compress(self, path: str) -> None:
        """Datei zu ``.gz`` komprimieren. Gibt es schon eine ``.gz`` (späte Zeilen), wird angehängt."""
        if not os.path.exists(path):
            return
        target = path + ".gz"
        try:
            if os.path.exists(target):
                with open(path, "rb") as src, gzip.open(target, "ab", compresslevel=6) as dst:
                    shutil.copyfileobj(src, dst)
            else:
                tmp = target + ".tmp"
                with open(path, "rb") as src, gzip.open(tmp, "wb", compresslevel=6) as dst:
                    shutil.copyfileobj(src, dst)
                os.replace(tmp, target)
            os.remove(path)
        except OSError as exc:
            self.say(f"Lerndaten nicht komprimiert: {exc}")

    def _loop(self) -> None:
        last_cleanup = time.time()
        while not self.stop.is_set():
            started = time.time()
            try:
                self.poll_prices()
            except Exception as exc:  # darf den Server nie stören
                self.say(f"Lerndaten-Kurse fehlgeschlagen: {exc}")
            if started - last_cleanup >= 3600:
                last_cleanup = started
                try:
                    self.cleanup()
                except Exception as exc:
                    self.say(f"Lerndaten-Aufräumen fehlgeschlagen: {exc}")
            self.stop.wait(max(5.0, self.poll_interval - (time.time() - started)))

    def start(self) -> None:
        if not self.enabled or self._thread is not None:
            return
        self.cleanup()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="lerndaten")
        self._thread.start()

