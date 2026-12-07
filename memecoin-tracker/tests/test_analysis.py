"""Tests für Papiertest und Auswertung (synthetische Kursverläufe)."""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest

from memetracker.analysis import (CURRENT_BUY_RULE, V1_BUY_RULE, V2_BUY_RULE, V3_BUY_RULE, V4_BUY_RULE, exit_grid,
                                  cooldown_hits, first_hits, is_flat, matches, portfolio, reentry_hits, report, simulate, trade_cost)
from memetracker.fees import fee_rate
from memetracker.forwardtest import market_from_dict, market_to_dict, safety_from_dict, safety_to_dict
from memetracker.models import SafetyReport

from tests.test_tracker import make_market


def series(t0, prices, step=30, liq=50_000):
    """Kursreihe ab t0 mit 30-s-Abständen. Preis None = kein Kurs."""
    out = []
    for i, p in enumerate(prices):
        out.append((t0 + i * step, p, liq if not isinstance(p, tuple) else p[1]))
    return [(t, (p[0] if isinstance(p, tuple) else p), l) for t, p, l in out]


class SimulateTest(unittest.TestCase):
    def test_entry_after_delay_and_hold(self):
        # Signal bei t=0; Kurs ab t=60 bei 1.0, steigt dann linear auf 1.5 nach 30 min
        s = series(0, [0.9, 0.95, 1.0] + [1.0 + 0.5 * i / 60 for i in range(1, 62)])
        t = simulate(s, 0, delay=60, cost=0.02)
        self.assertAlmostEqual(t["entry"], 1.0)
        self.assertAlmostEqual(t["gross"], 0.5, delta=0.02)
        self.assertAlmostEqual(t["net"], t["gross"] - 0.02)
        self.assertEqual(t["exit"], "zeit")
        self.assertGreater(t["r30"], t["r5"])

    def test_take_profit_and_stop_loss(self):
        up = series(0, [1.0] * 3 + [1.1, 1.2, 1.3, 1.1] + [1.0] * 60)
        t = simulate(up, 0, delay=60, tp=0.25, sl=0.15)
        self.assertEqual(t["exit"], "tp")
        self.assertAlmostEqual(t["gross"], 0.25)
        down = series(0, [1.0] * 3 + [0.95, 0.7, 1.5] + [1.5] * 60)
        t = simulate(down, 0, delay=60, tp=0.25, sl=0.15)
        self.assertEqual(t["exit"], "sl")
        self.assertAlmostEqual(t["gross"], -0.3)  # Kurs rutscht durch den Stop

    def test_late_exit_after_push(self):
        # Ziel +25 % wird erreicht, 30 s später (Verkauf von Hand) ist der Kurs schon wieder bei +10 %
        s = series(0, [1.0] * 3 + [1.1, 1.3, 1.1, 1.05] + [1.0] * 60)
        t = simulate(s, 0, delay=60, tp=0.25, sl=0.15, exit_delay=30)
        self.assertEqual(t["exit"], "tp")
        self.assertAlmostEqual(t["gross"], 0.1)
        self.assertAlmostEqual(simulate(s, 0, delay=60, tp=0.25, sl=0.15)["gross"], 0.25)
        # Wird der Pool in der Wartezeit ausgeräumt, ist es ein Rug
        r = series(0, [1.0] * 3 + [1.1, 1.3, (0.5, 2_000)] + [(0.5, 2_000)] * 60)
        self.assertEqual(simulate(r, 0, delay=60, tp=0.25, exit_delay=30)["exit"], "rug")

    def test_rug_by_liquidity_and_missing_prices(self):
        s = series(0, [1.0] * 3 + [(0.9, 50_000), (0.5, 5_000)] + [0.5] * 60)
        self.assertEqual(simulate(s, 0)["exit"], "rug")
        s = series(0, [1.0] * 3 + [None] * 70)
        s[2] = (60, 1.0, 50_000)
        self.assertEqual(simulate(s, 0)["exit"], "rug")

    def test_price_spike_in_empty_pool_is_a_rug_not_a_rocket(self):
        # Liquidität wird abgezogen, der Anzeigekurs springt auf das 1000-fache -> wertlos, kein Gewinn
        s = series(0, [1.0] * 3 + [(1.1, 50_000), (1000.0, 500)] + [(1000.0, 500)] * 60)
        t = simulate(s, 0)
        self.assertEqual(t["exit"], "rug")
        self.assertLessEqual(t["gross"], -0.9)
        self.assertLess(t["max"], 0.2)

    def test_fake_price_jump_is_not_a_rocket(self):
        # gefälschter Stablecoin: Anzeigekurs springt in 30 s auf das Milliardenfache, Liquidität „wächst“ mit
        s = series(0, [1.0] * 3 + [(1e9, 5e13)] * 70)
        t = simulate(s, 0)
        self.assertEqual(t["exit"], "rug")
        self.assertLess(t["max"], 0.01)
        # ein echter, steiler Anstieg (Verdopplung je Abfrage) bleibt erhalten
        s = series(0, [1.0] * 3 + [2.0, 4.0, 8.0] + [8.0] * 60)
        self.assertAlmostEqual(simulate(s, 0)["max"], 7.0)

    def test_no_entry_into_empty_pool(self):
        s = series(0, [(1.0, 0.0)] * 80)
        self.assertIsNone(simulate(s, 0))
        # erst handelbar, wenn wieder Liquidität da ist
        s = series(0, [(1.0, 0.0)] * 4 + [(2.0, 40_000)] * 76)
        self.assertAlmostEqual(simulate(s, 0)["entry"], 2.0)

    def test_incomplete_window_and_no_entry(self):
        self.assertIsNone(simulate(series(0, [1.0] * 20), 0))          # erst 10 min Daten
        self.assertIsNone(simulate(series(10_000, [1.0] * 80), 0))      # kein Kurs kurz nach dem Signal


class RuleTest(unittest.TestCase):
    def feature(self, **kw):
        base = {"stage": "deep", "fatal": False, "danger": False, "safety": 90, "momentum": 70, "attention": 70,
                "holders": 2000, "buyers": 400, "vol_h24": 500_000, "upb": 80, "h1": 40, "m5": 2, "buy_ratio": 0.6,
                "age": 120, "mcap": 500_000, "liq": 50_000, "key": "solana:A", "ts": 0}
        base.update(kw)
        return base

    def test_token_tax_counts_as_cost_and_limits_v5(self):
        from memetracker.analysis import CURRENT_BUY_RULE, run_trades
        probe = self.feature(top1=5, top10=30, chain="solana", tax=0.0)
        self.assertTrue(matches(probe, CURRENT_BUY_RULE))
        self.assertTrue(matches({**probe, "tax": 2.0}, CURRENT_BUY_RULE))
        self.assertFalse(matches({**probe, "tax": 8.1}, CURRENT_BUY_RULE))   # NaiWa: 4 % + 4,1 %
        # Kosten: Netto-Ertrag sinkt um die Steuer
        t0 = 1_796_400_000
        series = [(t0 + i * 30, 1.0 + (0.1 if i >= 4 else 0), 50_000) for i in range(80)]
        hit = self.feature(key="solana:A", ts=t0, tax=8.0)
        plain = run_trades([{**hit, "tax": 0.0}], {"solana:a": series}, delay=60, cost=0.02, horizon_min=10)
        taxed = run_trades([hit], {"solana:a": series}, delay=60, cost=0.02, horizon_min=10)
        self.assertAlmostEqual(plain[0]["net"] - taxed[0]["net"], 0.08)

    def test_trade_with_data_gap_is_not_evaluated(self):
        """Fällt die Aufzeichnung aus, darf nicht der erste Kurs nach der Lücke als Verkaufskurs zählen."""
        from memetracker.analysis import simulate
        t0 = 1_796_400_000
        ok = [(t0 + i * 30, 1.0, 50_000) for i in range(60)]
        self.assertIsNotNone(simulate(ok, t0, delay=60, horizon_min=10, exit_delay=30))
        gap = [(t0 + i * 30, 1.0, 50_000) for i in range(8)] + [(t0 + 2400 + i * 30, 1.5, 50_000) for i in range(40)]
        self.assertIsNone(simulate(gap, t0, delay=60, horizon_min=10, exit_delay=30))

    def test_current_rule(self):
        self.assertTrue(matches(self.feature(), V1_BUY_RULE))
        for bad in ({"holders": 100}, {"danger": True}, {"h1": 350}, {"upb": 10}, {"stage": "rejected"},
                    {"m5": -20}, {"vol_h24": 20_000}, {"fatal": True}):
            self.assertFalse(matches(self.feature(**bad), V1_BUY_RULE), bad)

    def test_v3_and_v4_rule(self):
        f = self.feature(momentum=75, h1=40, m5=2, buyers=150)
        self.assertTrue(matches(f, V3_BUY_RULE))
        self.assertTrue(matches(f, CURRENT_BUY_RULE))
        self.assertFalse(matches(f, V2_BUY_RULE))  # v2 wollte noch 200 Käufer
        for bad in ({"momentum": 65}, {"h1": 120}, {"m5": -6}, {"age": 30}, {"market_h1": -3}):
            self.assertFalse(matches(self.feature(**{"momentum": 75, **bad}), V3_BUY_RULE), bad)
        thin = self.feature(momentum=75, liq=15_000)
        self.assertTrue(matches(thin, V3_BUY_RULE))
        self.assertFalse(matches(thin, CURRENT_BUY_RULE))  # v4: dünner Pool

    def test_v5_blocks_suspiciously_flat_distribution(self):
        f = self.feature(momentum=75, top1=1.2, top10=9.0)
        self.assertTrue(is_flat(f))
        self.assertTrue(matches(f, V4_BUY_RULE))
        self.assertFalse(matches(f, CURRENT_BUY_RULE))
        self.assertTrue(matches(self.feature(momentum=75, top1=3.5, top10=22.0), CURRENT_BUY_RULE))
        self.assertTrue(matches(self.feature(momentum=75), CURRENT_BUY_RULE))  # ohne Holder-Daten nicht blockieren
        self.assertFalse(is_flat(self.feature(top1=1.0, top10=8.0, mcap=5_000_000)))  # große Coins sind natürlich breit
        self.assertFalse(is_flat(self.feature(top1=1.0, top10=8.0, chain="bsc")))  # nur für Solana belegt

    def test_cooldown_hits_like_pushes(self):
        rows = [self.feature(ts=t) for t in (0, 700, 3600, 7300)] + [self.feature(key="solana:B", ts=60)]
        hits = cooldown_hits(sorted(rows, key=lambda r: r["ts"]), lambda f: True, cooldown_min=120)
        self.assertEqual([(h["key"], h["ts"]) for h in hits], [("solana:A", 0), ("solana:B", 60), ("solana:A", 7300)])

    def test_candidate_without_high_risk(self):
        from memetracker.analysis import CANDIDATE_RULES, high_risk
        rule = dict(CANDIDATE_RULES)["v6?"]
        ok = self.feature(momentum=75, buy_ratio=0.55, buys_h1=600, buyers=400, vol_h1=50_000, liq=50_000, age=300)
        self.assertFalse(high_risk(ok))
        self.assertTrue(matches(ok, rule))
        risky = self.feature(momentum=75, buy_ratio=0.7, buys_h1=1500, buyers=400, vol_h1=300_000, liq=50_000, age=300)
        self.assertTrue(high_risk(risky))  # 3 Warnzeichen: viele Käufe/Käufer, Käuferanteil, Umschlag
        self.assertFalse(matches(risky, rule))

    def test_candidate_needs_smart_money(self):
        from memetracker.analysis import CANDIDATE_RULES, features
        rule = dict(CANDIDATE_RULES)["v5+SM?"]
        ok = self.feature(momentum=75, holders=2000, top1=4.0, top10=25.0)
        self.assertTrue(matches(ok, CURRENT_BUY_RULE))
        self.assertFalse(matches(ok, rule))
        self.assertTrue(matches({**ok, "smart": True}, rule))
        row = {"ts": 0, "key": "solana:A", "stage": "deep", "market": {}, "smart": {"wallets": 2}}
        self.assertTrue(features(row)["smart"])
        self.assertFalse(features({**row, "smart": None})["smart"])

    def test_reentry_after_trade_is_over(self):
        rows = [self.feature(ts=t) for t in (0, 300, 660, 700)] + [self.feature(key="solana:B", ts=60)]
        hits = reentry_hits(sorted(rows, key=lambda r: r["ts"]), lambda f: True, hold_min=10)
        self.assertEqual([(r["key"][-1], r["ts"]) for r in hits], [("A", 0), ("B", 60), ("A", 660)])

    def test_exit_grid_covers_hold_times(self):
        rows = [self.feature(key=f"solana:T{i}", ts=0) for i in range(8)]
        prices = {f"solana:t{i}": series(0, [1.0] * 3 + [1.0 + 0.01 * j for j in range(70)]) for i in range(8)}
        grid = exit_grid(rows, lambda f: True, prices)
        self.assertEqual({g["hold"] for g in grid}, {5, 10, 15, 20, 30})
        self.assertEqual((grid[0]["hold"], grid[0]["tp"]), (30, None))  # steigt stetig -> lange halten gewinnt

    def test_first_hit_per_token(self):
        rows = [self.feature(ts=1), self.feature(ts=2), self.feature(key="solana:B", ts=3)]
        self.assertEqual([r["ts"] for r in first_hits(rows, lambda f: True)], [1, 3])


class PortfolioTest(unittest.TestCase):
    def trade(self, start, end, gross, liq=1_000_000):
        return {"entry_ts": start, "exit_ts": end, "gross": gross, "entry_liq": liq}

    def test_cost_model(self):
        self.assertAlmostEqual(trade_cost(20, 30_000, fee=0.005), 0.01 + 0.01 + 4 * 20 / 30_000)  # + Pool-Gebühr 2×0,5 %
        self.assertGreater(trade_cost(100, 10_000), trade_cost(10, 10_000))  # größere Order = mehr Slippage

    def test_sequential_trades_with_costs(self):
        pf = portfolio([self.trade(0, 10, 0.5), self.trade(20, 30, -0.2)], budget=100, stake=20, fee=0.005, eur_usd=1.0)
        cost = 20 * trade_cost(20, 1_000_000, 0.005)
        self.assertAlmostEqual(pf["final"], 100 + 10 - 4 - 2 * cost, places=6)
        self.assertEqual((pf["taken"], pf["wins"]), (2, 1))
        self.assertAlmostEqual(pf["max_drawdown"], 4 + cost, places=6)

    def test_position_limit_and_cash(self):
        trades = [self.trade(0, 100, 0.1), self.trade(1, 100, 0.1), self.trade(2, 100, 0.1)]
        pf = portfolio(trades, budget=100, stake=40, fee=0.0, eur_usd=1.0)  # max. 2 gleichzeitig
        self.assertEqual((pf["taken"], pf["skipped"]), (2, 1))
        self.assertAlmostEqual(pf["final"], 100 + 2 * 4 - 2 * 40 * trade_cost(40, 1_000_000, 0.0), places=6)

    def test_fomo_fee_schedule(self):
        self.assertAlmostEqual(fee_rate(17.25), 0.02)           # 15 € -> 2 % je Seite
        self.assertAlmostEqual(fee_rate(95.0), 0.01)            # pauschal 0,95 USDC
        self.assertAlmostEqual(fee_rate(400.0), 0.005)
        self.assertAlmostEqual(fee_rate(2.0), 0.05)             # 0,10 USDC Mindestgebühr
        self.assertAlmostEqual(trade_cost(17.25, None), 0.04 + 0.01 + 0.04)  # Pool-Gebühr + 2 % Slippage je Seite

    def test_remaining_cash_is_used(self):
        # nach einem Verlust reicht das Geld nicht mehr für den vollen Einsatz -> Rest wird eingesetzt
        pf = portfolio([self.trade(0, 10, -0.5), self.trade(20, 30, 0.1)], budget=100, stake=90, fee=0.0, eur_usd=1.0)
        self.assertEqual(pf["taken"], 2)

    def test_total_loss_is_floored(self):
        pf = portfolio([self.trade(0, 10, -1.5)], budget=100, stake=20, fee=0.005)
        self.assertAlmostEqual(pf["final"], 80)


class RoundtripTest(unittest.TestCase):
    def test_market_and_safety_serialization(self):
        m = make_market()
        self.assertEqual(market_from_dict(json.loads(json.dumps(market_to_dict(m)))), m)
        rep = SafetyReport(checked=True)
        rep.add("danger", "X", "Test", 10)
        rep.details["holders"] = 123
        back = safety_from_dict(json.loads(json.dumps(safety_to_dict(rep))))
        self.assertEqual(back.score, rep.score)
        self.assertEqual(back.details["holders"], 123)

    def test_report_runs_on_synthetic_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            now = time.time() - 3600
            m = market_to_dict(make_market())
            rep = SafetyReport(checked=True)
            rep.details["holders"] = 2500
            obs = {"ts": now, "scan": 1, "key": m["chain"] + ":" + m["address"], "stage": "deep", "signal": "BUY",
                   "chance": 80, "momentum": 75, "attention": 70, "safety_score": 95, "failed": [],
                   "market": m, "safety": safety_to_dict(rep)}
            with open(os.path.join(tmp, "beobachtungen.jsonl"), "w") as fh:
                fh.write(json.dumps(obs) + "\n")
            with open(os.path.join(tmp, "kurse.jsonl"), "w") as fh:
                for i in range(80):
                    fh.write(json.dumps({"ts": now + i * 30, "key": obs["key"], "price": 1 + i * 0.01,
                                         "liq": 50_000, "mcap": 1}) + "\n")
            text, result = report(tmp)
        self.assertIn("Wie liefen die Signale", text)
        self.assertIn("🟢 Kauf", text)
        self.assertIn("rule", result)
        self.assertIn("Kaufregeln im Vergleich", text)
        self.assertIn("| v3 |", text)
        self.assertIn("| v6? |", text)

    def test_rule_check_on_learning_days(self):
        from memetracker.analysis import rule_check, rule_check_text
        with tempfile.TemporaryDirectory() as tmp:
            day = os.path.join(tmp, "2026-12-04")
            os.makedirs(day)
            now = time.time() - 3600
            m = market_to_dict(make_market(price_change={"m5": 3, "h1": 45, "h6": 120, "h24": 120}))
            rep = SafetyReport(checked=True)
            rep.details.update({"holders": 2500, "top1_pct": 3.0, "top10_pct": 22.0})
            key = m["chain"] + ":" + m["address"]
            with open(os.path.join(day, "beobachtungen.jsonl"), "w") as fh:
                for i in range(3):
                    fh.write(json.dumps({"ts": now + i * 3 * 3600 / 3, "scan": i, "key": key, "stage": "deep",
                                         "signal": "BUY", "momentum": 80, "attention": 70, "safety_score": 95,
                                         "failed": [], "market": m, "safety": safety_to_dict(rep)}) + "\n")
            with open(os.path.join(day, "kurse.jsonl"), "w") as fh:
                for i in range(400):
                    fh.write(json.dumps({"ts": now + i * 30, "key": key, "price": 1 + i * 0.002, "liq": 80_000}) + "\n")
            check = rule_check(tmp, days=14)
        names = [r["rule"] for r in check["rules"]]
        self.assertEqual(names, ["v5", "v6?", "v5+SM?"])
        self.assertGreaterEqual(check["rules"][0]["n"], 1)
        self.assertEqual(check["rules"][0]["skipped"], 0)
        self.assertIn("noch kein Kandidat sicher besser", check["verdict"])
        self.assertIn("v5:", rule_check_text(check))
        self.assertNotIn("nicht wertbar", rule_check_text(check))

    def test_same_time_baseline_compares_with_other_coins_in_the_same_window(self):
        from memetracker.analysis import same_time_baseline
        t0 = 1_796_400_000
        rising = [(t0 + i * 30, 1.0 + (0.1 if i >= 4 else 0.0), 50_000) for i in range(80)]
        flat = [(t0 + i * 30, 1.0, 50_000) for i in range(80)]
        prices = {"solana:a": rising, "solana:b": flat, "solana:c": flat, "solana:d": flat, "solana:e": rising}
        row = {"stage": "deep", "fatal": False, "age": 120, "liq": 50_000}
        rows = [{**row, "key": k, "ts": t0 + 20} for k in ("solana:A", "solana:B", "solana:C", "solana:D")]
        rows += [{**row, "key": "solana:E", "ts": t0 + 2000},              # anderes Zeitfenster: zählt nicht
                 {**row, "key": "solana:F", "ts": t0, "age": 10}]           # zu jung: zählt nicht
        trade = {"key": "solana:A", "ts": t0, "gross": 0.1}
        pairs = same_time_baseline(rows, prices, [trade], delay=60, horizon_min=10, cost=0.0)
        self.assertEqual(len(pairs), 1)
        rule, peers, n = pairs[0]
        self.assertEqual((rule, n), (0.1, 3))
        self.assertAlmostEqual(peers, 0.0)
        self.assertEqual(same_time_baseline(rows, prices, [trade], min_peers=4, delay=60, horizon_min=10), [])

    def test_rule_check_counts_signals_with_data_gap(self):
        """Ein Kaufsignal, dessen Kursverlauf eine Lücke hat, zählt nicht als Trade, wird aber offen genannt."""
        from memetracker.analysis import rule_check, rule_check_text
        with tempfile.TemporaryDirectory() as tmp:
            day = os.path.join(tmp, "2026-12-04")
            os.makedirs(day)
            now = time.time() - 3600
            m = market_to_dict(make_market(price_change={"m5": 3, "h1": 45, "h6": 120, "h24": 120}))
            rep = SafetyReport(checked=True)
            rep.details.update({"holders": 2500, "top1_pct": 3.0, "top10_pct": 22.0})
            key = m["chain"] + ":" + m["address"]
            with open(os.path.join(day, "beobachtungen.jsonl"), "w") as fh:
                fh.write(json.dumps({"ts": now, "scan": 1, "key": key, "stage": "deep", "signal": "BUY",
                                     "momentum": 80, "attention": 70, "safety_score": 95, "failed": [],
                                     "market": m, "safety": safety_to_dict(rep)}) + "\n")
            with open(os.path.join(day, "kurse.jsonl"), "w") as fh:
                for i in list(range(8)) + list(range(80, 120)):   # Aufzeichnung fällt nach 4 min für 36 min aus
                    fh.write(json.dumps({"ts": now + i * 30, "key": key, "price": 1 + i * 0.01, "liq": 80_000}) + "\n")
            check = rule_check(tmp, days=14)
        v5 = check["rules"][0]
        self.assertEqual((v5["n"], v5["skipped"]), (0, 1))
        self.assertIn("v5: keine Trades, 1 nicht wertbar", rule_check_text(check))


class LearningLogTest(unittest.TestCase):
    def test_rows_and_append(self):
        from memetracker.analysis import append_learning_log, learning_log_rows, read_learning_log
        check = {"rules": [{"rule": "v5", "n": 12, "avg": 0.074, "ci": (-0.058, 0.222)},
                           {"rule": "v6?", "n": 0, "avg": None}],
                 "verdict": "3 Tag(e) Lerndaten: noch kein Kandidat sicher besser als v5.", "days": 3}
        rows = learning_log_rows("2026-12-04", check, {"count": 42, "avg_net": -1.25, "win_rate": 40.0},
                                 {"closed": 3, "avg_net": 0.012, "median_delay_s": 48})
        self.assertEqual([r["art"] for r in rows], ["regel", "regel", "urteil", "nachweis", "tagebuch"])
        self.assertEqual(rows[0]["wert_pct"], "7.40")
        self.assertEqual((rows[0]["spanne_von_pct"], rows[0]["spanne_bis_pct"]), ("-5.80", "22.20"))
        self.assertEqual(rows[1]["wert_pct"], "")
        self.assertEqual(rows[3]["wert_pct"], "-1.25")   # Bilanz liefert schon Prozent
        self.assertEqual(rows[4]["hinweis"], "Kauf im Median 48 s nach der Push")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "lerndaten", "lernprotokoll.csv")
            append_learning_log(path, rows)
            append_learning_log(path, rows)                      # derselbe Tag nicht doppelt
            append_learning_log(path, learning_log_rows("2026-12-05", check, None, None))
            log = read_learning_log(path)
            self.assertEqual(len(log), 5 + 3)
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(fh.read().count("datum;art;name"), 1)  # Kopfzeile nur einmal
        self.assertEqual(learning_log_rows("2026-12-04", None, None, None), [])


if __name__ == "__main__":
    unittest.main()
