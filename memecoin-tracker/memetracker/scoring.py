"""Momentum-Bewertung ("Gewinnpotenzial") und Signal-Logik.

Wichtig: Das ist keine Vorhersage. Der Score misst, wie stark *gerade jetzt*
Kaufdruck, Volumen und Trend sind – und ob noch Luft nach oben ist.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from .models import Evaluation, Market, SafetyReport, SIGNAL_ORDER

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
    activity = 0.5 * interp(turnover, [(0.05, 0.1), (0.3, 0.6), (1.0, 1.0)]) \
        + 0.5 * interp(m.txns("h1"), [(30, 0.1), (300, 0.75), (1000, 1.0)])
    if m.txns("h1") >= 300:
        reasons.append(f"Sehr aktiv: {m.txns('h1')} Trades in 1h")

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


def _down(signal: str) -> str:
    """Eine Stufe abwerten (nicht unter NEUTRAL)."""
    idx = SIGNAL_ORDER.index(signal)
    floor = SIGNAL_ORDER.index("NEUTRAL")
    return SIGNAL_ORDER[max(floor, idx - 1)] if idx > floor else signal


def _cap(signal: str, maximum: str) -> str:
    return maximum if SIGNAL_ORDER.index(signal) > SIGNAL_ORDER.index(maximum) else signal


def decide(m: Market, mom: int, parts: Dict[str, float], safety: Optional[SafetyReport],
           cfg: Dict[str, Any]) -> Tuple[str, int, str, List[str]]:
    """Gibt (signal, chance, hinweis, zusätzliche_warnungen) zurück.

    Grundsignal aus Momentum + Sicherheit, danach harte Regeln:
      - ein offener ⛔-Punkt            -> höchstens BEOBACHTEN
      - überhitzt (+300 % in 1h)        -> höchstens BEOBACHTEN (nicht dem Top hinterherrennen)
      - Kurs 1h nicht im Plus oder
        mehr Verkäufer als Käufer       -> höchstens BEOBACHTEN
      - Dump läuft (−15 % in 5 min)     -> eine Stufe runter
      - jünger als 60 min               -> höchstens KAUFSIGNAL (nie "stark")
    """
    s = cfg["signals"]
    extra: List[str] = []
    if safety is None:
        return "NEUTRAL", round(mom * 0.5), "Nicht tief geprüft (zu schwaches Momentum)", extra
    if safety.fatal:
        reasons = "; ".join(f.text for f in safety.by_level("fatal"))
        return "AVOID", 0, f"Ausschluss: {reasons}", extra

    safe = safety.score
    chance = round(0.6 * mom + 0.4 * safe)
    if not safety.checked:
        return "UNCHECKED", chance, "Sicherheit nicht prüfbar – kein Kaufsignal", extra

    if mom >= s["strong"]["momentum"] and safe >= s["strong"]["safety"]:
        signal = "STRONG_BUY"
    elif mom >= s["buy"]["momentum"] and safe >= s["buy"]["safety"]:
        signal = "BUY"
    elif mom >= s["watch"]["momentum"] and safe >= s["watch"]["safety"]:
        signal = "WATCH"
    elif safe < 40:
        return "AVOID", chance, f"Sicherheits-Score zu niedrig ({safe}/100)", extra
    else:
        signal = "NEUTRAL"

    notes: List[str] = []

    def limit(maximum: str, note: str) -> None:
        nonlocal signal
        capped = _cap(signal, maximum)
        if capped != signal:
            signal = capped
            notes.append(note)

    dangers = safety.by_level("danger")
    if dangers:
        limit("WATCH", f"kein Kaufsignal wegen ⛔: {dangers[0].text}")
    if m.change("h1") >= s["overheated_h1_pct"]:
        extra.append(f"Überhitzt: {m.change('h1'):+.0f} % in 1h – Gefahr, das Top zu kaufen")
        limit("WATCH", "überhitzt – auf Rücksetzer/Konsolidierung warten")
    if m.change("h1") <= 0 or parts.get("kaufdruck", 0) < 0.4:
        limit("WATCH", "Kurs oder Kaufdruck der letzten Stunde nicht positiv")
    if m.change("m5") <= s["dumping_m5_pct"]:
        extra.append(f"Wird gerade abverkauft ({m.change('m5'):+.0f} % in 5 min)")
        before = signal
        signal = _down(signal)
        if signal != before:
            notes.append("eine Stufe abgewertet (Dump läuft)")
    age = m.age_minutes
    if age is not None and age < cfg["safety"]["young_minutes"]:
        limit("BUY", "sehr jung – höchstens normales Kaufsignal")
    if safety.partial:
        limit("WATCH", "nur Teil-Prüfung möglich")
    return signal, chance, "; ".join(notes), extra


def evaluate(m: Market, safety: Optional[SafetyReport], cfg: Dict[str, Any]) -> Evaluation:
    mom, parts, reasons, cautions = momentum(m)
    signal, chance, note, extra = decide(m, mom, parts, safety, cfg)
    return Evaluation(market=m, momentum=mom, momentum_parts=parts, reasons=reasons,
                      cautions=cautions + extra, safety=safety, chance=chance, signal=signal, signal_note=note)
