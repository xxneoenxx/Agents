"""Scan-Pipeline: Entdecken -> Marktdaten -> Vorfilter -> Momentum -> Sicherheit -> Signal."""
from __future__ import annotations

import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import CHAINS
from .http import HttpClient
from .models import Evaluation, Market, signal_rank
from .safety import assess
from .scoring import evaluate, market_regime, momentum
from .sources import DexScreener, GeckoTerminal, GoPlus, Honeypot, RugCheck, is_excluded, norm_address

FILTER_LABELS = {
    "excluded": "Stablecoin/Major/Aktien-Token",
    "bonding_curve": "noch auf Bonding-Curve",
    "liquidity": "zu wenig Liquidität",
    "mcap": "Market Cap außerhalb des Bereichs",
    "too_young": "zu jung",
    "too_old": "zu alt",
    "volume": "zu wenig Volumen (1h)",
    "txns": "zu wenige Trades (1h)",
}


@dataclass
class ScanResult:
    evaluations: List[Evaluation] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)
    started_at: float = field(default_factory=time.time)
    # Für den Papiertest: auch die im Vorfilter aussortierten Coins (Market, Grund)
    rejected: List[Tuple[Market, str]] = field(default_factory=list)
    # Marktampel dieses Scans (Median-Trend der etablierten Coins)
    regime: Dict[str, Any] = field(default_factory=dict)


def prefilter(m: Market, f: Dict[str, Any]) -> Optional[str]:
    """Gibt den Ausschlussgrund zurück oder None, wenn der Token weiter geprüft wird."""
    if is_excluded(m.chain, m.address, m.symbol, m.name):
        return "excluded"
    if m.is_bonding_curve:
        if not f["include_bonding_curve"]:
            return "bonding_curve"
    elif (m.liquidity_usd or 0) < f["min_liquidity_usd"]:
        return "liquidity"
    mc = m.market_cap or 0
    if mc < f["min_mcap_usd"] or mc > f["max_mcap_usd"]:
        return "mcap"
    age = m.age_minutes
    if age is not None:
        if age < f["min_age_minutes"]:
            return "too_young"
        if f["max_age_hours"] and age > f["max_age_hours"] * 60:
            return "too_old"
    if m.vol("h1") < f["min_volume_h1_usd"]:
        return "volume"
    if m.txns("h1") < f["min_txns_h1"]:
        return "txns"
    return None


def sort_key(ev: Evaluation) -> Tuple[int, int, int]:
    return (signal_rank(ev.signal), ev.chance, ev.momentum)


def _source_of(error: str) -> str:
    e = error.lower()
    for key, name in (("rugcheck", "RugCheck"), ("goplus", "GoPlus"), ("honeypot", "Honeypot.is"),
                      ("geckoterminal", "GeckoTerminal"), ("dexscreener", "DexScreener")):
        if key in e:
            return name
    return "andere Quelle"


def data_quality(deep: List[Market], reports: List[Any]) -> Dict[str, Any]:
    """Wie vollständig waren die Daten der tief geprüften Coins in diesem Scan?

    Fällt eine Prüfquelle aus (z. B. RugCheck), bekommen die Coins „ungeprüft“ und nie ein Kaufsignal; fehlen die
    Käuferzahlen von GeckoTerminal, wird geschätzt. Bisher war das nur am einzelnen Coin zu sehen; ``warning`` fasst
    es für die Statuszeile zusammen (leer, wenn alles da war)."""
    n = len(deep)
    errors: Counter = Counter()
    for rep in reports:
        for src in {_source_of(str(e)) for e in (getattr(rep, "errors", None) or [])}:
            errors[src] += 1
    unchecked = sum(1 for rep in reports if not getattr(rep, "checked", False))
    partial = sum(1 for rep in reports if getattr(rep, "partial", False))
    estimated = sum(1 for mk in deep if not ((mk.buyers or {}).get("h1") or (mk.sellers or {}).get("h1")))
    parts = []
    if unchecked:
        parts.append(f"{unchecked} von {n} Coins ohne Sicherheitsdaten")
    for src, k in errors.most_common():
        if k >= max(2, n // 4):
            parts.append(f"{src} bei {k} von {n} Prüfungen nicht erreichbar")
    if n and estimated >= max(3, n // 2):
        parts.append(f"Käuferzahlen bei {estimated} von {n} Coins nur geschätzt (GeckoTerminal)")
    return {"checked": n, "unchecked": unchecked, "partial": partial, "source_errors": dict(errors),
            "buyers_estimated": estimated, "warning": " · ".join(parts)}


class Scanner:
    def __init__(self, cfg: Dict[str, Any], http: Optional[HttpClient] = None) -> None:
        self.cfg = cfg
        self.http = http or HttpClient()
        self.dex = DexScreener(self.http)
        self.gecko = GeckoTerminal(self.http)
        self.clients = {
            "rugcheck": RugCheck(self.http),
            "goplus": GoPlus(self.http),
            "honeypot": Honeypot(self.http),
        }

    # -- Schritt 1: Kandidaten sammeln ------------------------------------
    def discover(self) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
        chains = self.cfg["chains"]
        # Die drei Quellen laufen über verschiedene Server -> gleichzeitig abfragen
        with ThreadPoolExecutor(max_workers=3) as pool:
            dex_job = pool.submit(self.dex.discover, chains)
            gt_job = pool.submit(self.gecko.discover, chains, self.cfg.get("gecko_new_pool_chains", ["solana"]))
            rc_job = pool.submit(self.clients["rugcheck"].discover) if "solana" in chains else None
            found = dex_job.result()
            gt_found, pool_stats = gt_job.result()
            found += gt_found
            if rc_job:
                found += rc_job.result()

        candidates: Dict[str, Dict[str, Any]] = {}
        for chain, address, source in found:
            if is_excluded(chain, address):
                continue
            key = f"{chain}:{norm_address(chain, address)}"
            entry = candidates.setdefault(key, {"chain": chain, "address": address, "sources": set()})
            entry["sources"].add(source)
        return candidates, pool_stats

    # -- Schritt 2: Marktdaten -------------------------------------------
    def load_markets(self, candidates: Dict[str, Dict[str, Any]],
                     pool_stats: Dict[str, Dict[str, Any]]) -> List[Market]:
        by_chain: Dict[str, List[str]] = {}
        for entry in candidates.values():
            by_chain.setdefault(entry["chain"], []).append(entry["address"])
        markets: List[Market] = []
        for chain, addresses in by_chain.items():
            for norm, market in self.dex.best_markets(chain, addresses).items():
                entry = candidates.get(f"{chain}:{norm}")
                if entry:
                    market.sources = sorted(entry["sources"])
                stats = pool_stats.get(f"{chain}:{norm_address(chain, market.pair_address)}")
                if stats:
                    market.buyers, market.sellers = stats["buyers"], stats["sellers"]
                markets.append(market)
        return markets

    # -- Gesamter Scan ---------------------------------------------------
    def scan(self, progress: Optional[Callable[[str], None]] = None) -> ScanResult:
        say = progress or (lambda _msg: None)
        result = ScanResult()
        say("Suche Kandidaten (DexScreener, GeckoTerminal, RugCheck) …")
        candidates, pool_stats = self.discover()
        say(f"{len(candidates)} Kandidaten gefunden – lade Marktdaten …")
        markets = self.load_markets(candidates, pool_stats)

        rejected: Counter = Counter()
        passed: List[Market] = []
        for m in markets:
            reason = prefilter(m, self.cfg["filters"])
            if reason:
                rejected[reason] += 1
                result.rejected.append((m, reason))
            else:
                passed.append(m)
        # Marktampel aus allen etablierten Coins dieses Scans (vor dem Vorfilter, ohne Stables/Majors)
        excluded = {id(m) for m, r in result.rejected if r == "excluded"}
        regime = result.regime = market_regime([m for m in markets if id(m) not in excluded], self.cfg)

        # Einzigartige Käufer nachladen (robuster als die reine Trade-Anzahl, die Bots aufblähen)
        missing: Dict[str, List[Market]] = {}
        for m in passed:
            if not (m.buyers.get("h1") or m.sellers.get("h1")):
                missing.setdefault(m.chain, []).append(m)
        for chain, items in missing.items():
            stats = self.gecko.pool_stats(chain, [mk.pair_address for mk in items])
            for mk in items:
                st = stats.get(norm_address(chain, mk.pair_address))
                if st:
                    mk.buyers, mk.sellers = st["buyers"], st["sellers"]

        # Momentum zuerst (billig), dann nur die besten tief prüfen (teuer)
        ranked = sorted(passed, key=lambda mk: momentum(mk)[0], reverse=True)
        deep = ranked[: self.cfg["max_safety_checks"]]
        say(f"{len(passed)} Tokens nach Vorfilter – Sicherheits-Check für die Top {len(deep)} …")
        with ThreadPoolExecutor(max_workers=4) as pool:
            reports = list(pool.map(lambda mk: assess(mk, self.clients, self.cfg), deep))

        quality = data_quality(deep, reports)
        if quality["warning"]:
            say(f"Datenlage: {quality['warning']}")
        evaluations = [evaluate(mk, rep, self.cfg, regime) for mk, rep in zip(deep, reports)]
        evaluations += [evaluate(mk, None, self.cfg, regime) for mk in ranked[len(deep):]]
        evaluations.sort(key=sort_key, reverse=True)

        result.evaluations = evaluations
        result.stats = {
            "candidates": len(candidates),
            "with_market_data": len(markets),
            "passed_filter": len(passed),
            "safety_checked": len(deep),
            "rejected": {FILTER_LABELS.get(k, k): v for k, v in rejected.most_common()},
            "signals": dict(Counter(ev.signal for ev in evaluations)),
            "duration_s": round(time.time() - result.started_at, 1),
            "data_quality": quality,
            "chains": [CHAINS[c]["label"] for c in self.cfg["chains"]],
            "market": regime,
            "plan": self.cfg.get("trade_plan", {}),
        }
        return result

    # -- Einzelner Token -------------------------------------------------
    def find_market(self, address: str, chain: Optional[str] = None) -> Optional[Market]:
        address = address.strip()
        if chain:
            chains = [chain]
        elif address.startswith("0x"):
            chains = [c for c, v in CHAINS.items() if v["kind"] == "evm"]
            chains.sort(key=lambda c: (c not in self.cfg["chains"], self.cfg["chains"].index(c)
                                       if c in self.cfg["chains"] else 99))
        else:
            chains = ["solana"]
        for c in chains:
            found = self.dex.best_markets(c, [address])
            if found:
                return next(iter(found.values()))
        return None

    def check(self, address: str, chain: Optional[str] = None) -> Optional[Evaluation]:
        market = self.find_market(address, chain)
        if market is None:
            return None
        stats = self.gecko.pool_stats(market.chain, [market.pair_address]).get(
            norm_address(market.chain, market.pair_address))
        if stats:
            market.buyers, market.sellers = stats["buyers"], stats["sellers"]
        report = assess(market, self.clients, self.cfg)
        return evaluate(market, report, self.cfg)
