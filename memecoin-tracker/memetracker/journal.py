"""Trade-Tagebuch: deine echten Käufe und Verkäufe (ein Tipp in der App).

Warum: Der Backtest nimmt an, dass du 60 s nach dem Signal kaufst und 30 s nach der Ausstiegsmeldung verkaufst, und
schätzt die Slippage. Wie schnell du wirklich bist und was nach Fomo-Gebühr und Slippage übrig bleibt, zeigt erst
das Tagebuch.

- Kurs und Liquidität werden beim Tipp von DexScreener geholt (so nah wie möglich an deinem echten Kauf/Verkauf).
- Trägst du beim Verkauf den Erlös aus Fomo ein, ist das Ergebnis exakt (alle Kosten drin). Sonst wird es aus den
  Kursen geschätzt, mit Fomo-Gebühr, Pool-Gebühr der Börse und Slippage wie in der Bilanz.
- Kam für den Coin vorher eine Kauf-Push, misst das Tagebuch die Verzögerung zwischen Push und deinem Kauf.
- Ab deinem Kauf kommen Ausstiegsmeldungen (Ziel, Notbremse, Rug-Alarm, Zeit) passend zu deinem Kaufkurs, nach dem
  Verkauf keine mehr.
"""
from __future__ import annotations

import json
import os
import statistics
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from .analysis import trade_cost
from .fees import EUR_USD

MAX_TRADES = 2000


class Journal:
    def __init__(self, path: str, plan: Optional[Dict[str, Any]] = None) -> None:
        self.path = path
        self.plan = plan or {}
        self.lock = threading.Lock()
        self.trades: List[Dict[str, Any]] = []
        if path and os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    self.trades = (json.load(fh) or {}).get("trades") or []
            except (OSError, ValueError):
                self.trades = []

    # ------------------------------------------------------------------ Speicher
    def _save(self) -> None:
        if not self.path:
            return
        self.trades = self.trades[-MAX_TRADES:]
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"trades": self.trades}, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass

    @staticmethod
    def key(chain: str, address: str) -> str:
        return f"{chain}:{address}".lower()

    def open_trade(self, chain: str, address: str) -> Optional[Dict[str, Any]]:
        key = self.key(chain, address)
        for t in reversed(self.trades):
            if t["key"] == key and not t.get("sell_ts"):
                return t
        return None

    # ------------------------------------------------------------------ Eintragen
    def buy(self, chain: str, address: str, symbol: str, price: Optional[float], liq: Optional[float],
            now: Optional[float] = None, stake_eur: Optional[float] = None,
            signal_ts: Optional[float] = None) -> Dict[str, Any]:
        """Kauf eintragen. Ein zweiter Tipp auf denselben offenen Coin legt keinen zweiten Kauf an."""
        now = time.time() if now is None else now
        with self.lock:
            existing = self.open_trade(chain, address)
            if existing:
                return existing
            t = {"id": uuid.uuid4().hex[:12], "key": self.key(chain, address), "chain": chain, "address": address,
                 "symbol": symbol or "?", "buy_ts": now, "buy_price": price, "buy_liq": liq,
                 "stake_eur": float(stake_eur or self.plan.get("stake_eur") or 15),
                 "signal_ts": signal_ts if signal_ts and 0 <= now - signal_ts <= 2 * 3600 else None,
                 "sell_ts": None, "sell_price": None, "sell_liq": None, "proceeds_eur": None}
            self.trades.append(t)
            self._save()
            return t

    def sell(self, chain: str, address: str, price: Optional[float], liq: Optional[float],
             now: Optional[float] = None, proceeds_eur: Optional[float] = None) -> Optional[Dict[str, Any]]:
        """Verkauf zum offenen Kauf eintragen. None, wenn es keinen offenen Kauf gibt."""
        now = time.time() if now is None else now
        with self.lock:
            t = self.open_trade(chain, address)
            if t is None:
                return None
            t.update({"sell_ts": now, "sell_price": price, "sell_liq": liq,
                      "proceeds_eur": float(proceeds_eur) if proceeds_eur is not None else None})
            self._save()
            return t

    def undo(self, trade_id: str) -> Optional[str]:
        """Letzten Schritt eines Eintrags zurücknehmen (Vertipper): Verkauf -> wieder offen, Kauf -> gelöscht."""
        with self.lock:
            for i, t in enumerate(self.trades):
                if t["id"] != trade_id:
                    continue
                if t.get("sell_ts"):
                    t.update({"sell_ts": None, "sell_price": None, "sell_liq": None, "proceeds_eur": None})
                    self._save()
                    return "sell"
                del self.trades[i]
                self._save()
                return "buy"
        return None

    # ------------------------------------------------------------------ Auswerten
    def result(self, t: Dict[str, Any], price_now: Optional[float] = None) -> Dict[str, Any]:
        out = dict(t)
        stake = t.get("stake_eur") or 15.0
        if t.get("sell_ts"):
            net = None
            if t.get("proceeds_eur") is not None and stake:
                net, out["exact"] = t["proceeds_eur"] / stake - 1, True
            elif t.get("buy_price") and t.get("sell_price") is not None:
                gross = t["sell_price"] / t["buy_price"] - 1
                net, out["exact"] = gross - trade_cost(stake * EUR_USD, t.get("buy_liq")), False
            out["net"] = net
            out["eur"] = round(stake * net, 2) if net is not None else None
            out["hold_s"] = t["sell_ts"] - t["buy_ts"]
        elif price_now and t.get("buy_price"):
            out["gain_now"] = price_now / t["buy_price"] - 1
        if t.get("signal_ts"):
            out["delay_s"] = t["buy_ts"] - t["signal_ts"]
        return out

    def summary(self, prices_now: Optional[Dict[str, float]] = None, limit: int = 50) -> Dict[str, Any]:
        prices_now = prices_now or {}
        with self.lock:
            rows = [self.result(t, prices_now.get(t["key"])) for t in self.trades]
        closed = [r for r in rows if r.get("net") is not None]
        delays = [r["delay_s"] for r in rows if r.get("delay_s") is not None]
        holds = [r["hold_s"] for r in closed]
        max_delay = float(self.plan.get("max_entry_delay_seconds") or 60)
        return {
            "trades": list(reversed(rows[-limit:])),
            "open": [r for r in rows if not r.get("sell_ts")],
            "closed": len(closed),
            "wins": sum(1 for r in closed if r["net"] > 0),
            "avg_net": statistics.mean(r["net"] for r in closed) if closed else None,
            "sum_eur": round(sum(r["eur"] for r in closed), 2) if closed else 0.0,
            "exact": sum(1 for r in closed if r.get("exact")),
            "median_delay_s": statistics.median(delays) if delays else None,
            "late_buys": sum(1 for d in delays if d > max_delay),
            "with_signal": len(delays),
            "median_hold_s": statistics.median(holds) if holds else None,
            "plan": {"max_entry_delay_s": max_delay, "max_hold_s": float(self.plan.get("max_hold_minutes") or 10) * 60},
        }

    def day_text(self, day: str) -> Optional[str]:
        """Kurzfassung der an einem Tag (JJJJ-MM-TT, Ortszeit) verkauften Trades für die Tagesbilanz."""
        with self.lock:
            rows = [self.result(t) for t in self.trades
                    if t.get("sell_ts") and time.strftime("%Y-%m-%d", time.localtime(t["sell_ts"])) == day]
        closed = [r for r in rows if r.get("net") is not None]
        if not rows:
            return None
        parts = [f"{len(rows)} Trade{'' if len(rows) == 1 else 's'}"]
        if closed:
            total = sum(r["eur"] for r in closed)
            parts.append(f"Ø netto {statistics.mean(r['net'] for r in closed) * 100:+.1f} %".replace(".", ","))
            parts.append(f"{'+' if total >= 0 else '−'}{abs(total):.2f} €".replace(".", ","))
        delays = [r["delay_s"] for r in rows if r.get("delay_s") is not None]
        if delays:
            parts.append(f"Kauf im Median {statistics.median(delays):.0f} s nach der Push")
        return " · ".join(parts)


def plan_compare(trades: List[Dict[str, Any]], plan_cache: Dict[str, Any], tolerance_s: float = 180) -> Dict[str, Any]:
    """Deine abgeschlossenen Trades gegen das Ergebnis nach Plan für dieselbe Kauf-Push.

    ``plan_cache``: gespeicherte Bilanz-Ergebnisse, Schlüssel "chain:adresse@JJJJ-MM-TT HH:MM:SS" (Ortszeit der Push).
    Zugeordnet wird über den Coin und die Zeit der Push (± ``tolerance_s``)."""
    by_key: Dict[str, List[Any]] = {}
    for ck, out in plan_cache.items():
        if not isinstance(out, dict) or out.get("net_pct") is None or "@" not in ck:
            continue
        key, when = ck.rsplit("@", 1)
        try:
            ts = time.mktime(time.strptime(when[:19], "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
        by_key.setdefault(key.lower(), []).append((ts, out["net_pct"] / 100))
    pairs = []
    for t in trades:
        if t.get("net") is None or not t.get("signal_ts"):
            continue
        best = min(by_key.get(t["key"], []), key=lambda x: abs(x[0] - t["signal_ts"]), default=None)
        if best and abs(best[0] - t["signal_ts"]) <= tolerance_s:
            pairs.append((t["net"], best[1]))
    if not pairs:
        return {"n": 0}
    real = statistics.mean(a for a, _ in pairs)
    planned = statistics.mean(b for _, b in pairs)
    return {"n": len(pairs), "real_avg": real, "plan_avg": planned, "gap": real - planned}

