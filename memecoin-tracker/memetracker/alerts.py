"""Telegram-Alarme, Alarm-Gedächtnis und Signal-Logbuch (für die Bilanz)."""
from __future__ import annotations

import csv
import html
import json
import os
import time
from typing import Any, Dict, List, Optional

from .config import CHAINS
from .http import HttpClient, HttpError
from .models import SIGNAL_EMOJI, SIGNAL_LABELS, Evaluation, signal_rank
from .output import age, pct, usd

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


def telegram_text(ev: Evaluation) -> str:
    m = ev.market
    s = ev.safety
    e = html.escape
    lines = [
        f"{SIGNAL_EMOJI[ev.signal]} <b>{e(SIGNAL_LABELS[ev.signal])}</b> — <b>${e(m.symbol)}</b> ({e(CHAINS[m.chain]['label'])})",
        f"Chance <b>{ev.chance}</b> · Momentum {ev.momentum} · Sicherheit {s.score if s else '–'}",
        f"MCap {usd(m.market_cap)} · Liq {usd(m.liquidity_usd)} · Alter {age(m.age_minutes)}",
        f"Kurs 5m {pct(m.change('m5'))} · 1h {pct(m.change('h1'))} · 6h {pct(m.change('h6'))}",
    ]
    for r in ev.reasons[:3]:
        lines.append(f"✅ {e(r)}")
    warnings = ev.cautions[:2] + [f.text for f in (s.by_level("danger", "warn") if s else [])][:3]
    for w in warnings[:3]:
        lines.append(f"⚠️ {e(w)}")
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
