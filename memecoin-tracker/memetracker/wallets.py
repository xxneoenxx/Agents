"""Wallet-Radar: lernt, welche Wallets früh in Coins kaufen, die danach steigen ("Smart Money").

Ablauf:
1. Für interessante Coins werden laufend die letzten Trades geholt (GeckoTerminal: Wallet, Kauf/Verkauf, Größe, Kurs).
2. Jeder Kauf ab ``min_buy_usd`` wird vorgemerkt. Nach ``horizon_minutes`` (30 min) wird geprüft, wie sich der Kurs
   seitdem entwickelt hat, und das der Wallet gutgeschrieben (Treffer ab +10 %) oder angelastet.
3. Bots werden aussortiert: sehr viele Trades pro Coin oder meist nur Sekunden bis wenige Minuten gehalten.
4. "Smart Money" ist eine Wallet mit mindestens ``min_buys`` bewerteten Käufen in verschiedenen Coins, einer
   Trefferquote (mit Vorsicht geschätzt) von mindestens ``min_win_rate`` und positivem Durchschnitt.
5. Kaufen solche Wallets gerade einen Coin, bekommt er den Indikator "🐋 Smart Money kauft".

Das Gedächtnis wird gespeichert und wächst mit jedem Tag. In den ersten Tagen kennt der Radar noch kaum Wallets.
Der Indikator ändert keine Kaufsignale; der Papiertest schreibt ihn mit, damit sich messen lässt, ob er hilft.
"""
from __future__ import annotations

import bisect
import calendar
import json
import os
import time
from collections import defaultdict
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .config import CHAINS

GECKO = "https://api.geckoterminal.com/api/v2"

# Trade: [Zeit, "buy"/"sell", USD, Wallet, Block, Kurs]
Trade = List[Any]


def parse_gecko_trades(data: Dict[str, Any]) -> List[Trade]:
    out: List[Trade] = []
    for t in (data or {}).get("data") or []:
        a = t.get("attributes") or {}
        try:
            ts = calendar.timegm(time.strptime(str(a.get("block_timestamp", ""))[:19], "%Y-%m-%dT%H:%M:%S"))
            kind = a.get("kind")
            price = float(a.get("price_to_in_usd") if kind == "buy" else a.get("price_from_in_usd") or 0)
            out.append([ts, kind, float(a.get("volume_in_usd") or 0), a.get("tx_from_address") or "",
                        a.get("block_number"), price])
        except (TypeError, ValueError):
            continue
    return out


class WalletBook:
    """Gedächtnis über Wallets: bewertete Käufe, Treffer, Bot-Verdacht."""

    def __init__(self, cfg: Optional[Dict[str, Any]] = None, path: str = "") -> None:
        c = dict((cfg or {}).get("wallets") or {})
        self.enabled = bool(c.get("enabled", True))
        self.horizon = float(c.get("horizon_minutes", 30)) * 60
        self.win_threshold = float(c.get("win_pct", 10)) / 100
        self.min_buy_usd = float(c.get("min_buy_usd", 50))
        self.min_buys = int(c.get("min_buys", 3))
        self.min_win_rate = float(c.get("min_win_rate", 0.55))
        self.window = float(c.get("signal_window_minutes", 10)) * 60
        self.max_wallets = int(c.get("max_wallets", 50000))
        self.path = path
        self.stats: Dict[str, Dict[str, Any]] = {}
        self.pending: List[List[Any]] = []          # [fällig, wallet, key, kaufzeit, kurs]
        self._seen: Dict[str, set] = defaultdict(set)
        self._first_buy: Dict[Tuple[str, str], float] = {}
        self._sold: set = set()
        self._recent: Dict[str, List[Trade]] = {}   # key -> Trades der letzten Zeit (für den Indikator)
        self._touched: Dict[str, float] = {}        # key -> letzter Abruf (zum Aufräumen im Dauerbetrieb)
        self._load()

    # ------------------------------------------------------------------ Speicher
    def _load(self) -> None:
        if self.path and os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    data = json.load(fh) or {}
                self.stats = data.get("stats") or {}
                self.pending = data.get("pending") or []
            except (OSError, ValueError):
                self.stats, self.pending = {}, []

    def save(self) -> None:
        if not self.path:
            return
        if len(self.stats) > self.max_wallets:
            # Zuerst unbewertete, am längsten inaktive Wallets vergessen. Bewertete Wallets sind das Gedächtnis des
            # Radars und dürfen nicht verdrängt werden, nur weil in ein paar Stunden viele neue Wallets handeln.
            keep = sorted(self.stats.items(), key=self._keep_rank, reverse=True)[: self.max_wallets]
            self.stats = dict(keep)
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"stats": self.stats, "pending": self.pending[-20000:]}, fh, separators=(",", ":"))
            os.replace(tmp, self.path)
        except OSError:
            pass

    def _wallet(self, w: str) -> Dict[str, Any]:
        st = self.stats.get(w)
        if st is None:
            st = self.stats[w] = {"n": 0, "wins": 0, "sum": 0.0, "coins": [], "trades": 0, "fast": 0, "holds": 0,
                                  "last": 0.0}
        return st

    # ------------------------------------------------------------------ Lernen
    def add_trades(self, key: str, trades: Iterable[Trade], now: Optional[float] = None) -> int:
        """Neue Trades eines Coins aufnehmen. Gibt die Zahl neu vorgemerkter Käufe zurück."""
        now = time.time() if now is None else now
        self._touched[key] = now
        seen = self._seen[key]
        added = 0
        fresh: List[Trade] = []
        for t in sorted(trades, key=lambda x: x[0]):
            ident = f"{t[0]}|{t[3]}|{t[1]}|{t[2]}|{t[4]}"
            if ident in seen or not t[3]:
                continue
            seen.add(ident)
            fresh.append(t)
            ts, kind, usd, w, _blk, price = t
            st = self._wallet(w)
            st["trades"] += 1
            st["last"] = max(st["last"], ts)
            fb = self._first_buy.get((w, key))
            if kind == "buy":
                if fb is None:
                    self._first_buy[(w, key)] = ts
                    if usd >= self.min_buy_usd and price > 0:
                        self.pending.append([ts + self.horizon, w, key, ts, price])
                        added += 1
            elif fb is not None and (w, key) not in self._sold:
                self._sold.add((w, key))
                st["holds"] += 1
                if ts - fb < 180:
                    st["fast"] += 1   # nach weniger als 3 min wieder verkauft
        if len(seen) > 20000:
            self._seen[key] = set(list(seen)[-10000:])
        if len(self._first_buy) > 300000:  # Speicher begrenzen
            self._first_buy = dict(list(self._first_buy.items())[-150000:])
            self._sold = {x for x in self._sold if x in self._first_buy}
        recent = self._recent.get(key, []) + fresh
        self._recent[key] = [t for t in recent if now - t[0] <= max(self.window, 900)]
        return added

    def _keep_rank(self, item: Tuple[str, Dict[str, Any]]) -> Tuple[bool, bool, float]:
        """Wichtigkeit einer Wallet beim Aufräumen: bewertet > mit bewerteten Käufen > zuletzt aktiv."""
        st = item[1]
        return st.get("n", 0) >= self.min_buys, st.get("n", 0) > 0, st.get("last", 0) or 0.0

    def prune(self, now: Optional[float] = None, idle_seconds: float = 6 * 3600) -> int:
        """Arbeitsspeicher von Coins freigeben, die seit ``idle_seconds`` nicht mehr abgefragt wurden.

        Vergessen werden die Trade-Kennungen zum Entdoppeln, die letzten Trades und die Erstkäufe je Coin sowie
        Wallets ohne einen einzigen bewerteten Kauf, die seit ``idle_seconds`` nicht gehandelt haben (im Abendtest
        waren das neun von zehn gespeicherten Wallets). Wallets mit bewerteten Käufen bleiben – das ist das Gedächtnis.
        Ohne das wächst der Speicher im Dauerbetrieb mit jedem Coin und jeder Wallet, die der Radar je sah."""
        now = time.time() if now is None else now
        old = [k for k, t in self._touched.items() if now - t > idle_seconds]
        for k in old:
            self._touched.pop(k, None)
            self._seen.pop(k, None)
            self._recent.pop(k, None)
        for k in [k for k in self._seen if k not in self._touched]:  # Reste ohne Zeitstempel
            self._seen.pop(k, None)
            self._recent.pop(k, None)
        if old:
            gone = set(old)
            self._first_buy = {wk: ts for wk, ts in self._first_buy.items() if wk[1] not in gone}
            self._sold = {wk for wk in self._sold if wk[1] not in gone}
        waiting = {item[1] for item in self.pending}
        self.stats = {w: st for w, st in self.stats.items()
                      if st.get("n", 0) > 0 or w in waiting or now - (st.get("last", 0) or 0) <= idle_seconds}
        return len(old)

    def settle(self, price_at: Callable[[str, float], Optional[float]], now: Optional[float] = None,
               max_late: float = 900) -> int:
        """Fällige Käufe bewerten. ``price_at(key, zeitpunkt)`` liefert den Kurs zu diesem Zeitpunkt (oder None)."""
        now = time.time() if now is None else now
        keep, done = [], 0
        for item in self.pending:
            due, w, key, t_buy, p_buy = item
            if due > now:
                keep.append(item)
                continue
            if now - due > max_late and price_at(key, due) is None:
                continue  # zu spät und kein Kurs mehr: verwerfen
            p = price_at(key, due)
            if p is None:
                if now - due <= max_late:
                    keep.append(item)
                continue
            r = max(-1.0, p / p_buy - 1)
            st = self._wallet(w)
            st["n"] += 1
            st["wins"] += 1 if r >= self.win_threshold else 0
            st["sum"] += r
            if key not in st["coins"]:
                st["coins"] = (st["coins"] + [key])[-50:]
            done += 1
        self.pending = keep
        return done

    # ------------------------------------------------------------------ Bewertung
    def is_bot(self, w: str) -> bool:
        st = self.stats.get(w)
        if not st:
            return False
        coins = max(1, len(st.get("coins") or []))
        if st["trades"] / coins > 25:
            return True
        return st["holds"] >= 5 and st["fast"] / st["holds"] >= 0.8

    def score(self, w: str) -> Optional[Dict[str, Any]]:
        st = self.stats.get(w)
        if not st or st["n"] < self.min_buys or len(st.get("coins") or []) < min(self.min_buys, 2):
            return None
        win = (st["wins"] + 1) / (st["n"] + 2)   # vorsichtig geschätzt (bei wenigen Käufen Richtung 50 %)
        return {"wallet": w, "n": st["n"], "win_rate": round(win, 3), "avg": round(st["sum"] / st["n"], 4),
                "bot": self.is_bot(w)}

    def is_smart(self, w: str) -> bool:
        sc = self.score(w)
        return bool(sc and not sc["bot"] and sc["win_rate"] >= self.min_win_rate and sc["avg"] > 0)

    def smart_buyers(self, key: str, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Smart-Money-Wallets, die in den letzten ``signal_window_minutes`` diesen Coin gekauft haben."""
        now = time.time() if now is None else now
        out, seen = [], set()
        for t in self._recent.get(key, []):
            if t[1] != "buy" or now - t[0] > self.window or t[3] in seen:
                continue
            if self.is_smart(t[3]):
                seen.add(t[3])
                out.append({**self.score(t[3]), "usd": round(t[2], 2), "ts": t[0]})
        return sorted(out, key=lambda x: -x["win_rate"])

    def summary(self) -> Dict[str, Any]:
        rated = [w for w, st in self.stats.items() if st["n"] >= self.min_buys]
        smart = [w for w in rated if self.is_smart(w)]
        return {"wallets": len(self.stats), "rated": len(rated), "smart": len(smart), "pending": len(self.pending),
                "bots": sum(1 for w in rated if self.is_bot(w))}


class WalletRadar:
    """Holt Trades für Kandidaten (mit Rücksicht auf das GeckoTerminal-Limit), bewertet und markiert Coins."""

    def __init__(self, cfg: Dict[str, Any], http: Any, dex: Any = None) -> None:
        self.cfg = cfg
        self.http = http
        self.dex = dex
        self.book = WalletBook(cfg, cfg.get("wallets_file") or "")
        c = cfg.get("wallets") or {}
        self.per_scan = int(c.get("fetch_per_scan", 2))
        self.refetch = float(c.get("refetch_minutes", 4)) * 60
        self.min_liq = float(c.get("min_liquidity_usd", 15000))
        self._last_fetch: Dict[str, float] = {}
        self._last_save = time.time()
        self._last_prune = time.time()

    @property
    def enabled(self) -> bool:
        return self.book.enabled

    def _fetch(self, chain: str, pool: str) -> List[Trade]:
        net = CHAINS.get(chain, {}).get("gecko")
        if not net or not pool:
            return []
        return parse_gecko_trades(self.http.get_json(f"{GECKO}/networks/{net}/pools/{pool}/trades", ttl=60))

    def update(self, evaluations: List[Any], now: Optional[float] = None,
               say: Callable[[str, bool], None] = lambda m, e: None) -> None:
        """Pro Scan ein paar Kandidaten abfragen, fällige Käufe bewerten, Coins markieren."""
        if not self.enabled:
            return
        now = time.time() if now is None else now
        rank = {"STRONG_BUY": 0, "BUY": 0, "WATCH": 1}
        cands = [ev for ev in evaluations if ev.safety is not None and (ev.market.liquidity_usd or 0) >= self.min_liq
                 and ev.market.pair_address and now - self._last_fetch.get(ev.market.key, 0) >= self.refetch]
        cands.sort(key=lambda ev: (rank.get(ev.signal, 2), self._last_fetch.get(ev.market.key, 0)))
        for ev in cands[: self.per_scan]:
            m = ev.market
            self._last_fetch[m.key] = now
            try:
                self.book.add_trades(m.key, self._fetch(m.chain, m.pair_address), now)
            except Exception as exc:  # Netzwerk: beim nächsten Scan erneut
                say(f"Wallet-Radar: Trades für ${m.symbol} nicht abrufbar ({exc})", True)
        self._settle(now)
        for ev in evaluations:
            buyers = self.book.smart_buyers(ev.market.key, now)
            # "buyers" (bis zu 8, mit Bilanz) erlaubt nachträglich strengere Wallet-Auswahl und Konsens-Regeln
            ev.smart_money = ({"wallets": len(buyers), "best_win_rate": buyers[0]["win_rate"],
                               "usd": round(sum(b["usd"] for b in buyers), 2),
                               "buyers": [{"w": b["wallet"], "n": b["n"], "wr": b["win_rate"], "avg": b["avg"],
                                           "usd": b["usd"], "ts": int(b["ts"])} for b in buyers[:8]]}
                              if buyers else None)
        if now - self._last_save > 300:
            self.book.save()
            self._last_save = now
        if now - self._last_prune > 600:
            self._last_prune = now
            self.book.prune(now)
            self._last_fetch = {k: t for k, t in self._last_fetch.items() if now - t < 6 * 3600}

    def _settle(self, now: float) -> None:
        due_keys = {item[2] for item in self.book.pending if item[0] <= now}
        if not due_keys or self.dex is None:
            return
        prices: Dict[str, float] = {}
        by_chain: Dict[str, List[str]] = defaultdict(list)
        for key in due_keys:
            chain, addr = key.split(":", 1)
            by_chain[chain].append(addr)
        for chain, addrs in by_chain.items():
            try:
                for m in self.dex.best_markets(chain, addrs[:60]).values():
                    if m.price_usd and (m.liquidity_usd or 0) >= 1000:
                        prices[m.key] = m.price_usd
                    elif m.price_usd:
                        prices[m.key] = 0.0  # Pool leer: Totalverlust
            except Exception:
                continue
        # Der aktuelle Kurs gilt nur für Käufe, deren 30 min gerade erst um sind. Ältere Käufe (z. B. beim ersten
        # Abruf eines ruhigen Coins Stunden zurück) würden sonst mit dem Kurs von Stunden später bewertet.
        self.book.settle(lambda key, due: prices.get(key) if now - due <= 900 else None, now)


def price_lookup_from_series(prices: Dict[str, List[Tuple[float, Optional[float], Optional[float]]]]
                             ) -> Callable[[str, float], Optional[float]]:
    """Für Auswertungen: Kurs eines Coins zu einem Zeitpunkt aus Papiertest-Kursreihen (leerer Pool = 0)."""
    times = {k: [p[0] for p in v] for k, v in prices.items()}

    def at(key: str, ts: float) -> Optional[float]:
        ser = prices.get(key.lower())
        if not ser:
            return None
        tl = times[key.lower()]
        i = bisect.bisect_left(tl, ts)
        while i < len(ser) and ser[i][1] is None and ser[i][0] < ts + 180:
            i += 1
        if i >= len(ser) or ser[i][0] > ts + 180 or ser[i][1] is None:
            return None
        liq = ser[i][2]
        return 0.0 if liq is not None and liq < 1000 else ser[i][1]
    return at


def wallet_stats_text(book: WalletBook) -> str:
    s = book.summary()
    return (f"{s['wallets']} Wallets gesehen · {s['rated']} mit mind. {book.min_buys} bewerteten Käufen · "
            f"{s['smart']} Smart Money · {s['bots']} Bots · {s['pending']} Käufe warten auf Bewertung")
