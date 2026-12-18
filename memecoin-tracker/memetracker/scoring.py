"""Momentum, Aufmerksamkeit und Signal-Logik.

Wichtig: Das ist keine Vorhersage. Der Score misst, wie stark *gerade jetzt*
Kaufdruck, Volumen und Trend sind – und ob noch Luft nach oben ist.
"""
from __future__ import annotations

import statistics
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .models import Evaluation, Market, SafetyReport

WEIGHTS = {"trend": 25, "kaufdruck": 25, "volumen": 20, "aktivitaet": 15, "luft": 15}


def interp(x: float, points: Sequence[Tuple[float, float]]) -> float:
    """Stückweise lineare Interpolation, außerhalb geklemmt."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def _ratio(buys: int, sells: int) -> Optional[float]:
    total = buys + sells
    return buys / total if total > 0 else None


def momentum(m: Market) -> Tuple[int, Dict[str, float], List[str], List[str]]:
    reasons: List[str] = []
    cautions: List[str] = []
    m5, h1, h6 = m.change("m5"), m.change("h1"), m.change("h6")
    age_h = (m.age_minutes or 24 * 60) / 60

    # 1) Trend über mehrere Zeitfenster – starker, aber nicht völlig überhitzter Anstieg ist ideal
    h1_s = interp(h1, [(-25, 0), (0, 0.3), (30, 0.9), (150, 1.0), (400, 0.55), (1000, 0.3)])
    h6_s = interp(h6, [(-40, 0), (0, 0.35), (50, 0.85), (100, 1.0), (600, 1.0), (2000, 0.5)])
    m5_mult = interp(m5, [(-20, 0.35), (-8, 0.7), (-2, 1.0), (25, 1.0), (60, 0.8)])
    trend = (0.6 * h1_s + 0.4 * h6_s) * m5_mult
    if h1 > 10 and h6 > 0:
        reasons.append(f"Aufwärtstrend: 1h {h1:+.0f} %, 6h {h6:+.0f} %")
    if m5 <= -8:
        cautions.append(f"Fällt gerade ({m5:+.0f} % in 5 min)")

    # 2) Kaufdruck – einzigartige Käufer/Verkäufer sind besser als reine Trade-Anzahl
    def pressure(tf: str) -> Optional[float]:
        if m.buyers.get(tf) or m.sellers.get(tf):
            return _ratio(m.buyers.get(tf, 0), m.sellers.get(tf, 0))
        if m.txns(tf) >= 10:
            return _ratio(m.buys.get(tf, 0), m.sells.get(tf, 0))
        return None

    p5, p1 = pressure("m5"), pressure("h1")
    curve = [(0.40, 0.0), (0.50, 0.4), (0.60, 0.8), (0.70, 1.0)]
    parts = [(0.4, interp(p5, curve)) if p5 is not None else None,
             (0.6, interp(p1, curve)) if p1 is not None else None]
    parts = [p for p in parts if p]
    buy_pressure = sum(w * s for w, s in parts) / sum(w for w, _ in parts) if parts else 0.3
    if p1 is not None and p1 >= 0.55:
        who = "Käufer" if m.buyers.get("h1") else "Käufe"
        reasons.append(f"Kaufdruck: {p1 * 100:.0f} % {who} in der letzten Stunde")
    if p1 is not None and p1 < 0.45:
        cautions.append(f"Mehr Verkäufer als Käufer (nur {p1 * 100:.0f} % Käufe in 1h)")

    # 3) Volumen-Beschleunigung: aktuelle Stunde vs. Durchschnitt der letzten Stunden
    hours = max(1.0, min(6.0, age_h))
    avg_hourly = m.vol("h6") / hours if m.vol("h6") else 0.0
    acc1 = m.vol("h1") / avg_hourly if avg_hourly > 0 else 1.0
    acc5 = m.vol("m5") / (m.vol("h1") / 12) if m.vol("h1") > 0 else 1.0
    volume = 0.7 * interp(acc1, [(0.4, 0), (1.0, 0.45), (2.0, 0.85), (3.0, 1.0)]) \
        + 0.3 * interp(acc5, [(0.3, 0), (1.0, 0.5), (2.0, 0.9), (3.0, 1.0)])
    if acc1 >= 1.5 and age_h > 1.5:
        reasons.append(f"Volumen zieht an: {acc1:.1f}× über dem Stunden-Schnitt")

    # 4) Aktivität: Umschlag der Liquidität + Anzahl Trades
    liq = m.liquidity_usd or 0.0
    turnover = m.vol("h1") / liq if liq > 0 else 0.0
    # Trades nur zählen, soweit echtes Geld dahintersteht (Ø ≥ 15 $) – Bot-Mini-Trades blähen sonst auf
    real_trades = min(m.txns("h1"), m.vol("h1") / 15)
    activity = 0.5 * interp(turnover, [(0.05, 0.1), (0.3, 0.6), (1.0, 1.0)]) \
        + 0.5 * interp(real_trades, [(30, 0.1), (300, 0.75), (1000, 1.0)])

    # 5) Luft nach oben: kleinere Market Caps können sich leichter vervielfachen (aber riskanter)
    mc = m.market_cap or 0.0
    upside = interp(mc, [(10_000, 0.5), (50_000, 1.0), (500_000, 1.0), (3_000_000, 0.8),
                         (20_000_000, 0.5), (100_000_000, 0.2)])
    if 0 < mc <= 3_000_000:
        reasons.append(f"Niedrige Market Cap (${mc:,.0f}) – viel Luft nach oben")

    # Volumen, Aktivität und Luft nach oben zählen nur, wenn die Richtung stimmt:
    # viel Volumen in einem Crash ist Abverkauf, kein Momentum.
    direction = 0.5 * trend + 0.5 * buy_pressure
    factor = 0.25 + 0.75 * min(1.0, direction / 0.6)
    volume, activity, upside = volume * factor, activity * factor, upside * factor

    comps = {"trend": trend, "kaufdruck": buy_pressure, "volumen": volume, "aktivitaet": activity, "luft": upside}
    score = sum(WEIGHTS[k] * v for k, v in comps.items())
    return round(score), {k: round(v, 3) for k, v in comps.items()}, reasons, cautions


ATTENTION_WEIGHTS = {"holder": 30, "kaeufer": 25, "volumen": 20, "praesenz": 15, "buzz": 10}
BUZZ_SOURCES = {"dex-boost", "dex-top-boost", "dex-cto", "gt-trending", "rc-trending", "rc-meistgesehen"}


def de_int(n: Optional[float]) -> str:
    """Zahl mit deutschem Tausenderpunkt."""
    return "?" if n is None else f"{int(n):,}".replace(",", ".")


def holders_of(safety: Optional[SafetyReport]) -> Optional[int]:
    h = (safety.details.get("holders") if safety else None)
    return int(h) if isinstance(h, (int, float)) and h > 0 else None


def attention(m: Market, safety: Optional[SafetyReport], cfg: Dict[str, Any]) -> Tuple[int, Dict[str, Any], List[str], List[str]]:
    """Wie viel echte Aufmerksamkeit hat der Coin? Holder, verschiedene Käufer, echtes Geld, Präsenz, Buzz.

    Rückgabe: (score 0–100, kennzahlen, gründe, warnungen)
    """
    a = cfg["attention"]
    reasons: List[str] = []
    cautions: List[str] = []
    holders = holders_of(safety)
    buyers = m.buyers.get("h1") if (m.buyers.get("h1") or m.sellers.get("h1")) else None
    vol24 = m.vol("h24")
    usd_per_buyer = m.vol("h1") / buyers if buyers else None
    usd_per_trade = m.vol("h1") / m.txns("h1") if m.txns("h1") else None

    holder_s = interp(holders, [(100, 0), (300, .25), (1000, .6), (3000, .85), (10000, 1)]) if holders else 0.0
    est_buyers = buyers if buyers is not None else m.buys.get("h1", 0) / 3  # ohne Daten grob geschätzt
    buyer_s = interp(est_buyers, [(30, 0), (100, .3), (300, .6), (1000, .85), (3000, 1)])
    if buyers is None:
        buyer_s *= 0.7  # Schätzung zählt weniger
    vol_s = interp(vol24, [(20_000, 0), (100_000, .4), (500_000, .8), (2_000_000, 1)])
    types = set(m.social_types())
    presence = min(1.0, (0.5 if types & {"twitter", "telegram"} else 0) + (0.3 if m.websites else 0)
                   + (0.2 if m.boosts or "dex-profil" in m.sources else 0))
    buzz_n = len(BUZZ_SOURCES & set(m.sources))
    buzz = interp(buzz_n, [(0, 0), (1, .6), (2, 1)])

    # Qualität: wenige Dollar pro Käufer = Mini-Käufe von Bots, die Aktivität vortäuschen
    if usd_per_buyer is not None:
        quality = interp(usd_per_buyer, [(10, .4), (a["min_usd_per_buyer"], .75), (50, 1)])
    elif usd_per_trade is not None:
        quality = interp(usd_per_trade, [(3, .4), (8, .75), (15, 1)])
    else:
        quality = 1.0

    comps = {"holder": holder_s, "kaeufer": buyer_s, "volumen": vol_s, "praesenz": presence, "buzz": buzz}
    score = round(sum(ATTENTION_WEIGHTS[k] * v for k, v in comps.items()) * quality)

    if holders:
        reasons.append(f"{de_int(holders)} Holder")
    if buyers and buyers >= 50:
        reasons.append(f"{de_int(buyers)} verschiedene Käufer in der letzten Stunde")
    if buzz_n:
        reasons.append("Trending/beworben auf DexScreener, GeckoTerminal oder RugCheck")
    if holders is None:
        cautions.append("Holderzahl unbekannt")
    elif holders < a["hard_min_holders"]:
        cautions.append(f"Nur {de_int(holders)} Holder – kaum Aufmerksamkeit")
    if usd_per_buyer is not None and usd_per_buyer < a["min_usd_per_buyer"]:
        cautions.append(f"Viele Mini-Käufe (Ø {usd_per_buyer:.0f} $ pro Käufer) – vermutlich Bots")

    facts = {"holders": holders, "buyers_h1": buyers, "volume_h24": vol24,
             "usd_per_buyer": None if usd_per_buyer is None else round(usd_per_buyer, 1),
             "usd_per_trade": None if usd_per_trade is None else round(usd_per_trade, 1),
             "quality": round(quality, 2), **{k: round(v, 3) for k, v in comps.items()}}
    return score, facts, reasons, cautions


LIGHT_LABELS = {"gruen": "🟢 grün", "gelb": "🟡 gelb", "rot": "🔴 rot", "unbekannt": "⚪ unbekannt"}


def regime_from_values(h1_values: Sequence[float], cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Marktampel aus den 1h-Änderungen etablierter Coins (Median, robust gegen einzelne Raketen)."""
    mk = cfg["signals"]["market"]
    vals = [v for v in h1_values if v is not None]
    if len(vals) < mk["min_markets"]:
        return {"light": "unbekannt", "h1_median": None, "n": len(vals),
                "text": f"Marktampel unbekannt (nur {len(vals)} etablierte Coins im Scan)"}
    med = statistics.median(vals)
    light = "rot" if med < mk["red_below_h1_pct"] else "gruen" if med >= mk["green_from_h1_pct"] else "gelb"
    # Papiertest (6 Phasen): Bei fallendem Markt wurden 42 von 95 Coins binnen 30 min ausgeräumt (Ø −48 % nach 30 min)
    hint = {"rot": "Meme-Markt fällt – keine Kaufsignale (im Papiertest wurden in solchen Phasen 44 % der Coins binnen "
                   "30 min ausgeräumt)", "gelb": "Markt seitwärts – nur normale Kaufsignale",
            "gruen": "Markt steigt – starke Signale möglich"}[light]
    return {"light": light, "h1_median": round(med, 2), "n": len(vals),
            "text": f"Marktampel {LIGHT_LABELS[light]}: Median {med:+.1f} % in 1h über {len(vals)} etablierte Coins – {hint}"}


def market_regime(markets: Iterable[Market], cfg: Dict[str, Any]) -> Dict[str, Any]:
    mk = cfg["signals"]["market"]
    vals = [m.change("h1") for m in markets
            if m.age_minutes is not None and m.age_minutes >= mk["min_age_minutes"]
            and (m.liquidity_usd or 0) >= mk["min_liquidity_usd"]]
    return regime_from_values(vals, cfg)


def _usd(x: float) -> str:
    return f"{x / 1e6:.1f}".replace(".", ",") + " Mio. $" if x >= 1e6 else f"{x / 1e3:.0f}k $"


def decide(m: Market, mom: int, parts: Dict[str, float], att: int, facts: Dict[str, Any],
           safety: Optional[SafetyReport], cfg: Dict[str, Any],
           regime: Optional[Dict[str, Any]] = None) -> Tuple[str, int, str, List[str], List[Dict[str, Any]]]:
    """Entscheidet das Signal anhand einer festen Checkliste.

    KAUFSIGNAL nur, wenn ALLE Kriterien erfüllt sind (Sicherheit, Momentum, Aufmerksamkeit, Holder,
    Käufer, Volumen, echte Käufe, Trend, nicht überhitzt, kein Dump, alt genug, Marktampel nicht rot).
    STARK braucht zusätzlich höhere Schwellen und eine grüne Ampel.
    Rückgabe: (signal, chance, hinweis, zusätzliche_warnungen, checkliste)
    """
    s, a = cfg["signals"], cfg["attention"]
    extra: List[str] = []
    if safety is None:
        return "NEUTRAL", round(mom * 0.5), "Nicht tief geprüft (zu schwaches Momentum)", extra, []
    if safety.fatal:
        reasons = "; ".join(f.text for f in safety.by_level("fatal"))
        return "AVOID", 0, f"Ausschluss: {reasons}", extra, []

    safe = safety.score
    chance = round(0.45 * mom + 0.30 * safe + 0.25 * att)
    if not safety.checked:
        return "UNCHECKED", chance, "Sicherheit nicht prüfbar – kein Kaufsignal", extra, []

    holders, buyers, vol24 = facts.get("holders"), facts.get("buyers_h1"), facts.get("volume_h24") or 0
    upb, upt = facts.get("usd_per_buyer"), facts.get("usd_per_trade")
    h1, m5 = m.change("h1"), m.change("m5")
    dangers = safety.by_level("danger")
    if h1 >= s["overheated_h1_pct"]:
        extra.append(f"Überhitzt: {h1:+.0f} % in 1h – Gefahr, das Top zu kaufen")
    if m5 <= s["dumping_m5_pct"]:
        extra.append(f"Fällt gerade ({m5:+.0f} % in 5 min)")

    if buyers is not None:
        buyers_ok, buyers_txt = buyers >= a["min_buyers_h1"], f"{de_int(buyers)}"
    else:  # ohne Käuferdaten: Käufe/3 als grobe Schätzung
        est = m.buys.get("h1", 0) // 3
        buyers_ok, buyers_txt = est >= a["min_buyers_h1"], f"≈ {de_int(est)} (geschätzt)"
    if upb is not None:
        real_ok, real_txt, real_need = upb >= a["min_usd_per_buyer"], f"{upb:.0f} $ pro Käufer", f"≥ {a['min_usd_per_buyer']} $"
    else:
        real_ok, real_txt, real_need = (upt or 0) >= 8, f"{(upt or 0):.0f} $ pro Trade", "≥ 8 $ pro Trade"

    def item(key: str, label: str, ok: bool, value: str, need: str) -> Dict[str, Any]:
        return {"key": key, "label": label, "ok": bool(ok), "value": value, "need": need}

    checklist = [
        item("sicherheit", "Sicherheit", safe >= s["buy"]["safety"] and not dangers,
             f"{safe}/100" + (f" · ⛔ {dangers[0].text}" if dangers else ""), f"≥ {s['buy']['safety']}, kein ⛔"),
        item("momentum", "Momentum", mom >= s["buy"]["momentum"], f"{mom}/100", f"≥ {s['buy']['momentum']}"),
        item("aufmerksamkeit", "Aufmerksamkeit", att >= a["min_score"], f"{att}/100", f"≥ {a['min_score']}"),
        item("holder", "Holder", bool(holders) and holders >= a["min_holders"],
             de_int(holders) if holders else "unbekannt", f"≥ {de_int(a['min_holders'])}"),
        item("kaeufer", "Käufer (1h)", buyers_ok, buyers_txt, f"≥ {a['min_buyers_h1']}"),
        item("volumen", "Volumen (24h)", vol24 >= a["min_volume_h24_usd"], _usd(vol24),
             f"≥ {_usd(a['min_volume_h24_usd'])}"),
        item("echt", "Echte Käufe statt Bots", real_ok, real_txt, real_need),
        item("trend", "Trend (1h)", h1 > 0 and parts.get("kaufdruck", 0) >= 0.4,
             f"{h1:+.0f} %", "im Plus, mehr Käufer als Verkäufer"),
        item("hitze", "Nicht überhitzt", h1 < s["overheated_h1_pct"], f"{h1:+.0f} % in 1h", f"< +{s['overheated_h1_pct']} %"),
        item("dump", "Nicht gerade fallend", m5 > s["dumping_m5_pct"], f"{m5:+.0f} % in 5 min", f"> {s['dumping_m5_pct']} %"),
    ]
    age = m.age_minutes
    age_txt = _age(age)
    checklist.append(item("alter", "Alt genug (Rug-Phase vorbei)", age is not None and age >= s["min_age_minutes"],
                          age_txt, f"≥ {_age(s['min_age_minutes'])}"))
    liq = m.liquidity_usd or 0.0
    checklist.append(item("liquiditaet", "Liquidität (kein dünner Pool)", liq >= s.get("min_liquidity_usd", 0),
                          _usd(liq), f"≥ {_usd(s.get('min_liquidity_usd', 0))}"))
    light = (regime or {}).get("light", "unbekannt")
    med = (regime or {}).get("h1_median")
    light_txt = LIGHT_LABELS[light] + (f" ({med:+.1f} %/h)" if med is not None else "")
    checklist.append(item("markt", "Marktampel", light != "rot", light_txt,
                          f"nicht rot (Markt ≥ {s['market']['red_below_h1_pct']} %/h)"))
    max_tax = s.get("max_token_tax_pct")
    if max_tax is not None:
        buy_tax, sell_tax = safety.details.get("buy_tax"), safety.details.get("sell_tax")
        tax = (buy_tax or 0.0) + (sell_tax or 0.0)
        tax_txt = (f"{tax:.1f} % (Kauf {buy_tax or 0:.1f} + Verkauf {sell_tax or 0:.1f})".replace(".", ",")
                   if buy_tax is not None or sell_tax is not None else "keine bekannt")
        checklist.append(item("steuer", "Token-Steuer", tax <= max_tax, tax_txt, f"höchstens {max_tax:g} % zusammen"))
    strong_extra = [
        item("st_sicherheit", "Sicherheit (stark)", safe >= s["strong"]["safety"], f"{safe}/100", f"≥ {s['strong']['safety']}"),
        item("st_momentum", "Momentum (stark)", mom >= s["strong"]["momentum"], f"{mom}/100", f"≥ {s['strong']['momentum']}"),
        item("st_aufmerksamkeit", "Aufmerksamkeit (stark)", att >= a["min_score_strong"], f"{att}/100",
             f"≥ {a['min_score_strong']}"),
        item("st_holder", "Holder (stark)", bool(holders) and holders >= a["min_holders_strong"],
             de_int(holders) if holders else "unbekannt", f"≥ {de_int(a['min_holders_strong'])}"),
        item("st_kaeufer", "Käufer 1h (stark)", buyers is not None and buyers >= a["min_buyers_h1_strong"],
             buyers_txt, f"≥ {a['min_buyers_h1_strong']}"),
        item("st_volumen", "Volumen 24h (stark)", vol24 >= a["min_volume_h24_strong_usd"], _usd(vol24),
             f"≥ {_usd(a['min_volume_h24_strong_usd'])}"),
        item("st_alter", "Alter (stark)", age is not None and age >= s["min_age_minutes_strong"], age_txt,
             f"≥ {_age(s['min_age_minutes_strong'])}"),
        item("st_markt", "Marktampel grün", light == "gruen", light_txt,
             f"grün (Markt ≥ {s['market']['green_from_h1_pct']:+} %/h)"),
    ]

    failed = [c for c in checklist if not c["ok"]]
    def why(items: List[Dict[str, Any]]) -> str:
        return " · ".join(f"{c['label']} {c['value']} (nötig {c['need']})" for c in items[:2])

    if holders is not None and holders < a["hard_min_holders"]:
        return "NEUTRAL", chance, f"Kaum Holder ({de_int(holders)}) – keine echte Aufmerksamkeit", extra, checklist
    if not failed:
        missing = [c for c in strong_extra if not c["ok"]]
        if not missing and not safety.partial:
            return "STRONG_BUY", chance, "", extra, checklist + strong_extra
        if safety.partial:
            return "WATCH", chance, "nur Teil-Prüfung möglich", extra, checklist
        return "BUY", chance, f"Für ein starkes Signal fehlt: {why(missing)}", extra, checklist + strong_extra
    if safe < 40:
        return "AVOID", chance, f"Sicherheits-Score zu niedrig ({safe}/100)", extra, checklist
    if mom >= s["watch"]["momentum"] and safe >= s["watch"]["safety"]:
        return "WATCH", chance, f"Kein Kaufsignal: {why(failed)}", extra, checklist
    return "NEUTRAL", chance, f"Kein Kaufsignal: {why(failed)}", extra, checklist


def _age(minutes: Optional[float]) -> str:
    if minutes is None:
        return "unbekannt"
    if minutes < 120:
        return f"{minutes:.0f} min"
    if minutes < 48 * 60:
        return f"{minutes / 60:.0f} h"
    return f"{minutes / 1440:.0f} Tage"


RUG_WARNING_PREFIX = "Rug-Warnzeichen: "


def rug_warnings(m: Market, cfg: Dict[str, Any]) -> List[str]:
    """Merkmale, bei denen im Papiertest (5 Phasen) deutlich häufiger ein Rug folgte. Nur ein Hinweis, kein Verbot.

    Viele Käufe pro Käufer, ein sehr hoher Käuferanteil und hoher Umschlag deuten auf Bots, die Aktivität vortäuschen;
    junge Coins werden öfter ausgeräumt (Rug-Rate jeweils etwa 9-11 % statt 2 %).
    """
    s = cfg.get("safety") or {}
    out: List[str] = []
    buys, buyers, sellers = m.buys.get("h1"), m.buyers.get("h1"), m.sellers.get("h1")
    vol, liq = m.volume.get("h1"), m.liquidity_usd
    max_tpb, max_share = s.get("warn_buys_per_buyer", 2.8), s.get("warn_buyer_share", 0.6)
    max_turn, min_age = s.get("warn_turnover_liq", 4.0), s.get("warn_age_minutes", 120)
    if max_tpb and buys and buyers and buys / buyers > max_tpb:
        out.append(f"{RUG_WARNING_PREFIX}{buys / buyers:.1f} Käufe pro Käufer in 1 h – Bots täuschen Aktivität vor")
    if max_share and buyers and sellers is not None and buyers + sellers > 0 and buyers / (buyers + sellers) > max_share:
        out.append(f"{RUG_WARNING_PREFIX}ungewöhnlich hoher Käuferanteil ({buyers / (buyers + sellers) * 100:.0f} % in 1 h)")
    if max_turn and vol and liq and vol / liq > max_turn:
        out.append(f"{RUG_WARNING_PREFIX}Umschlag {vol / liq:.0f}× der Liquidität pro Stunde")
    age = m.age_minutes
    if min_age and age is not None and age < min_age:
        out.append(f"{RUG_WARNING_PREFIX}jünger als {min_age / 60:g} Stunden")
    return out


# Papiertest (8 Phasen bis 4.12. spätabends, 2.939 Messpunkte, 258 Coins, je Coin höchstens alle 5 min): Rug binnen
# 30 min bei "hoch" 11,6 %, "mittel" 3,8 %, "niedrig" 0 % (in allen acht Phasen ohne Rug).
RISK_STATS = {"hoch": "11,6 %", "mittel": "3,8 %", "niedrig": "0 %"}


def risk_rating(safety: Optional[SafetyReport], cautions: List[str], cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Risiko-Ampel aus den Merkmalen, die im Papiertest Rugs vorhersagten (kein Ertrags-Versprechen).

    hoch: Gefahr-Punkt der Sicherheitsprüfung (z. B. verdächtig gleichmäßige Verteilung) oder ≥ 3 Rug-Warnzeichen
    mittel: 1–2 Rug-Warnzeichen oder weniger als 1.000 Holder
    niedrig: nichts davon
    """
    if safety is None:
        return {"level": "unbekannt", "reasons": ["nicht tief geprüft"], "rug_rate": None}
    reasons: List[str] = []
    dangers = [f for f in safety.flags if f.level in ("danger", "fatal")]
    warns = [c[len(RUG_WARNING_PREFIX):] for c in cautions if c.startswith(RUG_WARNING_PREFIX)]
    holders = safety.details.get("holders")
    min_h = (cfg.get("attention") or {}).get("min_holders", 1000)
    if dangers or len(warns) >= 3:
        level = "hoch"
        reasons += [f.text for f in dangers[:2]] + warns[:3]
    elif warns or (isinstance(holders, (int, float)) and 0 < holders < min_h):
        level = "mittel"
        reasons += warns[:2]
        if isinstance(holders, (int, float)) and 0 < holders < min_h:
            reasons.append(f"nur {de_int(holders)} Holder")
    else:
        level = "niedrig"
        reasons.append("keine Rug-Warnzeichen, Verteilung unauffällig")
    return {"level": level, "reasons": reasons, "rug_rate": RISK_STATS[level]}


def evaluate(m: Market, safety: Optional[SafetyReport], cfg: Dict[str, Any],
             regime: Optional[Dict[str, Any]] = None) -> Evaluation:
    mom, parts, reasons, cautions = momentum(m)
    att, facts, att_reasons, att_cautions = attention(m, safety, cfg)
    signal, chance, note, extra, checklist = decide(m, mom, parts, att, facts, safety, cfg, regime)
    all_cautions = rug_warnings(m, cfg) + att_cautions + cautions + extra
    return Evaluation(market=m, momentum=mom, momentum_parts=parts, reasons=att_reasons + reasons,
                      cautions=all_cautions, safety=safety, chance=chance,
                      signal=signal, signal_note=note, attention=att, attention_facts=facts, checklist=checklist,
                      risk=risk_rating(safety, all_cautions, cfg))
