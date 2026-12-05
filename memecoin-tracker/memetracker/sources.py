"""Clients für die öffentlichen Datenquellen (alle ohne API-Key nutzbar).

- DexScreener:   Entdeckung (Boosts, Profile, Community-Takeovers) + Marktdaten
- GeckoTerminal: Entdeckung (Trending / neue Pools je Chain) + einzigartige Käufer/Verkäufer
- RugCheck:      Solana-Sicherheitsbericht (Authorities, LP-Lock, Holder, Insider)
- GoPlus:        Contract-Sicherheit (EVM und Solana)
- Honeypot.is:   Kauf/Verkauf-Simulation auf EVM-Chains (Honeypot, echte Steuern)
"""
from __future__ import annotations

import re
import time
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .config import CHAINS
from .http import HttpClient, HttpError
from .models import TIMEFRAMES, Market

DEX = "https://api.dexscreener.com"
GECKO = "https://api.geckoterminal.com/api/v2"
RUGCHECK = "https://api.rugcheck.xyz/v1"
GOPLUS = "https://api.gopluslabs.io/api/v1"
HONEYPOT = "https://api.honeypot.is/v2"

# Stablecoins, Wrapped-Coins und Majors sind keine Meme-Coins -> nie als Kandidat
EXCLUDED_SYMBOLS = {
    "USDC", "USDT", "DAI", "USDE", "USDS", "PYUSD", "FDUSD", "USD1", "TUSD", "EURC", "USDBC", "USDB",
    "WETH", "ETH", "WBTC", "CBBTC", "BTCB", "SOL", "WSOL", "BNB", "WBNB", "MON", "WMON",
    "JITOSOL", "MSOL", "BSOL", "JUPSOL", "CBETH", "WSTETH", "STETH", "RETH",
}
EXCLUDED_ADDRESSES = {
    "So11111111111111111111111111111111111111112",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    "0x4200000000000000000000000000000000000006",
    "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
    "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    "0x55d398326f99059ff775485246999027b3197955",
    "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d",
    "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
}


def norm_address(chain: str, address: str) -> str:
    """EVM-Adressen sind case-insensitiv, Solana-Adressen nicht."""
    if CHAINS.get(chain, {}).get("kind") == "evm":
        return address.lower()
    return address


# Tokenisierte Aktien (xStocks & Co., z. B. NVDAc, AAPLx, wANTx) sind keine Meme-Coins
STOCK_SYMBOL = re.compile(r"w?[A-Z]{1,6}[cx]")
STOCK_NAME = re.compile(r"\b(inc\.?|corp\.?|corporation|xstock|tokeni[sz]ed|holdings)\b", re.I)


def is_excluded(chain: str, address: str, symbol: str = "", name: str = "") -> bool:
    return (norm_address(chain, address) in {norm_address(chain, a) for a in EXCLUDED_ADDRESSES}
            or (symbol or "").upper() in EXCLUDED_SYMBOLS
            or bool(symbol and STOCK_SYMBOL.fullmatch(symbol))
            or bool(name and STOCK_NAME.search(name)))


def _f(value: Any) -> Optional[float]:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _chunks(items: List[str], size: int) -> Iterable[List[str]]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


# ---------------------------------------------------------------------------
# DexScreener
# ---------------------------------------------------------------------------
class DexScreener:
    def __init__(self, http: HttpClient) -> None:
        self.http = http
        self._chain_by_dex = {v["dexscreener"]: k for k, v in CHAINS.items()}

    def discover(self, chains: List[str]) -> List[Tuple[str, str, str]]:
        """(chain, token_address, quelle) aus Boosts, Profilen und Community-Takeovers."""
        wanted = {CHAINS[c]["dexscreener"]: c for c in chains}
        feeds = [
            ("/token-boosts/latest/v1", "dex-boost"),
            ("/token-boosts/top/v1", "dex-top-boost"),
            ("/token-profiles/latest/v1", "dex-profil"),
            ("/community-takeovers/latest/v1", "dex-cto"),
        ]
        found: List[Tuple[str, str, str]] = []
        for path, tag in feeds:
            try:
                data = self.http.get_json(DEX + path) or []
            except HttpError:
                continue
            for item in data if isinstance(data, list) else []:
                chain = wanted.get(item.get("chainId", ""))
                addr = item.get("tokenAddress")
                if chain and addr:
                    found.append((chain, addr, tag))
        return found

    def pairs_for_tokens(self, chain: str, addresses: List[str]) -> List[Dict[str, Any]]:
        dex_chain = CHAINS[chain]["dexscreener"]
        pairs: List[Dict[str, Any]] = []
        for chunk in _chunks(list(dict.fromkeys(addresses)), 30):
            try:
                data = self.http.get_json(f"{DEX}/tokens/v1/{dex_chain}/{','.join(chunk)}", ttl=20)
            except HttpError:
                continue
            if isinstance(data, list):
                pairs.extend(data)
        return pairs

    def best_markets(self, chain: str, addresses: List[str]) -> Dict[str, Market]:
        """Pro Token den liquidesten Pool als Market zurückgeben (Key = normierte Adresse)."""
        wanted = {norm_address(chain, a) for a in addresses}
        best: Dict[str, Dict[str, Any]] = {}
        oldest: Dict[str, int] = {}
        for pair in self.pairs_for_tokens(chain, addresses):
            base = pair.get("baseToken") or {}
            key = norm_address(chain, base.get("address", ""))
            if key not in wanted:
                continue  # Token ist in diesem Pool nur Quote-Token
            created = pair.get("pairCreatedAt")
            if created and (key not in oldest or created < oldest[key]):
                oldest[key] = created
            current = best.get(key)
            if current is None or _pair_rank(pair) > _pair_rank(current):
                best[key] = pair
        markets = {k: market_from_dexscreener(chain, p) for k, p in best.items()}
        # Alter des Tokens = ältester Pool (ein alter Coin mit neuem Pool ist nicht "jung")
        for k, m in markets.items():
            if k in oldest:
                m.created_at_ms = oldest[k]
        return markets


def _pair_rank(pair: Dict[str, Any]) -> Tuple[float, float]:
    liq = _f((pair.get("liquidity") or {}).get("usd")) or 0.0
    vol = _f((pair.get("volume") or {}).get("h24")) or 0.0
    return (liq, vol)


_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def clean_text(value: Any, max_len: int = 60) -> str:
    """Token-Namen kommen von beliebigen Erstellern: Steuerzeichen (z. B. Terminal-Escapes) entfernen."""
    return _CONTROL.sub("", str(value or ""))[:max_len].strip()


def market_from_dexscreener(chain: str, pair: Dict[str, Any]) -> Market:
    base = pair.get("baseToken") or {}
    info = pair.get("info") or {}
    txns = pair.get("txns") or {}
    return Market(
        chain=chain,
        address=base.get("address", ""),
        symbol=clean_text(base.get("symbol"), 24) or "?",
        name=clean_text(base.get("name")),
        pair_address=pair.get("pairAddress", ""),
        dex=clean_text(pair.get("dexId"), 40),
        url=pair.get("url", ""),
        quote_symbol=clean_text((pair.get("quoteToken") or {}).get("symbol"), 24),
        price_usd=_f(pair.get("priceUsd")),
        mcap=_f(pair.get("marketCap")),
        fdv=_f(pair.get("fdv")),
        liquidity_usd=_f((pair.get("liquidity") or {}).get("usd")),
        created_at_ms=pair.get("pairCreatedAt"),
        price_change={tf: _f((pair.get("priceChange") or {}).get(tf)) or 0.0 for tf in TIMEFRAMES},
        volume={tf: _f((pair.get("volume") or {}).get(tf)) or 0.0 for tf in TIMEFRAMES},
        buys={tf: int((txns.get(tf) or {}).get("buys") or 0) for tf in TIMEFRAMES},
        sells={tf: int((txns.get(tf) or {}).get("sells") or 0) for tf in TIMEFRAMES},
        websites=[w.get("url", "") for w in info.get("websites") or [] if w.get("url")],
        socials=[{"type": s.get("type", ""), "url": s.get("url", "")} for s in info.get("socials") or []],
        boosts=int((pair.get("boosts") or {}).get("active") or 0),
        image_url=info.get("imageUrl", ""),
    )


# ---------------------------------------------------------------------------
# GeckoTerminal
# ---------------------------------------------------------------------------
class GeckoTerminal:
    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def discover(self, chains: List[str], new_pool_chains: Iterable[str] = ("solana",)
                 ) -> Tuple[List[Tuple[str, str, str]], Dict[str, Dict[str, Any]]]:
        """Liefert Kandidaten + Trader-Statistik je Pool (Key = chain:pool_address)."""
        new_pool_chains = set(new_pool_chains)
        found: List[Tuple[str, str, str]] = []
        pool_stats: Dict[str, Dict[str, Any]] = {}
        for chain in chains:
            network = CHAINS[chain].get("gecko")
            if not network:
                continue
            kinds = [("trending_pools", "gt-trending")]
            if chain in new_pool_chains:  # neue Pools sind auf EVM-Chains fast nur leere Pools
                kinds.append(("new_pools", "gt-neu"))
            for kind, tag in kinds:
                try:
                    data = self.http.get_json(f"{GECKO}/networks/{network}/{kind}", ttl=45)
                except HttpError:
                    continue
                for pool in (data or {}).get("data") or []:
                    parsed = parse_gecko_pool(chain, network, pool)
                    if not parsed:
                        continue
                    token, pool_addr, stats = parsed
                    found.append((chain, token, tag))
                    pool_stats[f"{chain}:{norm_address(chain, pool_addr)}"] = stats
        return found, pool_stats


    def pool_stats(self, chain: str, pool_addresses: List[str]) -> Dict[str, Dict[str, Any]]:
        """Einzigartige Käufer/Verkäufer für bis zu 30 Pools pro Aufruf (Key = normierte Pool-Adresse)."""
        network = CHAINS[chain].get("gecko")
        out: Dict[str, Dict[str, Any]] = {}
        if not network:
            return out
        for chunk in _chunks(list(dict.fromkeys(a for a in pool_addresses if a)), 30):
            try:
                data = self.http.get_json(f"{GECKO}/networks/{network}/pools/multi/{','.join(chunk)}", ttl=45)
            except HttpError:
                continue
            for pool in (data or {}).get("data") or []:
                parsed = parse_gecko_pool(chain, network, pool)
                if parsed:
                    out[norm_address(chain, parsed[1])] = parsed[2]
        return out


    def ohlcv_minute(self, chain: str, pool_address: str, before_ts: float, limit: int = 20) -> List[List[float]]:
        """Minutenkerzen [Zeit, Eröffnung, Hoch, Tief, Schluss, Volumen] eines Pools bis ``before_ts`` (älteste zuerst)."""
        network = CHAINS.get(chain, {}).get("gecko")
        if not network or not pool_address:
            return []
        data = self.http.get_json(f"{GECKO}/networks/{network}/pools/{pool_address}/ohlcv/minute",
                                  {"aggregate": 1, "before_timestamp": int(before_ts), "limit": limit, "currency": "usd"},
                                  ttl=600)
        rows = (((data or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
        out = []
        for row in rows:
            vals = [_f(x) for x in row[:6]]
            if len(vals) == 6 and all(v is not None for v in vals[:5]):
                out.append(vals)
        return sorted(out)


def parse_gecko_pool(chain: str, network: str, pool: Dict[str, Any]) -> Optional[Tuple[str, str, Dict[str, Any]]]:
    attrs = pool.get("attributes") or {}
    rel = ((pool.get("relationships") or {}).get("base_token") or {}).get("data") or {}
    token_id = rel.get("id", "")
    prefix = f"{network}_"
    if not token_id.startswith(prefix):
        return None
    token = token_id[len(prefix):]
    txs = attrs.get("transactions") or {}
    stats = {
        "buyers": {tf: int((txs.get(tf) or {}).get("buyers") or 0) for tf in TIMEFRAMES if tf in txs},
        "sellers": {tf: int((txs.get(tf) or {}).get("sellers") or 0) for tf in TIMEFRAMES if tf in txs},
    }
    return token, attrs.get("address", ""), stats


# ---------------------------------------------------------------------------
# RugCheck (Solana)
# ---------------------------------------------------------------------------
class RugCheck:
    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def report(self, mint: str) -> Dict[str, Any]:
        return self.http.get_json(f"{RUGCHECK}/tokens/{mint}/report", ttl=300) or {}

    def discover(self) -> List[Tuple[str, str, str]]:
        found: List[Tuple[str, str, str]] = []
        for path, tag in (("/stats/trending", "rc-trending"), ("/stats/recent", "rc-meistgesehen")):
            try:
                data = self.http.get_json(RUGCHECK + path, ttl=60) or []
            except HttpError:
                continue
            for item in data if isinstance(data, list) else []:
                mint = item.get("mint")
                if mint:
                    found.append(("solana", mint, tag))
        return found


# ---------------------------------------------------------------------------
# GoPlus
# ---------------------------------------------------------------------------
class GoPlus:
    def __init__(self, http: HttpClient) -> None:
        self.http = http

    def token_security(self, chain: str, address: str) -> Dict[str, Any]:
        if CHAINS[chain]["kind"] == "solana":
            url = f"{GOPLUS}/solana/token_security"
        else:
            url = f"{GOPLUS}/token_security/{CHAINS[chain]['evm_id']}"
        data = self.http.get_json(url, {"contract_addresses": address}, ttl=600) or {}
        result = data.get("result") or {}
        if not result:
            raise HttpError(f"GoPlus: keine Daten ({data.get('message', 'leer')})")
        # Schlüssel kann klein geschrieben zurückkommen
        for key, value in result.items():
            if key.lower() == address.lower():
                return value
        return next(iter(result.values()))


# ---------------------------------------------------------------------------
# Honeypot.is (EVM)
# ---------------------------------------------------------------------------
class PoolUnknown(HttpError):
    """Honeypot.is kennt keinen Pool des Tokens (z. B. Uniswap V4 oder Pancake Infinity): keine Störung der Quelle."""


class Honeypot:
    UNKNOWN_TTL = 30 * 60   # "pair not found" so lange merken, statt bei jedem Scan zweimal vergeblich zu fragen

    def __init__(self, http: HttpClient) -> None:
        self.http = http
        self._unknown: Dict[Tuple[str, str], float] = {}

    def check(self, chain: str, address: str, pair: str = "", now: Optional[float] = None) -> Dict[str, Any]:
        now = time.time() if now is None else now
        key = (chain, address.lower())
        if self._unknown.get(key, 0) > now:
            raise PoolUnknown("Honeypot.is kennt den Pool nicht (z. B. Uniswap V4 / Pancake Infinity)", status=404)
        params = {"address": address, "chainID": CHAINS[chain]["evm_id"]}
        # Erst mit dem konkreten Pool simulieren; kennt Honeypot.is den Pool nicht (z. B. Aerodrome Slipstream -> 404),
        # wählt es ohne pair selbst einen. 32-Byte-Pool-IDs (Uniswap V4, Pancake Infinity) kennt es nie.
        if pair and len(pair) == 42:
            try:
                return self.http.get_json(f"{HONEYPOT}/IsHoneypot", {**params, "pair": pair}, ttl=300) or {}
            except HttpError:
                pass
        try:
            return self.http.get_json(f"{HONEYPOT}/IsHoneypot", params, ttl=300) or {}
        except HttpError as exc:
            if exc.status != 404:
                raise
            if len(self._unknown) > 5000:
                self._unknown = {k: t for k, t in self._unknown.items() if t > now}
            self._unknown[key] = now + self.UNKNOWN_TTL
            raise PoolUnknown("Honeypot.is kennt den Pool nicht (z. B. Uniswap V4 / Pancake Infinity)",
                              status=404) from exc
