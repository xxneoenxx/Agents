"""Server für die iPhone-App „Meme Radar“.

Ein einziger Prozess erledigt drei Dinge:
  1. scannt dauerhaft (wie ``watch``),
  2. liefert die Web-App + JSON-API aus,
  3. schickt Push-Benachrichtigungen bei neuen Kaufsignalen.

Für Push auf dem iPhone muss die App über HTTPS erreichbar sein (z. B. mit Tailscale Funnel, siehe README).
"""
from __future__ import annotations

import hmac
import html
import json
import mimetypes
import os
import queue
import re
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import __version__, webpush
from .alerts import (AlertState, TargetWatch, _plan_cache_path, _plan_summary_all, compute_bilanz, daily_summary,
                     dispatch_signals, dispatch_targets, read_log, send_telegram, track_record_line)
from .config import CHAINS
from .models import SIGNAL_EMOJI, SIGNAL_LABELS, Evaluation, signal_rank
from .output import buy_deadline, count, pct, plan_text, usd
from .scanner import Scanner, ScanResult
from .news import NewsTracker, dispatch_news, update_news
from .forwardtest import LiveRecorder
from .journal import Journal, plan_compare
from .wallets import WalletRadar
from .scoring import RUG_WARNING_PREFIX

WEBAPP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp")
KEY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # ohne 0/O/1/I – leicht abzutippen

# Nur an echte Push-Dienste senden (Apple, Google, Mozilla, Microsoft)
# Platzhalter-Absender im VAPID-Token: Apple lehnt solche Tokens ab (403 BadJwtToken), dann ohne Push auf dem iPhone.
PLACEHOLDER_CONTACTS = ("example.org", "example.com", "example.net", "localhost", "127.0.0.1")
PUSH_HOST_SUFFIXES = ("push.apple.com", "fcm.googleapis.com", "android.googleapis.com",
                      "push.services.mozilla.com", "notify.windows.com")

CSP = ("default-src 'self'; img-src 'self' https: data:; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "connect-src 'self'; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; "
       "base-uri 'none'; form-action 'self'")


# ---------------------------------------------------------------------------
# Geheimnisse (Zugangsschlüssel + VAPID-Schlüssel)
# ---------------------------------------------------------------------------
def normalize_key(key: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (key or "").upper())


def new_access_key() -> str:
    raw = "".join(secrets.choice(KEY_ALPHABET) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def load_secrets(path: str) -> Dict[str, str]:
    data: Dict[str, str] = {}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    changed = False
    if not data.get("access_key"):
        data["access_key"] = new_access_key()
        changed = True
    if webpush.AVAILABLE and not data.get("vapid_private_pem"):
        data["vapid_private_pem"] = webpush.private_key_to_pem(webpush.generate_private_key())
        changed = True
    if changed:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return data


# ---------------------------------------------------------------------------
# Push-Verwaltung
# ---------------------------------------------------------------------------
# Ab so vielen Rug-Warnzeichen steht ein Hinweis in der Kaufsignal-Push. Einzelne Warnzeichen hat fast jedes
# Kaufsignal (hoher Käuferanteil gehört zum Momentum); mit 3 und mehr liefen Kaufsignale im Papiertest am schlechtesten.
RUG_WARNINGS_IN_PUSH = 3
RISK_EMOJI = {"niedrig": "🟢", "mittel": "🟡", "hoch": "🔴"}


def push_payload(ev: Evaluation, plan: Optional[Dict[str, Any]] = None, now: Optional[float] = None,
                 record: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    m = ev.market
    first_reason = ev.reasons[0] if ev.reasons else ""
    body = (f"{CHAINS[m.chain]['label']} · Chance {ev.chance} · {count(ev.attention_facts.get('holders'))} Holder · "
            f"MCap {usd(m.market_cap)} · 1h {pct(m.change('h1'))}")
    if ev.risk and ev.risk.get("level") in RISK_EMOJI:
        body += f"\n{RISK_EMOJI[ev.risk['level']]} Rug-Risiko {ev.risk['level']}"
    if plan and ev.signal in ("BUY", "STRONG_BUY"):
        deadline = buy_deadline(plan, now)
        if deadline:
            # Blockchain-Kurse (5.12.): bei Kaufsignalen war schneller besser (30 s: +1,3, 120 s: −1,9 Punkte)
            body += f"\n⏱️ Möglichst sofort kaufen, spätestens bis {deadline} ({plan['max_entry_delay_seconds']:g} s)"
        body += f"\n{plan_text(plan, short=True)}"
        line = track_record_line(record)
        if line:
            body += f"\n{line}"
        warn = sum(1 for c in ev.cautions if c.startswith(RUG_WARNING_PREFIX))
        if warn >= RUG_WARNINGS_IN_PUSH:
            body += f"\n⚠️ {warn} Rug-Warnzeichen – Details in der App"
    if ev.news and signal_rank(ev.signal) >= signal_rank("WATCH"):
        body += f"\n📰 News-Thema: {ev.news['label']}"
    if ev.smart_money and signal_rank(ev.signal) >= signal_rank("WATCH"):
        body += f"\n🐋 Smart Money kauft: {ev.smart_money['wallets']} Wallet(s)"
    elif first_reason:
        body += f"\n{first_reason}"
    return {
        "title": f"{SIGNAL_EMOJI[ev.signal]} {SIGNAL_LABELS[ev.signal]}: ${m.symbol}",
        "body": body,
        "url": f"/#/token/{m.chain}/{urllib.parse.quote(m.address)}",
        "tag": m.key,
        "signal": ev.signal,
    }


class PushManager:
    def __init__(self, cfg: Dict[str, Any], secret: Dict[str, str]) -> None:
        self.path = cfg["push_subscriptions"]
        self.contact = cfg["server"]["push_contact"]
        self.public_url = ""        # HTTPS-Adresse des Servers, setzt der Start; dient als Absender, wenn keiner gesetzt ist
        self.preferred = ""         # Absender, mit dem zuletzt zugestellt wurde
        self.plan = cfg.get("trade_plan")
        self.track_record: Optional[Dict[str, Any]] = None   # bisherige Bilanz nach Plan, setzt die Scan-Schleife
        self.lock = threading.Lock()
        self.available = webpush.AVAILABLE
        self.reason = webpush.IMPORT_ERROR
        self.public_key = ""
        self._key = None
        if self.available:
            self._key = webpush.private_key_from_pem(secret["vapid_private_pem"])
            self.public_key = webpush.b64url_encode(webpush.public_key_bytes(self._key))
        self.subs: List[Dict[str, Any]] = []
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    self.subs = json.load(fh)
            except (OSError, ValueError):
                self.subs = []

    def _save(self) -> None:
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.subs, fh, indent=1)

    @staticmethod
    def valid_endpoint(endpoint: str) -> bool:
        url = urllib.parse.urlparse(endpoint or "")
        host = (url.hostname or "").lower()
        return url.scheme == "https" and any(host == s or host.endswith("." + s) for s in PUSH_HOST_SUFFIXES)

    def subscribe(self, sub: Dict[str, Any], min_signal: str, user_agent: str = "") -> None:
        endpoint = sub.get("endpoint", "")
        keys = sub.get("keys") or {}
        if not self.valid_endpoint(endpoint):
            raise ValueError("Unbekannter Push-Dienst")
        if not keys.get("p256dh") or not keys.get("auth"):
            raise ValueError("Push-Subscription ohne Schlüssel")
        if min_signal not in ("BUY", "STRONG_BUY"):
            min_signal = "BUY"
        entry = {"endpoint": endpoint, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]},
                 "min_signal": min_signal, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                 "device": user_agent[:120], "vapid": self.public_key}
        with self.lock:
            self.subs = [s for s in self.subs if s["endpoint"] != endpoint] + [entry]
            self._save()

    def unsubscribe(self, endpoint: str) -> bool:
        with self.lock:
            before = len(self.subs)
            self.subs = [s for s in self.subs if s["endpoint"] != endpoint]
            self._save()
            return len(self.subs) != before

    def status(self, endpoint: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            return next((s for s in self.subs if s["endpoint"] == endpoint), None)

    def contacts(self) -> List[str]:
        """Absender für das VAPID-Token, der beste zuerst. Ein Platzhalter wie example.org kommt bei Apple nicht durch,
        dann dient die eigene HTTPS-Adresse des Servers als Absender (RFC 8292 erlaubt mailto: und https:)."""
        own = (self.contact or "").strip()
        placeholder = not own or " " in own or any(p in own.lower() for p in PLACEHOLDER_CONTACTS)
        url = (self.public_url or "").strip().rstrip("/")
        public = url if url.startswith("https://") and not any(p in url.lower() for p in PLACEHOLDER_CONTACTS) else ""
        out = ([own] if not placeholder else []) + ([public] if public else []) + ([own] if placeholder and own else [])
        if self.preferred in out:
            out.remove(self.preferred)
            out.insert(0, self.preferred)
        return out or [own]

    def send_to(self, sub: Dict[str, Any], payload: Dict[str, Any]) -> Tuple[int, str]:
        if not self.available:
            return 0, self.reason
        cands = self.contacts()
        status, text = 0, ""
        for i, contact in enumerate(cands):
            status, text = webpush.send(sub, payload, self._key, contact)
            if 200 <= status < 300:
                self.preferred = contact
                break
            if status != 403 or i + 1 == len(cands):  # nur ein abgelehntes Token mit dem nächsten Absender wiederholen
                break
        self._record(sub["endpoint"], status, text)
        if status in (404, 410):  # Gerät hat Push abgemeldet / App gelöscht
            self.unsubscribe(sub["endpoint"])
        elif not 200 <= status < 300:
            host = urllib.parse.urlparse(sub["endpoint"]).hostname or "?"
            print(f"{time.strftime('%d.%m. %H:%M:%S')} Push an {host} fehlgeschlagen: {status} {text[:160]}", flush=True)
        return status, text

    def _record(self, endpoint: str, status: int, text: str) -> None:
        """Merkt sich je Gerät die letzte Zustellung, damit die App Fehler anzeigen kann."""
        with self.lock:
            for s in self.subs:
                if s["endpoint"] == endpoint:
                    s["last"] = {"ts": time.time(), "status": status,
                                 "error": "" if 200 <= status < 300 else (text or "keine Antwort")[:200]}
                    self._save()
                    break

    def key_ok(self, sub: Dict[str, Any]) -> bool:
        """False, wenn das Gerät mit einem anderen Server-Schlüssel angemeldet ist (z. B. nach Neuinstallation)."""
        if sub.get("vapid") and sub["vapid"] != self.public_key:
            return False
        err = ((sub.get("last") or {}).get("error") or "").lower()
        return not any(m in err for m in ("vapidpkhashmismatch", "do not correspond", "mismatch"))

    def status_info(self, endpoint: str) -> Dict[str, Any]:
        sub = self.status(endpoint)
        if not sub:
            return {"subscribed": False, "minSignal": None}
        return {"subscribed": True, "minSignal": sub.get("min_signal"), "keyOk": self.key_ok(sub),
                "last": sub.get("last")}

    def notify(self, ev: Evaluation) -> int:
        return self.notify_payload(push_payload(ev, self.plan, record=self.track_record), ev.signal)

    def notify_payload(self, payload: Dict[str, Any], signal: str) -> int:
        """Schickt eine Nachricht an alle Geräte, die Signale dieser Stufe abonniert haben."""
        if not self.available:
            return 0
        with self.lock:
            targets = [s for s in self.subs if signal_rank(signal) >= signal_rank(s.get("min_signal", "BUY"))]
        return sum(1 for s in targets if 200 <= self.send_to(s, payload)[0] < 300)


# ---------------------------------------------------------------------------
# App-Zustand + Scan-Schleife
# ---------------------------------------------------------------------------
def build_payload(result: ScanResult, news: Optional[NewsTracker] = None) -> Dict[str, Any]:
    shown = [e for e in result.evaluations if e.safety is not None or signal_rank(e.signal) >= signal_rank("WATCH")]
    out = {
        "generated_at": time.time(),
        "generated_at_text": time.strftime("%d.%m.%Y %H:%M:%S"),
        "stats": result.stats,
        "tokens": [e.to_dict() for e in shown],
    }
    if news is not None and news.enabled:
        out["news"] = {"updated": news.updated, "topics": [
            {k: tp[k] for k in ("term", "label", "score", "headlines", "sources", "fresh", "spike", "meme_coins",
                                "wiki", "coingecko", "coins")} | {"example": (tp["examples"] or [None])[0]}
            for tp in news.topics[:8]]}
    return out


class AppContext:
    def __init__(self, cfg: Dict[str, Any], scanner: Scanner, push: PushManager, access_key: str,
                 interval: int) -> None:
        self.cfg = cfg
        self.scanner = scanner
        self.push = push
        self.access_key = normalize_key(access_key)
        self.interval = interval
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.scanning = False
        self.last_error: Optional[str] = None
        self.next_scan_at: Optional[float] = None
        self.paper = None   # Auto-Trader (Papier), setzt der Server-Start (papertrader.PaperTrader)
        self.payload: Dict[str, Any] = {"generated_at": None, "stats": {}, "tokens": []}
        self._check_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        self._check_slots = threading.Semaphore(2)
        self._bilanz_cache: Tuple[float, Optional[Dict[str, Any]]] = (0.0, None)
        self.news = NewsTracker(cfg, scanner.http)
        self.wallets = WalletRadar(cfg, scanner.http, scanner.dex)
        self.recorder = LiveRecorder(cfg, scanner.dex)
        self.state = AlertState(cfg.get("state_file") or "")
        self.watch = TargetWatch(cfg.get("trade_plan"))
        self.journal = Journal(cfg.get("journal_file") or "", cfg.get("trade_plan"))
        # Tagebuch-Tipps kommen aus dem HTTP-Thread, die Ausstiegs-Prüfung läuft im Scan-Thread: Änderungen an den
        # beobachteten Positionen werden deshalb hier gesammelt und vom Scan-Thread übernommen.
        self._watch_ops: "queue.Queue[Tuple[str, Any]]" = queue.Queue()
        try:  # Neustart: laufende Kaufsignale (Logbuch) und eigene offene Käufe (Tagebuch) weiter begleiten
            self.watch.resume_from_log(read_log(cfg.get("signal_log") or ""))
        except Exception:
            pass
        self._resume_open_trades()
        report = cfg.get("json_report")
        if report and os.path.exists(report):
            try:
                with open(report, "r", encoding="utf-8") as fh:
                    self.payload = json.load(fh)
            except (OSError, ValueError):
                pass

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            out = dict(self.payload)
            out.update({"scanning": self.scanning, "last_error": self.last_error,
                        "next_scan_at": self.next_scan_at, "interval": self.interval,
                        "server_time": time.time(), "version": __version__})
            return out

    # ------------------------------------------------------------------ Trade-Tagebuch
    def apply_watch_ops(self) -> int:
        """Gekauft/Verkauft aus dem Tagebuch in die Ausstiegs-Prüfung übernehmen (nur im Scan-Thread aufrufen)."""
        n = 0
        while True:
            try:
                op, arg = self._watch_ops.get_nowait()
            except queue.Empty:
                return n
            if op == "buy":
                self.watch.add_manual(arg)
            elif op == "sell":
                self.watch.remove(arg)
            n += 1

    def _resume_open_trades(self, now: Optional[float] = None) -> int:
        """Nach einem Neustart: Ausstiegsmeldungen für offene Tagebuch-Käufe weiterführen, solange ihre Haltedauer
        läuft (sonst wären sie mit dem Neustart verloren)."""
        now = time.time() if now is None else now
        n = 0
        for t in self.journal.summary().get("open") or []:
            if t.get("buy_price") and now - t["buy_ts"] <= self.watch.window:
                self._watch_ops.put(("buy", {"key": t["key"], "ts": t["buy_ts"], "price": t["buy_price"],
                                             "liq": t.get("buy_liq"), "symbol": t["symbol"], "chain": t["chain"],
                                             "address": t["address"]}))
                n += 1
        return n

    def _market_now(self, chain: str, address: str) -> Any:
        try:
            found = self.scanner.dex.best_markets(chain, [address])
        except Exception:  # Kurs nicht abrufbar: Eintrag trotzdem speichern
            return None
        return found.get(address.lower()) or next(iter(found.values()), None)

    def _signal_ts(self, chain: str, address: str) -> Optional[float]:
        for key in (f"{chain}:{address}", f"{chain}:{address}".lower()):
            prev = self.state.data.get(key)
            if prev and prev.get("ts"):
                return float(prev["ts"])
        return None

    def journal_buy(self, chain: str, address: str, symbol: str = "", stake_eur: Optional[float] = None,
                    now: Optional[float] = None) -> Dict[str, Any]:
        now = time.time() if now is None else now
        m = self._market_now(chain, address)
        trade = self.journal.buy(chain, address, (m.symbol if m else symbol) or symbol,
                                 m.price_usd if m else None, m.liquidity_usd if m else None, now=now,
                                 stake_eur=stake_eur, signal_ts=self._signal_ts(chain, address))
        if trade.get("buy_price"):
            self._watch_ops.put(("buy", {"key": trade["key"], "ts": trade["buy_ts"], "price": trade["buy_price"],
                                         "liq": trade.get("buy_liq"), "symbol": trade["symbol"], "chain": chain,
                                         "address": address, "url": m.url if m else None}))
        return self.journal.result(trade)

    def journal_sell(self, chain: str, address: str, proceeds_eur: Optional[float] = None,
                     now: Optional[float] = None) -> Optional[Dict[str, Any]]:
        now = time.time() if now is None else now
        if self.journal.open_trade(chain, address) is None:
            return None
        m = self._market_now(chain, address)
        trade = self.journal.sell(chain, address, m.price_usd if m else None, m.liquidity_usd if m else None,
                                  now=now, proceeds_eur=proceeds_eur)
        if trade is None:
            return None
        self._watch_ops.put(("sell", trade["key"]))
        return self.journal.result(trade)

    def journal_undo(self, trade_id: str) -> Optional[str]:
        """Vertipper zurücknehmen – und die Ausstiegsmeldungen passend dazu: zurückgenommener Kauf -> keine Meldungen
        mehr, zurückgenommener Verkauf -> wieder Meldungen ab dem Kauf (solange die Haltedauer läuft)."""
        trade = next((dict(t) for t in self.journal.trades if t["id"] == trade_id), None)
        undone = self.journal.undo(trade_id)
        if undone == "buy" and trade:
            self._watch_ops.put(("sell", trade["key"]))
        elif undone == "sell" and trade and trade.get("buy_price"):
            self._watch_ops.put(("buy", {"key": trade["key"], "ts": trade["buy_ts"], "price": trade["buy_price"],
                                         "liq": trade.get("buy_liq"), "symbol": trade["symbol"],
                                         "chain": trade["chain"], "address": trade["address"]}))
        return undone

    def journal_summary(self) -> Dict[str, Any]:
        """Tagebuch für die App, offene Käufe mit aktuellem Stand aus dem letzten Scan."""
        prices: Dict[str, float] = {}
        with self.lock:
            tokens = list(self.payload.get("tokens") or [])
            positions = list(self.payload.get("positions") or [])
        for t in tokens:
            price = t.get("price_usd")
            if price and t.get("chain") and t.get("address"):
                prices[f"{t['chain']}:{t['address']}".lower()] = price
        for p in positions:  # die Ausstiegs-Prüfung kennt den letzten Kurs auch für Coins außerhalb des Scans
            if p.get("price_now") and p.get("chain") and p.get("address"):
                prices[f"{p['chain']}:{p['address']}".lower()] = p["price_now"]
        out = self.journal.summary(prices)
        with self.journal.lock:
            closed = [self.journal.result(t) for t in self.journal.trades if t.get("sell_ts")]
        out["vs_plan"] = plan_compare(closed, self._plan_cache())
        return out

    def _plan_cache(self) -> Dict[str, Any]:
        path = _plan_cache_path(self.cfg)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh) or {}
        except (OSError, ValueError):
            return {}

    def set_positions(self, positions: List[Dict[str, Any]]) -> None:
        """Laufende Signale (Countdown bis zum Verkauf laut Plan) in die App-Daten übernehmen."""
        with self.lock:
            self.payload = {**self.payload, "positions": positions}

    def set_payload(self, payload: Dict[str, Any]) -> None:
        with self.lock:
            self.payload = payload
            self.last_error = None
        report = self.cfg.get("json_report")
        if report:
            tmp = report + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False)
            os.replace(tmp, report)

    def check(self, address: str, chain: Optional[str]) -> Optional[Dict[str, Any]]:
        key = f"{chain or 'auto'}:{address}"
        hit = self._check_cache.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
        with self._check_slots:
            ev = self.scanner.check(address, chain)
        data = ev.to_dict() if ev else None
        if data:
            now = time.time()
            self._check_cache = {k: v for k, v in self._check_cache.items() if v[0] > now}  # Abgelaufenes vergessen
            self._check_cache[key] = (now + 60, data)
        return data

    def bilanz(self) -> Dict[str, Any]:
        expires, cached = self._bilanz_cache
        if cached is not None and expires > time.time():
            return cached
        data = compute_bilanz(self.cfg, self.scanner.dex, limit=100, gecko=self.scanner.gecko)
        data["learning"] = self.learning_summary(data)
        self._bilanz_cache = (time.time() + 60, data)
        return data

    # Für einen sicheren Nachweis von +3 % je Trade braucht es rund 370 bewertete Kaufsignale (Papiertest 4.12.)
    PROOF_TRADES = 370

    def learning_log_path(self) -> str:
        return os.path.join(self.recorder.root, "lernprotokoll.csv")

    def learning_history(self, days: int = 7) -> List[Dict[str, Any]]:
        """Verlauf des abendlichen Lern-Checks für die App (aktuelle Regel und Kandidaten, letzte Tage)."""
        from .analysis import read_learning_log
        rows = [r for r in read_learning_log(self.learning_log_path()) if r.get("art") in ("regel", "nachweis")]
        dates = sorted({r["datum"] for r in rows})[-days:]
        out = []
        for d in dates:
            entry: Dict[str, Any] = {"date": d, "rules": []}
            for r in rows:
                if r["datum"] != d:
                    continue
                item = {"name": r["name"], "n": int(r["anzahl"] or 0),
                        "avg_pct": float(r["wert_pct"]) if r["wert_pct"] else None}
                if r["art"] == "nachweis":
                    entry["proof"] = item
                else:
                    entry["rules"].append(item)
            out.append(entry)
        return out

    def learning_summary(self, bilanz: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Was der Bot bisher gelernt hat: Wallet-Gedächtnis, Lerndaten, News, Fortschritt zum Nachweis."""
        days, rows = 0, 0
        root = self.recorder.root
        if self.recorder.enabled and os.path.isdir(root):
            for name in os.listdir(root):
                plain = os.path.join(root, name, "beobachtungen.jsonl")
                packed = plain + ".gz"
                if os.path.exists(plain) or os.path.exists(packed):
                    days += 1
                    # grob: ca. 1,3 KB je Zeile, komprimiert etwa 7× kleiner
                    rows += os.path.getsize(plain) // 1300 if os.path.exists(plain) else 0
                    rows += os.path.getsize(packed) * 7 // 1300 if os.path.exists(packed) else 0
        plan = (bilanz or {}).get("plan_all") or (bilanz or {}).get("plan_summary") or {}
        return {"wallets": self.wallets.book.summary() if self.wallets.enabled else None,
                "learning_days": days, "learning_rows": rows,
                "news_topics": len(self.news.topics) if self.news.enabled else None,
                "plan_trades": plan.get("count", 0), "plan_avg_net": plan.get("avg_net"),
                "plan_ci": plan.get("ci"), "plan_verdict": plan.get("verdict"),
                "proof_trades": self.PROOF_TRADES, "history": self.learning_history()}


def daily_report_due(state: AlertState, cfg: Dict[str, Any], now: Optional[float] = None) -> Optional[str]:
    """Tag (JJJJ-MM-TT), für den die Tagesbilanz jetzt fällig ist, sonst None. Merkt sich den Tag im Alarm-Gedächtnis."""
    hour = cfg.get("daily_report_hour")
    if hour is None:
        return None
    now = time.time() if now is None else now
    lt = time.localtime(now)
    day = time.strftime("%Y-%m-%d", lt)
    if lt.tm_hour < int(hour) or (state.data.get("__tagesbilanz__") or {}).get("day") == day:
        return None
    state.data["__tagesbilanz__"] = {"ts": now, "signal": "NEUTRAL", "day": day}
    state.save()
    return day


def send_daily_report(ctx: "AppContext", day: str, telegram: bool, say: Callable[[str, bool], None]) -> None:
    data = compute_bilanz(ctx.cfg, ctx.scanner.dex, limit=100, gecko=ctx.scanner.gecko, max_new=20)
    msg = daily_summary(data, ctx.cfg.get("trade_plan") or {}, day)
    check, check_data = None, None
    if ctx.recorder.enabled and os.path.isdir(ctx.recorder.root):
        try:
            from .analysis import rule_check, rule_check_text
            check_data = rule_check(ctx.recorder.root, days=14)
            check = rule_check_text(check_data)
        except Exception as exc:  # der Lern-Check darf die Tagesbilanz nicht verhindern
            say(f"Lern-Check fehlgeschlagen: {exc}", True)
    try:  # Lernprotokoll: jeden Abend eine Momentaufnahme, damit der Verlauf über Wochen sichtbar wird
        from .analysis import append_learning_log, learning_log_rows
        append_learning_log(ctx.learning_log_path(), learning_log_rows(
            day, check_data, data.get("plan_all"), ctx.journal.summary()))
    except Exception as exc:
        say(f"Lernprotokoll nicht geschrieben: {exc}", True)
    mine = ctx.journal.day_text(day)
    if msg is None and not check and not mine:
        return
    if msg is None:
        msg = {"title": "📊 Tagesbilanz: keine Kaufsignale heute", "body": ""}
    if mine:
        msg["body"] = (msg["body"] + "\n" if msg["body"] else "") + "📓 Dein Tagebuch: " + mine
    total = data.get("plan_all") or {}
    if total.get("count"):
        avg = f"{total['avg_net']:+.1f}".replace(".", ",")
        ci = total.get("ci")
        spread = (f" (95 %: {ci[0]:+.1f} bis {ci[1]:+.1f} %)".replace(".", ",") if ci else "")
        msg["body"] = (msg["body"] + "\n" if msg["body"] else "") + (
            f"📈 Nachweis: {total['count']} von {AppContext.PROOF_TRADES} Kaufsignalen nach Plan bewertet, "
            f"bisher Ø netto {avg} %{spread} – {total.get('verdict') or 'zu wenig Daten'}")
    if check:
        msg["body"] = (msg["body"] + "\n" if msg["body"] else "") + "🧠 Lern-Check (letzte 14 Tage, wie die Pushs): " + check
    say(f"{msg['title']} – {msg['body']}", False)
    if telegram:
        tg = ctx.cfg["telegram"]
        err = send_telegram(ctx.scanner.http, tg["bot_token"], tg["chat_id"], f"<b>{html.escape(msg['title'])}</b>\n"
                            f"{html.escape(msg['body'])}")
        if err:
            say(f"Telegram-Fehler: {err}", True)
    ctx.push.notify_payload({"title": msg["title"], "body": msg["body"], "url": "/#/bilanz", "tag": f"tagesbilanz:{day}",
                             "signal": "BUY"}, "STRONG_BUY")


def scan_loop(ctx: AppContext, telegram: bool, on_result: Callable[[ScanResult], None],
              say: Callable[[str, bool], None]) -> None:
    state = ctx.state
    watch = ctx.watch
    while not ctx.stop.is_set():
        started = time.time()
        with ctx.lock:
            ctx.scanning = True
        try:
            result = ctx.scanner.scan()
            update_news(ctx.news, result, say)
            ctx.wallets.update(result.evaluations, say=say)
            if ctx.paper is not None:
                ctx.paper.record_signals(result.evaluations)
            ctx.recorder.start()
            ctx.recorder.record(result)
            ctx.set_payload(build_payload(result, ctx.news))
            on_result(result)
            record = _plan_summary_all(ctx.cfg, ctx.cfg.get("trade_plan") or {}, with_ci=False)  # nur Datei lesen
            ctx.push.track_record = record
            sent = dispatch_signals(result.evaluations, ctx.cfg, state, ctx.scanner.http, telegram=telegram,
                                    push=ctx.push, say=say, record=record)
            dispatch_news(ctx.news, ctx.cfg, ctx.scanner.http, telegram=telegram, push=ctx.push, say=say)
            ctx.apply_watch_ops()
            dispatch_targets(watch, ctx.scanner.dex, ctx.cfg, ctx.scanner.http, telegram=telegram, push=ctx.push,
                             say=say)
            watch.add(sent)
            ctx.apply_watch_ops()
            ctx.set_positions(watch.snapshot())
            day = daily_report_due(state, ctx.cfg)
            if day:
                send_daily_report(ctx, day, telegram, say)
        except Exception as exc:  # Netzwerkprobleme dürfen den Server nicht beenden
            with ctx.lock:
                ctx.last_error = str(exc)[:300]
            say(f"Scan fehlgeschlagen: {exc}", True)
        finally:
            with ctx.lock:
                ctx.scanning = False
                ctx.next_scan_at = time.time() + max(5.0, ctx.interval - (time.time() - started))
        ctx.stop.wait(max(5.0, ctx.interval - (time.time() - started)))


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
def static_files() -> Dict[str, str]:
    files: Dict[str, str] = {}
    for root, _dirs, names in os.walk(WEBAPP_DIR):
        for name in names:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, WEBAPP_DIR).replace(os.sep, "/")
            files["/" + rel] = full
    files["/"] = os.path.join(WEBAPP_DIR, "index.html")
    return files


CONTENT_TYPES = {".webmanifest": "application/manifest+json", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
                 ".png": "image/png", ".svg": "image/svg+xml"}


def make_handler(ctx: AppContext):
    files = static_files()

    class Handler(BaseHTTPRequestHandler):
        server_version = f"MemeRadar/{__version__}"
        sys_version = ""

        def log_message(self, fmt: str, *args: Any) -> None:  # leise
            return

        # -- Helfer ----------------------------------------------------
        def _headers(self, code: int, ctype: str, length: int, cache: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()

        def send_json(self, code: int, obj: Any) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self._headers(code, "application/json; charset=utf-8", len(body), "no-store")
            self.wfile.write(body)

        def read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > 32_768:
                raise ValueError("Ungültige Anfrage")
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Ungültige Anfrage")
            return data

        def authorized(self) -> bool:
            given = normalize_key(self.headers.get("X-Access-Key", ""))
            if given and hmac.compare_digest(given, ctx.access_key):
                return True
            time.sleep(0.4)  # bremst Raten
            return False

        # -- GET ---------------------------------------------------------
        def do_GET(self) -> None:
            try:
                self._get()
            except (BrokenPipeError, ConnectionResetError):
                pass  # App hat die Verbindung vor der Antwort geschlossen (z. B. Tab zu) – kein Fehler

        def _get(self) -> None:
            url = urllib.parse.urlparse(self.path)
            if url.path.startswith("/api/"):
                try:
                    self.api_get(url.path, urllib.parse.parse_qs(url.query))
                except (BrokenPipeError, ConnectionResetError):
                    raise
                except Exception as exc:  # z. B. Datenquelle fällt bei /api/token aus
                    self.send_json(502, {"error": f"Fehler beim Abruf: {str(exc)[:200]}"})
            else:
                self.static(url.path)

        def do_HEAD(self) -> None:
            url = urllib.parse.urlparse(self.path)
            if url.path.startswith("/api/"):
                self.send_json(405, {"error": "Nur GET/POST"})
            else:
                self.static(url.path, head=True)

        def static(self, path: str, head: bool = False) -> None:
            full = files.get(path)
            if full is None:
                # Unbekannte Pfade (z. B. Deep-Links) -> App ausliefern
                full = files["/"] if "." not in path.rsplit("/", 1)[-1] else None
            if full is None:
                self.send_json(404, {"error": "Nicht gefunden"})
                return
            with open(full, "rb") as fh:
                body = fh.read()
            ext = os.path.splitext(full)[1]
            ctype = CONTENT_TYPES.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
            cache = "no-cache" if ext in (".html", ".js", ".css", ".webmanifest") else "public, max-age=86400"
            self._headers(200, ctype, len(body), cache)
            if not head:
                self.wfile.write(body)

        def api_get(self, path: str, query: Dict[str, List[str]]) -> None:
            if path == "/api/health":
                self.send_json(200, {"ok": True, "version": __version__})
                return
            if not self.authorized():
                self.send_json(401, {"error": "Zugangsschlüssel fehlt oder ist falsch"})
                return
            if path == "/api/signals":
                self.send_json(200, ctx.snapshot())
            elif path == "/api/token":
                address = (query.get("address") or [""])[0].strip()
                chain = (query.get("chain") or [""])[0].strip() or None
                if not re.fullmatch(r"[A-Za-z0-9]{20,64}", address):
                    self.send_json(400, {"error": "Ungültige Adresse"})
                    return
                if chain and chain not in CHAINS:
                    self.send_json(400, {"error": "Unbekannte Chain"})
                    return
                data = ctx.check(address, chain)
                if data is None:
                    self.send_json(404, {"error": "Kein Handelspaar für diese Adresse gefunden"})
                else:
                    self.send_json(200, {"token": data})
            elif path == "/api/news":
                self.send_json(200, ctx.news.to_dict())
            elif path == "/api/bilanz":
                self.send_json(200, ctx.bilanz())
            elif path == "/api/journal":
                self.send_json(200, ctx.journal_summary())
            elif path == "/api/autotrader":
                self.send_json(200, ctx.paper.summary() if ctx.paper is not None else {"enabled": False})
            elif path == "/api/push/key":
                self.send_json(200, {"available": ctx.push.available, "reason": ctx.push.reason,
                                     "publicKey": ctx.push.public_key})
            else:
                self.send_json(404, {"error": "Unbekannter Endpunkt"})

        # -- POST --------------------------------------------------------
        def do_POST(self) -> None:
            try:
                self._post()
            except (BrokenPipeError, ConnectionResetError):
                pass  # App hat die Verbindung vor der Antwort geschlossen

        def _post(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            if not self.authorized():
                self.send_json(401, {"error": "Zugangsschlüssel fehlt oder ist falsch"})
                return
            try:
                body = self.read_json()
            except (ValueError, UnicodeDecodeError):
                self.send_json(400, {"error": "Ungültige Anfrage"})
                return
            if path.startswith("/api/journal/"):
                self.journal_post(path, body)
                return
            push = ctx.push
            endpoint = str(body.get("endpoint") or (body.get("subscription") or {}).get("endpoint") or "")
            if path == "/api/push/subscribe":
                if not push.available:
                    self.send_json(503, {"error": push.reason})
                    return
                try:
                    push.subscribe(body.get("subscription") or {}, str(body.get("minSignal") or "BUY"),
                                   self.headers.get("User-Agent", ""))
                except ValueError as exc:
                    self.send_json(400, {"error": str(exc)})
                    return
                self.send_json(200, {"ok": True})
            elif path == "/api/push/unsubscribe":
                self.send_json(200, {"ok": True, "removed": push.unsubscribe(endpoint)})
            elif path == "/api/push/status":
                self.send_json(200, push.status_info(endpoint))
            elif path == "/api/push/test":
                sub = push.status(endpoint)
                if not sub:
                    self.send_json(404, {"error": "Dieses Gerät ist nicht für Push angemeldet"})
                    return
                status, text = push.send_to(sub, {
                    "title": "✅ Meme Radar ist verbunden",
                    "body": "So sehen deine Kaufsignale aus. Tippen öffnet die App.",
                    "url": "/#/signale", "tag": "test"})
                ok = 200 <= status < 300
                self.send_json(200 if ok else 502, {"ok": ok, "status": status,
                                                     "error": None if ok else f"Push-Dienst: {status} {text}"})
            else:
                self.send_json(404, {"error": "Unbekannter Endpunkt"})

        def journal_post(self, path: str, body: Dict[str, Any]) -> None:
            """Trade-Tagebuch: /api/journal/buy, /sell (chain, address, eur optional) und /undo (id)."""
            if path == "/api/journal/undo":
                undone = ctx.journal_undo(str(body.get("id") or ""))
                if undone is None:
                    self.send_json(404, {"error": "Eintrag nicht gefunden"})
                else:
                    self.send_json(200, {"ok": True, "undone": undone})
                return
            chain, address = str(body.get("chain") or ""), str(body.get("address") or "").strip()
            if chain not in CHAINS or not re.fullmatch(r"[A-Za-z0-9]{20,64}", address):
                self.send_json(400, {"error": "Ungültige Chain oder Adresse"})
                return
            eur = body.get("eur")
            if eur in ("", None):
                eur = None
            else:
                try:
                    eur = float(str(eur).replace(",", "."))
                except ValueError:
                    eur = -1.0
                if not 0 <= eur <= 1_000_000:
                    self.send_json(400, {"error": "Betrag in € ungültig"})
                    return
            if path == "/api/journal/buy":
                if eur == 0:
                    self.send_json(400, {"error": "Einsatz muss größer als 0 sein"})
                    return
                trade = ctx.journal_buy(chain, address, str(body.get("symbol") or "")[:40], eur)
                self.send_json(200, {"ok": True, "trade": trade})
            elif path == "/api/journal/sell":
                trade = ctx.journal_sell(chain, address, eur)
                if trade is None:
                    self.send_json(404, {"error": "Kein offener Kauf für diesen Coin im Tagebuch"})
                else:
                    self.send_json(200, {"ok": True, "trade": trade})
            else:
                self.send_json(404, {"error": "Unbekannter Endpunkt"})

    return Handler


def create_server(ctx: AppContext, host: str, port: int) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), make_handler(ctx))
    httpd.daemon_threads = True
    return httpd
