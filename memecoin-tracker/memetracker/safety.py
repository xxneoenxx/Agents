"""Sicherheitsprüfung: Ist der Token technisch sicher handelbar?

Jeder Prüfpunkt wird als ``Flag`` gespeichert:
  fatal  -> Ausschluss (Signal "MEIDEN"), egal wie gut der Chart aussieht
  danger -> hoher Punktabzug
  warn   -> kleiner Punktabzug
  ok     -> bestandener Check (wird als ✅ angezeigt)
Der Sicherheits-Score ist 100 minus Summe der Abzüge (bei fatal immer 0).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .config import CHAINS
from .http import HttpError
from .models import Market, SafetyReport

DEAD_ADDRESSES = {
    "",
    "0x0000000000000000000000000000000000000000",
    "0x000000000000000000000000000000000000dead",
    "0xdead000000000000000042069420694206942069",
    "11111111111111111111111111111111",
}
CONCENTRATED_MARKETS = ("dlmm", "clmm", "whirlpool", "damm", "concentrated")
BONDING_MARKETS = ("pump_fun", "pumpfun", "moonshot", "launchlab", "bonk")
HONEYPOT_SLUG = {"ethereum": "ethereum", "bsc": "bsc", "base": "base"}


def _pct(x: Optional[float]) -> str:
    return "?" if x is None else f"{x:.1f} %"


def _num(value: Any) -> Optional[float]:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _is_set(authority: Any) -> bool:
    return bool(authority) and str(authority) not in DEAD_ADDRESSES


# ---------------------------------------------------------------------------
# Marktbasierte Checks (alle Chains)
# ---------------------------------------------------------------------------
def evaluate_market(m: Market, rep: SafetyReport, cfg: Dict[str, Any]) -> None:
    liq = m.liquidity_usd
    mc = m.market_cap
    if m.is_bonding_curve:
        rep.add("warn", "BONDING", "Noch auf der Bonding-Curve (pump.fun o. ä.) – sehr früh, extrem volatil", 10)
    elif liq is None:
        rep.add("warn", "LIQ_UNKNOWN", "Liquidität unbekannt", 10)
    elif liq < cfg["thin_liquidity_usd"]:
        rep.add("warn", "THIN_LIQ", f"Dünne Liquidität (${liq:,.0f}) – hohe Slippage, leicht zu manipulieren", 10)

    if liq and mc:
        ratio = liq / mc
        rep.details["liq_mcap_ratio"] = round(ratio, 4)
        if ratio < cfg["min_liq_mcap_ratio"]:
            rep.add("warn", "LIQ_MCAP",
                    f"Liquidität nur {ratio * 100:.1f} % der Marktkapitalisierung – Verkäufe drücken den Kurs stark", 10)

    age = m.age_minutes
    if age is not None and age < cfg["young_minutes"]:
        rep.add("warn", "YOUNG", f"Sehr jung ({age:.0f} min) – in der ersten Stunde passieren die meisten Rugs", 10)

    if not m.websites and not m.socials:
        rep.add("warn", "NO_SOCIALS", "Keine Website/Socials auf DexScreener hinterlegt", 6)

    if liq and liq > 0 and m.vol("h24") / liq > cfg["wash_volume_liq_ratio"]:
        rep.add("warn", "WASH", f"24h-Volumen = {m.vol('h24') / liq:.0f}× Liquidität – möglicher Wash-Trading/Bot-Handel", 8)

    worst = min(m.change("h6"), m.change("h24"))
    if worst <= -60:
        rep.add("danger", "CRASHED", f"Kurs ist bereits um {worst:.0f} % eingebrochen – möglicher Rug/Dev-Dump", 25)


# ---------------------------------------------------------------------------
# Solana: RugCheck
# ---------------------------------------------------------------------------
RC_RISK_MAP = {
    "creator history of rugged tokens": ("danger", "CREATOR_RUGS", "Ersteller hat schon Tokens gerugged (RugCheck)", 35),
    "copycat token": ("warn", "COPYCAT", "Kopiert Name/Symbol eines bekannten Tokens", 10),
    "high holder correlation": ("warn", "HOLDER_CORR",
                                "Viele Top-Holder wurden aus derselben Quelle finanziert – mögliches Bundle", 15),
}
# Diese RugCheck-Risiken prüfen wir selbst genauer -> nicht doppelt zählen
RC_COVERED = ("freeze authority", "mint authority", "mutable metadata", "top 10 holder", "single holder",
              "lp unlocked", "low liquidity", "transfer fee", "permanent delegate", "low amount of lp providers")


def evaluate_rugcheck(r: Dict[str, Any], m: Market, rep: SafetyReport, cfg: Dict[str, Any]) -> None:
    token = r.get("token") or {}
    supply = _num(token.get("supply")) or 0.0

    if r.get("rugged"):
        rep.add("fatal", "RUGGED", "RugCheck markiert den Token als GERUGGT")

    # Authorities
    mint_auth = r.get("mintAuthority", token.get("mintAuthority"))
    freeze_auth = r.get("freezeAuthority", token.get("freezeAuthority"))
    if _is_set(mint_auth):
        rep.add("fatal", "MINT", "Mint-Authority aktiv – Entwickler kann unbegrenzt neue Tokens drucken")
    else:
        rep.add("ok", "MINT", "Mint-Authority deaktiviert")
    if _is_set(freeze_auth):
        rep.add("fatal", "FREEZE", "Freeze-Authority aktiv – deine Tokens können eingefroren werden (Honeypot)")
    else:
        rep.add("ok", "FREEZE", "Freeze-Authority deaktiviert")

    # Token-2022-Erweiterungen
    ext = r.get("token_extensions") or {}
    if ext.get("permanentDelegate"):
        rep.add("fatal", "PERM_DELEGATE", "Permanent Delegate – Dritte können Tokens aus deiner Wallet bewegen")
    if ext.get("nonTransferable"):
        rep.add("fatal", "NON_TRANSFER", "Token ist nicht übertragbar")
    hook = ext.get("transferHook")
    if hook and (not isinstance(hook, dict) or hook.get("programId")):
        rep.add("danger", "TRANSFER_HOOK", "Transfer-Hook aktiv – Verkäufe können blockiert werden", 25)
    if ext.get("pausableConfig"):
        rep.add("danger", "PAUSABLE", "Token-Handel kann pausiert werden", 25)
    das = ext.get("defaultAccountState")
    if das and "frozen" in str(das).lower():
        rep.add("fatal", "DEFAULT_FROZEN", "Neue Token-Konten sind standardmäßig eingefroren")

    fee = _num((r.get("transferFee") or {}).get("pct")) or 0.0
    # Token-2022-Transfergebühr: RugCheck meldet in "transferFee" teils 0 %, obwohl die Erweiterung eine Gebühr
    # festlegt (Papiertest 5.12.: BURN mit 500 Basispunkten = 5 % je Übertragung, also beim Kauf und beim Verkauf).
    # Maßgeblich ist der höhere Satz aus alter und neuer Gebührenstufe der Erweiterung.
    tfc = ext.get("transferFeeConfig") or {}
    if isinstance(tfc, dict):
        bps = [_num((tfc.get(k) or {}).get("transferFeeBasisPoints")) for k in ("olderTransferFee", "newerTransferFee")]
        bps = [b for b in bps if b is not None]
        if bps:
            fee = max(fee, max(bps) / 100)
    _tax_flags(rep, fee, fee, cfg)

    meta = r.get("tokenMeta") or {}
    if meta.get("mutable"):
        rep.add("warn", "MUTABLE", "Metadaten (Name/Bild) können noch geändert werden", 4)

    # Liquiditäts-Lock
    markets: List[Dict[str, Any]] = r.get("markets") or []
    _solana_lp(markets, m, rep, cfg)

    # Holder-Verteilung (ohne Pools und Locker)
    known = r.get("knownAccounts") or {}
    pool_accounts = set()
    for mk in markets:
        pool_accounts.update({mk.get("pubkey"), mk.get("liquidityA"), mk.get("liquidityB"),
                              (mk.get("liquidityAAccount") or {}).get("owner"),
                              (mk.get("liquidityBAccount") or {}).get("owner")})
    pool_accounts.update(a for a, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER"))
    pool_accounts.discard(None)
    holders = [h for h in r.get("topHolders") or []
               if h.get("address") not in pool_accounts and h.get("owner") not in pool_accounts]
    pcts = sorted((_num(h.get("pct")) or 0.0 for h in holders), reverse=True)
    _holder_flags(rep, pcts[0] if pcts else None, sum(pcts[:10]) if pcts else None, cfg, m.mcap or m.fdv)

    # Insider / Bundles
    insider_top = sum(_num(h.get("pct")) or 0.0 for h in r.get("topHolders") or [] if h.get("insider"))
    network_pct = 0.0
    if supply > 0:
        held = sum(_num(n.get("currentHolding", n.get("tokenAmount"))) or 0.0 for n in r.get("insiderNetworks") or [])
        network_pct = min(100.0, held / supply * 100)
    insider_pct = max(insider_top, network_pct)
    rep.details["insider_pct"] = round(insider_pct, 2)
    rep.details["insider_wallets"] = r.get("graphInsidersDetected") or 0
    if insider_pct >= cfg["danger_insider_pct"]:
        rep.add("danger", "INSIDERS",
                f"Insider-/Bundle-Netzwerke halten ca. {insider_pct:.0f} % – Gefahr eines koordinierten Dumps", 30)
    elif insider_pct >= cfg["danger_insider_pct"] / 2:
        rep.add("warn", "INSIDERS", f"Insider-/Bundle-Wallets halten ca. {insider_pct:.0f} %", 12)
    else:
        rep.add("ok", "INSIDERS", f"Keine auffälligen Insider-Netzwerke ({insider_pct:.0f} %)")

    # Creator
    creator_bal = _num(r.get("creatorBalance")) or 0.0
    creator_pct = creator_bal / supply * 100 if supply else 0.0
    rep.details["creator_pct"] = round(creator_pct, 2)
    if creator_pct >= 10:
        rep.add("danger", "CREATOR_BAG", f"Ersteller hält noch {creator_pct:.1f} % der Tokens", 20)
    elif creator_pct >= 5:
        rep.add("warn", "CREATOR_BAG", f"Ersteller hält noch {creator_pct:.1f} % der Tokens", 10)

    total_holders = r.get("totalHolders")
    # 0 heißt bei RugCheck meist „noch nicht erfasst“ -> unbekannt
    rep.details["holders"] = total_holders if isinstance(total_holders, int) and total_holders > 0 else None
    if rep.details["holders"] and rep.details["holders"] < cfg["min_holders"]:
        rep.add("warn", "FEW_HOLDERS", f"Nur {total_holders} Holder", 8)

    # Restliche RugCheck-Risiken
    for risk in r.get("risks") or []:
        name = (risk.get("name") or "").strip()
        lname = name.lower()
        if lname in RC_RISK_MAP:
            level, code, text, pen = RC_RISK_MAP[lname]
            rep.add(level, code, text, pen)
        elif any(c in lname for c in RC_COVERED):
            continue
        elif risk.get("level") == "danger":
            rep.add("danger", f"RC_{lname[:24]}", f"RugCheck: {name} – {risk.get('description', '')}".strip(" –"), 15)
        elif risk.get("level") == "warn":
            rep.add("warn", f"RC_{lname[:24]}", f"RugCheck: {name}", 5)

    rep.details["rugcheck_score"] = r.get("score_normalised")
    launchpad = (r.get("launchpad") or {}).get("name")
    if launchpad:
        rep.details["launchpad"] = launchpad


def _solana_lp(markets: List[Dict[str, Any]], m: Market, rep: SafetyReport, cfg: Dict[str, Any]) -> None:
    def mtype(mk: Dict[str, Any]) -> str:
        return (mk.get("marketType") or "").lower()

    if not markets:
        rep.add("warn", "LP", "Keine Pool-Daten bei RugCheck – LP-Lock unbekannt", 10)
        return
    classic = [mk for mk in markets if not any(c in mtype(mk) for c in CONCENTRATED_MARKETS)]
    if not classic:
        rep.add("warn", "LP", "Nur konzentrierte Liquiditäts-Pools (CLMM/DLMM) – LP-Lock nicht klassisch prüfbar", 8)
        return
    target = next((mk for mk in classic if mk.get("pubkey") == m.pair_address), None)
    if target is None:
        target = max(classic, key=lambda mk: _num((mk.get("lp") or {}).get("quoteUSD")) or 0.0)
    if any(b == mtype(target) for b in BONDING_MARKETS):
        rep.add("info", "LP", "Bonding-Curve: keine abziehbare LP, aber hohes Dev-/Sniper-Dump-Risiko")
        return
    pct = _num((target.get("lp") or {}).get("lpLockedPct"))
    rep.details["lp_locked_pct"] = None if pct is None else round(pct, 1)
    _lp_flags(rep, pct, cfg)


def _lp_flags(rep: SafetyReport, pct: Optional[float], cfg: Dict[str, Any], concentrated: bool = False) -> None:
    if pct is None:
        rep.add("warn", "LP", "LP-Lock unbekannt", 10)
    elif pct >= cfg["min_lp_locked_pct"]:
        rep.add("ok", "LP", f"Liquidität zu {pct:.0f} % gesperrt/verbrannt")
    elif concentrated:
        rep.add("warn", "LP", f"V3/V4-Pool: LP-Lock nicht verifizierbar ({pct:.0f} % als gesperrt erkannt)", 8)
    elif pct < cfg["danger_lp_locked_pct"]:
        rep.add("danger", "LP", f"Nur {pct:.0f} % der Liquidität gesperrt – LP kann abgezogen werden (Rug Pull)", 30)
    else:
        rep.add("warn", "LP", f"Nur {pct:.0f} % der Liquidität gesperrt", 10)


def _holder_flags(rep: SafetyReport, top1: Optional[float], top10: Optional[float], cfg: Dict[str, Any],
                  mcap: Optional[float] = None, check_flat: bool = True) -> None:
    rep.details["top1_pct"] = None if top1 is None else round(top1, 2)
    rep.details["top10_pct"] = None if top10 is None else round(top10, 2)
    if top1 is None or top10 is None:
        rep.add("warn", "HOLDERS", "Holder-Verteilung unbekannt", 10)
        return
    if check_flat and _suspiciously_flat(top1, top10, mcap, cfg):
        rep.add("danger", "FLAT", f"Verdächtig gleichmäßig verteilt: Top-10 halten nur {top10:.1f} %, größter Wallet "
                f"{top1:.1f} % – typisch, wenn ein Betreiber seinen Bestand auf viele Wallets verteilt (Rug-Gefahr)", 20)
        return
    if top1 >= cfg["danger_single_holder_pct"]:
        rep.add("danger", "TOP1", f"Ein einzelner Wallet hält {top1:.1f} % – kann den Kurs allein crashen", 30)
    elif top1 >= cfg["max_single_holder_pct"]:
        rep.add("warn", "TOP1", f"Größter Wallet hält {top1:.1f} %", 12)
    if top10 >= cfg["danger_top10_pct"]:
        rep.add("danger", "TOP10", f"Top-10-Wallets halten {top10:.1f} % – starke Konzentration", 25)
    elif top10 >= cfg["max_top10_pct"]:
        rep.add("warn", "TOP10", f"Top-10-Wallets halten {top10:.1f} %", 10)
    else:
        rep.add("ok", "TOP10", f"Gute Verteilung: Top-10 halten {top10:.1f} %, größter Wallet {top1:.1f} %")


def _suspiciously_flat(top1: float, top10: float, mcap: Optional[float], cfg: Dict[str, Any]) -> bool:
    """Größter Wallet und Top-10 auffällig klein bei einem kleinen Coin (Papiertest: Rug-Muster mit Sybil-Wallets)."""
    max1, max10 = cfg.get("flat_max_top1_pct"), cfg.get("flat_max_top10_pct")
    if max1 is None or max10 is None:
        return False
    max_mcap = cfg.get("flat_max_mcap_usd")
    small = max_mcap is None or mcap is None or mcap < max_mcap
    return top1 < max1 and top10 < max10 and small


def _tax_flags(rep: SafetyReport, buy: Optional[float], sell: Optional[float], cfg: Dict[str, Any]) -> None:
    rep.details["buy_tax"] = buy
    rep.details["sell_tax"] = sell
    worst = max(buy or 0.0, sell or 0.0)
    if worst >= cfg["max_tax_pct"]:
        rep.add("fatal", "TAX", f"Steuer zu hoch: Kauf {_pct(buy)} / Verkauf {_pct(sell)}")
    elif worst >= cfg["warn_tax_pct"]:
        rep.add("danger", "TAX", f"Hohe Steuer: Kauf {_pct(buy)} / Verkauf {_pct(sell)}", 20)
    elif worst > 1:
        rep.add("warn", "TAX", f"Steuer: Kauf {_pct(buy)} / Verkauf {_pct(sell)}", 5)
    elif buy is not None or sell is not None:
        rep.add("ok", "TAX", f"Keine nennenswerte Steuer (Kauf {_pct(buy)} / Verkauf {_pct(sell)})")


# ---------------------------------------------------------------------------
# Solana-Fallback: GoPlus
# ---------------------------------------------------------------------------
def evaluate_goplus_solana(g: Dict[str, Any], rep: SafetyReport, cfg: Dict[str, Any]) -> None:
    def status(key: str) -> bool:
        return str((g.get(key) or {}).get("status", "0")) == "1"

    if status("mintable"):
        rep.add("fatal", "MINT", "Mint-Authority aktiv – Entwickler kann unbegrenzt neue Tokens drucken")
    else:
        rep.add("ok", "MINT", "Mint-Authority deaktiviert")
    if status("freezable"):
        rep.add("fatal", "FREEZE", "Freeze-Authority aktiv – deine Tokens können eingefroren werden (Honeypot)")
    else:
        rep.add("ok", "FREEZE", "Freeze-Authority deaktiviert")
    if status("balance_mutable_authority"):
        rep.add("fatal", "BALANCE_MUTABLE", "Kontostände können vom Entwickler verändert werden")
    if str(g.get("non_transferable", "0")) == "1":
        rep.add("fatal", "NON_TRANSFER", "Token ist nicht übertragbar")
    if g.get("transfer_hook"):
        rep.add("danger", "TRANSFER_HOOK", "Transfer-Hook aktiv – Verkäufe können blockiert werden", 25)
    if status("closable"):
        rep.add("danger", "CLOSABLE", "Token-Konto kann vom Entwickler geschlossen werden", 20)
    if status("metadata_mutable"):
        rep.add("warn", "MUTABLE", "Metadaten (Name/Bild) können noch geändert werden", 4)
    fee = g.get("transfer_fee") or {}
    fee_pct = _num(fee.get("fee_rate")) if isinstance(fee, dict) else None
    if fee_pct:
        _tax_flags(rep, fee_pct, fee_pct, cfg)


# ---------------------------------------------------------------------------
# EVM: GoPlus + Honeypot.is
# ---------------------------------------------------------------------------
def evaluate_goplus_evm(g: Dict[str, Any], m: Market, rep: SafetyReport, cfg: Dict[str, Any]) -> Dict[str, Optional[float]]:
    def yes(key: str) -> bool:
        return str(g.get(key, "")) == "1"

    owner = (g.get("owner_address") or "").lower()
    renounced = owner in DEAD_ADDRESSES
    rep.details["owner_renounced"] = renounced

    if str(g.get("is_open_source", "")) == "0":
        rep.add("fatal", "CLOSED_SOURCE", "Contract-Code ist nicht verifiziert (Closed Source)")
    elif yes("is_open_source"):
        rep.add("ok", "OPEN_SOURCE", "Contract-Code verifiziert")
    # GoPlus simuliert selbst Kauf und Verkauf; "0"/"1" heißt, es gibt ein Ergebnis
    rep.details["goplus_sim"] = str(g.get("is_honeypot", "")) in ("0", "1")
    if yes("is_honeypot"):
        rep.add("fatal", "HONEYPOT", "GoPlus: HONEYPOT – Verkauf nicht möglich")
    if yes("cannot_sell_all"):
        rep.add("fatal", "CANNOT_SELL_ALL", "Man kann nicht alle Tokens verkaufen")
    if yes("cannot_buy"):
        rep.add("fatal", "CANNOT_BUY", "Kauf ist gesperrt")
    if yes("owner_change_balance"):
        rep.add("fatal", "OWNER_BALANCE", "Owner kann Kontostände verändern")

    if yes("is_mintable"):
        if renounced:
            rep.add("warn", "MINTABLE", "Contract hat Mint-Funktion (Owner aber renounced)", 10)
        else:
            rep.add("danger", "MINTABLE", "Owner kann neue Tokens minten", 25)
    if yes("hidden_owner"):
        rep.add("danger", "HIDDEN_OWNER", "Versteckter Owner im Contract", 30)
    if yes("can_take_back_ownership"):
        rep.add("danger", "TAKE_BACK", "Ownership kann zurückgeholt werden (Fake-Renounce)", 30)
    if yes("selfdestruct"):
        rep.add("danger", "SELFDESTRUCT", "Contract kann sich selbst zerstören", 25)
    if yes("is_proxy"):
        rep.add("danger", "PROXY", "Upgradebarer Proxy-Contract – Logik kann jederzeit geändert werden", 15)
    if yes("transfer_pausable"):
        rep.add("danger" if not renounced else "warn", "PAUSABLE", "Handel kann pausiert werden", 20 if not renounced else 5)
    if yes("slippage_modifiable"):
        rep.add("danger" if not renounced else "warn", "TAX_MODIFIABLE", "Steuer kann nachträglich erhöht werden",
                20 if not renounced else 5)
    if yes("personal_slippage_modifiable"):
        rep.add("danger", "PERSONAL_TAX", "Steuer kann für einzelne Wallets geändert werden", 25)
    if yes("is_blacklisted"):
        rep.add("danger" if not renounced else "warn", "BLACKLIST", "Blacklist-Funktion: Wallets können gesperrt werden",
                15 if not renounced else 4)
    if yes("trading_cooldown"):
        rep.add("warn", "COOLDOWN", "Trading-Cooldown im Contract", 8)
    if yes("external_call"):
        rep.add("warn", "EXTERNAL_CALL", "Contract ruft externe Contracts auf", 8)
    if yes("anti_whale_modifiable"):
        rep.add("warn", "ANTI_WHALE_MOD", "Anti-Whale-Limits können geändert werden", 5)
    if renounced:
        rep.add("ok", "RENOUNCED", "Ownership renounced")
    else:
        rep.add("warn", "OWNER", "Owner hat noch Kontrolle über den Contract (nicht renounced)", 8)

    same_creator = int(_num(g.get("honeypot_with_same_creator")) or 0)
    if same_creator > 0:
        rep.add("danger", "SERIAL_SCAMMER", f"Ersteller hat bereits {same_creator} Honeypot(s) gebaut", 20)

    # Creator/Owner-Anteil (GoPlus liefert Anteile als Bruch, 0.1 = 10 %)
    for key, label in (("creator_percent", "Ersteller"), ("owner_percent", "Owner")):
        share = (_num(g.get(key)) or 0.0) * 100
        if share >= 15:
            rep.add("danger", f"{key.upper()}", f"{label} hält {share:.1f} % der Tokens", 20)
        elif share >= 5:
            rep.add("warn", f"{key.upper()}", f"{label} hält {share:.1f} % der Tokens", 10)

    # LP-Lock
    dex = g.get("dex") or []
    pair = (m.pair_address or "").lower()
    main = next((d for d in dex if (d.get("pair") or "").lower() == pair), None)
    if main is None and dex:
        main = max(dex, key=lambda d: _num(d.get("liquidity")) or 0.0)
    concentrated = bool(main) and (main.get("liquidity_type") or "").upper() not in ("UNIV2", "")
    lp_holders = g.get("lp_holders") or []
    if lp_holders:
        locked = 0.0
        for h in lp_holders:
            tag = (h.get("tag") or "").lower()
            if (str(h.get("is_locked")) == "1" or (h.get("address") or "").lower() in DEAD_ADDRESSES
                    or "lock" in tag or "burn" in tag):
                locked += (_num(h.get("percent")) or 0.0) * 100
        locked = min(100.0, locked)
        rep.details["lp_locked_pct"] = round(locked, 1)
        _lp_flags(rep, locked, cfg, concentrated=concentrated)
    else:
        rep.add("warn", "LP", "LP-Lock unbekannt (keine LP-Holder-Daten)", 8 if concentrated else 12)

    # Holder-Verteilung
    excluded = {(d.get("pair") or "").lower() for d in dex} | {(d.get("pool_manager") or "").lower() for d in dex}
    excluded |= DEAD_ADDRESSES
    pcts = []
    for h in g.get("holders") or []:
        addr = (h.get("address") or "").lower()
        if addr in excluded or str(h.get("is_locked")) == "1":
            continue
        if str(h.get("is_contract")) == "1" and h.get("tag"):
            continue  # bekannte Contracts (Locker, Bridges, Börsen)
        pcts.append((_num(h.get("percent")) or 0.0) * 100)
    pcts.sort(reverse=True)
    # Verteilungs-Warnung FLAT nur für Solana: Die GoPlus-Holderdaten der EVM-Chains sind dafür zu unzuverlässig
    # (oft 100 %, 20 % oder 0,1 %), und belegt ist das Muster bisher nur mit RugCheck-Daten.
    _holder_flags(rep, pcts[0] if pcts else None, sum(pcts[:10]) if pcts else None, cfg, m.mcap or m.fdv,
                  check_flat=False)

    holder_count = int(_num(g.get("holder_count")) or 0)
    rep.details["holders"] = holder_count or None
    if holder_count and holder_count < cfg["min_holders"]:
        rep.add("warn", "FEW_HOLDERS", f"Nur {holder_count} Holder", 8)

    buy = _num(g.get("buy_tax"))
    sell = _num(g.get("sell_tax"))
    return {"buy": None if buy is None else buy * 100, "sell": None if sell is None else sell * 100}


def evaluate_honeypot(h: Dict[str, Any], rep: SafetyReport) -> Dict[str, Optional[float]]:
    if not rep.details.get("holders"):
        holders = int(_num((h.get("token") or {}).get("totalHolders")) or 0)
        if holders > 0:
            rep.details["holders"] = holders
    result = h.get("honeypotResult") or {}
    if result.get("isHoneypot"):
        reason = result.get("honeypotReason") or "Verkauf schlägt fehl"
        rep.add("fatal", "HONEYPOT", f"Honeypot.is: HONEYPOT – {reason}")
    elif h.get("simulationSuccess") is False:
        rep.add("danger", "SIM_FAIL", "Kauf/Verkauf konnte nicht simuliert werden (Honeypot.is)", 20)
    elif h.get("simulationSuccess"):
        rep.add("ok", "SIM_OK", "Kauf & Verkauf erfolgreich simuliert – kein Honeypot")

    holders = h.get("holderAnalysis") or {}
    siphoned = int(_num(holders.get("siphoned")) or 0)
    if siphoned > 0:
        rep.add("danger", "SIPHONED", f"Bei {siphoned} Holdern wurden Tokens abgezogen (siphoned)", 25)
    high_tax = int(_num(holders.get("highTaxWallets")) or 0)
    if high_tax > 0:
        rep.add("warn", "HIGH_TAX_WALLETS", f"{high_tax} Holder zahlen beim Verkauf eine hohe Steuer", 10)

    # summary.flags enthält Beschreibung + Schweregrad; die Top-Level-Liste nur Kürzel
    flags = (h.get("summary") or {}).get("flags") or [{"flag": f, "severity": "medium"} for f in h.get("flags") or []]
    for item in flags:
        if not isinstance(item, dict):
            item = {"flag": str(item), "severity": "medium"}
        sev = str(item.get("severity", "")).lower()
        text = item.get("description") or item.get("flag") or ""
        code = f"HP_{item.get('flag') or text[:24]}"
        if not text:
            continue
        if sev == "critical":
            rep.add("danger", code, f"Honeypot.is: {text}", 30)
        elif sev == "high":
            rep.add("danger", code, f"Honeypot.is: {text}", 15)
        elif sev == "medium":
            rep.add("warn", code, f"Honeypot.is: {text}", 5)

    sim = h.get("simulationResult") or {}
    return {"buy": _num(sim.get("buyTax")), "sell": _num(sim.get("sellTax"))}


# ---------------------------------------------------------------------------
# Orchestrierung
# ---------------------------------------------------------------------------
def assess(m: Market, clients: Dict[str, Any], cfg: Dict[str, Any]) -> SafetyReport:
    scfg = cfg["safety"]
    rep = SafetyReport()
    chain = CHAINS[m.chain]

    if chain["kind"] == "solana":
        rep.links["RugCheck"] = f"https://rugcheck.xyz/tokens/{m.address}"
        rep.links["Solscan"] = f"https://solscan.io/token/{m.address}"
        try:
            report = clients["rugcheck"].report(m.address)
            if report.get("token") or report.get("mint"):
                evaluate_rugcheck(report, m, rep, scfg)
                rep.checked = True
                rep.sources.append("RugCheck")
            else:
                rep.errors.append("RugCheck: leere Antwort")
        except HttpError as exc:
            rep.errors.append(str(exc))
        if not rep.checked:
            try:
                evaluate_goplus_solana(clients["goplus"].token_security(m.chain, m.address), rep, scfg)
                rep.checked = True
                rep.partial = True
                rep.sources.append("GoPlus")
                rep.add("warn", "HOLDERS", "Holder-Verteilung/LP nicht geprüft (RugCheck nicht erreichbar)", 10)
            except HttpError as exc:
                rep.errors.append(str(exc))
    else:
        rep.links["GoPlus"] = f"https://gopluslabs.io/token-security/{chain['evm_id']}/{m.address}"
        taxes: List[Dict[str, Optional[float]]] = []
        try:
            taxes.append(evaluate_goplus_evm(clients["goplus"].token_security(m.chain, m.address), m, rep, scfg))
            rep.checked = True
            rep.sources.append("GoPlus")
        except HttpError as exc:
            rep.errors.append(str(exc))
        if chain.get("honeypot"):
            rep.links["Honeypot.is"] = f"https://honeypot.is/{HONEYPOT_SLUG.get(m.chain, '')}?address={m.address}"
            try:
                taxes.append(evaluate_honeypot(clients["honeypot"].check(m.chain, m.address, m.pair_address), rep))
                rep.checked = True
                rep.sources.append("Honeypot.is")
            except HttpError as exc:
                # Neue BNB- und Base-Memecoins (Uniswap V4, Pancake Infinity) kennt Honeypot.is nicht ("pair not
                # found", in den Papiertests jeder BNB-Coin). Das ist keine Störung der Quelle und kein Fehler für
                # die App; als Fehler zählt nur, wenn Honeypot.is nicht erreichbar war.
                unknown = getattr(exc, "status", None) == 404
                if not unknown:
                    rep.errors.append(f"Honeypot.is: {exc}")
                why = "Honeypot.is kennt den Pool nicht" if unknown else "Honeypot.is nicht erreichbar"
                if rep.details.get("goplus_sim"):
                    # GoPlus hat den Verkauf simuliert: kein Abzug (Solana-Coins haben gar keine Simulation).
                    rep.add("ok", "SIM_GOPLUS", f"Verkauf von GoPlus simuliert ({why})")
                else:
                    rep.add("warn", "NO_SIM", f"Verkaufs-Simulation nicht verfügbar ({why})", 10)
        else:
            rep.add("warn", "NO_SIM", f"Für {chain['label']} gibt es keine Verkaufs-Simulation", 5)
        buys = [t["buy"] for t in taxes if t.get("buy") is not None]
        sells = [t["sell"] for t in taxes if t.get("sell") is not None]
        if buys or sells:
            _tax_flags(rep, max(buys) if buys else None, max(sells) if sells else None, scfg)

    evaluate_market(m, rep, scfg)
    if not rep.checked:
        rep.add("warn", "UNCHECKED", "Sicherheitsdaten nicht abrufbar – selbst prüfen, bevor du kaufst", 0)
    return rep
