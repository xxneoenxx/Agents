"""Telegram-Alarme, Alarm-Gedächtnis, Ausstiegsmeldungen (Ziel, Notbremse, Rug, Zeit) und Signal-Logbuch."""
from __future__ import annotations

import csv
from collections import Counter
import html
import json
import os
import statistics
import time
import urllib.parse
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .config import CHAINS
from .http import HttpClient, HttpError
from .models import SIGNAL_EMOJI, SIGNAL_LABELS, Evaluation, signal_rank
from .output import age, buy_deadline, count, pct, plan_text, price, usd

LOG_FIELDS = ["zeit", "chain", "adresse", "symbol", "signal", "chance", "momentum", "sicherheit",
              "preis_usd", "mcap_usd", "liquiditaet_usd", "dexscreener", "pool"]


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
        """Pro Coin höchstens ein Kauf-Alarm je Sperrzeit – auch keine Extra-Meldung bei der Hochstufung zu „stark“.

        Papiertest (5 Phasen, v3–v5): Wiedereinstiege kurz nach einem Trade verloren im Schnitt 5–7 %, eine Sperre
        von 1–2 h war am besten, 6 h blockierten gute neue Anläufe Stunden später. Die Hochstufung Kauf -> Stark
        ist so ein schneller Nachkauf (S-CLAUDIA: 18 min nach dem Kaufsignal, danach −52 %).
        """
        prev = self.data.get(key)
        if not prev:
            return True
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


def track_record_line(record: Optional[Dict[str, Any]]) -> Optional[str]:
    """Bisherige Bilanz nach Plan (alle bewerteten Kaufsignale) für die Kauf-Meldung – damit man im Moment der
    Entscheidung sieht, wie die Signale bisher wirklich liefen."""
    if not record or not record.get("count"):
        return None
    avg = f"{record['avg_net']:+.1f}".replace(".", ",")
    note = " – noch wenig Daten" if record["count"] < 30 else ""
    return f"📈 Bisher nach Plan: {record['count']} Trades, Ø {avg} % nach Kosten{note}"


def telegram_text(ev: Evaluation, plan: Optional[Dict[str, Any]] = None,
                  record: Optional[Dict[str, Any]] = None) -> str:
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
    if ev.risk and ev.risk.get("rug_rate"):
        rk = ev.risk
        mark = {"niedrig": "🟢", "mittel": "🟡", "hoch": "🔴"}.get(rk["level"], "")
        lines.append(f"{mark} Rug-Risiko <b>{e(rk['level'])}</b> (Papiertest: {e(rk['rug_rate'])} Rugs binnen 30 min)"
                     + (f" – {e(', '.join(rk['reasons'][:2]))}" if rk["level"] != "niedrig" else ""))
    if ev.smart_money:
        sm = ev.smart_money
        lines.append(f"🐋 Smart Money kauft: {sm['wallets']} Wallet(s) mit guter Trefferquote "
                     f"(bis {sm['best_win_rate'] * 100:.0f} %) in den letzten 10 min")
    if ev.news:
        n = ev.news
        lines.append(f"📰 News-Thema: <b>{e(n['label'])}</b> ({n['headlines']} Schlagzeilen"
                     f"{', hochkochend' if n.get('fresh') else ''}) – Achtung, dazu starten auch Nachahmer-Coins")
    warnings = ev.cautions[:2] + [f.text for f in (s.by_level("danger", "warn") if s else [])][:3]
    for w in warnings[:3]:
        lines.append(f"⚠️ {e(w)}")
    if plan and ev.signal in ("BUY", "STRONG_BUY"):
        deadline = buy_deadline(plan)
        if deadline:
            lines.append(f"⏱️ <b>Möglichst sofort kaufen, spätestens bis {deadline}</b> "
                         f"({plan['max_entry_delay_seconds']:g} s nach dem Signal, "
                         "so ist der Plan getestet).")
        lines.append(f"🎯 {e(plan_text(plan))}")
        line = track_record_line(record)
        if line:
            lines.append(e(line))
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


def _migrate_log(path: str) -> None:
    """Ältere Logbücher ohne Spalte „pool“ einmalig auf die aktuellen Spalten bringen (Inhalt bleibt erhalten)."""
    try:
        with open(path, "r", encoding="utf-8", newline="") as fh:
            header = fh.readline().strip().split(";")
            if header == LOG_FIELDS or not header or header == [""]:
                return
            fh.seek(0)
            rows = list(csv.DictReader(fh, delimiter=";"))
    except OSError:
        return
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=LOG_FIELDS, delimiter=";", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) or "" for k in LOG_FIELDS})
    os.replace(tmp, path)


def log_signal(path: str, ev: Evaluation) -> None:
    if not path:
        return
    m = ev.market
    new = not os.path.exists(path)
    if not new:
        _migrate_log(path)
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
            # Pool beim Signal: die Bilanz findet ihn so auch, wenn DexScreener den Coin später nicht mehr führt
            "pool": m.pair_address or "",
        })


def read_log(path: str) -> List[Dict[str, str]]:
    if not path or not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def dispatch_signals(evaluations: Iterable[Evaluation], cfg: Dict[str, Any], state: AlertState, http: HttpClient,
                     telegram: bool = False, push: Any = None,
                     say: Callable[[str, bool], None] = lambda msg, err: None,
                     record: Optional[Dict[str, Any]] = None) -> List[Evaluation]:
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
            err = send_telegram(http, tg["bot_token"], tg["chat_id"], telegram_text(ev, cfg.get("trade_plan"), record))
            say(f"Telegram-Fehler: {err}" if err else f"→ Telegram-Alarm gesendet: ${ev.market.symbol}", bool(err))
        if push is not None:
            reached = push.notify(ev)
            if reached:
                say(f"→ Push an {reached} Gerät(e) gesendet: ${ev.market.symbol}", False)
        state.mark(ev.market.key, ev.signal)
        sent.append(ev)
    state.save()
    return sent


class TargetWatch:
    """Begleitet frische Kaufsignale durch den Handelsplan und meldet, wann laut Plan verkauft wird.

    Fomo bietet für Memecoins offenbar nur Marktorders, also kein automatisches Kursziel und keinen Stop-Loss. Deshalb meldet
    der Bot jeden Ausstieg selbst, je Signal genau einmal:

    - ``ziel``: Kursziel erreicht (z. B. +50 %)
    - ``notbremse``: Stop-Loss erreicht (z. B. −25 %)
    - ``rug``: Liquidität seit dem Signal stark gefallen oder Pool leer – der Pool wird ausgeräumt
    - ``zeit``: Haltedauer vorbei (z. B. 10 min)

    Gemessen wird ab Kurs und Liquidität beim Signal (gekauft wird laut Plan innerhalb von 60 s). Ist die Haltedauer
    plus eine Minute Puffer vorbei, ist der Trade beendet und es wird nichts mehr gemeldet.
    """

    MAX_JUMP = 50  # Kurs über das 50-Fache: manipulierter Anzeigekurs, kein echtes Ziel

    def __init__(self, plan: Optional[Dict[str, Any]]) -> None:
        plan = plan or {}
        self.target = (plan.get("take_profit_pct") or 0) / 100
        self.stop = (plan.get("stop_loss_pct") or 0) / 100
        self.hold = (plan.get("max_hold_minutes") or 30) * 60
        self.window = self.hold + 60
        self.exit_alerts = bool(plan.get("exit_alerts", True))
        self.rug_drop = (plan.get("rug_alert_liq_drop_pct") or 0) / 100
        self.open: Dict[str, Dict[str, Any]] = {}

    @property
    def active(self) -> bool:
        return self.target > 0 or self.exit_alerts

    def add(self, evaluations: Iterable[Evaluation], now: Optional[float] = None) -> None:
        if not self.active:
            return
        now = time.time() if now is None else now
        for ev in evaluations:
            m = ev.market
            if ev.signal not in ("BUY", "STRONG_BUY") or not m.price_usd:
                continue
            key = m.key.lower()
            if key in self.open and now - self.open[key]["ts"] <= self.window:
                continue  # läuft schon (z. B. Hochstufung Kauf -> Stark): ab dem ersten Signal messen
            self.open[key] = {"ts": now, "price": m.price_usd, "liq": m.liquidity_usd, "symbol": m.symbol,
                              "chain": m.chain, "address": m.address, "signal": ev.signal, "url": m.url}

    def add_manual(self, pos: Dict[str, Any]) -> None:
        """Echter Kauf aus dem Trade-Tagebuch: Ausstiegsmeldungen ab deinem Kaufkurs und Kaufzeitpunkt.

        ``pos``: key (klein geschrieben), ts, price, liq, symbol, chain, address, url (optional). Läuft für den Coin
        schon ein Signal, wird es durch deinen Kauf ersetzt (Haltedauer und Ziel zählen ab deinem Kauf)."""
        if not self.active or not pos.get("price"):
            return
        prev = self.open.get(pos["key"]) or {}
        self.open[pos["key"]] = {"ts": pos["ts"], "price": pos["price"], "liq": pos.get("liq") or prev.get("liq"),
                                 "symbol": pos.get("symbol") or prev.get("symbol") or "?", "chain": pos["chain"],
                                 "address": pos["address"], "signal": "STRONG_BUY",  # an alle Geräte melden
                                 "url": pos.get("url") or prev.get("url"), "manual": True}

    def resume_from_log(self, log_rows: Iterable[Dict[str, str]], now: Optional[float] = None) -> int:
        """Nach einem Neustart: Kaufsignale aus dem Logbuch, deren Haltedauer noch läuft, wieder begleiten (sonst
        fehlen nach einem Neustart in den ersten 10 Minuten die Ausstiegsmeldungen). Eigene Käufe haben Vorrang."""
        if not self.active:
            return 0
        now = time.time() if now is None else now
        n = 0
        for row in log_rows:
            if row.get("signal") not in ("BUY", "STRONG_BUY"):
                continue
            try:
                ts = time.mktime(time.strptime(row["zeit"][:19], "%Y-%m-%d %H:%M:%S"))
                price = float(row.get("preis_usd") or 0)
            except (KeyError, ValueError):
                continue
            key = f"{row.get('chain')}:{row.get('adresse')}".lower()
            if not price or now - ts > self.window or now < ts or key in self.open:
                continue
            liq = row.get("liquiditaet_usd")
            self.open[key] = {"ts": ts, "price": price, "liq": float(liq) if liq else None,
                              "symbol": row.get("symbol") or "?", "chain": row.get("chain"),
                              "address": row.get("adresse"), "signal": row["signal"], "url": row.get("dexscreener")}
            n += 1
        return n

    def remove(self, key: str) -> bool:
        """Verkauft: für diesen Coin nichts mehr melden."""
        return self.open.pop(key, None) is not None

    def snapshot(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Laufende Signale für die App: seit wann, aktueller Stand, Restzeit bis zum Verkauf laut Plan."""
        now = time.time() if now is None else now
        out = []
        for pos in sorted(self.open.values(), key=lambda p: p["ts"]):
            age = now - pos["ts"]
            if age > self.window:
                continue
            last = pos.get("last_price")
            out.append({"symbol": pos["symbol"], "chain": pos["chain"], "address": pos["address"],
                        "signal": pos["signal"], "since": pos["ts"], "minutes": round(age / 60, 1),
                        "remaining_s": max(0, int(self.hold - age)),
                        "gain_pct": round((last / pos["price"] - 1) * 100, 1) if last else None,
                        "target_pct": round(self.target * 100) if self.target else None,
                        "stop_pct": round(self.stop * 100) if self.stop else None, "url": pos.get("url"),
                        "manual": bool(pos.get("manual")), "price_now": last})
        return out

    def by_chain(self) -> Dict[str, List[str]]:
        out: Dict[str, List[str]] = {}
        for pos in self.open.values():
            out.setdefault(pos["chain"], []).append(pos["address"])
        return out

    def _kind(self, pos: Dict[str, Any], m: Any, age: float) -> Optional[str]:
        price_now = getattr(m, "price_usd", None) if m is not None else None
        liq_now = getattr(m, "liquidity_usd", None) if m is not None else None
        if self.exit_alerts and m is not None and price_now:
            drained = liq_now is not None and liq_now < 1000
            dropped = (self.rug_drop > 0 and pos.get("liq") and liq_now is not None
                       and liq_now < pos["liq"] * (1 - self.rug_drop))
            if drained or dropped:
                return "rug"
        if price_now and (liq_now or 0) >= 1000:
            gain = price_now / pos["price"] - 1
            if self.target and self.target <= gain < self.MAX_JUMP - 1:
                return "ziel"
            if self.exit_alerts and self.stop and gain <= -self.stop:
                return "notbremse"
        if self.exit_alerts and age >= self.hold:
            return "zeit"
        return None

    def check(self, markets: Dict[str, Any], now: Optional[float] = None) -> List[Dict[str, Any]]:
        """``markets``: Schlüssel (klein geschrieben) -> aktueller Markt. Gibt fällige Ausstiege zurück."""
        now = time.time() if now is None else now
        hits: List[Dict[str, Any]] = []
        for key, pos in list(self.open.items()):
            age = now - pos["ts"]
            if age > self.window:
                del self.open[key]  # verpasst (z. B. Bot pausiert): nicht mehr melden
                continue
            m = markets.get(key)
            if m is not None and getattr(m, "price_usd", None):
                pos["last_price"], pos["last_liq"], pos["last_check"] = m.price_usd, m.liquidity_usd, now
            kind = self._kind(pos, m, age)
            if kind is None:
                continue
            price_now = getattr(m, "price_usd", None) if m is not None else None
            liq_now = getattr(m, "liquidity_usd", None) if m is not None else None
            hits.append({**pos, "kind": kind, "price_now": price_now, "liq_now": liq_now, "minutes": age / 60,
                         "gain": price_now / pos["price"] - 1 if price_now else None,
                         "liq_change": liq_now / pos["liq"] - 1 if liq_now is not None and pos.get("liq") else None})
            del self.open[key]
        return hits


def target_telegram_text(hit: Dict[str, Any], target_pct: float) -> str:
    e = html.escape
    label = CHAINS.get(hit["chain"], {}).get("label", hit["chain"])
    lines = [
        f"🎯 <b>Ziel +{target_pct:g} % erreicht: ${e(hit['symbol'])}</b> ({e(label)})",
        f"{pct(hit['gain'] * 100)} {_since_word(hit)} vor {hit['minutes']:.0f} min "
        f"({price(hit['price'])} → {price(hit['price_now'])})",
        "Laut Plan jetzt verkaufen. Was darüber geht, entscheidest du selbst.",
        f"\nAdresse:\n<code>{e(hit['address'])}</code>",
    ]
    if hit.get("url"):
        lines.append(f'<a href="{e(hit["url"])}">DexScreener</a>')
    return "\n".join(lines)


def target_push_payload(hit: Dict[str, Any], target_pct: float) -> Dict[str, Any]:
    return {
        "title": f"🎯 Ziel +{target_pct:g} % erreicht: ${hit['symbol']}",
        "body": f"{pct(hit['gain'] * 100)} {_since_word(hit)} vor {hit['minutes']:.0f} min · laut Plan jetzt "
                "verkaufen, was darüber geht, entscheidest du",
        "url": f"/#/token/{hit['chain']}/{urllib.parse.quote(hit['address'])}",
        "tag": f"{hit['chain']}:{hit['address']}:ziel",
        "signal": hit["signal"],
    }


def _since_word(hit: Dict[str, Any]) -> str:
    return "seit deinem Kauf" if hit.get("manual") else "seit dem Kaufsignal"


def _exit_head(hit: Dict[str, Any], watch: TargetWatch) -> Tuple[str, str]:
    """Titel und Kernaussage einer Ausstiegsmeldung."""
    sym = f"${hit['symbol']}"
    since = f" {_since_word(hit)} vor {hit['minutes']:.0f} min"
    gain = f"{pct(hit['gain'] * 100)}{since}" if hit.get("gain") is not None else f"Kurs gerade nicht abrufbar ({since.strip()})"
    kind = hit["kind"]
    if kind == "notbremse":
        return f"🛑 Notbremse −{watch.stop * 100:g} %: {sym}", f"{gain} · laut Plan jetzt verkaufen"
    if kind == "zeit":
        # Papiertests: in den ersten 10 min wurden 0,4 % der Einstiege ausgeräumt, wer 30 min hielt, traf 4,3 %
        return (f"⏱️ {watch.hold / 60:g} Minuten um: {sym}",
                f"{gain} · laut Plan jetzt verkaufen – wer länger hält, erwischt deutlich öfter einen Rug")
    if kind == "rug":
        liq = (f"Liquidität {pct(hit['liq_change'] * 100)} {'seit deinem Kauf' if hit.get('manual') else 'seit dem Signal'}"
               if hit.get("liq_change") is not None
               else "Pool fast leer")
        return f"🚨 Rug-Alarm: {sym}", f"{liq} ({gain}) · sofort verkaufen, falls noch möglich"
    return (f"🎯 Ziel +{watch.target * 100:g} % erreicht: {sym}",
            f"{gain} · laut Plan jetzt verkaufen, was darüber geht, entscheidest du")


def exit_telegram_text(hit: Dict[str, Any], watch: TargetWatch) -> str:
    if hit["kind"] == "ziel":
        return target_telegram_text(hit, watch.target * 100)
    e = html.escape
    label = CHAINS.get(hit["chain"], {}).get("label", hit["chain"])
    title, body = _exit_head(hit, watch)
    lines = [f"<b>{e(title)}</b> ({e(label)})", e(body), f"\nAdresse:\n<code>{e(hit['address'])}</code>"]
    if hit.get("url"):
        lines.append(f'<a href="{e(hit["url"])}">DexScreener</a>')
    return "\n".join(lines)


def exit_push_payload(hit: Dict[str, Any], watch: TargetWatch) -> Dict[str, Any]:
    if hit["kind"] == "ziel":
        return target_push_payload(hit, watch.target * 100)
    title, body = _exit_head(hit, watch)
    return {
        "title": title,
        "body": body,
        "url": f"/#/token/{hit['chain']}/{urllib.parse.quote(hit['address'])}",
        "tag": f"{hit['chain']}:{hit['address']}:{hit['kind']}",
        "signal": hit["signal"],
    }


def dispatch_targets(watch: TargetWatch, dex: Any, cfg: Dict[str, Any], http: HttpClient, telegram: bool = False,
                     push: Any = None, say: Callable[[str, bool], None] = lambda msg, err: None) -> List[Dict[str, Any]]:
    """Aktuelle Kurse der offenen Signale holen und fällige Ausstiege (Ziel, Notbremse, Rug, Zeit) melden.

    ``push`` braucht ``notify_payload(payload, signal) -> int`` (Anzahl erreichter Geräte).
    """
    if not watch.active or not watch.open:
        return []
    markets: Dict[str, Any] = {}
    for chain, addresses in watch.by_chain().items():
        try:
            for market in dex.best_markets(chain, addresses).values():
                markets[market.key.lower()] = market
        except Exception as exc:  # Netzwerkprobleme dürfen den Bot nicht beenden
            say(f"Ausstiegs-Prüfung fehlgeschlagen ({chain}): {exc}", True)
    hits = watch.check(markets)
    tg = cfg["telegram"]
    for hit in hits:
        title, body = _exit_head(hit, watch)
        say(f"{title} ({body})", False)
        if telegram:
            err = send_telegram(http, tg["bot_token"], tg["chat_id"], exit_telegram_text(hit, watch))
            if err:
                say(f"Telegram-Fehler: {err}", True)
        if push is not None:
            reached = push.notify_payload(exit_push_payload(hit, watch), hit["signal"])
            if reached:
                say(f"→ Push an {reached} Gerät(e) gesendet: {title}", False)
    return hits


def plan_outcome(candles: List[List[float]], t_signal: float, plan: Dict[str, Any],
                 liq_usd: Optional[float] = None, complete: bool = False) -> Optional[Dict[str, Any]]:
    """Ergebnis eines Kaufsignals nach Handelsplan aus Minutenkerzen [Zeit, Eröffnung, Hoch, Tief, Schluss, Volumen].

    Kauf 60 s nach dem Signal (Schlusskurs dieser Minute), dann Notbremse, Kursziel oder Zeit – wie im Plan. Fomo hat
    nur Marktorders: Fällt der Kurs in der Minute des Kursziels schon wieder darunter, zählt die Mitte aus Ziel und
    Schlusskurs (Verkauf rund 30 s nach der Nachricht). Liegen Stop und Ziel in derselben Minute, zählt der Stop.
    Ein Absturz unter 20 % des Einstiegs gilt als Rug (−90 %). None = Fenster noch nicht vorbei oder keine Kurse.

    GeckoTerminal liefert nur Kerzen für Minuten mit Handel. Endet die Reihe vor dem Ende der Haltedauer, zählt ein
    Auslöser davor trotzdem (nach einem Rug wird nicht mehr gehandelt – ohne das fielen gerade Rugs aus der Bilanz).
    ``complete=True`` (Fenster längst vorbei): fehlende letzte Minuten heißen "kein Handel", es gilt der letzte Kurs.
    """
    from .analysis import trade_cost
    from .fees import EUR_USD
    delay = 60.0
    hold = (plan.get("max_hold_minutes") or 10) * 60
    tp = (plan.get("take_profit_pct") or 0) / 100
    sl = (plan.get("stop_loss_pct") or 0) / 100
    t_entry = t_signal + delay
    t_end = t_entry + hold
    cs = sorted(c for c in candles if c[4] and c[4] > 0)
    if not cs:
        return None
    start = int(t_entry // 60 * 60)
    entry_c = next((c for c in cs if start <= c[0] <= start + 180), None)
    if entry_c is None:
        return None
    entry = entry_c[4]
    gross, kind, t_exit = None, "zeit", t_end
    for ts, _o, high, low, close, _v in (c for c in cs if entry_c[0] < c[0] < t_end):
        if low <= entry * 0.2:
            gross, kind, t_exit = -0.9, "rug", ts
            break
        if sl and low <= entry * (1 - sl):
            gross, kind, t_exit = min(close / entry - 1, -sl), "notbremse", ts
            break
        if tp and high >= entry * (1 + tp):
            r_close = close / entry - 1
            gross, kind, t_exit = (tp if r_close >= tp else (tp + r_close) / 2), "ziel", ts
            break
    if gross is None:
        if cs[-1][0] < t_end - 60 and not complete:
            return None  # Fenster (noch) nicht vollständig
        last = [c for c in cs if c[0] < t_end]
        gross = last[-1][4] / entry - 1
    stake_usd = float(plan.get("stake_eur") or 15) * EUR_USD
    net = gross - trade_cost(stake_usd, liq_usd)
    return {"exit": kind, "gross_pct": round(gross * 100, 2), "net_pct": round(net * 100, 2),
            "minutes": round((t_exit - t_entry) / 60, 1), "entry": entry}


def _pool_from_url(url: str) -> str:
    """Pool-Adresse aus dem DexScreener-Link (https://dexscreener.com/<chain>/<pool>)."""
    parts = urllib.parse.urlparse(url or "").path.strip("/").split("/")
    return parts[1] if len(parts) >= 2 else ""


def _plan_cache_path(cfg: Dict[str, Any]) -> str:
    base, _ = os.path.splitext(cfg.get("signal_log") or "signal_log.csv")
    return base + "_plan.json"


def _boot_ci_pct(values: List[float], n: int = 2000, seed: int = 17) -> Optional[List[float]]:
    """95-%-Spanne des Durchschnitts (Bootstrap, fester Startwert: gleiche Daten -> gleiche Spanne)."""
    if len(values) < 5:
        return None
    import random
    rnd = random.Random(seed)
    means = sorted(statistics.mean(rnd.choices(values, k=len(values))) for _ in range(n))
    return [round(means[int(0.025 * n)], 2), round(means[int(0.975 * n) - 1], 2)]


def proof_verdict(count: int, ci: Optional[List[float]], min_trades: int = 30) -> str:
    """Ehrliches Urteil über die Bilanz nach Plan: "nachgewiesen" erst, wenn die ganze 95-%-Spanne über null liegt."""
    if not ci or count < min_trades:
        return "zu wenig Daten"
    if ci[0] > 0:
        return "Vorteil nachgewiesen"
    if ci[1] < 0:
        return "im Minus"
    return "noch offen"


def _plan_summary(rows: List[Dict[str, Any]], plan: Dict[str, Any], with_ci: bool = True) -> Optional[Dict[str, Any]]:
    done = [r["plan"] for r in rows if r.get("plan") and r["plan"].get("net_pct") is not None]
    if not done:
        return None
    from .fees import EUR_USD, fee_rate
    stake = float(plan.get("stake_eur") or 15)
    nets = [d["net_pct"] for d in done]
    fomo_fee = 2 * fee_rate(stake * EUR_USD) * 100
    ci = _boot_ci_pct(nets) if with_ci else None  # Bootstrap kostet bei Hunderten Trades einige 100 ms
    return {
        "count": len(done), "avg_net": round(statistics.mean(nets), 2),
        "ci": ci, "verdict": proof_verdict(len(nets), ci),
        "win_rate": round(sum(1 for x in nets if x > 0) / len(nets) * 100, 1),
        "targets": sum(1 for d in done if d["exit"] == "ziel"),
        "stops": sum(1 for d in done if d["exit"] == "notbremse"),
        "rugs": sum(1 for d in done if d["exit"] == "rug"),
        "timeouts": sum(1 for d in done if d["exit"] == "zeit"),
        "eur": round(sum(x / 100 * stake for x in nets), 2), "stake_eur": stake,
        # Anteil der Fomo-Gebühr (Kauf + Verkauf) am Ergebnis: zeigt, was die Signale vor der App-Gebühr bringen
        "fomo_fee_pct": round(fomo_fee, 2), "avg_without_fee": round(statistics.mean(nets) + fomo_fee, 2),
    }


def compute_bilanz(cfg: Dict[str, Any], dex: Any, limit: int = 50, gecko: Any = None,
                   max_new: int = 6) -> Dict[str, Any]:
    """Wie haben sich die geloggten Kaufsignale entwickelt?

    Immer: Preis beim Signal vs. jetzt. Mit ``gecko`` zusätzlich das Ergebnis nach Handelsplan (Kursziel, Notbremse,
    Zeit, mit Fomo-Gebühr) aus Minutenkerzen. Fertige Ergebnisse werden gespeichert, pro Aufruf höchstens
    ``max_new`` neue Abfragen.
    """
    # Jede Kauf-Push zählt einzeln: Nach der Push-Sperre (2 h) darf derselbe Coin erneut gemeldet werden.
    signals: Dict[str, Dict[str, str]] = {}
    for row in read_log(cfg["signal_log"]):
        if row.get("signal") in ("BUY", "STRONG_BUY"):
            signals.setdefault(f"{row['chain']}:{row['adresse']}@{row['zeit']}", row)
    recent = sorted(signals.values(), key=lambda r: r["zeit"], reverse=True)[:limit]

    by_chain: Dict[str, List[str]] = {}
    for row in recent:
        if row["chain"] in CHAINS and row["adresse"] not in by_chain.get(row["chain"], []):
            by_chain.setdefault(row["chain"], []).append(row["adresse"])
    now: Dict[str, Any] = {}
    for chain, addrs in by_chain.items():
        for market in dex.best_markets(chain, addrs).values():
            now[market.key.lower()] = market

    rows: List[Dict[str, Any]] = []
    for row in recent:
        key = f"{row['chain']}:{row['adresse']}"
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
            # Pool-Adresse in exakter Schreibweise (der DexScreener-Link schreibt Solana-Adressen klein): zuerst der
            # beim Signal gespeicherte Pool, sonst der heutige. Ohne den gespeicherten fielen Coins, die DexScreener
            # nicht mehr führt (oft nach einem Rug), still aus der Bilanz.
            "pool": row.get("pool") or (market.pair_address if market is not None and market.pair_address else ""),
        })

    plan = cfg.get("trade_plan") or {}
    if gecko is not None and rows:
        _attach_plan(cfg, rows, signals, gecko, plan, max_new)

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
    return {"rows": rows, "summary": summary, "plan_summary": _plan_summary(rows, plan),
            "plan_all": _plan_summary_all(cfg, plan)}


def _plan_summary_all(cfg: Dict[str, Any], plan: Dict[str, Any], with_ci: bool = True) -> Optional[Dict[str, Any]]:
    """Ergebnis nach Plan über alle je bewerteten Kaufsignale (gespeichert), nicht nur die letzten in der Liste –
    das zählt für den Nachweis (rund 370 Trades)."""
    path = _plan_cache_path(cfg)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            cache = json.load(fh) or {}
    except (OSError, ValueError):
        return None
    return _plan_summary([{"plan": v} for v in cache.values() if isinstance(v, dict)], plan, with_ci)


def _attach_plan(cfg: Dict[str, Any], rows: List[Dict[str, Any]], signals: Dict[str, Dict[str, str]], gecko: Any,
                 plan: Dict[str, Any], max_new: int) -> None:
    path = _plan_cache_path(cfg)
    cache: Dict[str, Any] = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                cache = json.load(fh) or {}
        except (OSError, ValueError):
            cache = {}
    hold = (plan.get("max_hold_minutes") or 10) * 60
    fetched, changed = 0, False
    now = time.time()
    for r in rows:
        key = f"{r['chain']}:{r['address']}"
        ck = f"{key}@{r['time']}"
        log_row = signals.get(ck) or {}
        if ck in cache:
            r["plan"] = cache[ck]
            continue
        try:
            t_sig = time.mktime(time.strptime(r["time"][:19], "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
        if now < t_sig + 60 + hold + 120:
            r["plan"] = {"exit": "laeuft", "net_pct": None}
            continue
        pool = r.get("pool") or (_pool_from_url(r.get("url") or "") if r["chain"] != "solana" else "")
        if not pool or fetched >= max_new:
            continue
        fetched += 1
        try:
            candles = gecko.ohlcv_minute(r["chain"], pool, t_sig + 60 + hold + 120, limit=int(hold / 60) + 6)
        except Exception:  # Netzwerkfehler: beim nächsten Mal erneut versuchen
            continue
        liq = _float(log_row.get("liquiditaet_usd"))
        out = plan_outcome(candles, t_sig, plan, liq, complete=now > t_sig + 60 + hold + 600)
        if out is None and r.get("change_pct") == -100.0 and now > t_sig + 3600:
            # Keine Minutenkurse, Pool inzwischen leer: als Rug zählen – sonst fehlen gerade die schlimmsten Fälle
            from .analysis import trade_cost
            from .fees import EUR_USD
            cost = trade_cost(float(plan.get("stake_eur") or 15) * EUR_USD, liq)
            out = {"exit": "rug", "gross_pct": -90.0, "net_pct": round((-0.9 - cost) * 100, 2), "minutes": None,
                   "entry": None, "note": "Pool leer, keine Minutenkurse"}
        if out is None:
            if now > t_sig + 86400:  # alte Signale ohne Kurse nicht immer wieder abfragen
                cache[ck] = {"exit": "keine_daten", "net_pct": None}
                changed = True
            continue
        cache[ck] = out
        r["plan"] = out
        changed = True
    if changed:
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(cache, fh)
            os.replace(tmp, path)
        except OSError:
            pass


def daily_summary(data: Dict[str, Any], plan: Dict[str, Any], day: str) -> Optional[Dict[str, str]]:
    """Tagesbilanz aus ``compute_bilanz``: Kaufsignale des Tages (``day`` = JJJJ-MM-TT) und ihr Ergebnis nach Plan.

    Gibt Titel und Text zurück oder None, wenn es heute keine Kaufsignale gab.
    """
    rows = [r for r in data.get("rows") or [] if str(r.get("time", "")).startswith(day)]
    if not rows:
        return None
    done = [r["plan"] for r in rows if r.get("plan") and r["plan"].get("net_pct") is not None]
    running = sum(1 for r in rows if (r.get("plan") or {}).get("exit") == "laeuft")
    stake = float(plan.get("stake_eur") or 15)
    n = len(rows)
    title = f"📊 Tagesbilanz: {n} Kaufsignal{'e' if n != 1 else ''}"
    if not done:
        return {"title": title, "body": "Ergebnis nach Plan noch offen (Kurse werden nachgeladen)."}
    count = Counter(d["exit"] for d in done)
    eur_total = sum(d["net_pct"] / 100 * stake for d in done)
    parts = [f"🎯 Ziel {count.get('ziel', 0)}", f"🛑 Notbremse {count.get('notbremse', 0)}",
             f"⏱️ Zeit {count.get('zeit', 0)}"]
    if count.get("rug"):
        parts.append(f"🚨 Rug {count['rug']}")
    sign = "+" if eur_total >= 0 else "−"
    eur_text = f"{abs(eur_total):.2f}".replace(".", ",")
    body = f"Nach Plan: {' · '.join(parts)}\nMit {stake:g} € je Trade: {sign}{eur_text} € (Fomo- und Pool-Gebühr eingerechnet)"
    if running:
        body += f"\n{running} noch offen"
    return {"title": title, "body": body}


def _float(value: Any) -> Optional[float]:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
