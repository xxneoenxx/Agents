"""Offline-Tests mit echten API-Antworten (tests/fixtures). Start: python -m unittest -v"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import time
import unittest

from memetracker.alerts import (AlertState, TargetWatch, compute_bilanz, dispatch_targets, exit_push_payload,
                                exit_telegram_text, log_signal, plan_outcome, read_log, telegram_text)
from memetracker.config import DEFAULTS, load_config
from memetracker.models import Market, SafetyReport
from memetracker.output import plan_text, write_html
from memetracker.safety import evaluate_goplus_evm, evaluate_honeypot, evaluate_market, evaluate_rugcheck
from memetracker.scanner import prefilter
from memetracker.scoring import evaluate, market_regime, momentum, regime_from_values, rug_warnings
from memetracker.sources import clean_text, is_excluded, market_from_dexscreener, parse_gecko_pool

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
CFG = copy.deepcopy(DEFAULTS)
GREEN = {"light": "gruen", "h1_median": 1.5, "n": 40}


def fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as fh:
        return json.load(fh)


def make_market(**kw) -> Market:
    """Gesunder Beispiel-Token, einzelne Felder per kw überschreiben."""
    base = dict(
        chain="solana", address="Tok1111111111111111111111111111111111111pump", symbol="TEST", name="Test",
        pair_address="Pair111", dex="pumpswap", url="https://dexscreener.com/solana/pair111",
        price_usd=0.0001, mcap=400_000, liquidity_usd=60_000,
        created_at_ms=int(time.time() * 1000) - 5 * 3600 * 1000,
        price_change={"m5": 3, "h1": 45, "h6": 120, "h24": 120},
        volume={"m5": 12_000, "h1": 90_000, "h6": 250_000, "h24": 300_000},
        buys={"m5": 60, "h1": 700, "h6": 2500, "h24": 3000},
        buyers={"m5": 40, "h1": 450}, sellers={"m5": 25, "h1": 300},
        sells={"m5": 35, "h1": 420, "h6": 1800, "h24": 2200},
        websites=["https://example.org"], socials=[{"type": "twitter", "url": "https://x.com/test"}],
    )
    base.update(kw)
    return Market(**base)


def clean_report(holders=2500) -> SafetyReport:
    rep = SafetyReport(checked=True, sources=["Test"])
    rep.add("ok", "MINT", "Mint-Authority deaktiviert")
    if holders is not None:
        rep.details["holders"] = holders
    return rep


def hyped_market(**kw) -> Market:
    """Coin mit viel echter Aufmerksamkeit: viele Käufer, viel Volumen, trending, älter als 1h."""
    base = dict(buyers={"m5": 120, "h1": 1500}, sellers={"m5": 70, "h1": 900},
                volume={"m5": 60_000, "h1": 400_000, "h6": 1_200_000, "h24": 2_000_000},
                buys={"m5": 300, "h1": 3000, "h6": 9000, "h24": 12000},
                sells={"m5": 150, "h1": 1800, "h6": 6000, "h24": 8000},
                sources=["dex-boost", "gt-trending"], liquidity_usd=150_000, mcap=900_000)
    base.update(kw)
    return make_market(**base)


class SourcesTest(unittest.TestCase):
    def test_dexscreener_pair_parsing(self):
        m = market_from_dexscreener("solana", fixture("tokens_v1.json")[0])
        self.assertEqual(m.symbol, "CatBoy")
        self.assertEqual(m.dex, "pumpswap")
        self.assertGreater(m.liquidity_usd, 100_000)
        self.assertEqual(m.buys["h1"], 5402)
        self.assertEqual(m.socials[0]["type"], "twitter")
        self.assertFalse(m.is_bonding_curve)

    def test_gecko_pool_parsing(self):
        pool = fixture("gt_base_trending.json")["data"][0]
        token, pool_addr, stats = parse_gecko_pool("base", "base", pool)
        self.assertTrue(token.startswith("0x"))
        self.assertEqual(pool_addr, pool["attributes"]["address"])
        self.assertIn("h1", stats["buyers"])

    def test_exclusions(self):
        self.assertTrue(is_excluded("solana", "So11111111111111111111111111111111111111112"))
        self.assertTrue(is_excluded("base", "0x4200000000000000000000000000000000000006".upper().replace("X", "x")))
        self.assertTrue(is_excluded("base", "0xabc", "NVDAc", "NVIDIA Corporation"))
        self.assertTrue(is_excluded("solana", "abc", "AAPLx"))
        self.assertTrue(is_excluded("base", "0xabc", "USDC"))
        self.assertFalse(is_excluded("solana", "abc", "BONK", "Bonk"))
        self.assertFalse(is_excluded("solana", "abc", "CatBoy", "CatBoy"))

    def test_control_characters_are_removed(self):
        self.assertEqual(clean_text("EVIL\x1b[2J‮COIN"), "EVIL[2JCOIN")


class RugCheckTest(unittest.TestCase):
    def setUp(self):
        self.report = fixture("rc_report.json")
        self.market = make_market(address=self.report["mint"], pair_address=self.report["markets"][0]["pubkey"])

    def run_eval(self, report):
        rep = SafetyReport(checked=True)
        evaluate_rugcheck(report, self.market, rep, CFG["safety"])
        return rep

    def test_token2022_transfer_fee_from_extension_counts_as_tax(self):
        """RugCheck meldet transferFee 0 %, die Token-2022-Erweiterung aber 500 Basispunkte (so bei BURN am 5.12.)."""
        import copy
        report = copy.deepcopy(self.report)
        report["transferFee"] = {"pct": 0, "maxAmount": 0, "authority": "11111111111111111111111111111111"}
        report["token_extensions"] = {"transferFeeConfig": {
            "olderTransferFee": {"epoch": 1105, "maximumFee": 10 ** 15, "transferFeeBasisPoints": 300},
            "newerTransferFee": {"epoch": 1105, "maximumFee": 10 ** 15, "transferFeeBasisPoints": 500}}}
        rep = self.run_eval(report)
        self.assertEqual((rep.details["buy_tax"], rep.details["sell_tax"]), (5.0, 5.0))
        self.assertIn(next(f.level for f in rep.flags if f.code == "TAX"), ("danger", "fatal"))
        # ohne Erweiterung bleibt es bei 0 %
        plain = self.run_eval(self.report)
        self.assertLess(plain.details["buy_tax"] or 0, 2)

    def test_clean_token_passes(self):
        rep = self.run_eval(self.report)
        codes = {f.code: f.level for f in rep.flags}
        self.assertEqual(codes["MINT"], "ok")
        self.assertEqual(codes["FREEZE"], "ok")
        self.assertEqual(codes["LP"], "ok")
        self.assertFalse(rep.fatal)
        self.assertEqual(rep.details["lp_locked_pct"], 100)
        # Der Pool-Account (2,7 %) darf nicht als Holder zählen
        self.assertLess(rep.details["top1_pct"], 2.0)

    def test_freeze_authority_is_fatal(self):
        r = copy.deepcopy(self.report)
        r["freezeAuthority"] = "SomeAuthority1111111111111111111111111111111"
        rep = self.run_eval(r)
        self.assertTrue(rep.fatal)
        self.assertEqual(rep.score, 0)

    def test_mint_authority_is_fatal(self):
        r = copy.deepcopy(self.report)
        r["mintAuthority"] = "SomeAuthority1111111111111111111111111111111"
        self.assertTrue(self.run_eval(r).fatal)

    def test_insider_network_is_danger(self):
        r = copy.deepcopy(self.report)
        supply = r["token"]["supply"]
        r["insiderNetworks"] = [{"id": "x", "size": 9, "tokenAmount": supply * 0.4, "currentHolding": supply * 0.4}]
        rep = self.run_eval(r)
        flag = next(f for f in rep.flags if f.code == "INSIDERS")
        self.assertEqual(flag.level, "danger")

    def test_unlocked_lp_is_danger(self):
        r = copy.deepcopy(self.report)
        r["markets"][0]["lp"]["lpLockedPct"] = 10
        flag = next(f for f in self.run_eval(r).flags if f.code == "LP")
        self.assertEqual(flag.level, "danger")

    def test_suspiciously_flat_distribution_is_danger(self):
        # Fixture: 9 der Top-10-Wallets halten fast exakt gleich viel (1,22-1,24 %) – Bundle-Fingerabdruck
        rep = self.run_eval(self.report)
        flag = next(f for f in rep.flags if f.code == "FLAT")
        self.assertEqual(flag.level, "danger")
        self.assertNotIn("TOP10", {f.code for f in rep.flags})

    def test_flat_check_respects_mcap_and_switch(self):
        self.market = make_market(address=self.report["mint"], pair_address=self.report["markets"][0]["pubkey"],
                                  mcap=5_000_000)
        self.assertNotIn("FLAT", {f.code for f in self.run_eval(self.report).flags})
        self.market = make_market(address=self.report["mint"], pair_address=self.report["markets"][0]["pubkey"])
        rep = SafetyReport(checked=True)
        evaluate_rugcheck(self.report, self.market, rep, {**CFG["safety"], "flat_max_top10_pct": None})
        codes = {f.code: f.level for f in rep.flags}
        self.assertNotIn("FLAT", codes)
        self.assertEqual(codes["TOP10"], "ok")

    def test_concentrated_holders_are_not_flat(self):
        r = copy.deepcopy(self.report)
        r["topHolders"][1]["pct"] = 6.0
        rep = self.run_eval(r)
        self.assertNotIn("FLAT", {f.code for f in rep.flags})

    def test_creator_rug_history(self):
        r = copy.deepcopy(self.report)
        r["risks"] = [{"name": "Creator history of rugged tokens", "level": "danger", "score": 1}]
        flag = next(f for f in self.run_eval(r).flags if f.code == "CREATOR_RUGS")
        self.assertEqual(flag.level, "danger")

    def test_rugged_flag(self):
        r = copy.deepcopy(self.report)
        r["rugged"] = True
        self.assertTrue(self.run_eval(r).fatal)


class EvmTest(unittest.TestCase):
    def setUp(self):
        data = fixture("gp_base.json")["result"]
        self.gp = next(iter(data.values()))
        self.market = make_market(chain="base", address="0x532f27101965dd16442e59d40670faf5ebb142e4",
                                  pair_address="0xba3f945812a83471d709bce9c3ca699a19fb46f7")

    def test_goplus_established_token(self):
        rep = SafetyReport(checked=True)
        taxes = evaluate_goplus_evm(self.gp, self.market, rep, CFG["safety"])
        codes = {f.code: f.level for f in rep.flags}
        self.assertEqual(codes["RENOUNCED"], "ok")
        self.assertEqual(codes["OPEN_SOURCE"], "ok")
        self.assertEqual(taxes, {"buy": 0.0, "sell": 0.0})
        self.assertFalse(rep.fatal)
        # V3-Pool: LP-Lock nicht klassisch prüfbar -> nur Warnung, keine Gefahr
        self.assertEqual(codes["LP"], "warn")

    def test_flat_check_only_for_solana(self):
        gp = dict(self.gp, holders=[{"address": f"0x{i:040x}", "percent": "0.009", "is_contract": 0} for i in range(12)])
        rep = SafetyReport(checked=True)
        evaluate_goplus_evm(gp, self.market, rep, CFG["safety"])
        self.assertNotIn("FLAT", {f.code for f in rep.flags})  # GoPlus-Holderdaten zu unzuverlässig

    def test_goplus_honeypot_and_tax(self):
        gp = dict(self.gp, is_honeypot="1")
        rep = SafetyReport(checked=True)
        evaluate_goplus_evm(gp, self.market, rep, CFG["safety"])
        self.assertTrue(rep.fatal)

    def test_goplus_simulation_replaces_missing_honeypot_is(self):
        """Neue BNB-Memecoins kennt Honeypot.is nicht (404 "pair not found"); GoPlus hat den Verkauf simuliert."""
        from memetracker.http import HttpError
        from memetracker.safety import assess

        class GoPlus:
            def __init__(self, gp):
                self.gp = gp

            def token_security(self, chain, address):
                return self.gp

        class NoHoneypot:
            def check(self, chain, address, pair=""):
                raise HttpError("GET https://api.honeypot.is/v2/IsHoneypot fehlgeschlagen: HTTP Error 404: Not Found")

        market = make_market(chain="bsc", address="0x8aEa3F8b82DB242acf90796F77E604C5726c7777",
                             pair_address="0x35FEfF6EeAe478AB0Db345025Bf22a3c88EDAcD7")
        rep = assess(market, {"goplus": GoPlus(dict(self.gp, is_honeypot="0")), "honeypot": NoHoneypot()}, CFG)
        codes = {f.code for f in rep.flags}
        self.assertIn("SIM_GOPLUS", codes)
        self.assertNotIn("NO_SIM", codes)
        self.assertTrue(rep.errors[0].startswith("Honeypot.is: "))
        self.assertIn("nicht erreichbar", next(f.text for f in rep.flags if f.code == "SIM_GOPLUS"))

        # Kennt Honeypot.is den Pool nicht (404, z. B. Uniswap V4), ist das keine Störung: kein Fehler für die App
        class UnknownPool:
            def check(self, chain, address, pair=""):
                raise HttpError("Honeypot.is kennt den Pool nicht", status=404)

        rep = assess(market, {"goplus": GoPlus(dict(self.gp, is_honeypot="0")), "honeypot": UnknownPool()}, CFG)
        self.assertEqual(rep.errors, [])
        self.assertIn("kennt den Pool nicht", next(f.text for f in rep.flags if f.code == "SIM_GOPLUS"))
        # Ohne GoPlus-Ergebnis bleibt es bei der Warnung
        rep = assess(market, {"goplus": GoPlus({k: v for k, v in self.gp.items() if k != "is_honeypot"}),
                              "honeypot": NoHoneypot()}, CFG)
        self.assertIn("NO_SIM", {f.code for f in rep.flags})

    def test_hidden_owner_is_danger(self):
        gp = dict(self.gp, hidden_owner="1", owner_address="0x1234567890123456789012345678901234567890")
        rep = SafetyReport(checked=True)
        evaluate_goplus_evm(gp, self.market, rep, CFG["safety"])
        self.assertEqual(next(f for f in rep.flags if f.code == "HIDDEN_OWNER").level, "danger")

    def test_honeypot_is(self):
        rep = SafetyReport()
        evaluate_honeypot({"honeypotResult": {"isHoneypot": True, "honeypotReason": "TRANSFER_FAILED"}}, rep)
        self.assertTrue(rep.fatal)

        rep = SafetyReport()
        hp = {"simulationSuccess": False, "flags": ["high_fail_rate"],
              "summary": {"flags": [{"flag": "high_fail_rate", "severity": "critical",
                                     "description": "A very high amount of users cannot sell their tokens."}]}}
        evaluate_honeypot(hp, rep)
        levels = sorted(f.level for f in rep.flags)
        self.assertEqual(levels, ["danger", "danger"])  # keine Doppelzählung der Kürzel-Liste

        rep = SafetyReport()
        taxes = evaluate_honeypot({"simulationSuccess": True, "simulationResult": {"buyTax": 1, "sellTax": 3}}, rep)
        self.assertEqual(taxes, {"buy": 1.0, "sell": 3.0})


class MarketChecksTest(unittest.TestCase):
    def test_crash_and_thin_liquidity(self):
        m = make_market(liquidity_usd=8_000, price_change={"m5": 0, "h1": 5, "h6": -80, "h24": -85})
        rep = SafetyReport(checked=True)
        evaluate_market(m, rep, CFG["safety"])
        codes = {f.code: f.level for f in rep.flags}
        self.assertEqual(codes["CRASHED"], "danger")
        self.assertEqual(codes["THIN_LIQ"], "warn")


class ScoringTest(unittest.TestCase):
    def test_uptrend_beats_dump(self):
        up = momentum(make_market())[0]
        down = momentum(make_market(price_change={"m5": -12, "h1": -30, "h6": -45, "h24": -50},
                                    buys={"m5": 10, "h1": 200}, sells={"m5": 40, "h1": 500},
                                    buyers={"m5": 8, "h1": 120}, sellers={"m5": 30, "h1": 380}))[0]
        self.assertGreater(up, 60)
        self.assertLess(down, 35)

    def test_buy_signal_for_clean_uptrend(self):
        ev = evaluate(make_market(), clean_report(), CFG)
        self.assertIn(ev.signal, ("BUY", "STRONG_BUY"))
        self.assertTrue(ev.reasons)

    def test_fatal_means_avoid(self):
        rep = clean_report()
        rep.add("fatal", "FREEZE", "Freeze aktiv")
        ev = evaluate(make_market(), rep, CFG)
        self.assertEqual(ev.signal, "AVOID")
        self.assertEqual(ev.chance, 0)

    def test_open_danger_caps_at_watch(self):
        rep = clean_report()
        rep.add("danger", "CREATOR_RUGS", "Ersteller hat schon gerugged", 10)
        ev = evaluate(make_market(), rep, CFG)
        self.assertEqual(ev.signal, "WATCH")
        self.assertIn("⛔", ev.signal_note)

    def test_overheated_caps_at_watch(self):
        m = make_market(price_change={"m5": 5, "h1": 450, "h6": 600, "h24": 600})
        ev = evaluate(m, clean_report(), CFG)
        self.assertEqual(ev.signal, "WATCH")
        self.assertTrue(any("Überhitzt" in c for c in ev.cautions))

    def test_v3_needs_strong_momentum_and_no_dip(self):
        # Papiertest Phase 2: Kaufsignal erst ab Momentum 70, höchstens +100 %/h, nicht fallend in 5 min
        hot = hyped_market(price_change={"m5": 3, "h1": 150, "h6": 200, "h24": 200})
        ev = evaluate(hot, clean_report(holders=5000), CFG, GREEN)
        self.assertNotIn(ev.signal, ("BUY", "STRONG_BUY"))
        self.assertFalse(next(c for c in ev.checklist if c["key"] == "hitze")["ok"])
        dip = hyped_market(price_change={"m5": -7, "h1": 45, "h6": 120, "h24": 120})
        ev = evaluate(dip, clean_report(holders=5000), CFG, GREEN)
        self.assertNotIn(ev.signal, ("BUY", "STRONG_BUY"))
        self.assertFalse(next(c for c in ev.checklist if c["key"] == "dump")["ok"])

    def test_thin_pool_is_no_buy(self):
        m = hyped_market(liquidity_usd=15_000)
        ev = evaluate(m, clean_report(holders=5000), CFG, GREEN)
        self.assertNotIn(ev.signal, ("BUY", "STRONG_BUY"))
        self.assertFalse(next(c for c in ev.checklist if c["key"] == "liquiditaet")["ok"])

    def test_falling_hour_is_no_buy(self):
        m = make_market(price_change={"m5": 1, "h1": -3, "h6": 150, "h24": 150})
        ev = evaluate(m, clean_report(), CFG)
        self.assertNotIn(ev.signal, ("BUY", "STRONG_BUY"))

    def test_young_token_no_buy(self):
        # Papiertest: unter 60 min ist Rug-Phase -> kein Kaufsignal, egal wie gut der Rest aussieht
        m = hyped_market(created_at_ms=int(time.time() * 1000) - 30 * 60 * 1000)
        ev = evaluate(m, clean_report(holders=5000), CFG, GREEN)
        self.assertEqual(ev.signal, "WATCH")
        self.assertFalse(next(c for c in ev.checklist if c["key"] == "alter")["ok"])
        self.assertIn("Alt genug", ev.signal_note)

    def test_unknown_age_no_buy(self):
        ev = evaluate(hyped_market(created_at_ms=None), clean_report(holders=5000), CFG, GREEN)
        self.assertNotIn(ev.signal, ("BUY", "STRONG_BUY"))

    def test_strong_needs_older_token(self):
        m = hyped_market(created_at_ms=int(time.time() * 1000) - 90 * 60 * 1000)
        ev = evaluate(m, clean_report(holders=5000), CFG, GREEN)
        self.assertEqual(ev.signal, "BUY")
        self.assertIn("Alter (stark)", ev.signal_note)

    def test_red_market_blocks_buy(self):
        red = regime_from_values([-5.0] * 20, CFG)
        self.assertEqual(red["light"], "rot")
        ev = evaluate(hyped_market(), clean_report(holders=5000), CFG, red)
        self.assertEqual(ev.signal, "WATCH")
        self.assertIn("Marktampel", ev.signal_note)

    def test_strong_needs_green_market(self):
        yellow = regime_from_values([-1.0] * 20, CFG)
        self.assertEqual(yellow["light"], "gelb")
        self.assertEqual(evaluate(hyped_market(), clean_report(holders=5000), CFG, yellow).signal, "BUY")
        # ohne Ampel (z. B. Einzel-Check): Kauf möglich, stark nicht
        self.assertEqual(evaluate(hyped_market(), clean_report(holders=5000), CFG).signal, "BUY")

    def test_market_regime_uses_established_liquid_coins(self):
        old = int(time.time() * 1000) - 5 * 3600 * 1000
        young = int(time.time() * 1000) - 10 * 60 * 1000
        ms = [make_market(created_at_ms=old, price_change={"h1": 3}) for _ in range(15)]
        ms += [make_market(created_at_ms=young, price_change={"h1": -90}) for _ in range(30)]  # zu jung
        ms += [make_market(created_at_ms=old, liquidity_usd=2000, price_change={"h1": -90}) for _ in range(30)]
        reg = market_regime(ms, CFG)
        self.assertEqual((reg["light"], reg["n"], reg["h1_median"]), ("gruen", 15, 3))
        self.assertEqual(market_regime(ms[:5], CFG)["light"], "unbekannt")

    def test_strong_signal_needs_real_attention(self):
        ev = evaluate(hyped_market(), clean_report(holders=5000), CFG, GREEN)
        self.assertEqual(ev.signal, "STRONG_BUY")
        self.assertTrue(all(c["ok"] for c in ev.checklist))
        self.assertGreaterEqual(ev.attention, 70)
        self.assertTrue(any("Holder" in r for r in ev.reasons))

    def test_one_or_two_holders_never_show_up(self):
        for holders in (1, 2, 40):
            ev = evaluate(hyped_market(), clean_report(holders=holders), CFG)
            self.assertEqual(ev.signal, "NEUTRAL", holders)
            self.assertIn("Kaum Holder", ev.signal_note)

    def test_too_few_holders_for_buy(self):
        ev = evaluate(hyped_market(), clean_report(holders=300), CFG)
        self.assertEqual(ev.signal, "WATCH")
        holder = next(c for c in ev.checklist if c["key"] == "holder")
        self.assertFalse(holder["ok"])
        self.assertIn("Holder", ev.signal_note)

    def test_unknown_holders_no_buy(self):
        ev = evaluate(hyped_market(), clean_report(holders=None), CFG)
        self.assertNotIn(ev.signal, ("BUY", "STRONG_BUY"))
        self.assertIn("Holderzahl unbekannt", ev.cautions)

    def test_bot_micro_buys_block_buy(self):
        # 2.000 "Käufer", aber nur 20k $ Volumen in 1h = 10 $ pro Käufer
        m = hyped_market(buyers={"m5": 300, "h1": 2000}, buys={"m5": 900, "h1": 9000},
                         volume={"m5": 2000, "h1": 20_000, "h6": 60_000, "h24": 400_000})
        ev = evaluate(m, clean_report(holders=3000), CFG)
        self.assertNotIn(ev.signal, ("BUY", "STRONG_BUY"))
        self.assertFalse(next(c for c in ev.checklist if c["key"] == "echt")["ok"])
        self.assertTrue(any("Mini-Käufe" in c for c in ev.cautions))

    def test_low_volume_no_buy(self):
        m = make_market(volume={"m5": 2000, "h1": 20_000, "h6": 40_000, "h24": 50_000},
                        buyers={"m5": 20, "h1": 200}, sellers={"m5": 10, "h1": 120})
        ev = evaluate(m, clean_report(holders=2000), CFG)
        self.assertNotIn(ev.signal, ("BUY", "STRONG_BUY"))
        self.assertFalse(next(c for c in ev.checklist if c["key"] == "volumen")["ok"])

    def test_attention_rises_with_holders_and_buyers(self):
        low = evaluate(make_market(buyers={"h1": 60}, sellers={"h1": 40}), clean_report(holders=200), CFG).attention
        high = evaluate(hyped_market(), clean_report(holders=8000), CFG).attention
        self.assertLess(low, 40)
        self.assertGreater(high, 80)

    def test_unchecked_is_never_buy(self):
        ev = evaluate(make_market(), SafetyReport(checked=False), CFG)
        self.assertEqual(ev.signal, "UNCHECKED")


class FilterTest(unittest.TestCase):
    def test_prefilter(self):
        f = CFG["filters"]
        self.assertIsNone(prefilter(make_market(), f))
        self.assertEqual(prefilter(make_market(liquidity_usd=2_000), f), "liquidity")
        self.assertEqual(prefilter(make_market(mcap=5e9), f), "mcap")
        self.assertEqual(prefilter(make_market(created_at_ms=int(time.time() * 1000) - 60_000), f), "too_young")
        self.assertEqual(prefilter(make_market(dex="pumpfun", liquidity_usd=None), f), "bonding_curve")
        self.assertEqual(prefilter(make_market(symbol="USDC"), f), "excluded")


class OutputTest(unittest.TestCase):
    def test_html_escapes_token_names(self):
        m = make_market(symbol='<script>alert(1)</script>', name='"><img src=x onerror=alert(1)>',
                        url="javascript:alert(1)")
        ev = evaluate(m, clean_report(), CFG)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.html")
            write_html(path, [ev], {"candidates": 1, "chains": ["Solana"]})
            with open(path, encoding="utf-8") as fh:
                page = fh.read()
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertNotIn("<img src=x", page)
        self.assertNotIn('href="javascript:', page)
        self.assertIn("&lt;script&gt;", page)

    def test_html_shows_market_light_and_plan(self):
        ev = evaluate(hyped_market(), clean_report(holders=5000), CFG, GREEN)
        stats = {"candidates": 1, "chains": ["Solana"], "market": regime_from_values([-4.0] * 20, CFG),
                 "plan": CFG["trade_plan"]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.html")
            write_html(path, [ev], stats)
            with open(path, encoding="utf-8") as fh:
                page = fh.read()
        self.assertIn("m-rot", page)
        self.assertIn("keine Kaufsignale", page)
        self.assertIn("nach 10 min verkaufen", page)

    def test_token_tax_blocks_buy_signal(self):
        """NaiWa (4.12.): 4 % Kauf- + 4,1 % Verkaufssteuer – mit Fomo rund 12 % Kosten pro Trade: kein Kaufsignal."""
        market = hyped_market(created_at_ms=int(time.time() * 1000) - 90 * 60 * 1000)
        ok = evaluate(market, clean_report(holders=5000), CFG, GREEN)
        self.assertEqual(ok.signal, "BUY")
        taxed_rep = clean_report(holders=5000)
        taxed_rep.details.update({"buy_tax": 4.0, "sell_tax": 4.1})
        taxed = evaluate(market, taxed_rep, CFG, GREEN)
        self.assertNotIn(taxed.signal, ("BUY", "STRONG_BUY"))
        item = next(c for c in taxed.checklist if c["key"] == "steuer")
        self.assertFalse(item["ok"])
        self.assertEqual(item["value"], "8,1 % (Kauf 4,0 + Verkauf 4,1)")
        small = clean_report(holders=5000)
        small.details.update({"buy_tax": 1.0, "sell_tax": 1.0})
        self.assertEqual(evaluate(market, small, CFG, GREEN).signal, "BUY")   # 2 % zusammen ist noch erlaubt

    def test_telegram_buy_contains_plan(self):
        ev = evaluate(hyped_market(created_at_ms=int(time.time() * 1000) - 90 * 60 * 1000),
                      clean_report(holders=5000), CFG, GREEN)
        self.assertEqual(ev.signal, "BUY")
        text = telegram_text(ev, CFG["trade_plan"])
        self.assertIn("Stop-Loss −25 %", text)
        self.assertIn("15 € Einsatz", text)
        self.assertRegex(text, r"Möglichst sofort kaufen, spätestens bis \d\d:\d\d:\d\d</b> \(60 s nach dem Signal, so ist der Plan getestet\)")
        watch = evaluate(make_market(price_change={"m5": 1, "h1": -3, "h6": 1, "h24": 1}), clean_report(), CFG)
        self.assertNotIn("🎯", telegram_text(watch, CFG["trade_plan"]))
        rec = telegram_text(ev, CFG["trade_plan"], {"count": 40, "avg_net": 1.5})
        self.assertIn("📈 Bisher nach Plan: 40 Trades, Ø +1,5 % nach Kosten", rec)

    def test_plan_text_with_and_without_take_profit(self):
        plan = dict(CFG["trade_plan"])
        text = plan_text(plan)
        self.assertIn("Ziel +50 %: dort verkaufen, was darüber geht, entscheidest du", text)
        self.assertIn("spätestens nach 10 min verkaufen", text)
        self.assertIn("innerhalb von 60 s", text)
        self.assertIn("Fomo-Gebühr bei diesem Einsatz ca. 4,0 %", text)
        self.assertIn("Ziel +50 % · spätestens nach 10 min raus", plan_text(plan, short=True))
        plan["take_profit_pct"] = None
        self.assertNotIn("Ziel", plan_text(plan))
        self.assertNotIn("spätestens", plan_text(plan))
        self.assertIn("nach 10 min verkaufen", plan_text(plan))
        self.assertEqual(plan_text(None), "")

    def test_telegram_text_escapes(self):
        ev = evaluate(make_market(symbol="<b>X</b>"), clean_report(), CFG)
        text = telegram_text(ev)
        self.assertIn("&lt;b&gt;X&lt;/b&gt;", text)
        self.assertIn(ev.market.address, text)


class FakeDex:
    def __init__(self, markets):
        self.markets = markets
        self.calls = []

    def best_markets(self, chain, addresses):
        self.calls.append((chain, sorted(addresses)))
        return {m.address.lower(): m for m in self.markets if m.chain == chain and m.address in addresses}


class FakePush:
    def __init__(self):
        self.sent = []

    def notify_payload(self, payload, signal):
        self.sent.append((payload, signal))
        return 1


class TargetWatchTest(unittest.TestCase):
    def signal(self, signal="BUY", **kw):
        ev = evaluate(make_market(**kw), clean_report(holders=5000), CFG, GREEN)
        ev.signal = signal
        return ev

    def test_target_reached_once(self):
        watch = TargetWatch(CFG["trade_plan"])
        key = make_market().key.lower()
        watch.add([self.signal(price_usd=0.001)], now=1000)
        self.assertEqual(watch.check({key: make_market(price_usd=0.0014)}, now=1100), [])
        hits = watch.check({key: make_market(price_usd=0.00155)}, now=1200)
        self.assertEqual(len(hits), 1)
        self.assertAlmostEqual(hits[0]["gain"], 0.55)
        self.assertEqual(watch.check({key: make_market(price_usd=0.002)}, now=1230), [])  # nur einmal melden

    def test_no_target_on_fake_jump_and_nothing_after_plan_window(self):
        key = make_market().key.lower()
        watch = TargetWatch({**CFG["trade_plan"], "exit_alerts": False})
        watch.add([self.signal(price_usd=0.001)], now=0)
        self.assertEqual(watch.check({key: make_market(price_usd=0.002, liquidity_usd=500)}, now=60), [])  # Pool leer
        self.assertEqual(watch.check({key: make_market(price_usd=1.0)}, now=90), [])  # Anzeigekurs manipuliert
        self.assertEqual(watch.check({key: make_market(price_usd=0.002)}, now=11 * 60 + 61), [])
        self.assertEqual(watch.open, {})

    def test_stop_loss_alert(self):
        key = make_market().key.lower()
        watch = TargetWatch(CFG["trade_plan"])
        watch.add([self.signal(price_usd=0.001)], now=0)
        self.assertEqual(watch.check({key: make_market(price_usd=0.0008)}, now=60), [])  # -20 %: noch nicht
        hits = watch.check({key: make_market(price_usd=0.00074)}, now=120)
        self.assertEqual([h["kind"] for h in hits], ["notbremse"])
        self.assertAlmostEqual(hits[0]["gain"], -0.26)
        self.assertEqual(watch.open, {})

    def test_time_alert_once_after_hold(self):
        key = make_market().key.lower()
        watch = TargetWatch(CFG["trade_plan"])
        watch.add([self.signal(price_usd=0.001)], now=0)
        self.assertEqual(watch.check({key: make_market(price_usd=0.00103)}, now=9 * 60), [])
        hits = watch.check({key: make_market(price_usd=0.00103)}, now=10 * 60 + 5)
        self.assertEqual([h["kind"] for h in hits], ["zeit"])
        self.assertAlmostEqual(hits[0]["gain"], 0.03)
        self.assertEqual(watch.check({key: make_market(price_usd=0.00103)}, now=10 * 60 + 35), [])

    def test_time_alert_without_price(self):
        watch = TargetWatch(CFG["trade_plan"])
        watch.add([self.signal(price_usd=0.001)], now=0)
        hits = watch.check({}, now=10 * 60 + 5)
        self.assertEqual([h["kind"] for h in hits], ["zeit"])
        self.assertIsNone(hits[0]["gain"])

    def test_rug_alert_on_liquidity_drop_or_empty_pool(self):
        key = make_market().key.lower()
        watch = TargetWatch(CFG["trade_plan"])
        watch.add([self.signal(price_usd=0.001, liquidity_usd=60_000)], now=0)
        self.assertEqual(watch.check({key: make_market(price_usd=0.00098, liquidity_usd=40_000)}, now=60), [])
        hits = watch.check({key: make_market(price_usd=0.00095, liquidity_usd=30_000)}, now=90)
        self.assertEqual([h["kind"] for h in hits], ["rug"])
        self.assertAlmostEqual(hits[0]["liq_change"], -0.5)
        watch.add([self.signal(price_usd=0.001)], now=200)
        hits = watch.check({key: make_market(price_usd=0.002, liquidity_usd=500)}, now=230)
        self.assertEqual([h["kind"] for h in hits], ["rug"])  # Pool leer: Rug-Alarm statt Kursziel

    def test_snapshot_for_app(self):
        key = make_market().key.lower()
        watch = TargetWatch(CFG["trade_plan"])
        watch.add([self.signal(price_usd=0.001)], now=0)
        watch.check({key: make_market(price_usd=0.0012)}, now=240)
        snap = watch.snapshot(now=240)
        self.assertEqual(len(snap), 1)
        self.assertAlmostEqual(snap[0]["gain_pct"], 20.0)
        self.assertEqual(snap[0]["remaining_s"], 360)
        self.assertEqual(snap[0]["target_pct"], 50)
        self.assertEqual(snap[0]["stop_pct"], 25)
        self.assertEqual(watch.snapshot(now=11 * 60 + 61), [])

    def test_exit_push_texts(self):
        watch = TargetWatch(CFG["trade_plan"])
        base = {"symbol": "TEST", "chain": "solana", "address": "Tok1", "signal": "BUY", "minutes": 4.0,
                "price": 0.001, "url": ""}
        stop = exit_push_payload({**base, "kind": "notbremse", "gain": -0.27}, watch)
        self.assertEqual(stop["title"], "🛑 Notbremse −25 %: $TEST")
        self.assertIn("-27%", stop["body"])
        self.assertIn("jetzt verkaufen", stop["body"])
        self.assertTrue(stop["tag"].endswith(":notbremse"))
        zeit = exit_push_payload({**base, "kind": "zeit", "gain": 0.03}, watch)
        self.assertEqual(zeit["title"], "⏱️ 10 Minuten um: $TEST")
        self.assertIn("jetzt verkaufen – wer länger hält, erwischt deutlich öfter einen Rug", zeit["body"])
        rug = exit_push_payload({**base, "kind": "rug", "gain": -0.5, "liq_change": -0.6}, watch)
        self.assertEqual(rug["title"], "🚨 Rug-Alarm: $TEST")
        self.assertIn("Liquidität -60%", rug["body"])
        self.assertIn("<b>", exit_telegram_text({**base, "kind": "zeit", "gain": None}, watch))

    def test_upgrade_keeps_first_signal_price_and_watch_signals_are_ignored(self):
        key = make_market().key.lower()
        watch = TargetWatch(CFG["trade_plan"])
        watch.add([self.signal(price_usd=0.001), self.signal("WATCH", address="Other1")], now=0)
        watch.add([self.signal("STRONG_BUY", price_usd=0.0013)], now=120)
        self.assertEqual(list(watch.open), [key])
        self.assertEqual(watch.open[key]["price"], 0.001)

    def test_inactive_without_target_and_exit_alerts(self):
        watch = TargetWatch({**CFG["trade_plan"], "take_profit_pct": None, "exit_alerts": False})
        watch.add([self.signal(price_usd=0.001)], now=0)
        self.assertFalse(watch.active)
        self.assertEqual(watch.open, {})

    def test_exit_alerts_without_target(self):
        key = make_market().key.lower()
        watch = TargetWatch({**CFG["trade_plan"], "take_profit_pct": None})
        watch.add([self.signal(price_usd=0.001)], now=0)
        self.assertTrue(watch.active)
        self.assertEqual(watch.check({key: make_market(price_usd=0.003)}, now=60), [])  # kein Ziel gesetzt

    def test_dispatch_sends_push(self):
        watch = TargetWatch(CFG["trade_plan"])
        watch.add([self.signal(price_usd=0.001)])
        dex, push = FakeDex([make_market(price_usd=0.0016)]), FakePush()
        hits = dispatch_targets(watch, dex, CFG, http=None, push=push)
        self.assertEqual(len(hits), 1)
        payload, signal = push.sent[0]
        self.assertEqual(signal, "BUY")
        self.assertEqual(payload["title"], "🎯 Ziel +50 % erreicht: $TEST")
        self.assertIn("+60%", payload["body"])
        self.assertIn("entscheidest du", payload["body"])
        self.assertEqual(dispatch_targets(watch, dex, CFG, http=None, push=push), [])
        self.assertEqual(len(dex.calls), 1)  # nichts mehr offen -> keine Abfrage


def candles(t0, closes, highs=None, lows=None):
    """Minutenkerzen ab t0 (Minutenanfang): [Zeit, Eröffnung, Hoch, Tief, Schluss, Volumen]."""
    out, prev = [], closes[0]
    for i, c in enumerate(closes):
        hi = highs[i] if highs and highs[i] is not None else max(prev, c)
        lo = lows[i] if lows and lows[i] is not None else min(prev, c)
        out.append([t0 + 60 * i, prev, hi, lo, c, 100.0])
        prev = c
    return out


class RugWarningTest(unittest.TestCase):
    def test_healthy_market_has_no_warnings(self):
        self.assertEqual(rug_warnings(make_market(), CFG), [])

    def test_bot_activity_and_youth_are_flagged(self):
        m = make_market(buys={"m5": 60, "h1": 1500, "h6": 2500, "h24": 3000}, buyers={"m5": 40, "h1": 450},
                        sellers={"m5": 10, "h1": 150}, volume={"m5": 12_000, "h1": 300_000, "h6": 1, "h24": 1},
                        created_at_ms=int(time.time() * 1000) - 70 * 60 * 1000)
        warns = rug_warnings(m, CFG)
        self.assertEqual(len(warns), 4)
        self.assertTrue(all(w.startswith("Rug-Warnzeichen: ") for w in warns))
        self.assertIn("3.3 Käufe pro Käufer", warns[0])
        ev = evaluate(m, clean_report(holders=5000), CFG, GREEN)
        self.assertEqual(ev.cautions[:4], warns)

    def test_push_mentions_many_rug_warnings_for_buy_signals(self):
        from memetracker.server import push_payload
        one = evaluate(make_market(buys={"m5": 60, "h1": 1500, "h6": 2500, "h24": 3000}), clean_report(holders=5000),
                       CFG, GREEN)
        one.signal = "BUY"
        self.assertNotIn("Rug-Warnzeichen", push_payload(one, CFG["trade_plan"])["body"])  # einzelne: kein Rauschen
        many = evaluate(make_market(buys={"m5": 60, "h1": 1500, "h6": 2500, "h24": 3000}, sellers={"m5": 10, "h1": 150},
                                    volume={"m5": 12_000, "h1": 300_000, "h6": 1, "h24": 1}),
                        clean_report(holders=5000), CFG, GREEN)
        many.signal = "BUY"
        self.assertIn("⚠️ 3 Rug-Warnzeichen", push_payload(many, CFG["trade_plan"])["body"])
        many.signal = "WATCH"
        self.assertNotIn("Rug-Warnzeichen", push_payload(many, CFG["trade_plan"])["body"])


class RiskRatingTest(unittest.TestCase):
    def test_levels(self):
        low = evaluate(make_market(), clean_report(holders=5000), CFG, GREEN)
        self.assertEqual(low.risk["level"], "niedrig")
        self.assertEqual(low.to_dict()["risk"]["rug_rate"], "0 %")
        few = evaluate(make_market(), clean_report(holders=600), CFG, GREEN)
        self.assertEqual(few.risk["level"], "mittel")
        self.assertIn("nur 600 Holder", few.risk["reasons"])
        rep = clean_report(holders=5000)
        rep.add("danger", "FLAT", "Verdächtig gleichmäßig verteilt", 20)
        self.assertEqual(evaluate(make_market(), rep, CFG, GREEN).risk["level"], "hoch")
        many = evaluate(make_market(buys={"m5": 60, "h1": 1500, "h6": 1, "h24": 1}, sellers={"m5": 10, "h1": 150},
                                    volume={"m5": 12_000, "h1": 300_000, "h6": 1, "h24": 1}),
                        clean_report(holders=5000), CFG, GREEN)
        self.assertEqual(many.risk["level"], "hoch")  # 3 Rug-Warnzeichen
        self.assertEqual(evaluate(make_market(), None, CFG, GREEN).risk["level"], "unbekannt")

    def test_push_and_telegram_show_risk(self):
        from memetracker.server import push_payload
        ev = evaluate(make_market(), clean_report(holders=600), CFG, GREEN)
        ev.signal = "BUY"
        self.assertIn("🟡 Rug-Risiko mittel", push_payload(ev, CFG["trade_plan"])["body"])
        self.assertIn("Rug-Risiko <b>mittel</b>", telegram_text(ev, CFG["trade_plan"]))


class PlanOutcomeTest(unittest.TestCase):
    PLAN = {**CFG["trade_plan"], "stake_eur": 15}

    def test_time_exit_with_fees(self):
        out = plan_outcome(candles(0, [1.0, 1.0] + [1.05] * 12), 0, self.PLAN, liq_usd=1_000_000)
        self.assertEqual(out["exit"], "zeit")
        self.assertAlmostEqual(out["gross_pct"], 5.0)
        self.assertLess(out["net_pct"], 1.5)  # Fomo-Gebühr ca. 4 % für Kauf und Verkauf

    def test_target_with_manual_exit(self):
        # Ziel +50 % in Minute 3, Schlusskurs der Minute nur +30 % -> Mitte (+40 %)
        out = plan_outcome(candles(0, [1.0, 1.0, 1.1, 1.3] + [1.3] * 10, highs=[None, None, None, 1.6] + [None] * 10),
                           0, self.PLAN)
        self.assertEqual(out["exit"], "ziel")
        self.assertAlmostEqual(out["gross_pct"], 40.0)
        held = plan_outcome(candles(0, [1.0, 1.0, 1.6] + [1.6] * 11), 0, self.PLAN)
        self.assertAlmostEqual(held["gross_pct"], 50.0)

    def test_stop_and_rug(self):
        out = plan_outcome(candles(0, [1.0, 1.0, 0.9, 0.7] + [0.7] * 10), 0, self.PLAN)
        self.assertEqual(out["exit"], "notbremse")
        self.assertAlmostEqual(out["gross_pct"], -30.0)  # rutscht durch den Stop
        rug = plan_outcome(candles(0, [1.0, 1.0, 0.05] + [0.05] * 11), 0, self.PLAN)
        self.assertEqual(rug["exit"], "rug")
        self.assertAlmostEqual(rug["gross_pct"], -90.0)
        both = plan_outcome(candles(0, [1.0, 1.0, 1.0] + [1.0] * 11, highs=[None, None, 1.7] + [None] * 11,
                                    lows=[None, None, 0.7] + [None] * 11), 0, self.PLAN)
        self.assertEqual(both["exit"], "notbremse")  # Stop und Ziel in derselben Minute: Stop zählt

    def test_incomplete_window(self):
        self.assertIsNone(plan_outcome(candles(0, [1.0] * 5), 0, self.PLAN))

    def test_rug_counts_even_without_later_candles(self):
        """Nach einem Rug wird nicht mehr gehandelt – GeckoTerminal liefert dann keine weiteren Minutenkerzen."""
        rug = plan_outcome(candles(0, [1.0, 1.0, 1.02, 0.05]), 0, self.PLAN)
        self.assertEqual(rug["exit"], "rug")
        stop = plan_outcome(candles(0, [1.0, 1.0, 0.7]), 0, self.PLAN)
        self.assertEqual(stop["exit"], "notbremse")

    def test_quiet_end_counts_last_price_once_window_is_long_over(self):
        quiet = candles(0, [1.0, 1.0, 1.04, 1.06])          # danach kein Handel mehr
        self.assertIsNone(plan_outcome(quiet, 0, self.PLAN))                # könnte noch nachkommen
        out = plan_outcome(quiet, 0, self.PLAN, complete=True)              # längst vorbei: letzter Kurs
        self.assertEqual(out["exit"], "zeit")
        self.assertAlmostEqual(out["gross_pct"], 6.0)
        self.assertIsNone(plan_outcome([], 0, self.PLAN))


class FakeGecko:
    def __init__(self, data):
        self.data = data
        self.calls = 0

    def ohlcv_minute(self, chain, pool, before_ts, limit=20):
        self.calls += 1
        return self.data


class BilanzPlanTest(unittest.TestCase):
    def test_plan_results_are_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = {**CFG, "signal_log": os.path.join(tmp, "log.csv")}
            ev = evaluate(make_market(price_usd=1.0), clean_report(), CFG)
            ev.signal = "BUY"
            log_signal(cfg["signal_log"], ev)
            rows = read_log(cfg["signal_log"])
            t_sig = time.mktime(time.strptime(rows[0]["zeit"], "%Y-%m-%d %H:%M:%S"))
            # Signal liegt 1 h zurück
            rows[0]["zeit"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t_sig - 3600))
            with open(cfg["signal_log"], "w", encoding="utf-8", newline="") as fh:
                import csv
                w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), delimiter=";")
                w.writeheader()
                w.writerow(rows[0])
            t0 = int((t_sig - 3600) // 60 * 60)
            gecko = FakeGecko(candles(t0, [1.0, 1.0, 1.6] + [1.6] * 12))
            dex = FakeDex([make_market(price_usd=1.2)])
            data = compute_bilanz(cfg, dex, gecko=gecko)
            self.assertEqual(data["rows"][0]["plan"]["exit"], "ziel")
            self.assertEqual(data["plan_summary"]["targets"], 1)
            self.assertGreater(data["plan_summary"]["eur"], 0)
            again = compute_bilanz(cfg, dex, gecko=gecko)
            self.assertEqual(gecko.calls, 1)  # zweites Mal aus dem Speicher
            self.assertEqual(again["rows"][0]["plan"]["exit"], "ziel")
            self.assertIsNone(compute_bilanz(cfg, dex)["plan_summary"])  # ohne Kursquelle kein Plan-Ergebnis


class BilanzLoggedPoolTest(unittest.TestCase):
    def test_pool_from_signal_time_is_used_when_dexscreener_no_longer_lists_the_coin(self):
        import csv

        class PoolGecko(FakeGecko):
            def ohlcv_minute(self, chain, pool, before_ts, limit=20):
                self.pools = getattr(self, "pools", []) + [pool]
                return super().ohlcv_minute(chain, pool, before_ts, limit)

        with tempfile.TemporaryDirectory() as tmp:
            cfg = {**CFG, "signal_log": os.path.join(tmp, "log.csv")}
            ev = evaluate(make_market(price_usd=1.0, pair_address="PoolBeimSignal111"), clean_report(), CFG)
            ev.signal = "BUY"
            log_signal(cfg["signal_log"], ev)
            row = read_log(cfg["signal_log"])[0]
            self.assertEqual(row["pool"], "PoolBeimSignal111")
            t_sig = time.time() - 3600
            row["zeit"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t_sig))
            with open(cfg["signal_log"], "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(row.keys()), delimiter=";")
                w.writeheader()
                w.writerow(row)
            gecko = PoolGecko(candles(int(t_sig // 60 * 60), [1.0, 1.0, 0.95] + [0.95] * 12))
            data = compute_bilanz(cfg, FakeDex([]), gecko=gecko)   # DexScreener führt den Coin nicht mehr
            self.assertEqual(gecko.pools, ["PoolBeimSignal111"])
            self.assertEqual(data["rows"][0]["plan"]["exit"], "zeit")

    def test_old_log_without_pool_column_is_migrated(self):
        from memetracker.alerts import LOG_FIELDS
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "log.csv")
            old_fields = [f for f in LOG_FIELDS if f != "pool"]
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(";".join(old_fields) + "\n")
                fh.write("2026-12-04 10:00:00;solana;AltAdresse1;ALT;BUY;80;75;95;0.5;1;50000;https://x\n")
            ev = evaluate(make_market(price_usd=1.0, pair_address="NeuerPool1"), clean_report(), CFG)
            ev.signal = "BUY"
            log_signal(path, ev)
            rows = read_log(path)
            self.assertEqual(len(rows), 2)
            self.assertEqual((rows[0]["adresse"], rows[0]["pool"], rows[0]["dexscreener"]), ("AltAdresse1", "", "https://x"))
            self.assertEqual(rows[1]["pool"], "NeuerPool1")
            self.assertNotIn(None, rows[1])          # keine überzähligen Spalten


class ProofVerdictTest(unittest.TestCase):
    def test_verdict_needs_whole_range_above_zero(self):
        from memetracker.alerts import _plan_summary, proof_verdict
        self.assertEqual(proof_verdict(10, [1.0, 5.0]), "zu wenig Daten")
        self.assertEqual(proof_verdict(50, [0.4, 3.0]), "Vorteil nachgewiesen")
        self.assertEqual(proof_verdict(50, [-3.0, -0.2]), "im Minus")
        self.assertEqual(proof_verdict(50, [-2.0, 2.0]), "noch offen")
        good = _plan_summary([{"plan": {"exit": "zeit", "net_pct": 2.0 + (i % 3)}} for i in range(40)], CFG["trade_plan"])
        self.assertEqual(good["verdict"], "Vorteil nachgewiesen")
        self.assertEqual(good["fomo_fee_pct"], 4.0)  # 15 € ≈ 17 USDC: 2 % je Kauf und Verkauf
        self.assertAlmostEqual(good["avg_without_fee"], good["avg_net"] + 4.0, delta=0.02)
        self.assertLess(good["ci"][0], good["avg_net"])
        mixed = _plan_summary([{"plan": {"exit": "zeit", "net_pct": v}} for v in [30.0, -25.0] * 20], CFG["trade_plan"])
        self.assertEqual(mixed["verdict"], "noch offen")
        few = _plan_summary([{"plan": {"exit": "zeit", "net_pct": 5.0}}] * 3, CFG["trade_plan"])
        self.assertIsNone(few["ci"])
        self.assertEqual(few["verdict"], "zu wenig Daten")


class BilanzEmptyPoolTest(unittest.TestCase):
    def test_empty_pool_without_candles_counts_as_rug(self):
        import csv
        with tempfile.TemporaryDirectory() as tmp:
            cfg = {**CFG, "signal_log": os.path.join(tmp, "log.csv")}
            ev = evaluate(make_market(price_usd=1.0), clean_report(), CFG)
            ev.signal = "BUY"
            log_signal(cfg["signal_log"], ev)
            row = read_log(cfg["signal_log"])[0]
            row["zeit"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 2 * 3600))
            with open(cfg["signal_log"], "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(row.keys()), delimiter=";")
                w.writeheader()
                w.writerow(row)
            gecko = FakeGecko([])                                         # keine Minutenkerzen
            dex = FakeDex([make_market(price_usd=0.01, liquidity_usd=300)])   # Pool fast leer
            data = compute_bilanz(cfg, dex, gecko=gecko)
            self.assertEqual(data["rows"][0]["plan"]["exit"], "rug")
            self.assertLess(data["rows"][0]["plan"]["net_pct"], -90)
            self.assertEqual(data["plan_all"]["rugs"], 1)
            alive = compute_bilanz({**cfg, "signal_log": os.path.join(tmp, "log2.csv")}, dex, gecko=gecko)
            self.assertEqual(alive["rows"], [])


class BilanzEveryPushTest(unittest.TestCase):
    def test_repeat_pushes_count_and_all_time_summary(self):
        """Nach der Push-Sperre darf derselbe Coin wieder gemeldet werden – jede Push ist ein eigener Trade."""
        import csv
        with tempfile.TemporaryDirectory() as tmp:
            cfg = {**CFG, "signal_log": os.path.join(tmp, "log.csv")}
            ev = evaluate(make_market(price_usd=1.0), clean_report(), CFG)
            ev.signal = "BUY"
            log_signal(cfg["signal_log"], ev)
            row = read_log(cfg["signal_log"])[0]
            base = time.time() - 6 * 3600
            rows = []
            for hours in (0, 3):   # zwei Pushs desselben Coins, 3 h auseinander
                rows.append({**row, "zeit": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(base + hours * 3600))})
            with open(cfg["signal_log"], "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(row.keys()), delimiter=";")
                w.writeheader()
                w.writerows(rows)

            class WindowGecko:  # liefert Minutenkerzen passend zum angefragten Zeitfenster
                calls = 0

                def ohlcv_minute(self, chain, pool, before_ts, limit=20):
                    self.calls += 1
                    start = int((before_ts - limit * 60) // 60 * 60)
                    return candles(start, [1.0] * limit)

            gecko = WindowGecko()
            dex = FakeDex([make_market(price_usd=1.0)])
            data = compute_bilanz(cfg, dex, gecko=gecko)
            self.assertEqual(len(data["rows"]), 2)
            self.assertEqual(data["plan_all"]["count"], 2)
            only_last = compute_bilanz(cfg, dex, limit=1, gecko=gecko)
            self.assertEqual(len(only_last["rows"]), 1)
            self.assertEqual(only_last["plan_summary"]["count"], 1)
            self.assertEqual(only_last["plan_all"]["count"], 2)   # Nachweis zählt alle je bewerteten Signale


class DailyReportTest(unittest.TestCase):
    def test_summary_of_todays_signals(self):
        from memetracker.alerts import daily_summary
        data = {"rows": [
            {"time": "2026-12-04 10:01:00", "plan": {"exit": "ziel", "net_pct": 45.8}},
            {"time": "2026-12-04 12:30:00", "plan": {"exit": "notbremse", "net_pct": -30.0}},
            {"time": "2026-12-04 20:55:00", "plan": {"exit": "laeuft", "net_pct": None}},
            {"time": "2026-12-03 18:00:00", "plan": {"exit": "rug", "net_pct": -94.0}}]}
        msg = daily_summary(data, {"stake_eur": 15}, "2026-12-04")
        self.assertEqual(msg["title"], "📊 Tagesbilanz: 3 Kaufsignale")
        self.assertIn("🎯 Ziel 1", msg["body"])
        self.assertIn("🛑 Notbremse 1", msg["body"])
        self.assertNotIn("Rug", msg["body"])
        self.assertIn("+2,37 €", msg["body"])
        self.assertIn("1 noch offen", msg["body"])
        self.assertIsNone(daily_summary(data, {"stake_eur": 15}, "2026-12-05"))

    def test_daily_report_once_per_day_after_hour(self):
        from memetracker.server import daily_report_due
        with tempfile.TemporaryDirectory() as tmp:
            state = AlertState(os.path.join(tmp, "state.json"))
            cfg = {"daily_report_hour": 21}
            # Datum relativ zu heute: das Alarm-Gedächtnis verwirft Einträge, die älter als 7 Tage sind
            y = time.localtime(time.time() - 86400)
            evening = time.mktime((y.tm_year, y.tm_mon, y.tm_mday, 21, 5, 0, 0, 0, -1))
            self.assertIsNone(daily_report_due(state, cfg, now=evening - 3600))
            self.assertEqual(daily_report_due(state, cfg, now=evening), time.strftime("%Y-%m-%d", y))
            self.assertIsNone(daily_report_due(state, cfg, now=evening + 600))
            self.assertIsNone(daily_report_due(state, {"daily_report_hour": None}, now=evening + 86400))


class AlertTest(unittest.TestCase):
    def test_cooldown_and_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = AlertState(os.path.join(tmp, "state.json"))
            self.assertTrue(state.should_alert("solana:A", "BUY", 2))
            state.mark("solana:A", "BUY")
            self.assertFalse(state.should_alert("solana:A", "BUY", 2))
            self.assertFalse(state.should_alert("solana:A", "STRONG_BUY", 2))  # Hochstufung = Nachkauf: keine Extra-Push
            state.save()
            reloaded = AlertState(os.path.join(tmp, "state.json"))
            self.assertFalse(reloaded.should_alert("solana:A", "BUY", 2))
            reloaded.data["solana:A"]["ts"] -= 2 * 3600 + 1
            self.assertTrue(reloaded.should_alert("solana:A", "STRONG_BUY", 2))

    def test_signal_log_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "log.csv")
            ev = evaluate(make_market(), clean_report(), CFG)
            log_signal(path, ev)
            log_signal(path, ev)
            rows = read_log(path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["symbol"], "TEST")


class ConfigTest(unittest.TestCase):
    def test_override_and_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "c.json")
            with open(path, "w") as fh:
                json.dump({"chains": ["solana"], "filters": {"min_liquidity_usd": 1}, "_kommentar": "x"}, fh)
            os.environ["TELEGRAM_CHAT_ID"] = "42"
            try:
                cfg = load_config(path)
            finally:
                del os.environ["TELEGRAM_CHAT_ID"]
        self.assertEqual(cfg["chains"], ["solana"])
        self.assertEqual(cfg["filters"]["min_liquidity_usd"], 1)
        self.assertEqual(cfg["filters"]["min_mcap_usd"], DEFAULTS["filters"]["min_mcap_usd"])
        self.assertEqual(cfg["telegram"]["chat_id"], "42")

    def test_unknown_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "c.json")
            with open(path, "w") as fh:
                json.dump({"chains": ["dogechain"]}, fh)
            with self.assertRaises(ValueError):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
