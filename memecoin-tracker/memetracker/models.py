"""Datenstrukturen."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .config import CHAINS

TIMEFRAMES = ("m5", "h1", "h6", "h24")

# Reihenfolge = Rang (höher = besser)
SIGNAL_ORDER = ["AVOID", "UNCHECKED", "NEUTRAL", "WATCH", "BUY", "STRONG_BUY"]
SIGNAL_LABELS = {
    "STRONG_BUY": "STARKES KAUFSIGNAL",
    "BUY": "KAUFSIGNAL",
    "WATCH": "BEOBACHTEN",
    "NEUTRAL": "NEUTRAL",
    "UNCHECKED": "UNGEPRÜFT",
    "AVOID": "MEIDEN",
}
SIGNAL_EMOJI = {
    "STRONG_BUY": "🟢🟢",
    "BUY": "🟢",
    "WATCH": "🟡",
    "NEUTRAL": "⚪",
    "UNCHECKED": "⚫",
    "AVOID": "🔴",
}


def signal_rank(signal: str) -> int:
    return SIGNAL_ORDER.index(signal) if signal in SIGNAL_ORDER else 0


@dataclass
class Market:
    """Marktdaten des liquidesten Pools eines Tokens."""

    chain: str
    address: str
    symbol: str
    name: str
    pair_address: str = ""
    dex: str = ""
    url: str = ""
    quote_symbol: str = ""
    price_usd: Optional[float] = None
    mcap: Optional[float] = None
    fdv: Optional[float] = None
    liquidity_usd: Optional[float] = None
    created_at_ms: Optional[int] = None
    price_change: Dict[str, float] = field(default_factory=dict)
    volume: Dict[str, float] = field(default_factory=dict)
    buys: Dict[str, int] = field(default_factory=dict)
    sells: Dict[str, int] = field(default_factory=dict)
    # Einzigartige Käufer/Verkäufer (GeckoTerminal), robuster gegen Bot-Splitting
    buyers: Dict[str, int] = field(default_factory=dict)
    sellers: Dict[str, int] = field(default_factory=dict)
    websites: List[str] = field(default_factory=list)
    socials: List[Dict[str, str]] = field(default_factory=list)
    boosts: int = 0
    image_url: str = ""
    sources: List[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.chain}:{self.address}"

    @property
    def age_minutes(self) -> Optional[float]:
        if not self.created_at_ms:
            return None
        return max(0.0, (time.time() * 1000 - self.created_at_ms) / 60000.0)

    @property
    def market_cap(self) -> Optional[float]:
        return self.mcap or self.fdv

    @property
    def is_bonding_curve(self) -> bool:
        return self.dex in ("pumpfun", "pump.fun", "moonshot", "letsbonk", "bonkfun") and not self.liquidity_usd

    def change(self, tf: str) -> float:
        return float(self.price_change.get(tf) or 0.0)

    def vol(self, tf: str) -> float:
        return float(self.volume.get(tf) or 0.0)

    def txns(self, tf: str) -> int:
        return int(self.buys.get(tf) or 0) + int(self.sells.get(tf) or 0)

    def social_types(self) -> List[str]:
        return sorted({(s.get("type") or "").lower() for s in self.socials if s.get("type")})


@dataclass
class Flag:
    """Ein Prüfpunkt. level: ok | info | warn | danger | fatal"""

    level: str
    code: str
    text: str
    penalty: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {"level": self.level, "code": self.code, "text": self.text, "penalty": self.penalty}


@dataclass
class SafetyReport:
    checked: bool = False           # wurden Contract-/Holder-Daten wirklich geprüft?
    partial: bool = False           # nur teilweise (z. B. Holder-Verteilung fehlt)
    flags: List[Flag] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)
    links: Dict[str, str] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)

    def add(self, level: str, code: str, text: str, penalty: int = 0) -> None:
        if any(f.code == code for f in self.flags):
            return
        self.flags.append(Flag(level, code, text, penalty))

    @property
    def fatal(self) -> bool:
        return any(f.level == "fatal" for f in self.flags)

    @property
    def score(self) -> int:
        if self.fatal:
            return 0
        return max(0, 100 - sum(f.penalty for f in self.flags))

    def by_level(self, *levels: str) -> List[Flag]:
        return [f for f in self.flags if f.level in levels]


@dataclass
class Evaluation:
    market: Market
    momentum: int = 0
    momentum_parts: Dict[str, float] = field(default_factory=dict)
    reasons: List[str] = field(default_factory=list)     # was für den Token spricht
    cautions: List[str] = field(default_factory=list)    # Markt-Warnungen (überhitzt, Dump …)
    safety: Optional[SafetyReport] = None
    chance: int = 0
    signal: str = "NEUTRAL"
    signal_note: str = ""
    attention: int = 0
    attention_facts: Dict[str, Any] = field(default_factory=dict)
    checklist: List[Dict[str, Any]] = field(default_factory=list)
    news: Optional[Dict[str, Any]] = None   # passendes News-Thema (siehe news.py), nur Indikator
    smart_money: Optional[Dict[str, Any]] = None  # Smart-Money-Käufer (siehe wallets.py), nur Indikator
    risk: Optional[Dict[str, Any]] = None   # Risiko-Ampel: niedrig / mittel / hoch (siehe scoring.risk_rating)

    @property
    def safety_score(self) -> Optional[int]:
        return self.safety.score if self.safety else None

    def to_dict(self) -> Dict[str, Any]:
        m = self.market
        s = self.safety
        return {
            "signal": self.signal,
            "signal_label": SIGNAL_LABELS.get(self.signal, self.signal),
            "signal_note": self.signal_note,
            "news": self.news,
            "smart_money": self.smart_money,
            "risk": self.risk,
            "chance": self.chance,
            "momentum": self.momentum,
            "safety": s.score if s else None,
            "attention": self.attention,
            "attention_facts": self.attention_facts,
            "holders": self.attention_facts.get("holders"),
            "checklist": self.checklist,
            "chain": m.chain,
            "address": m.address,
            "symbol": m.symbol,
            "name": m.name,
            "dex": m.dex,
            "pair_address": m.pair_address,
            "url": m.url,
            "price_usd": m.price_usd,
            "market_cap": m.market_cap,
            "liquidity_usd": m.liquidity_usd,
            "age_minutes": round(m.age_minutes, 1) if m.age_minutes is not None else None,
            "price_change": m.price_change,
            "volume": m.volume,
            "buys": m.buys,
            "sells": m.sells,
            "buyers": m.buyers,
            "sellers": m.sellers,
            "reasons": self.reasons,
            "cautions": self.cautions,
            "momentum_parts": self.momentum_parts,
            "safety_flags": [f.to_dict() for f in s.flags] if s else [],
            "safety_details": s.details if s else {},
            "safety_links": s.links if s else {},
            "safety_errors": s.errors if s else [],
            "sources": m.sources,
            "chain_label": CHAINS.get(m.chain, {}).get("label", m.chain),
            "quote_symbol": m.quote_symbol,
            "image_url": m.image_url if m.image_url.startswith("https://") else "",
            "websites": [w for w in m.websites if w.startswith("https://")],
            "socials": [s_ for s_ in m.socials if (s_.get("url") or "").startswith("https://")],
            "boosts": m.boosts,
        }
