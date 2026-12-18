"""Auswertung des Papiertests: Wie haben sich Coins NACH dem Signal entwickelt – und welche Regeln wären besser?

Annahmen (realistisch statt geschönt):
  - Einstieg erst `delay` Sekunden nach dem Signal (Reaktionszeit), zum dann aktuellen Kurs
  - Kosten pro Trade (Kauf + Verkauf) `cost`, z. B. 2 % für Gebühr + Slippage
  - Ausstieg: Take-Profit / Stop-Loss (falls gesetzt) oder spätestens nach `horizon` Minuten
  - Rug: Liquidität fällt unter 25 % des Einstiegs (bzw. unter 1.000 $) oder der Kurs um mehr als 80 %
    -> Ausstieg mit mindestens −90 % (aus einem leergezogenen Pool kann man nicht zum Anzeigekurs verkaufen)
  - Kurse aus Pools ohne nennenswerte Liquidität zählen nicht – dort kann der Anzeigekurs beliebig springen
  - Ein Kurssprung um mehr als das 50-Fache zwischen zwei Abfragen (30 s) gilt als manipulierter Anzeigekurs
"""
from __future__ import annotations

import bisect
import gzip
import json
import math
import os
import statistics
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .fees import DEX_FEE_PER_SIDE, EUR_USD, fee_rate

HORIZONS = (5, 10, 20, 30)
MIN_TRADABLE_LIQ = 1_000      # darunter ist ein Kurs nicht handelbar (toter oder leergezogener Pool)
RETURN_CAP = 1.0              # für robuste Durchschnitte: Gewinne über +100 % zählen nur als +100 %
MAX_TICK_JUMP = 50            # mehr als x-fach in 30 s: kein echter Kurs (z. B. gefälschter Stablecoin)
# Größte erlaubte Lücke in einer Kursreihe während eines Trades. Fällt die Aufzeichnung aus (Neustart, Rechner aus),
# ist der Trade nicht beobachtbar – sonst würde der erste Kurs nach der Lücke als Verkaufskurs zählen.
MAX_PRICE_GAP_S = 180


# ---------------------------------------------------------------------------
# Daten laden
# ---------------------------------------------------------------------------
def _data_files(folder: str, name: str) -> List[str]:
    """Vorhandene Fassungen einer Datendatei: komprimiert (abgeschlossene Lerntage) und/oder unkomprimiert."""
    return [p for p in (os.path.join(folder, name + ".gz"), os.path.join(folder, name)) if os.path.exists(p)]


def has_data(folder: str) -> bool:
    return bool(_data_files(folder, "beobachtungen.jsonl"))


def _read_jsonl(paths: List[str]) -> Iterable[Dict[str, Any]]:
    for path in paths:
        opener = gzip.open if path.endswith(".gz") else open
        try:
            with opener(path, "rt", encoding="utf-8") as fh:
                for line in fh:
                    try:
                        yield json.loads(line)
                    except ValueError:
                        continue
        except (OSError, EOFError):  # z. B. abgebrochene Komprimierung: lesbare Zeilen behalten
            continue


def load(outdir: str, days_limit: Optional[int] = None
         ) -> Tuple[List[Dict[str, Any]], Dict[str, List[Tuple[float, Optional[float], Optional[float]]]]]:
    """Papiertest-Ordner laden. Ein Ordner mit Tagesordnern (Lerndaten des Servers) wird zusammengeführt, auf Wunsch
    nur die letzten ``days_limit`` Tage (alle Tage auf einmal brauchen nach Wochen mehrere GB Arbeitsspeicher)."""
    if not has_data(outdir):
        days = sorted(d for d in (os.listdir(outdir) if os.path.isdir(outdir) else [])
                      if has_data(os.path.join(outdir, d)))
        if days_limit:
            days = days[-days_limit:]
        if days:
            all_obs: List[Dict[str, Any]] = []
            all_prices: Dict[str, List[Tuple[float, Optional[float], Optional[float]]]] = defaultdict(list)
            for d in days:
                o, p = load(os.path.join(outdir, d))
                all_obs += o
                for k, v in p.items():
                    all_prices[k] += v
            for series in all_prices.values():
                series.sort(key=lambda x: x[0])
            all_obs.sort(key=lambda r: r["ts"])
            return all_obs, all_prices
    obs: List[Dict[str, Any]] = list(_read_jsonl(_data_files(outdir, "beobachtungen.jsonl")))
    prices: Dict[str, List[Tuple[float, Optional[float], Optional[float]]]] = defaultdict(list)
    for p in _read_jsonl(_data_files(outdir, "kurse.jsonl")):
        if p.get("key"):
            prices[p["key"].lower()].append((p["ts"], p.get("price"), p.get("liq")))
    for series in prices.values():
        series.sort(key=lambda x: x[0])
    obs.sort(key=lambda r: r["ts"])
    return obs, prices


# ---------------------------------------------------------------------------
# Kennzahlen je Beobachtung
# ---------------------------------------------------------------------------
def features(row: Dict[str, Any]) -> Dict[str, Any]:
    m = row["market"]
    pc, vol = m.get("price_change") or {}, m.get("volume") or {}
    buyers, sellers = (m.get("buyers") or {}).get("h1"), (m.get("sellers") or {}).get("h1")
    buys, sells = (m.get("buys") or {}).get("h1", 0), (m.get("sells") or {}).get("h1", 0)
    safety = row.get("safety") or {}
    details = safety.get("details") or {}
    holders = details.get("holders")
    flags = safety.get("flags") or []
    created = m.get("created_at_ms")
    age = (row["ts"] * 1000 - created) / 60000 if created else None
    if buyers or sellers:
        ratio = buyers / (buyers + sellers) if (buyers or 0) + (sellers or 0) else None
    else:
        ratio = buys / (buys + sells) if buys + sells else None
    vol_h1 = vol.get("h1") or 0.0
    return {
        "ts": row["ts"], "key": row["key"], "symbol": m.get("symbol"), "chain": m.get("chain"),
        "stage": row["stage"], "reason": row.get("reason"), "signal": row.get("signal"),
        "momentum": row.get("momentum"), "attention": row.get("attention"), "safety": row.get("safety_score"),
        "holders": holders if isinstance(holders, (int, float)) and holders > 0 else None,
        "buyers": buyers, "upb": vol_h1 / buyers if buyers else None, "buys_h1": buys,
        "vol_h1": vol_h1, "vol_h24": vol.get("h24") or 0.0,
        "mcap": m.get("mcap") or m.get("fdv"), "liq": m.get("liquidity_usd"), "age": age,
        "m5": pc.get("m5") or 0.0, "h1": pc.get("h1") or 0.0, "h6": pc.get("h6") or 0.0,
        "buy_ratio": ratio, "danger": any(f["level"] == "danger" for f in flags),
        "fatal": any(f["level"] == "fatal" for f in flags), "failed": row.get("failed") or [],
        "dex": m.get("dex"), "sources": m.get("sources") or [],
        "scan": row.get("scan"), "market_h1": row.get("market_h1"),
        "top1": details.get("top1_pct"), "top10": details.get("top10_pct"), "insider_pct": details.get("insider_pct"),
        "news": (row.get("news") or {}).get("term"),
        # Smart-Money-Wallets (Wallet-Radar) haben in den letzten 10 min gekauft
        "smart": bool(row.get("smart")),
        # Token-Steuer Kauf + Verkauf in % (kommt zur Fomo-Gebühr dazu)
        "tax": (details.get("buy_tax") or 0.0) + (details.get("sell_tax") or 0.0),
    }


def add_market_regime(rows: List[Dict[str, Any]], cfg: Optional[Dict[str, Any]] = None) -> None:
    """Marktampel je Scan nachrechnen, falls sie nicht mitgeschrieben wurde (ältere Papiertests)."""
    from .config import DEFAULTS
    from .scoring import regime_from_values
    cfg = cfg or DEFAULTS
    mk = cfg["signals"]["market"]
    by_scan: Dict[Any, List[float]] = defaultdict(list)
    for f in rows:
        if f["age"] is not None and f["age"] >= mk["min_age_minutes"] and (f["liq"] or 0) >= mk["min_liquidity_usd"]:
            by_scan[f["ts"]].append(f["h1"])
    medians = {sc: regime_from_values(vals, cfg)["h1_median"] for sc, vals in by_scan.items()}
    for f in rows:
        if f.get("market_h1") is None:
            f["market_h1"] = medians.get(f["ts"])


# ---------------------------------------------------------------------------
# Trade-Simulation
# ---------------------------------------------------------------------------
def _tradable(liq: Optional[float]) -> bool:
    return liq is None or liq >= MIN_TRADABLE_LIQ


def simulate(series: List[Tuple[float, Optional[float], Optional[float]]], t_signal: float, *, delay: float = 60,
             horizon_min: float = 30, cost: float = 0.02, tp: Optional[float] = None,
             sl: Optional[float] = None, exit_delay: float = 0) -> Optional[Dict[str, Any]]:
    """Simuliert einen Trade. Gibt None zurück, wenn kein Einstieg möglich oder das Fenster noch nicht vorbei ist.

    ``exit_delay``: Verkauf erst so viele Sekunden nach dem Auslöser (Ziel, Stop, Zeit) zum dann gültigen Kurs –
    so wie bei Fomo, wo man nach der Push-Nachricht von Hand verkauft. 0 = sofort zum Auslöse-Kurs.
    """
    if not series:
        return None
    times = [s[0] for s in series]
    i = bisect.bisect_left(times, t_signal + delay)
    while i < len(series) and (series[i][1] is None or not _tradable(series[i][2])) \
            and series[i][0] < t_signal + delay + 180:
        i += 1
    if i >= len(series) or series[i][1] is None or not _tradable(series[i][2]) \
            or series[i][0] > t_signal + delay + 180:
        return None
    entry_ts, entry, entry_liq = series[i]
    end_ts = entry_ts + horizon_min * 60
    if times[-1] < end_ts + exit_delay - 45:
        return None  # Beobachtungsfenster noch nicht abgeschlossen
    j_end = bisect.bisect_right(times, end_ts + exit_delay + 60)
    window = times[i:j_end + 1]
    if any(b - a > MAX_PRICE_GAP_S for a, b in zip(window, window[1:])):
        return None  # Datenlücke im Trade-Fenster (z. B. Aufzeichnung ausgefallen): nicht auswertbar
    rets_at: Dict[int, Optional[float]] = {}
    max_ret, min_ret = 0.0, 0.0
    exit_ret: Optional[float] = None
    exit_reason = "zeit"
    exit_ts = end_ts
    last_ret = 0.0
    last_price = entry
    missing = 0
    for ts, price, liq in series[i + 1:]:
        if ts > end_ts + 1:
            break
        if price is not None and price > last_price * MAX_TICK_JUMP:
            price = None  # manipulierter Anzeigekurs, nicht handelbar
        if price is None:
            missing += 1
            if missing >= 4:  # 2 Minuten kein Kurs mehr -> als Rug werten
                exit_ret, exit_reason, exit_ts = min(last_ret, -0.9), "rug", ts
                break
            continue
        missing = 0
        r = price / entry - 1
        pulled = liq is not None and ((entry_liq and liq < 0.25 * entry_liq) or liq < MIN_TRADABLE_LIQ)
        if pulled or r < -0.8:
            # Rug: Kurse ab hier sind nicht mehr verkaufbar (Anzeigekurs eines leeren Pools ist wertlos)
            exit_ret, exit_reason, exit_ts = (min(r, -0.9) if pulled else r), "rug", ts
            min_ret = min(min_ret, exit_ret)
            break
        last_ret, last_price = r, price
        max_ret, min_ret = max(max_ret, r), min(min_ret, r)
        for h in HORIZONS:
            if h not in rets_at and ts >= entry_ts + h * 60 - 15:
                rets_at[h] = r
        if tp is not None and r >= tp:
            exit_ret, exit_reason, exit_ts = tp, "tp", ts
            break
        if sl is not None and r <= -sl:
            exit_ret, exit_reason, exit_ts = r, "sl", ts  # Kurs kann durch den Stop durchrutschen
            break
    if exit_ret is None:
        exit_ret = last_ret
    if exit_delay > 0 and exit_reason != "rug":
        exit_ret, exit_reason, exit_ts = _delayed_exit(series, times, i, entry, entry_liq, exit_ts + exit_delay,
                                                       exit_ret, exit_reason)
    for h in HORIZONS:
        rets_at.setdefault(h, exit_ret)
    return {"entry_ts": entry_ts, "exit_ts": exit_ts, "entry": entry, "entry_liq": entry_liq,
            "gross": exit_ret, "net": exit_ret - cost, "exit": exit_reason,
            "max": max_ret, "min": min_ret, **{f"r{h}": rets_at[h] for h in HORIZONS}}


def _delayed_exit(series, times, i_entry: int, entry: float, entry_liq: Optional[float], t_exec: float,
                  fallback: float, reason: str) -> Tuple[float, str, float]:
    """Kurs beim verspäteten Verkauf. Wird der Pool vorher ausgeräumt, ist es ein Rug."""
    k = max(bisect.bisect_left(times, t_exec), i_entry + 1)
    while k < len(series) and series[k][1] is None:
        k += 1
    if k >= len(series):
        return fallback, reason, t_exec
    for ts, price, liq in series[i_entry + 1:k + 1]:
        pulled = liq is not None and ((entry_liq and liq < 0.25 * entry_liq) or liq < MIN_TRADABLE_LIQ)
        if pulled or (price is not None and price / entry - 1 < -0.8):
            return -0.9, "rug", ts
    return series[k][1] / entry - 1, reason, series[k][0]


def rug_warning_count(f: Dict[str, Any]) -> int:
    """Rug-Warnzeichen wie im Bot (scoring.rug_warnings) aus den gespeicherten Kennzahlen."""
    n = 0
    buyers, buys = f.get("buyers"), f.get("buys_h1")
    if buyers and buys and buys / buyers > 2.8:
        n += 1
    if f.get("buy_ratio") is not None and f["buy_ratio"] > 0.6:
        n += 1
    if f.get("vol_h1") and f.get("liq") and f["vol_h1"] / f["liq"] > 4:
        n += 1
    if f.get("age") is not None and f["age"] < 120:
        n += 1
    return n


def high_risk(f: Dict[str, Any]) -> bool:
    """Rug-Risiko "hoch" wie die Ampel im Bot: ⛔-Punkt, verdächtige Verteilung oder ≥ 3 Rug-Warnzeichen."""
    return bool(f.get("danger") or f.get("fatal") or is_flat(f) or rug_warning_count(f) >= 3)


def is_flat(f: Dict[str, Any], max_top1: float = 2.0, max_top10: float = 15.0, max_mcap: float = 1_000_000) -> bool:
    """Verdächtig gleichmäßige Verteilung (größter Wallet < 2 %, Top-10 < 15 %) bei kleinen Coins – Rug-Muster."""
    t1, t10 = f.get("top1"), f.get("top10")
    if f.get("chain") not in (None, "solana"):
        return False  # wie im Bot: nur mit RugCheck-Daten (Solana) belegt
    return (t1 is not None and t10 is not None and t1 < max_top1 and t10 < max_top10
            and (f.get("mcap") is None or f["mcap"] < max_mcap))


# ---------------------------------------------------------------------------
# Regeln (entsprechen der Checkliste im Tracker)
# ---------------------------------------------------------------------------
# Kaufregel bis zum Papiertest (v1) – zum Vergleich
V1_BUY_RULE = {
    "min_safety": 65, "no_danger": True, "min_momentum": 60, "min_attention": 50, "min_holders": 500,
    "min_buyers": 100, "min_vol24": 100_000, "min_upb": 25, "min_h1": 0.0001, "max_h1": 300, "min_m5": -15,
    "min_buy_ratio": 0.5, "min_age": 0, "max_age": None, "max_mcap": None, "min_market": None,
}
# v2 (nach Phase 1): alt genug, Marktampel nicht rot, mehr Käufer, früher überhitzt
V2_BUY_RULE = {**V1_BUY_RULE, "min_buyers": 200, "max_h1": 200, "min_age": 60, "min_market": -2}
# v3 (nach Phase 2): stärkeres Momentum, höchstens +100 %/h, kein Rücksetzer in den letzten 5 min;
# 200 Käufer haben in Phase 2 nichts gebracht -> wieder 100
V3_BUY_RULE = {**V2_BUY_RULE, "min_momentum": 70, "min_buyers": 100, "max_h1": 100, "min_m5": -5}
# v4 (nach Phase 3): dazu mindestens 25.000 $ Liquidität (dünne Pools stürzten am
# stärksten ab und kosten mehr Slippage)
V4_BUY_RULE = {**V3_BUY_RULE, "min_liq": 25_000}
# v5 (nach Phase 5): dazu keine verdächtig flache Verteilung (größter Wallet < 2 % und Top-10 < 15 %) und mindestens
# 1.000 Holder. Im Bot ist die Verteilung die Sicherheitsprüfung FLAT (Gefahr ⛔); hier wird sie aus den
# gespeicherten Holder-Daten nachgerechnet.
CURRENT_BUY_RULE = {**V4_BUY_RULE, "no_flat": True, "min_holders": 1000, "max_tax": 2.0}
RULES = (("v1", V1_BUY_RULE), ("v2", V2_BUY_RULE), ("v3", V3_BUY_RULE), ("v4", V4_BUY_RULE), ("v5", CURRENT_BUY_RULE))
# Kandidaten, die erst auf neuen Daten (Lerndaten des Servers) beweisen müssen, dass sie besser sind.
# v6?: v3 ohne Rug-Risiko "hoch" (kein ⛔, keine verdächtige Verteilung, weniger als 3 Rug-Warnzeichen). Auf den
# 6 Phasen vom 3./4.12. live-nah 16 Trades, +7,8 % je Trade – aber auf denselben Daten ausgesucht.
# Wie die Live-Regel ohne Coins mit mehr als 2 % Token-Steuer – so würde der Kandidat im Bot laufen.
# v5+SM?: v5 nur, wenn der Wallet-Radar im selben Scan Smart-Money-Käufe sieht (Fenster 10 min). Vor Phase 10
# festgelegt (7.12.): Phase 7–9 nur 6 Trades (Ø −3,9 % gegen −0,6 % für v5) – offen, erst neue Daten entscheiden.
# Phase 10 (7.–9.12.): v5+SM? 23 Trades Ø +0,8 % gegen v5 62 Trades Ø −7,5 %, aber von einem Trade (+122 %) getragen
# (ohne ihn −4,8 %) und gegen die Richtung von Phase 7–9 → nicht übernommen, bleibt Kandidat. v6? Ø −7,1 % (nicht
# besser als v5 in den Zeiträumen davor) → bleibt nur zum Vergleich. Details: ERKENNTNISSE.md, Abschnitt 12.
CANDIDATE_RULES = (("v6?", {**V3_BUY_RULE, "no_high_risk": True, "max_tax": 2.0}),
                   ("v5+SM?", {**CURRENT_BUY_RULE, "need_smart": True}))


def matches(f: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    if f["stage"] != "deep" or f["fatal"] or f["safety"] is None:
        return False
    def ge(val, limit):
        return limit is None or (val is not None and val >= limit)
    def le(val, limit):
        return limit is None or (val is not None and val <= limit)
    return (ge(f["safety"], rule.get("min_safety")) and not (rule.get("no_danger") and f["danger"])
            and ge(f["momentum"], rule.get("min_momentum")) and ge(f["attention"], rule.get("min_attention"))
            and ge(f["holders"], rule.get("min_holders")) and ge(f["buyers"], rule.get("min_buyers"))
            and ge(f["vol_h24"], rule.get("min_vol24")) and (f["upb"] is None or ge(f["upb"], rule.get("min_upb")))
            and ge(f["h1"], rule.get("min_h1")) and f["h1"] < (rule.get("max_h1") or math.inf)
            and f["m5"] > (rule.get("min_m5") if rule.get("min_m5") is not None else -math.inf)
            and (f["buy_ratio"] is None or ge(f["buy_ratio"], rule.get("min_buy_ratio")))
            and ge(f["age"], rule.get("min_age")) and le(f["age"], rule.get("max_age"))
            and ge(f["liq"], rule.get("min_liq"))
            and le(f["mcap"], rule.get("max_mcap"))
            and (f.get("market_h1") is None or ge(f["market_h1"], rule.get("min_market")))
            and not (rule.get("no_flat") and is_flat(f))
            and not (rule.get("no_high_risk") and high_risk(f))
            and not (rule.get("need_smart") and not f.get("smart"))
            and le(f.get("tax") or 0.0, rule.get("max_tax")))


def first_hits(rows: Iterable[Dict[str, Any]], predicate) -> List[Dict[str, Any]]:
    """Pro Token nur der erste Treffer – so wie ein Alarm nur einmal kommt."""
    seen, out = set(), []
    for f in rows:
        if f["key"] in seen or not predicate(f):
            continue
        seen.add(f["key"])
        out.append(f)
    return out


def reentry_hits(rows: Iterable[Dict[str, Any]], predicate, hold_min: float = 30) -> List[Dict[str, Any]]:
    """Wie first_hits, aber ein Coin darf erneut gekauft werden, sobald der vorige Trade vorbei ist."""
    busy: Dict[str, float] = {}
    out = []
    for f in rows:
        if f["ts"] < busy.get(f["key"], 0) or not predicate(f):
            continue
        busy[f["key"]] = f["ts"] + (hold_min + 1) * 60
        out.append(f)
    return out


def cooldown_hits(rows: Iterable[Dict[str, Any]], predicate, cooldown_min: float = 120) -> List[Dict[str, Any]]:
    """Wie die Push-Nachrichten kommen: pro Coin höchstens ein Treffer je Sperrzeit (``alert_cooldown_hours``)."""
    busy: Dict[str, float] = {}
    out = []
    for f in rows:
        if f["ts"] < busy.get(f["key"], 0) or not predicate(f):
            continue
        busy[f["key"]] = f["ts"] + cooldown_min * 60
        out.append(f)
    return out


def run_trades(hits: List[Dict[str, Any]], prices, **kw) -> List[Dict[str, Any]]:
    trades = []
    for f in hits:
        t = simulate(prices.get(f["key"].lower(), []), f["ts"], **kw)
        if t:
            tax = (f.get("tax") or 0.0) / 100  # Token-Steuer ist ein fester Kostenanteil wie die Gebühr
            trades.append({**f, **t, "net": t["net"] - tax})
    return trades


def same_time_baseline(rows: List[Dict[str, Any]], prices, trades: List[Dict[str, Any]], window_s: float = 300,
                       min_peers: int = 3, **sim_kw) -> List[Tuple[float, float, int]]:
    """Zufall zur selben Zeit: je Trade der Bruttoertrag aller anderen handelbaren Coins (tief geprüft, ab 60 min
    Alter, ab 25.000 $ Liquidität, kein K.-o.), die im Fenster ±``window_s`` um das Signal geprüft wurden, mit
    demselben Ausstieg. Der Unterschied ist der Vorsprung der Auswahl – unabhängig davon, ob der ganze Markt gerade
    steigt oder fällt. Liefert je Trade (Regel brutto, Schnitt der Vergleichs-Coins brutto, Anzahl Vergleichs-Coins)."""
    base = sorted((f for f in rows if f.get("stage") == "deep" and not f.get("fatal")
                   and (f.get("age") or 0) >= 60 and (f.get("liq") or 0) >= 25_000), key=lambda f: f["ts"])
    base_ts = [f["ts"] for f in base]
    cache: Dict[Tuple[str, float], Optional[float]] = {}
    out = []
    for t in trades:
        lo, hi = bisect.bisect_left(base_ts, t["ts"] - window_s), bisect.bisect_right(base_ts, t["ts"] + window_s)
        nearest: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        for f in base[lo:hi]:
            d = abs(f["ts"] - t["ts"])
            if f["key"] != t["key"] and (f["key"] not in nearest or d < nearest[f["key"]][0]):
                nearest[f["key"]] = (d, f)
        peers = []
        for _d, f in nearest.values():
            ck = (f["key"], f["ts"])
            if ck not in cache:
                sim = simulate(prices.get(f["key"].lower(), []), f["ts"], **sim_kw)
                cache[ck] = sim["gross"] if sim else None
            if cache[ck] is not None:
                peers.append(cache[ck])
        if len(peers) >= min_peers:
            out.append((t["gross"], statistics.mean(peers), len(peers)))
    return out


def summarize(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not trades:
        return {"n": 0}
    net = [t["net"] for t in trades]
    capped = [min(t["gross"], RETURN_CAP) + t["net"] - t["gross"] for t in trades]
    return {
        "n": len(trades), "avg": statistics.mean(net), "median": statistics.median(net),
        "capped": statistics.mean(capped),
        "win": sum(1 for x in net if x > 0) / len(net), "sum": sum(net),
        "avg_max": statistics.mean(t["max"] for t in trades), "avg_min": statistics.mean(t["min"] for t in trades),
        "rugs": sum(1 for t in trades if t["exit"] == "rug"),
        **{f"r{h}": statistics.mean(t[f"r{h}"] for t in trades) for h in HORIZONS},
    }


def exit_grid(rows, predicate, prices, cost=0.02, delay=60, min_trades: int = 8) -> List[Dict[str, Any]]:
    """Ausstiege durchprobieren: Haltedauer × Take-Profit × Stop-Loss (mit Wiedereinstieg pro Coin)."""
    out = []
    for hold in (5, 10, 15, 20, 30):
        hits = reentry_hits(rows, predicate, hold)
        for tp in (None, 0.1, 0.15, 0.2, 0.3, 0.5):
            for sl in (None, 0.1, 0.15, 0.25):
                s = summarize(run_trades(hits, prices, tp=tp, sl=sl, cost=cost, delay=delay, horizon_min=hold))
                if s["n"] >= min_trades:
                    out.append({"hold": hold, "tp": tp, "sl": sl, **s})
    return sorted(out, key=lambda x: x["avg"], reverse=True)


SEARCH_SPACE = {
    "min_momentum": [40, 50, 55, 60, 65, 70, 75],
    "min_attention": [0, 30, 40, 50, 60, 70, 80],
    "min_safety": [50, 60, 65, 70, 80, 90],
    "min_holders": [None, 150, 300, 500, 1000, 2000],
    "min_buyers": [None, 50, 100, 200, 400],
    "min_vol24": [None, 50_000, 100_000, 300_000, 1_000_000],
    "min_upb": [None, 15, 25, 40, 60],
    "max_h1": [50, 100, 200, 300, 500, None],
    "min_h1": [None, -10, 0.0001, 10, 25],
    "min_m5": [None, -15, -5, 0],
    "min_buy_ratio": [None, 0.45, 0.5, 0.55, 0.6],
    "min_age": [0, 10, 30, 60, 120],
    "max_age": [None, 30, 60, 180, 720],
    "max_mcap": [None, 250_000, 1_000_000, 5_000_000],
    "min_market": [None, -3, -2, -1, 0],
    "min_liq": [None, 15_000, 25_000, 50_000, 100_000],
}


def search(rows, prices, start: Dict[str, Any], min_trades: int = 8, passes: int = 3,
           exit_kw: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], Dict[str, Any], List[str]]:
    """Koordinatensuche: jeden Parameter einzeln verbessern (Trades mit Wiedereinstieg, Ausstieg laut exit_kw).

    Ziel ist der gedeckelte Ø (Gewinne über +100 % zählen als +100 %), damit eine einzelne Rakete
    keine schlechte Regel gut aussehen lässt; dazu mind. `min_trades` Trades.
    """
    exit_kw = exit_kw or {}
    hold = exit_kw.get("horizon_min", 30)
    def score(rule):
        s = summarize(run_trades(reentry_hits(rows, lambda f: matches(f, rule), hold), prices, **exit_kw))
        return (s["capped"] if s["n"] >= min_trades else -math.inf), s

    best = dict(start)
    best_score, best_sum = score(best)
    log = [f"Start: Ø {fmt_pct(best_score)} (gedeckelt) bei {best_sum['n']} Trades"]
    for _ in range(passes):
        improved = False
        for param, values in SEARCH_SPACE.items():
            for v in values:
                if v == best.get(param):
                    continue
                cand = {**best, param: v}
                sc, sm = score(cand)
                if sc > best_score + 0.005:
                    best, best_score, best_sum, improved = cand, sc, sm, True
                    log.append(f"{param} = {v}: Ø {fmt_pct(sc)} (gedeckelt) bei {sm['n']} Trades")
        if not improved:
            break
    return best, best_sum, log


# ---------------------------------------------------------------------------
# Portfolio mit Startbudget
# ---------------------------------------------------------------------------
def trade_cost(stake_usd: float, liq_usd: Optional[float], fee: Optional[float] = None) -> float:
    """Kosten eines Trades (Kauf + Verkauf) als Anteil: Gebühr je Seite + Pool-Gebühr der Börse je Seite + Preis-Impact.

    Ohne festen Satz `fee` gilt die Fomo-Staffel nach Ordergröße. Die Pool-Gebühr (PumpSwap, Raydium …) steckt nicht
    in den Kursreihen (Mittelkurs), gemessen rund 0,5 % je Seite (siehe ``fees.DEX_FEE_PER_SIDE``). Bei x*y=k bewegt
    ein Kauf über Δ den Preis um ca. 2Δ/Liquidität – einmal beim Kauf, einmal beim Verkauf.
    """
    rate = fee if fee is not None else fee_rate(stake_usd)
    impact = min(0.15, 2 * stake_usd / liq_usd) if liq_usd else 0.02
    return 2 * rate + 2 * DEX_FEE_PER_SIDE + 2 * impact


def portfolio(trades: List[Dict[str, Any]], budget: float = 100.0, stake: float = 20.0,
              max_positions: Optional[int] = None, fee: Optional[float] = None,
              eur_usd: float = EUR_USD, min_stake: float = 10.0) -> Dict[str, Any]:
    """Spielt die Trades chronologisch mit echtem Budget durch (Einsatz pro Trade, keine Hebel).

    Reicht das freie Geld nicht mehr für den vollen Einsatz, wird mit dem Rest gehandelt (mindestens `min_stake`).
    """
    max_positions = max_positions or max(1, int(budget // stake))
    cash = budget
    open_pos: List[Tuple[float, float, float]] = []  # (exit_ts, stake, auszahlung)
    taken = skipped = wins = 0
    fees_paid = 0.0
    peak = budget
    max_dd = 0.0
    results: List[float] = []

    def close_until(ts: float) -> None:
        nonlocal cash, peak, max_dd
        for pos in sorted([p for p in open_pos if p[0] <= ts]):
            open_pos.remove(pos)
            cash += pos[2]
            equity = cash + sum(p[1] for p in open_pos)
            peak = max(peak, equity)
            max_dd = max(max_dd, peak - equity)

    for t in sorted(trades, key=lambda x: x["entry_ts"]):
        close_until(t["entry_ts"])
        size = min(stake, cash)
        if len(open_pos) >= max_positions or size < min(stake, min_stake) - 1e-9:
            skipped += 1
            continue
        cost = trade_cost(size * eur_usd, t.get("entry_liq") or t.get("liq"), fee) + (t.get("tax") or 0.0) / 100
        payout = max(0.0, size * (1 + t["gross"]) - size * cost)
        fees_paid += size * cost
        cash -= size
        open_pos.append((t["exit_ts"], size, payout))
        taken += 1
        wins += payout > size
        results.append(payout - size)
    close_until(math.inf)
    return {"budget": budget, "stake": stake, "max_positions": max_positions, "final": cash, "profit": cash - budget,
            "taken": taken, "skipped": skipped, "wins": wins, "fees": fees_paid, "max_drawdown": max_dd,
            "best": max(results) if results else 0.0, "worst": min(results) if results else 0.0}


def eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------------------------------------------------------------------
# Bericht
# ---------------------------------------------------------------------------
def fmt_pct(x: Optional[float]) -> str:
    if x is None or (isinstance(x, float) and math.isinf(x)):
        return "–"
    return f"{x * 100:+.1f} %".replace(".", ",")


def bucket_table(rows, prices, feature: str, edges: List[float], label: str, **kw) -> List[str]:
    out = [f"| {label} | Coins | Ø nach 30 min | Median | Gewinnquote | Ø Hoch | Ø Tief | Rugs |",
           "|---|---|---|---|---|---|---|---|"]
    bounds = [-math.inf] + edges + [math.inf]
    for lo, hi in zip(bounds, bounds[1:]):
        hits = first_hits(rows, lambda f, lo=lo, hi=hi: f[feature] is not None and lo <= f[feature] < hi)
        s = summarize(run_trades(hits, prices, **kw))
        if not s["n"]:
            continue
        name = (f"< {edges[0]:g}" if lo == -math.inf else f"≥ {lo:g}" if hi == math.inf else f"{lo:g} – {hi:g}")
        out.append(f"| {name} | {s['n']} | {fmt_pct(s['avg'])} | {fmt_pct(s['median'])} | {s['win'] * 100:.0f} % | "
                   f"{fmt_pct(s['avg_max'])} | {fmt_pct(s['avg_min'])} | {s['rugs']} |")
    return out


def report(outdir: str, cost: float = 0.052, delay: float = 60, train_until: Optional[float] = None,
           rule_file: Optional[str] = None, budget: float = 100.0,
           fee: Optional[float] = None, days: Optional[int] = None) -> Tuple[str, Dict[str, Any]]:
    obs, prices = load(outdir, days)
    rows = [features(r) for r in obs]
    n_scans = len({r["ts"] for r in obs})
    del obs  # Rohdaten werden ab hier nicht mehr gebraucht (spart bei Lerndaten viel Speicher)
    if not rows:
        return "Keine Daten.", {}
    add_market_regime(rows)
    deep = [f for f in rows if f["stage"] == "deep"]
    t0, t1 = rows[0]["ts"], rows[-1]["ts"]
    kw = {"cost": cost, "delay": delay}
    lines: List[str] = []
    add = lines.append
    import time as _t
    add("# Auswertung Papiertest\n")
    add(f"Zeitraum: {_t.strftime('%d.%m. %H:%M', _t.localtime(t0))} – {_t.strftime('%H:%M', _t.localtime(t1))} · "
        f"{n_scans} Scans · {len({f['key'] for f in rows})} Coins beobachtet · "
        f"{len({f['key'] for f in deep})} davon tief geprüft · {sum(len(v) for v in prices.values())} Kurspunkte")
    cost_txt = f"{cost * 100:.1f}".replace(".", ",")
    add(f"Annahmen: Einstieg {delay:.0f} s nach dem Signal, {cost_txt} % Kosten pro Trade (Kauf+Verkauf; "
        "5,2 % entspricht Fomo-Gebühr bei 15 €, Pool-Gebühr der Börse und Slippage) zuzüglich Token-Steuer, "
        "Ausstieg nach 30 min (ohne TP/SL, wenn nicht anders angegeben), Rug = Liquidität < 25 % bzw. < 1.000 $ "
        "oder Kurs −80 % (Rug-Ausstieg mit mind. −90 %). Kurse aus Pools ohne Liquidität und Kurssprünge über "
        "das 50-Fache in 30 s zählen nicht. Achtung: Die Kurse stammen von DexScreener, das der Blockchain rund 45 s "
        "hinterherhinkt; bei denselben Trades lag diese Rechnung im Papiertest rund 4 Prozentpunkte zu günstig. "
        "Maßgeblich ist die Bilanz nach Plan in der App (Minutenkurse der Blockchain).\n")

    # 1) Live-Signale
    add("## 1. Wie liefen die Signale des Bots?\n")
    add("| Signal | Coins | Ø nach 5 min | Ø nach 10 min | Ø nach 20 min | Ø nach 30 min (netto) | Median | Gewinnquote | Ø Hoch | Ø Tief | Rugs |")
    add("|---|---|---|---|---|---|---|---|---|---|---|")
    for sig, label in (("STRONG_BUY", "🟢🟢 Stark"), ("BUY", "🟢 Kauf"), ("WATCH", "🟡 Beobachten"),
                       ("NEUTRAL", "⚪ Neutral"), ("AVOID", "🔴 Meiden")):
        s = summarize(run_trades(first_hits(rows, lambda f, sig=sig: f["signal"] == sig), prices, **kw))
        if s["n"]:
            add(f"| {label} | {s['n']} | {fmt_pct(s['r5'])} | {fmt_pct(s['r10'])} | {fmt_pct(s['r20'])} | "
                f"{fmt_pct(s['avg'])} | {fmt_pct(s['median'])} | {s['win'] * 100:.0f} % | {fmt_pct(s['avg_max'])} | "
                f"{fmt_pct(s['avg_min'])} | {s['rugs']} |")
    add("\n*Ø Hoch / Ø Tief: bester bzw. schlechtester Stand innerhalb der 30 Minuten (brutto).*\n")

    # 1b) Kaufregeln im Vergleich, Ausstieg nach dem Handelsplan des Bots
    from .config import DEFAULTS
    from .output import plan_text
    plan = DEFAULTS["trade_plan"]
    hold_min = plan["max_hold_minutes"]
    plan_kw = {**kw, "tp": (plan.get("take_profit_pct") or 0) / 100 or None,
               "sl": (plan.get("stop_loss_pct") or 0) / 100 or None, "horizon_min": hold_min}
    add("## Kaufregeln im Vergleich\n")
    add("v1 = vor dem Papiertest · v2 = nach Phase 1 (ab 60 min Alter, Marktampel nicht rot, ≥ 200 Käufer/h, "
        "höchstens +200 %/h) · v3 = nach Phase 2 (dazu Momentum ≥ 70, höchstens +100 %/h, in den letzten 5 min nicht "
        "gefallen, ≥ 100 Käufer/h) · v4 = nach Phase 3 (dazu ≥ 25.000 $ Liquidität) · v5 = nach Phase 5 (dazu keine "
        "verdächtig gleichmäßige Verteilung: größter Wallet < 2 % und Top-10 < 15 %, mind. 1.000 Holder und "
        "höchstens 2 % Token-Steuer für Kauf + Verkauf). Token-Steuern zählen in allen Ergebnissen als Kosten. "
        f"Ausstieg nach Handelsplan – {plan_text(plan)}. "
        "„Wiedereinstieg“: Ein Coin darf nach dem Verkauf erneut gekauft werden, wenn er noch alle Punkte erfüllt.\n")
    cd_min = float(DEFAULTS.get("alert_cooldown_hours") or 2) * 60
    add("„Wie die Pushs“: pro Coin höchstens ein Kaufsignal je Push-Sperre, Verkauf 30 s nach der Meldung – so, wie "
        "du live handelst.\n")
    add("| Regel | Daten | Trades | Ø netto | Median | Gewinnquote | Rugs | Trades mit Wiedereinstieg | Ø netto | "
        "Gewinnquote | Trades wie die Pushs | Ø netto |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|")
    periods = [("alle", rows)]
    if train_until:
        periods += [("vor dem Split", [f for f in rows if f["ts"] < train_until]),
                    ("nach dem Split (Test)", [f for f in rows if f["ts"] >= train_until])]
    compare: Dict[str, Any] = {}
    pushed_all: Dict[str, List[Dict[str, Any]]] = {}
    push_kw = {**plan_kw, "exit_delay": 30}
    for rname, rule in RULES + CANDIDATE_RULES:
        for pname, prow in periods:
            pred = (lambda f, rule=rule: matches(f, rule))
            once = summarize(run_trades(first_hits(prow, pred), prices, **plan_kw))
            again = summarize(run_trades(reentry_hits(prow, pred, hold_min), prices, **plan_kw))
            pushed_trades = run_trades(cooldown_hits(prow, pred, cd_min), prices, **push_kw)
            if pname == "alle":
                pushed_all[rname] = pushed_trades
            pushed = summarize(pushed_trades)
            compare[f"{rname}/{pname}"] = {"once": once, "reentry": again, "pushed": pushed}
            if not once["n"]:
                add(f"| {rname} | {pname} | 0 | – | – | – | – | 0 | – | – | 0 | – |")
                continue
            add(f"| {rname} | {pname} | {once['n']} | {fmt_pct(once['avg'])} | {fmt_pct(once['median'])} | "
                f"{once['win'] * 100:.0f} % | {once['rugs']} | {again['n']} | {fmt_pct(again['avg'])} | "
                f"{again['win'] * 100:.0f} % | {pushed['n']} | {fmt_pct(pushed.get('avg'))} |")
    add("")

    # 1c) Auswahl gegen Zufall zur selben Zeit (nimmt die Marktlage heraus)
    add("### Wählt die Regel besser als der Zufall zur selben Zeit?\n")
    add("Je Trade wie die Pushs: Bruttoertrag gegen den Schnitt aller anderen handelbaren Coins (tief geprüft, ab "
        "60 min Alter, ab 25.000 $ Liquidität, kein K.-o.), die im selben 10-Minuten-Fenster geprüft wurden, mit "
        "demselben Ausstieg. Der Vorsprung zeigt, ob die Auswahl etwas taugt, auch wenn der ganze Markt gerade fällt. "
        "Gewinn bringt eine Regel aber erst, wenn ihr Bruttoertrag die Kosten (rund 5 % je Trade) übersteigt.\n")
    add("| Regel | Trades mit Vergleich | Regel brutto | Zufall brutto | Vorsprung | 95-%-Spanne |")
    add("|---|---|---|---|---|---|")
    same_time: Dict[str, Any] = {}
    for rname, _rule in RULES + CANDIDATE_RULES:
        pairs = same_time_baseline(rows, prices, pushed_all.get(rname) or [], **push_kw)
        if len(pairs) < 5:
            add(f"| {rname} | {len(pairs)} | – | – | – | zu wenig Trades |")
            continue
        diffs = [a - b for a, b, _n in pairs]
        ci = _boot_ci(diffs)
        avg_rule, avg_peer = statistics.mean(a for a, _b, _n in pairs), statistics.mean(b for _a, b, _n in pairs)
        same_time[rname] = {"n": len(pairs), "rule": avg_rule, "peers": avg_peer,
                            "edge": statistics.mean(diffs), "ci": ci}
        add(f"| {rname} | {len(pairs)} | {fmt_pct(avg_rule)} | {fmt_pct(avg_peer)} | {fmt_pct(statistics.mean(diffs))} | "
            f"{fmt_pct(ci[0])} bis {fmt_pct(ci[1])} |")
    add("")

    # 2) Kennzahlen
    add("## 2. Welche Kennzahlen sagen Gewinner voraus?\n")
    add("Alle tief geprüften Coins, jeweils ab der ersten Beobachtung.\n")
    for feat, edges, label in (("momentum", [40, 55, 70], "Momentum"), ("attention", [40, 55, 70], "Aufmerksamkeit"),
                               ("safety", [65, 80, 95], "Sicherheit"), ("holders", [300, 1000, 3000], "Holder"),
                               ("buyers", [100, 300, 1000], "Käufer 1h"), ("upb", [15, 25, 60], "$ pro Käufer"),
                               ("h1", [0, 30, 100, 300], "Kurs 1h (%)"), ("m5", [-10, 0, 10], "Kurs 5 min (%)"),
                               ("age", [30, 60, 180, 720], "Alter (min)"), ("mcap", [100_000, 300_000, 1_000_000], "Market Cap ($)"),
                               ("buy_ratio", [0.5, 0.55, 0.6], "Käuferanteil 1h"),
                               ("top10", [12, 15, 25], "Top-10-Wallets (%)"), ("top1", [2, 3, 5], "Größter Wallet (%)"),
                               # Marktlage: Median der 1h-Kursänderung aller etablierten Coins (Marktampel rot < −2 %)
                               ("market_h1", [-2, 0, 2], "Meme-Markt 1h (Median, %)")):
        add(f"### {label}\n")
        lines.extend(bucket_table(deep, prices, feat, edges, label, **kw))
        add("")

    add("### Rug-Risiko-Ampel (wie im Bot)\n")
    add("| Rug-Risiko | Coins | Ø nach 30 min | Median | Gewinnquote | Ø Hoch | Ø Tief | Rugs |")
    add("|---|---|---|---|---|---|---|---|")
    for name, cond in (("hoch", lambda f: high_risk(f)),
                       ("mittel", lambda f: not high_risk(f) and (rug_warning_count(f) >= 1 or (f.get("holders") or 0) < 1000)),
                       ("niedrig", lambda f: not high_risk(f) and rug_warning_count(f) == 0 and (f.get("holders") or 0) >= 1000)):
        s_ = summarize(run_trades(first_hits(deep, cond), prices, **kw))
        if s_["n"]:
            add(f"| {name} | {s_['n']} | {fmt_pct(s_['avg'])} | {fmt_pct(s_['median'])} | {s_['win'] * 100:.0f} % | "
                f"{fmt_pct(s_['avg_max'])} | {fmt_pct(s_['avg_min'])} | {s_['rugs']} |")
    add("")

    if any(f.get("news") for f in deep):
        add("### News-Thema (Name passt zu einem heißen Thema in den News)\n")
        add("| News-Thema | Coins | Ø nach 30 min | Median | Gewinnquote | Ø Hoch | Ø Tief | Rugs |")
        add("|---|---|---|---|---|---|---|---|")
        for name, cond in (("ja", lambda f: bool(f.get("news"))), ("nein", lambda f: not f.get("news"))):
            s = summarize(run_trades(first_hits(deep, cond), prices, **kw))
            if s["n"]:
                add(f"| {name} | {s['n']} | {fmt_pct(s['avg'])} | {fmt_pct(s['median'])} | {s['win'] * 100:.0f} % | "
                    f"{fmt_pct(s['avg_max'])} | {fmt_pct(s['avg_min'])} | {s['rugs']} |")
        add("")

    # 3) Regel-Suche (Training) + Test
    split = train_until if train_until else None
    train = [f for f in rows if split is None or f["ts"] < split]
    test = [f for f in rows if split is not None and f["ts"] >= split]
    start_rule = dict(CURRENT_BUY_RULE)
    if rule_file and os.path.exists(rule_file):
        with open(rule_file, "r", encoding="utf-8") as fh:
            start_rule.update(json.load(fh).get("rule", {}))
    cur = summarize(run_trades(reentry_hits(train, lambda f: matches(f, start_rule), hold_min), prices, **plan_kw))
    best_rule, best_sum, log = search(train, prices, start_rule, exit_kw=plan_kw)
    add("## 3. Bessere Kaufregel (Suche auf den Daten" + (" bis zum Split" if split else "") + ")\n")
    add("Mit Wiedereinstieg und Ausstieg nach Handelsplan.\n")
    add(f"Aktuelle Kaufregel: {cur['n']} Trades, Ø {fmt_pct(cur.get('avg'))}, Gewinnquote "
        f"{(cur.get('win') or 0) * 100:.0f} %.\n")
    add("Suchverlauf:\n")
    lines.extend(f"- {entry}" for entry in log)
    changed = {k: v for k, v in best_rule.items() if start_rule.get(k) != v}
    add(f"\nGeänderte Schwellen: `{json.dumps(changed, ensure_ascii=False)}`\n")
    add(f"Ergebnis: {best_sum.get('n', 0)} Trades, Ø {fmt_pct(best_sum.get('avg'))} "
        f"(gedeckelt {fmt_pct(best_sum.get('capped'))}), Median {fmt_pct(best_sum.get('median'))}, "
        f"Gewinnquote {(best_sum.get('win') or 0) * 100:.0f} %, Ø Hoch {fmt_pct(best_sum.get('avg_max'))}.\n")
    result: Dict[str, Any] = {"rule": best_rule, "train": best_sum, "current": cur, "compare": compare,
                              "same_time": same_time}
    if test:
        t_cur = summarize(run_trades(reentry_hits(test, lambda f: matches(f, start_rule), hold_min), prices, **plan_kw))
        t_new = summarize(run_trades(reentry_hits(test, lambda f: matches(f, best_rule), hold_min), prices, **plan_kw))
        add("### Test auf neuen Daten (nach dem Split)\n")
        add("| Regel | Trades | Ø netto | Median | Gewinnquote |\n|---|---|---|---|---|")
        for name, s in (("bisher", t_cur), ("neu", t_new)):
            add(f"| {name} | {s['n']} | {fmt_pct(s.get('avg'))} | {fmt_pct(s.get('median'))} | "
                f"{(s.get('win') or 0) * 100:.0f} % |")
        add("")
        result["test_current"], result["test_new"] = t_cur, t_new

    # 4) Ausstieg für die aktuelle Regel
    cur_pred = (lambda f: matches(f, CURRENT_BUY_RULE))
    grid = exit_grid(rows, cur_pred, prices, cost=cost, delay=delay)
    add("## 4. Bester Ausstieg für die aktuelle Regel (v5)\n")
    add("Mit Wiedereinstieg, alle Daten, mindestens 8 Trades.\n")
    add("| Haltedauer | Take-Profit | Stop-Loss | Trades | Ø netto | Median | Gewinnquote |\n|---|---|---|---|---|---|---|")
    for g in grid[:8]:
        add(f"| {g['hold']} min | {'+' + format(g['tp'] * 100, '.0f') + ' %' if g['tp'] else 'keiner'} | "
            f"{'−' + format(g['sl'] * 100, '.0f') + ' %' if g['sl'] else 'keiner'} | {g['n']} | {fmt_pct(g['avg'])} | "
            f"{fmt_pct(g['median'])} | {g['win'] * 100:.0f} % |")
    result["exit"] = grid[0] if grid else None
    add("")

    # 5) Startbudget mit dem Handelsplan
    add(f"## 5. Mit {eur(budget)} Startbudget\n")
    add(f"Aktuelle Regel (v5) mit Wiedereinstieg, Ausstieg nach Handelsplan – {plan_text(plan)}. Kosten je Trade: "
        + (f"Fomo-Gebühr {fee * 100:.1f} % pro Kauf und Verkauf" if fee is not None else
           "Fomo-Gebühr nach Ordergröße (unter 47,50 USDC 2 %, bis 190 USDC pauschal 0,95 USDC, darüber 0,5 %; "
           f"1 € = {EUR_USD} $)") + " plus rund 0,5 % Pool-Gebühr der Börse je Seite und Slippage passend zur Ordergröße und Liquidität.\n")
    add("| Daten | Einsatz pro Trade | Max. gleichzeitig | Trades | Übersprungen | Gewonnen | Endkapital | Gewinn | "
        "Gebühren + Slippage | Größter Rückgang |")
    add("|---|---|---|---|---|---|---|---|---|---|")
    gross_kw = {**plan_kw, "cost": 0.0}
    budget_rows = []
    stake_plan = float(plan["stake_eur"])
    for pname, prow in periods:
        trades_cur = run_trades(reentry_hits(prow, cur_pred, hold_min), prices, **gross_kw)
        stakes = sorted({10.0, stake_plan, 20.0, 33.0}) if pname == "alle" else [stake_plan]
        for stake in stakes:
            maxpos = plan["max_positions"] if stake == stake_plan else None
            pf = portfolio(trades_cur, budget=budget, stake=stake, max_positions=maxpos, fee=fee)
            budget_rows.append({"period": pname, **pf})
            add(f"| {pname} | {eur(stake)}{' (Plan)' if stake == stake_plan else ''} | {pf['max_positions']} | "
                f"{pf['taken']} | {pf['skipped']} | {pf['wins']} | {eur(pf['final'])} | {eur(pf['profit'])} | "
                f"{eur(pf['fees'])} | {eur(pf['max_drawdown'])} |")
    others = []
    for rname, rule in RULES[:-1]:
        tr = run_trades(reentry_hits(rows, lambda f, rule=rule: matches(f, rule), hold_min), prices, **gross_kw)
        pf = portfolio(tr, budget=budget, stake=stake_plan, max_positions=plan["max_positions"], fee=fee)
        others.append(f"{rname}: {pf['taken']} Trades, Endkapital {eur(pf['final'])} ({eur(pf['profit'])})")
    add("\nZum Vergleich mit gleichem Plan (alle Daten): " + " · ".join(others) + "\n")
    late = run_trades(reentry_hits(rows, cur_pred, hold_min), prices, **{**gross_kw, "exit_delay": 30})
    pf_late = portfolio(late, budget=budget, stake=stake_plan, max_positions=plan["max_positions"], fee=fee)
    add(f"Realistischer mit Verkauf 30 s nach der Nachricht (Fomo kennt nur Marktorders, verkauft wird von Hand): "
        f"{pf_late['taken']} Trades, Endkapital {eur(pf_late['final'])} ({eur(pf_late['profit'])}).\n")
    result["budget_late_exit"] = pf_late
    cd_hours = float(DEFAULTS.get("alert_cooldown_hours") or 2)
    push_hits = cooldown_hits(rows, cur_pred, cd_hours * 60)
    pushed = run_trades(push_hits, prices, **{**gross_kw, "exit_delay": 30})
    pf_push = portfolio(pushed, budget=budget, stake=stake_plan, max_positions=plan["max_positions"], fee=fee)
    skipped = len(push_hits) - len(pushed)
    note = (f" {skipped} weitere Kaufsignale sind nicht gewertet, weil der Kursverlauf eine Lücke hatte oder die Daten "
            "endeten (der erste Kurs nach einer Lücke wäre kein ehrlicher Verkaufskurs)." if skipped else "")
    add(f"So wie die Push-Nachrichten kommen (pro Coin höchstens ein Kaufsignal in {cd_hours:g} h, Verkauf 30 s nach "
        f"der Nachricht): {pf_push['taken']} Trades, Endkapital {eur(pf_push['final'])} ({eur(pf_push['profit'])}).{note}\n")
    result["budget_as_pushed"] = pf_push
    result["as_pushed_skipped"] = skipped
    result["budget"] = {"rows": budget_rows, "plan": plan}

    # 6) Frühester Einstieg
    add("## 6. Frühester Einstieg: Wann waren die Raketen erkennbar?\n")
    first_seen: Dict[str, Dict[str, Any]] = {}
    for f in rows:
        first_seen.setdefault(f["key"], f)
    rockets = []
    for key, f in first_seen.items():
        t = simulate(prices.get(key.lower(), []), f["ts"], delay=delay, cost=cost)
        if t and t["max"] >= 0.5:
            buy = next((g for g in rows if g["key"] == key and g["signal"] in ("BUY", "STRONG_BUY")), None)
            new = next((g for g in rows if g["key"] == key and matches(g, CURRENT_BUY_RULE)), None)
            rockets.append((f, t, buy, new))
    rockets.sort(key=lambda x: x[1]["max"], reverse=True)
    add(f"{len(rockets)} Coins stiegen innerhalb von 30 min nach dem ersten Auftauchen um mind. +50 %.\n")
    add("| Coin | Hoch | Zuerst gesehen als | Alter | Holder | Kaufsignal (live) | Kaufsignal (v5) |")
    add("|---|---|---|---|---|---|---|")
    for f, t, buy, new in rockets[:15]:
        seen_as = f["signal"] if f["stage"] != "rejected" else f"aussortiert: {f['reason']}"
        def when(g):
            return "nie" if g is None else f"nach {(g['ts'] - f['ts']) / 60:.0f} min"
        add(f"| ${f['symbol']} | {fmt_pct(t['max'])} | {seen_as} | {('%.0f min' % f['age']) if f['age'] else '?'} | "
            f"{f['holders'] or '–'} | {when(buy)} | {when(new)} |")
    reasons = defaultdict(int)
    for rocket in rockets:
        reasons[rocket[0]["reason"] or rocket[0]["signal"]] += 1
    result["rockets"] = {"count": len(rockets), "first_seen_as": dict(reasons)}
    add("")
    return "\n".join(lines), result


# ---------------------------------------------------------------------------
# Lernkreislauf: Regeln auf neuen Daten vergleichen
# ---------------------------------------------------------------------------
def load_recent(root: str, days: int = 14):
    """Die letzten ``days`` Tagesordner der Lerndaten laden (oder einen einzelnen Papiertest-Ordner)."""
    if has_data(root):
        return load(root)
    names = sorted(d for d in (os.listdir(root) if os.path.isdir(root) else [])
                   if has_data(os.path.join(root, d)))[-days:]
    obs: List[Dict[str, Any]] = []
    prices: Dict[str, List[Tuple[float, Optional[float], Optional[float]]]] = defaultdict(list)
    for d in names:
        o, p = load(os.path.join(root, d))
        obs += o
        for k, v in p.items():
            prices[k] += v
    for series in prices.values():
        series.sort(key=lambda x: x[0])
    obs.sort(key=lambda r: r["ts"])
    return obs, prices


def _boot_ci(values: List[float], n: int = 2000, seed: int = 7) -> Tuple[float, float]:
    import random
    rnd = random.Random(seed)
    means = sorted(statistics.mean(rnd.choices(values, k=len(values))) for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def _learning_folders(root: str, days: int) -> List[str]:
    if has_data(root):
        return [root]
    names = sorted(d for d in (os.listdir(root) if os.path.isdir(root) else [])
                   if has_data(os.path.join(root, d)))[-days:]
    return [os.path.join(root, d) for d in names]


def load_prices(folders: List[str], keys: Optional[set] = None
                ) -> Dict[str, List[Tuple[float, Optional[float], Optional[float]]]]:
    """Kursreihen aus mehreren Ordnern, auf Wunsch nur für bestimmte Coins (spart im Dauerbetrieb viel Speicher)."""
    prices: Dict[str, List[Tuple[float, Optional[float], Optional[float]]]] = defaultdict(list)
    for folder in folders:
        for p in _read_jsonl(_data_files(folder, "kurse.jsonl")):
            key = str(p.get("key") or "").lower()
            if key and (keys is None or key in keys):
                prices[key].append((p["ts"], p.get("price"), p.get("liq")))
    for series in prices.values():
        series.sort(key=lambda x: x[0])
    return prices


def _rule_rows(folders: List[str], rules) -> Tuple[List[Dict[str, Any]], set]:
    """Beobachtungen streamen und nur Zeilen behalten, die eine der Regeln erfüllen könnten. Nach zwei Wochen
    Dauerbetrieb sind das Hunderttausende Zeilen – alle auf einmal zu laden würde den Server um Gigabytes aufblähen."""
    from .config import DEFAULTS
    from .scoring import regime_from_values
    mk = DEFAULTS["signals"]["market"]
    min_mom = min((r.get("min_momentum") or 0) for _, r in rules)
    rows: List[Dict[str, Any]] = []
    days: set = set()
    scans: Dict[float, List[float]] = defaultdict(list)
    for folder in folders:
        for raw in _read_jsonl(_data_files(folder, "beobachtungen.jsonl")):
            if raw.get("stage") != "deep" or "market" not in raw:
                continue
            f = features(raw)
            days.add(time_day(f["ts"]))
            if f.get("market_h1") is None:  # ältere Daten ohne Marktampel: Median je Scan nachrechnen
                if f["age"] is not None and f["age"] >= mk["min_age_minutes"] and (f["liq"] or 0) >= mk["min_liquidity_usd"]:
                    scans[f["ts"]].append(f["h1"])
                if (f["momentum"] or 0) >= min_mom:
                    rows.append(f)
            elif any(matches(f, r) for _, r in rules):
                rows.append(f)
    if scans:
        medians = {ts: regime_from_values(vals, DEFAULTS)["h1_median"] for ts, vals in scans.items()}
        for f in rows:
            if f.get("market_h1") is None:
                f["market_h1"] = medians.get(f["ts"])
    rows.sort(key=lambda f: f["ts"])
    return rows, days


def rule_check(root: str, days: int = 14, cooldown_min: float = 120, exit_delay: float = 30,
               stake_eur: float = 15.0, min_trades: int = 200) -> Dict[str, Any]:
    """Aktuelle Regel und Kandidaten so rechnen, wie die Pushs kommen (1× je Coin und Sperrzeit, Verkauf 30 s nach
    der Meldung, Fomo-Kosten und Token-Steuer). Ein Kandidat gilt erst als besser, wenn er auf mindestens
    ``min_trades`` Trades liegt und die 95-%-Spanne seines Vorsprungs über null liegt."""
    from .config import DEFAULTS
    folders = _learning_folders(root, days)
    rules = (("v5", CURRENT_BUY_RULE),) + tuple(CANDIDATE_RULES)
    rows, day_set = _rule_rows(folders, rules)
    if not day_set:
        return {"rules": [], "verdict": "Noch keine Lerndaten."}
    hits = {name: cooldown_hits(rows, lambda f, r=rule: matches(f, r), cooldown_min) for name, rule in rules}
    prices = load_prices(folders, {f["key"].lower() for h in hits.values() for f in h})
    plan = DEFAULTS["trade_plan"]
    kw = {"delay": 60, "cost": 0.0, "horizon_min": plan["max_hold_minutes"], "exit_delay": exit_delay,
          "tp": (plan.get("take_profit_pct") or 0) / 100 or None, "sl": (plan.get("stop_loss_pct") or 0) / 100 or None}
    out = []
    nets: Dict[str, List[float]] = {}
    for name, _rule in rules:
        trades = run_trades(hits[name], prices, **kw)
        net = [t["gross"] - trade_cost(stake_eur * EUR_USD, t.get("entry_liq")) - (t.get("tax") or 0.0) / 100
               for t in trades]
        nets[name] = net
        # Kaufsignale ohne vollständigen Kursverlauf (Lücke in der Aufzeichnung, Datenende) offen mitzählen
        entry = {"rule": name, "n": len(net), "avg": statistics.mean(net) if net else None,
                 "skipped": len(hits[name]) - len(trades)}
        if len(net) >= 5:
            entry["ci"] = _boot_ci(net)
        out.append(entry)
    days_n = len(day_set)
    base = nets.get("v5") or []
    verdict = f"{days_n} Tag(e) Lerndaten: "
    better = []
    for name, net in nets.items():
        if name == "v5" or len(net) < min_trades or len(base) < 30:
            continue
        lo, _hi = _diff_ci(net, base)
        if lo > 0:
            better.append(name)
    if better:
        verdict += f"Kandidat {', '.join(better)} ist auf neuen Daten sicher besser als v5 – Umstellung prüfen."
    else:
        verdict += "noch kein Kandidat sicher besser als v5."
    return {"rules": out, "verdict": verdict, "days": days_n}


def _diff_ci(a: List[float], b: List[float], n: int = 2000, seed: int = 11) -> Tuple[float, float]:
    """95-%-Spanne für den Unterschied der Mittelwerte zweier unabhängiger Trade-Mengen (Bootstrap)."""
    import random
    rnd = random.Random(seed)
    diffs = sorted(statistics.mean(rnd.choices(a, k=len(a))) - statistics.mean(rnd.choices(b, k=len(b)))
                   for _ in range(n))
    return diffs[int(0.025 * n)], diffs[int(0.975 * n) - 1]


def time_day(ts: float) -> str:
    import time as _t
    return _t.strftime("%Y-%m-%d", _t.localtime(ts))


def rule_check_text(check: Dict[str, Any]) -> str:
    parts = []
    for r in check.get("rules") or []:
        skipped = f", {r['skipped']} nicht wertbar (Kursverlauf lückenhaft)" if r.get("skipped") else ""
        if not r["n"]:
            parts.append(f"{r['rule']}: keine Trades{skipped}")
            continue
        ci = r.get("ci")
        spread = f" (95 %: {ci[0] * 100:+.1f} bis {ci[1] * 100:+.1f} %)" if ci else ""
        parts.append(f"{r['rule']}: {r['n']} Trades, Ø {r['avg'] * 100:+.1f} %{spread}".replace(".", ",") + skipped)
    return " · ".join(parts) + ("\n" if parts else "") + check.get("verdict", "")


# ---------------------------------------------------------------------------
# Lernprotokoll: jeden Abend eine Momentaufnahme, damit der Verlauf über Wochen sichtbar wird
# ---------------------------------------------------------------------------
LEARNING_LOG_FIELDS = ["datum", "art", "name", "anzahl", "wert_pct", "spanne_von_pct", "spanne_bis_pct", "hinweis"]


def learning_log_rows(day: str, check: Optional[Dict[str, Any]], plan_all: Optional[Dict[str, Any]],
                      journal: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Zeilen für das Lernprotokoll: Regel-Check (je Regel Trades, Ø netto, 95-%-Spanne), Stand des Nachweises
    (Bilanz nach Plan über alle Signale) und eigene Trades aus dem Tagebuch. Prozentwerte mit Punkt (für Tabellen)."""
    def pct(x: Optional[float], scale: float = 100.0) -> str:
        return "" if x is None else f"{x * scale:.2f}"

    rows: List[Dict[str, Any]] = []
    for r in (check or {}).get("rules") or []:
        ci = r.get("ci") or (None, None)
        rows.append({"datum": day, "art": "regel", "name": r["rule"], "anzahl": r["n"], "wert_pct": pct(r.get("avg")),
                     "spanne_von_pct": pct(ci[0]), "spanne_bis_pct": pct(ci[1]), "hinweis": ""})
    if check and check.get("verdict"):
        rows.append({"datum": day, "art": "urteil", "name": "lern-check", "anzahl": check.get("days", ""),
                     "wert_pct": "", "spanne_von_pct": "", "spanne_bis_pct": "", "hinweis": check["verdict"]})
    if plan_all and plan_all.get("count"):
        rows.append({"datum": day, "art": "nachweis", "name": "bilanz_nach_plan", "anzahl": plan_all["count"],
                     "wert_pct": pct(plan_all.get("avg_net"), 1.0), "spanne_von_pct": "", "spanne_bis_pct": "",
                     "hinweis": f"{plan_all['win_rate']} % im Plus" if plan_all.get("win_rate") is not None else ""})
    if journal and journal.get("closed"):
        delay = journal.get("median_delay_s")
        rows.append({"datum": day, "art": "tagebuch", "name": "eigene_trades", "anzahl": journal["closed"],
                     "wert_pct": pct(journal.get("avg_net")), "spanne_von_pct": "", "spanne_bis_pct": "",
                     "hinweis": f"Kauf im Median {delay:.0f} s nach der Push" if delay is not None else ""})
    return rows


def append_learning_log(path: str, rows: List[Dict[str, Any]]) -> None:
    """An das Lernprotokoll (CSV mit Semikolon, öffnet in Excel) anhängen; einen Tag nicht doppelt schreiben."""
    import csv
    if not rows or not path:
        return
    day = rows[0]["datum"]
    existing = read_learning_log(path)
    if any(r.get("datum") == day for r in existing):
        return
    new_file = not os.path.exists(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=LEARNING_LOG_FIELDS, delimiter=";")
        if new_file:
            w.writeheader()
        w.writerows(rows)


def read_learning_log(path: str) -> List[Dict[str, str]]:
    import csv
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return list(csv.DictReader(fh, delimiter=";"))
    except (OSError, csv.Error):
        return []

