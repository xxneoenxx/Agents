import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "autotrader"))
from autotrader import POLICIES, Trader, decide  # noqa: E402
import argparse  # noqa: E402
import json  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402


def run(policy, path):
    """path: Liste (Sekunden, Gewinn) → Liste der Verkäufe (Sekunden, Gewinn, Anteil)."""
    st, held, out = {}, 1.0, []
    for age, r in path:
        f = decide(POLICIES[policy], st, r, age)
        if f > 0:
            out.append((age, r, f))
            held = held * (1 - f) if f < 1 else 0.0
            if held <= 0:
                break
    return out


class DecideTest(unittest.TestCase):
    def test_fixed_target_and_stop(self):
        self.assertEqual(run("fest50", [(10, .1), (20, .55)]), [(20, .55, 1.0)])
        self.assertEqual(run("fest50", [(10, -.1), (20, -.3)]), [(20, -.3, 1.0)])
        self.assertEqual(run("fest50", [(300, .1), (600, .2)]), [(600, .2, 1.0)])   # nach 10 min raus

    def test_trailing_lets_winner_run_and_locks_profit(self):
        # steigt auf +120 %, fällt dann: Ausstieg bei 20 % unter dem Hoch (1,2 → 2,2 × 0,8 − 1 = +76 %)
        path = [(30, .3), (60, .55), (90, .9), (120, 1.2), (150, 1.0), (180, .75)]
        self.assertEqual(run("nachziehen", path), [(180, .75, 1.0)])

    def test_trailing_never_below_floor_and_caps_at_150(self):
        self.assertEqual(run("nachziehen", [(30, .55), (60, .29)]), [(60, .29, 1.0)])   # Boden +30 %
        self.assertEqual(run("nachziehen", [(30, .6), (60, 1.2), (90, 1.55)]), [(90, 1.55, 1.0)])   # Höchstziel

    def test_no_profit_mode_exits_after_base_hold(self):
        self.assertEqual(run("nachziehen", [(300, .2), (600, .1)]), [(600, .1, 1.0)])
        self.assertEqual(run("nachziehen", [(60, -.26)]), [(60, -.26, 1.0)])          # Notbremse

    def test_half_then_trail(self):
        out = run("halb+nachziehen", [(30, .5), (60, .8), (90, .55), (120, .4)])
        self.assertEqual(out[0], (30, .5, .5))     # Hälfte bei +50 %
        self.assertEqual(out[1], (120, .4, 1.0))   # Rest: Stopp 20 % unter dem Hoch (+80 % → +44 %), +55 % hält noch

    def test_ladder_takes_half_at_100_and_lets_rest_run_to_target(self):
        path = [(60, .6), (300, 1.05), (900, 1.6), (1500, 2.05), (1800, 3.1)]
        self.assertEqual(run("leiter200", path), [(300, 1.05, .5), (1500, 2.05, 1.0)])
        self.assertEqual(run("leiter300", path), [(300, 1.05, .5), (1800, 3.1, 1.0)])

    def test_ladder_rest_never_below_entry_and_trails_35(self):
        # nach der Hälfte bei +100 % fällt der Kurs zurück: Rest spätestens bei ±0 % raus
        self.assertEqual(run("leiter300", [(200, 1.0), (400, .4), (500, -.05)]), [(200, 1.0, .5), (500, -.05, 1.0)])
        # Hoch +180 %: Stopp 35 % darunter = 2,8 × 0,65 − 1 = +82 %
        self.assertEqual(run("leiter300", [(200, 1.0), (600, 1.8), (700, .85), (800, .8)]),
                         [(200, 1.0, .5), (800, .8, 1.0)])

    def test_ladder_without_100_exits_like_the_others(self):
        self.assertEqual(run("leiter200", [(300, .6), (600, .4)]), [(600, .4, 1.0)])     # +100 % nicht erreicht
        self.assertEqual(run("leiter300", [(60, -.26)]), [(60, -.26, 1.0)])              # Notbremse −25 %
        self.assertEqual(run("leiter300", [(200, 1.0), (3600, 1.5)]), [(200, 1.0, .5), (3600, 1.5, 1.0)])  # 60 min

    def test_momentum_gives_fast_risers_more_room(self):
        fast = [(60, .55), (90, 1.0), (120, .5)]      # +50 % nach 60 s: Abstand 30 % → Stopp bei +40 %
        self.assertEqual(run("schwung", fast), [])     # +50 % liegt noch über dem Stopp
        slow = [(400, .55), (430, 1.0), (460, .65)]   # +50 % erst nach 400 s: Abstand 15 % → Stopp bei +70 %
        self.assertEqual(run("schwung", slow), [(460, .65, 1.0)])



class SourceTest(unittest.TestCase):
    def test_fomo_neu_is_own_source(self):
        """Ranglisten-Wallets (Gruppe fomo-neu) bekommen eine eigene Quelle und mischen sich nicht in "fomo"."""
        with tempfile.TemporaryDirectory() as d:
            kol, pt, out = (os.path.join(d, x) for x in ("kol", "pt", "out"))
            for x in (kol, pt, out):
                os.makedirs(x)
            json.dump({"A": {"group": "fomo-neu"}, "B": {"group": "fomo"}, "C": {"group": "fomo-neu"}},
                      open(os.path.join(kol, "wallets.json"), "w"))
            now = time.time()
            with open(os.path.join(kol, "holdings.jsonl"), "w") as f:
                for w in ("A", "C"):
                    f.write(json.dumps({"kind": "up", "new": True, "ts": now, "wallet": w, "mint": "M",
                                        "now": 10, "prev": 0}) + "\n")
            a = argparse.Namespace(folder=out, kol=kol, papiertest=pt, vorauswahl=None, alle=True)
            t = Trader(a)
            t.state["offsets"] = {"hold": 0, "obs": 0}
            srcs = [c["src"] for c in t.candidates(now)]
            self.assertEqual(srcs.count("fomo-neu"), 2)
            self.assertNotIn("fomo", srcs)
            self.assertNotIn("fomo-konsens", srcs)
            self.assertEqual(srcs.count("fomo-roh"), 2)     # Zusatzvariante (Nachtrag 12.12. 14:15 UTC)

    def test_fomo_roh_skips_min_buy_only(self):
        """fomo-roh nimmt auch kleine Fomo-Käufe, die übrigen Quellen behalten den 50-$-Mindestkauf."""
        class Jup:
            def prices(self, mints):
                return {m: {"usd": 1.0, "liq": 8000.0} for m in mints}

            def quote(self, a, b, amount):
                return {"outAmount": "1000", "priceImpactPct": "0.01"}
        with tempfile.TemporaryDirectory() as d:
            kol, pt, out = (os.path.join(d, x) for x in ("kol", "pt", "out"))
            for x in (kol, pt, out):
                os.makedirs(x)
            json.dump({}, open(os.path.join(kol, "wallets.json"), "w"))
            t = Trader(argparse.Namespace(folder=out, kol=kol, papiertest=pt, vorauswahl=None, alle=True))
            t.jup, t.sol_usd = Jup(), 150.0
            now = time.time()
            import autotrader as at
            orig = at.mint_danger
            at.mint_danger = lambda m: None          # offline: keine RPC-Abfrage im Test
            try:
                for src in ("fomo", "fomo-roh"):
                    t.enter({"ts": now, "mint": "M", "wallet": "A", "src": src, "tokens": 20}, now)   # Kauf 20 $
            finally:
                at.mint_danger = orig
            self.assertEqual([p["src"] for p in t.state["open"].values()], ["fomo-roh"])
            t.skip_f.flush()
            skipped = [json.loads(l) for l in open(os.path.join(out, "skipped.jsonl"))]
            self.assertEqual([(r["src"], r["why"]) for r in skipped], [("fomo", "Kauf der Wallet nur 20 $")])

    def test_entry_records_coin_check_and_buy_delay(self):
        """Überprüfung 15.12.: Coin-Prüfung wird bei jeder Quelle mitgeschrieben (keine Regel), Kaufanfrage 10 s später
        einmal je Coin geloggt."""
        import autotrader as at

        class Jup:
            def __init__(self):
                self.out = 1000

            def prices(self, mints):
                return {m: {"usd": 1.0, "liq": 8000.0} for m in mints}

            def quote(self, a, b, amount):
                return {"outAmount": str(self.out), "priceImpactPct": "0.01"}
        with tempfile.TemporaryDirectory() as d:
            kol, pt, out = (os.path.join(d, x) for x in ("kol", "pt", "out"))
            for x in (kol, pt, out):
                os.makedirs(x)
            json.dump({}, open(os.path.join(kol, "wallets.json"), "w"))
            t = Trader(argparse.Namespace(folder=out, kol=kol, papiertest=pt, vorauswahl=None, alle=True))
            t.jup, t.sol_usd = Jup(), 150.0
            now = time.time()
            orig = at.mint_danger
            at.mint_danger = lambda m: "Freeze-Authority (Honeypot-Gefahr)"
            try:
                for src in ("alle-kol", "konsens"):
                    t.enter({"ts": now, "mint": "M", "wallet": "A", "src": src, "tokens": 100}, now)
            finally:
                at.mint_danger = orig
            self.assertEqual(sorted(p["src"] for p in t.state["open"].values()), ["alle-kol", "konsens"])  # trotzdem gekauft
            self.assertTrue(all(p["gefahr"].startswith("Freeze") for p in t.state["open"].values()))
            self.assertEqual(len(t.state["delayed_buy"]), 1)                     # einmal je Coin
            t.jup.out = 800                                                      # 10 s später weniger Coins
            t.delayed(now + 11)
            rows = [json.loads(l) for l in open(os.path.join(out, "delay_buy.jsonl"))]
            self.assertEqual([(r["tokens"], r["tokens_10s"]) for r in rows], [(1000, 800)])
            self.assertEqual(t.state["delayed_buy"], [])
            pid = next(iter(t.state["open"]))
            t.close(pid, t.state["open"][pid], now + 20)
            t.log_f.flush()
            logged = [json.loads(l) for l in open(os.path.join(out, "trades.jsonl"))]
            self.assertTrue(logged[0]["gefahr"].startswith("Freeze"))


class FastFomoTest(unittest.TestCase):
    def test_fast_source_takes_recent_fomo_buys_only(self):
        """fomo-schnell (Nachtrag 14.12. 12:00 UTC): genaue Käufe der Fomo-Wallets aus der schnellen Beobachtung."""
        with tempfile.TemporaryDirectory() as d:
            kol, pt, out, fast = (os.path.join(d, x) for x in ("kol", "pt", "out", "fast"))
            for x in (kol, pt, out, fast):
                os.makedirs(x)
            json.dump({"A": {"group": "fomo"}, "B": {"group": "fomo-neu"}, "C": {"group": "radar"}},
                      open(os.path.join(kol, "wallets.json"), "w"))
            now = time.time()
            with open(os.path.join(fast, "trades.jsonl"), "w") as f:
                for w, kind, age in (("A", "buy", 20), ("B", "buy", 5), ("C", "buy", 5), ("A", "sell", 5),
                                     ("B", "buy", 900)):
                    f.write(json.dumps({"ts": now - age, "wallet": w, "mint": "M" + w, "kind": kind,
                                        "tokens": 100.0}) + "\n")
            t = Trader(argparse.Namespace(folder=out, kol=kol, papiertest=pt, vorauswahl=None, alle=True,
                                          schnell=fast))
            t.state["offsets"] = {"hold": 0, "obs": 0, "schnell": 0}
            with open(os.path.join(fast, "holdings.jsonl"), "w") as f:
                for w, mint, new in (("A", "H1", True), ("C", "H2", True), ("B", "H3", False)):
                    f.write(json.dumps({"kind": "up", "new": new, "ts": now - 30, "wallet": w, "mint": mint,
                                        "now": 10, "prev": 0}) + "\n")
            t.state["offsets"]["schnell_hold"] = 0
            got = sorted((c["src"], c["mint"]) for c in t.candidates(now) if c["src"] == "fomo-schnell")
            self.assertEqual(got, [("fomo-schnell", "H1"), ("fomo-schnell", "MA"), ("fomo-schnell", "MB")])

    def test_fast_source_not_in_total(self):
        from memetracker.papertrader import dedupe
        trades = [{"src": "fomo-schnell", "mint": "X", "entry_ts": 1}, {"src": "fomo", "mint": "Y", "entry_ts": 2}]
        self.assertEqual([t["src"] for t in dedupe(trades)], ["fomo"])


class SafeFomoTest(unittest.TestCase):
    def test_safe_sources_copy_fomo_candidates_and_check_on_entry(self):
        import autotrader as at
        class Jup:
            def prices(self, mints):
                return {m: {"usd": 1.0, "liq": 8000.0} for m in mints}

            def quote(self, a, b, amount):
                return {"outAmount": "1000", "priceImpactPct": "0.01"}
        with tempfile.TemporaryDirectory() as d:
            kol, pt, out = (os.path.join(d, x) for x in ("kol", "pt", "out"))
            for x in (kol, pt, out):
                os.makedirs(x)
            json.dump({"A": {"group": "fomo"}}, open(os.path.join(kol, "wallets.json"), "w"))
            now = time.time()
            with open(os.path.join(kol, "holdings.jsonl"), "w") as f:
                f.write(json.dumps({"kind": "up", "new": True, "ts": now, "wallet": "A", "mint": "M",
                                    "now": 100, "prev": 0}) + "\n")
            t = Trader(argparse.Namespace(folder=out, kol=kol, papiertest=pt, vorauswahl=None, alle=False))
            t.state["offsets"] = {"hold": 0, "obs": 0}
            srcs = sorted(c["src"] for c in t.candidates(now))
            self.assertEqual(srcs, ["fomo", "fomo-roh", "fomo-sicher", "fomo-sicher-lp"])
            t.jup, t.sol_usd = Jup(), 150.0
            orig = (at.mint_danger, at.lp_danger)
            try:
                at.mint_danger = lambda m: None
                at.lp_danger = lambda m: "Liquidität nur 0 % gesperrt"
                for src in ("fomo-sicher", "fomo-sicher-lp"):
                    t.enter({"ts": now, "mint": "M", "wallet": "A", "src": src, "tokens": 100}, now)
                self.assertEqual([p["src"] for p in t.state["open"].values()], ["fomo-sicher"])
                at.mint_danger = lambda m: "Freeze-Authority (Honeypot-Gefahr)"
                t.enter({"ts": now, "mint": "N", "wallet": "A", "src": "fomo-sicher", "tokens": 100}, now)
                self.assertEqual(len(t.state["open"]), 1)
            finally:
                at.mint_danger, at.lp_danger = orig

    def test_safe_sources_not_in_total(self):
        from memetracker.papertrader import dedupe
        trades = [{"src": "fomo-sicher", "mint": "X", "entry_ts": 1}, {"src": "fomo-sicher-lp", "mint": "Z", "entry_ts": 1},
                  {"src": "fomo", "mint": "Y", "entry_ts": 2}]
        self.assertEqual([t["src"] for t in dedupe(trades)], ["fomo"])


class MigratedTest(unittest.TestCase):
    """Quelle "migriert" (Nachtrag 13.12. 16:40 UTC): frisch zu PumpSwap migrierte Coins."""

    @staticmethod
    def row(now, key="solana:M", dex="pumpswap", pool_age=120, liq=9000, row_age=5, signal=None):
        ts = now - row_age
        return {"ts": ts, "key": key, "signal": signal, "stage": "rejected",
                "market": {"dex": dex, "created_at_ms": (ts - pool_age) * 1000, "liquidity_usd": liq,
                           "symbol": "JEMO"}}

    def test_rule(self):
        from autotrader import migrated
        now = time.time()
        self.assertTrue(migrated(self.row(now), now))
        self.assertTrue(migrated(self.row(now, pool_age=599), now))
        self.assertFalse(migrated(self.row(now, pool_age=601), now))           # Pool älter als 10 min
        self.assertFalse(migrated(self.row(now, liq=4999), now))               # zu wenig Liquidität
        self.assertFalse(migrated(self.row(now, dex="pumpfun"), now))          # noch auf der Bonding-Curve
        self.assertFalse(migrated(self.row(now, key="base:0xM"), now))         # nur Solana
        self.assertFalse(migrated(self.row(now, row_age=121), now))            # zu spät eingelesen
        self.assertFalse(migrated({"ts": now, "key": "solana:M", "market": {"dex": "pumpswap"}}, now))

    def test_candidate_from_paper_test_rows(self):
        with tempfile.TemporaryDirectory() as d:
            kol, pt, out = (os.path.join(d, x) for x in ("kol", "pt", "out"))
            for x in (kol, pt, out):
                os.makedirs(x)
            json.dump({}, open(os.path.join(kol, "wallets.json"), "w"))
            now = time.time()
            with open(os.path.join(pt, "beobachtungen.jsonl"), "w") as f:
                f.write(json.dumps(self.row(now)) + "\n")
                f.write(json.dumps(self.row(now, key="solana:OLD", pool_age=3600)) + "\n")
                f.write(json.dumps(self.row(now, key="solana:B", signal="BUY", pool_age=3600, dex="raydium")) + "\n")
            t = Trader(argparse.Namespace(folder=out, kol=kol, papiertest=pt, vorauswahl=None, alle=True))
            t.state["offsets"] = {"hold": 0, "obs": 0}
            got = sorted((c["src"], c["mint"]) for c in t.candidates(now))
            self.assertEqual(got, [("bot", "B"), ("migriert", "M")])


class NotInAllTest(unittest.TestCase):
    def test_fomo_roh_not_in_total(self):
        from memetracker.papertrader import dedupe
        trades = [{"src": "fomo-roh", "mint": "X", "entry_ts": 1}, {"src": "konsens", "mint": "Y", "entry_ts": 2}]
        self.assertEqual([t["src"] for t in dedupe(trades)], ["konsens"])

    def test_migriert_not_in_total(self):
        from memetracker.papertrader import dedupe
        trades = [{"src": "migriert", "mint": "X", "entry_ts": 1}, {"src": "fomo", "mint": "Y", "entry_ts": 2}]
        self.assertEqual([t["src"] for t in dedupe(trades)], ["fomo"])

if __name__ == "__main__":
    unittest.main()
