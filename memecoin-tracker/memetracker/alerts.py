"""Telegram-Alarme, Alarm-Gedächtnis und Signal-Logbuch (für die Bilanz)."""
from __future__ import annotations

import csv
import html
import json
import os
import statistics
import time
from typing import Any, Callable, Dict, Iterable, List, Optional

from .config import CHAINS
from .http import HttpClient, HttpError
from .models import SIGNAL_EMOJI, SIGNAL_LABELS, Evaluation, signal_rank
from .output import age, count, pct, plan_text, usd

LOG_FIELDS = ["zeit", "chain", "adresse", "symbol", "signal", "chance", "momentum", "sicherheit",
              "preis_usd", "mcap_usd", "liquiditaet_usd", "dexscreener"]


class AlertState:
    """Merkt sich, wann zu welchem Token zuletzt alarmiert wurde (übersteht Neustarts)."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.data: Dict[str, Dict[str, Any]] = {}
        if path and os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    self.data = json.load(fh).get("alerted", {})
            except (OSError, ValueError):
                self.data = {}

    def should_alert(self, key: str, signal: str, cooldown_hours: float) -> bool:
        prev = self.data.get(key)
        if not prev:
            return True
        if signal_rank(signal) > signal_rank(prev.get("signal", "NEUTRAL")):
            return True  # Hochstufung, z. B. KAUFSIGNAL -> STARKES KAUFSIGNAL
        return time.time() - prev.get("ts", 0) > cooldown_hours * 3600

    def mark(self, key: str, signal: str) -> None:
        self.data[key] = {"ts": time.time(), "signal": signal}

    def save(self) -> None:
        if not self.path:
            return
        cutoff = time.time() - 7 * 86400
        self.data = {k: v for k, v in self.data.items() if v.get("ts", 0) > cutoff}
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"alerted": self.data}, fh, indent=1)


def telegram_text(ev: Evaluation, plan: Optional[Dict[str, Any]] = None) -> str:
    m = ev.market
    s = ev.safety
    e = html.escape
    lines = [
        f"{SIGNAL_EMOJI[ev.signal]} <b>{e(SIGNAL_LABELS[ev.signal])}</b> — <b>${e(m.symbol)}</b> ({e(CHAINS[m.chain]['label'])})",
        f"Chance <b>{ev.chance}</b> · Momentum {ev.momentum} · Sicherheit {s.score if s else '–'} · Aufmerksamkeit {ev.attention}",
        f"Holder {count(ev.attention_facts.get('holders'))} · MCap {usd(m.market_cap)} · Liq {usd(m.liquidity_usd)} · "
        f"Alter {age(m.age_minutes)}",
        f"Kurs 5m {pct(m.change('m5'))} · 1h {pct(m.change('h1'))} · 6h {pct(m.change('h6'))}",
    ]
    for r in ev.reasons[:3]:
        lines.append(f"✅ {e(r)}")
    warnings = ev.cautions[:2] + [f.text for f in (s.by_level("danger", "warn") if s else [])][:3]
    for w in warnings[:3]:
        lines.append(f"⚠️ {e(w)}")
    if plan and ev.signal in ("BUY", "STRONG_BUY"):
        lines.append(f"🎯 {e(plan_text(plan))}")
    lines.append(f"\nAdresse (tippen = kopieren, dann in Fomo suchen):\n<code>{e(m.address)}</code>")
    links = [f'<a href="{e(m.url)}">DexScreener</a>'] if m.url else []
    if s:
        links += [f'<a href="{e(u)}">{e(k)}</a>' for k, u in s.links.items()]
    lines.append(" | ".join(links))
    lines.append("<i>Keine Anlageberatung – selbst prüfen, Exit-Plan festlegen.</i>")
    return "\n".join(lines)


def send_telegram(http: HttpClient, token: str, chat_id: str, text: str) -> Optional[str]:
    """Sendet eine Nachricht. Gibt None bei Erfolg zurück, sonst die Fehlermeldung."""
    try:
        res = http.post_json(f"https://api.telegram.org/bot{token}/sendMessage",
                             {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                              "disable_web_page_preview": True})
    except HttpError as exc:
        return str(exc).replace(token, "***")
    if not (res or {}).get("ok"):
        return f"Telegram-Antwort: {res}"
    return None


def log_signal(path: str, ev: Evaluation) -> None:
    if not path:
        return
    m = ev.market
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=LOG_FIELDS, delimiter=";")
        if new:
            writer.writeheader()
        writer.writerow({
            "zeit": time.strftime("%Y-%m-%d %H:%M:%S"), "chain": m.chain, "adresse": m.address,
            "symbol": m.symbol, "signal": ev.signal, "chance": ev.chance, "momentum": ev.momentum,
            "sicherheit": ev.safety_score if ev.safety_score is not None else "",
            "preis_usd": m.price_usd or "", "mcap_usd": m.market_cap or "",
            "liquiditaet_usd": m.liquidity_usd or "", "dexscreener": m.url,
        })


def read_log(path: str) -> List[Dict[str, str]]:
    if not path or not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def dispatch_signals(evaluations: Iterable[Evaluation], cfg: Dict[str, Any], state: AlertState, http: HttpClient,
                     telegram: bool = False, push: Any = None,
                     say: Callable[[str, bool], None] = lambda msg, err: None) -> List[Evaluation]:
    """Neue Kaufsignale ins Logbuch schreiben und per Telegram/Push melden.

    ``push`` ist ein Objekt mit ``notify(ev) -> int`` (Anzahl erreichter Geräte), z. B. der PushManager
    des Servers. ``say(text, ist_fehler)`` bekommt Statusmeldungen für die Konsole.
    """
    min_rank = signal_rank(cfg["alert_min_signal"])
    tg = cfg["telegram"]
    sent: List[Evaluation] = []
    for ev in evaluations:
        if signal_rank(ev.signal) < min_rank:
            continue
        if not state.should_alert(ev.market.key, ev.signal, cfg["alert_cooldown_hours"]):
            continue
        log_signal(cfg["signal_log"], ev)
        if telegram:
            err = send_telegram(http, tg["bot_token"], tg["chat_id"], telegram_text(ev, cfg.get("trade_plan")))
            say(f"Telegram-Fehler: {err}" if err else f"→ Telegram-Alarm gesendet: ${ev.market.symbol}", bool(err))
        if push is not None:
            reached = push.notify(ev)
            if reached:
                say(f"→ Push an {reached} Gerät(e) gesendet: ${ev.market.symbol}", False)
        state.mark(ev.market.key, ev.signal)
        sent.append(ev)
    state.save()
    return sent


def compute_bilanz(cfg: Dict[str, Any], dex: Any, limit: int = 50) -> Dict[str, Any]:
    """Wie haben sich die geloggten Kaufsignale seitdem entwickelt? (Preis beim Signal vs. jetzt)"""
    first: Dict[str, Dict[str, str]] = {}
    for row in read_log(cfg["signal_log"]):
        if row.get("signal") in ("BUY", "STRONG_BUY"):
            first.setdefault(f"{row['chain']}:{row['adresse']}", row)

    by_chain: Dict[str, List[str]] = {}
    for row in first.values():
        if row["chain"] in CHAINS:
            by_chain.setdefault(row["chain"], []).append(row["adresse"])
    now: Dict[str, Any] = {}
    for chain, addrs in by_chain.items():
        for market in dex.best_markets(chain, addrs).values():
            now[market.key.lower()] = market

    rows: List[Dict[str, Any]] = []
    for key, row in sorted(first.items(), key=lambda kv: kv[1]["zeit"], reverse=True)[:limit]:
        then = _float(row.get("preis_usd"))
        market = now.get(key.lower())
        current = market.price_usd if market else None
        change = (current / then - 1) * 100 if then and current else None
        if market is not None and (market.liquidity_usd or 0) < 1000 and not market.is_bonding_curve:
            change = -100.0  # Liquidität weg -> praktisch Totalverlust
        rows.append({
            "time": row["zeit"], "chain": row["chain"],
            "chain_label": CHAINS.get(row["chain"], {}).get("label", row["chain"]),
            "address": row["adresse"], "symbol": row["symbol"], "signal": row["signal"],
            "price_then": then, "price_now": current,
            "change_pct": None if change is None else round(change, 2),
            "url": row.get("dexscreener", ""),
        })

    changes = [r["change_pct"] for r in rows if r["change_pct"] is not None]
    summary = None
    if changes:
        summary = {
            "count": len(changes),
            "win_rate": round(sum(1 for x in changes if x > 0) / len(changes) * 100, 1),
            "avg": round(statistics.mean(changes), 2),
            "median": round(statistics.median(changes), 2),
            "big_wins": sum(1 for x in changes if x >= 50),
            "big_losses": sum(1 for x in changes if x <= -50),
        }
    return {"rows": rows, "summary": summary}


def _float(value: Any) -> Optional[float]:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
