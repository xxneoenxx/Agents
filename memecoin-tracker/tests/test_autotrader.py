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


class WalTest(unittest.TestCase):
    """Wal-Ausstieg (Nachtrag 17.12.): der größte Halter wird während Großhalter-Positionen beobachtet."""

    def test_decide_sells_all_when_whale_left_otherwise_like_base(self):
        st = {}
        self.assertEqual(decide(POLICIES["fest50+wal"], st, 0.1, 30), 0.0)
        st["wal_raus"] = True
        self.assertEqual(decide(POLICIES["fest50+wal"], st, 0.1, 40), 1.0)
        path = [(30, .3), (60, .55), (90, .9), (120, 1.2), (150, 1.0), (180, .75), (600, .7)]
        for k, base in (("fest50+wal", "fest50"), ("nachziehen+wal", "nachziehen")):
            self.assertEqual(run(k, path), run(base, path))
            self.assertEqual(run(k, [(10, -.3)]), run(base, [(10, -.3)]))

    @staticmethod
    def trader(d):
        kol, pt, out = (os.path.join(d, x) for x in ("kol", "pt", "out"))
        for x in (kol, pt, out):
            os.makedirs(x)
        json.dump({}, open(os.path.join(kol, "wallets.json"), "w"))
        return Trader(argparse.Namespace(folder=out, kol=kol, papiertest=pt, vorauswahl=None, alle=True)), out

    @staticmethod
    def pos(mint, entry, src="migriert"):
        return {"id": f"{int(entry)}-{src}-{mint}", "src": src, "mint": mint, "name": "X", "wallet": None,
                "signal_ts": entry, "entry_ts": entry, "stake_sol": 0.1, "liq": 9000.0, "impact": 0.0,
                "tokens": 1000, "mid_at_entry": 1.0,
                "pol": {k: {"held": 1.0, "sol_back": 0.0, "peak": 0.0} for k in POLICIES
                        if not POLICIES[k].get("wal") and not POLICIES[k].get("warte")}}

    @staticmethod
    def watch(p, konto, menge0=1000):
        import autotrader as at
        p["wal"] = {"konto": konto, "menge0": menge0, "top1": 60.0, "rest": 1.0, "art": None}
        for w, base in at.WAL_POLICIES.items():
            p["pol"][w] = dict(p["pol"][base])

    def test_entry_creates_no_whale_rules(self):
        import autotrader as at

        class Jup:
            def prices(self, mints):
                return {m: {"usd": 1.0, "liq": 8000.0} for m in mints}

            def quote(self, a, b, amount):
                return {"outAmount": "1000", "priceImpactPct": "0.01"}
        with tempfile.TemporaryDirectory() as d:
            t, _ = self.trader(d)
            t.jup, t.sol_usd = Jup(), 150.0
            orig = at.mint_danger
            at.mint_danger = lambda m: None
            try:
                t.enter({"ts": time.time(), "mint": "M", "wallet": None, "src": "migriert", "name": "X"}, time.time())
            finally:
                at.mint_danger = orig
            p = next(iter(t.state["open"].values()))
            self.assertIn("fest50", p["pol"])
            self.assertFalse(any(k in p["pol"] for k in at.WAL_POLICIES))

    def test_reads_holder_file_and_assigns_only_large_holders(self):
        with tempfile.TemporaryDirectory() as d:
            t, out = self.trader(d)
            now = time.time()
            t.state["open"] = {"a": self.pos("M1", now - 30), "b": self.pos("M2", now - 30),
                               "c": self.pos("M3", now - 200), "d": self.pos("M4", now - 30, src="konsens"),
                               "e": self.pos("M6", now - 30), "f": self.pos("M7", now - 30)}
            t.state["open"]["a"]["pol"]["fest50"]["peak"] = 0.2            # bisheriger Zustand wird übernommen
            path = os.path.join(out, "holder.jsonl")
            t.wal_lesen()                                                   # Datei fehlt noch: nichts passiert
            with open(path, "w") as f:
                for rec in ({"mint": "M1", "ts": now - 29, "top1_pct": 70.0, "top10_pct": 72.0, "top1_addr": "K1",
                             "top1_amount": 700, "top1_art": None},
                            {"mint": "M2", "ts": now - 29, "top1_pct": 10.0, "top10_pct": 20.0, "top1_addr": "K2",
                             "top1_amount": 100},
                            {"mint": "M4", "ts": now - 29, "top1_pct": 70.0, "top10_pct": 72.0, "top1_addr": "K4",
                             "top1_amount": 700},
                            {"mint": "M6", "ts": now - 29, "top1_pct": 70.0, "top10_pct": 72.0},   # alte Messung ohne Konto
                            {"mint": "M7", "ts": now - 29, "top1_pct": 0.0, "top10_pct": 0, "holders": 0}):  # leer
                    f.write(json.dumps(rec) + "\n")
            rec5 = json.dumps({"mint": "M5", "ts": now - 29, "top1_pct": 50.0, "top10_pct": 55.0, "top1_addr": "K5",
                               "top1_amount": 5})
            with open(path, "a") as f:
                f.write(rec5[:20])                                          # halbe Zeile: noch nicht lesen
            t.wal_lesen()
            t.wal_zuordnen(now)
            self.assertNotIn("M5", t.holder_recs)
            with open(path, "a") as f:
                f.write(rec5[20:] + "\n")
            t.wal_lesen()
            self.assertIn("M5", t.holder_recs)
            a, b, c, dd, e = (t.state["open"][k] for k in "abcde")
            self.assertEqual(a["wal"], {"konto": "K1", "menge0": 700, "top1": 70.0, "rest": 2.0, "art": None})
            self.assertEqual(a["pol"]["fest50+wal"], a["pol"]["fest50"])
            self.assertIsNot(a["pol"]["fest50+wal"], a["pol"]["fest50"])
            self.assertEqual(a["pol"]["nachziehen+wal"], a["pol"]["nachziehen"])
            self.assertIsNone(b["wal"])                                     # kein Großhalter
            self.assertNotIn("fest50+wal", b["pol"])
            self.assertIsNone(c["wal"])                                     # keine Messung, Einstieg zu lange her
            self.assertNotIn("wal", dd)                                     # andere Quellen: nichts
            self.assertIsNone(e["wal"])                                     # Messung ohne Konto des Halters
            self.assertNotIn("wal", t.state["open"]["f"])                   # leerer Bericht zählt nicht, wartet weiter

    def test_balance_check_marks_whale_exit(self):
        import autotrader as at
        with tempfile.TemporaryDirectory() as d:
            t, _ = self.trader(d)
            now = time.time()
            p1, p2, p3 = self.pos("M1", now - 30), self.pos("M2", now - 30), self.pos("M3", now - 30)
            self.watch(p1, "K1")
            self.watch(p2, "K2")
            p1["last_r"] = 0.12
            t.state["open"] = {"a": p1, "b": p2}
            calls = []
            answers = [[{"data": {"parsed": {"info": {"tokenAmount": {"amount": "960"}}}}}, None],   # 4 %, geschlossen
                       [{"data": {"parsed": {"info": {"tokenAmount": {"amount": "700"}}}}}]]          # 30 % abgegeben

            def fake(url, body=None, timeout=15):
                calls.append(body["params"][0])
                return {"result": {"value": answers[len(calls) - 1]}}
            orig = at._get_json
            at._get_json = fake
            try:
                t.wal_pruefen(now)
                t.wal_pruefen(now + 5)                                      # innerhalb des Takts: keine Abfrage
                self.assertEqual(calls, [["K1", "K2"]])
                self.assertNotIn("wal_5", p1)
                self.assertNotIn("wal_raus", p1)
                self.assertEqual(p2["wal_raus"][1], 1.0)
                self.assertTrue(p2["pol"]["fest50+wal"]["wal_raus"])
                self.assertTrue(p2["pol"]["nachziehen+wal"]["wal_raus"])
                self.assertNotIn("wal_raus", p2["pol"]["fest50"])
                t.wal_pruefen(now + 11)
                self.assertEqual(calls[-1], ["K1"])                         # M2 wird nicht mehr abgefragt
                self.assertEqual(p1["wal_5"][1:], [0.3, 0.12])
                self.assertEqual(p1["wal_raus"][1:], [0.3, 0.12])
                self.watch(p3, "K3")
                t.state["open"]["c"] = p3

                def boom(*a, **k):
                    raise OSError("weg")
                at._get_json = boom
                t.wal_pruefen(now + 30)
                self.assertEqual(t.wal_fehler, 1)
                self.assertNotIn("wal_raus", p3)
            finally:
                at._get_json = orig

    def test_step_sells_whale_rules_and_close_logs_details(self):
        class Jup:
            def prices(self, mints):
                return {m: {"usd": 1.1, "liq": 8000.0} for m in mints}

            def quote(self, a, b, amount):
                return {"outAmount": str(int(0.11e9 * amount / 1000)), "priceImpactPct": "0"}
        with tempfile.TemporaryDirectory() as d:
            t, out = self.trader(d)
            t.jup = Jup()
            now = time.time()
            p = self.pos("M1", now - 60)
            self.watch(p, "K1")
            for k in ("fest50+wal", "nachziehen+wal"):
                p["pol"][k]["wal_raus"] = True
            p["wal_raus"] = [50, 0.5, 0.1]
            t.state["open"] = {"a": p}
            t.last_wal = now                                                # keine RPC-Abfrage in diesem Test
            t.step(now)
            self.assertEqual(p["pol"]["fest50+wal"]["held"], 0.0)
            self.assertEqual(p["pol"]["nachziehen+wal"]["held"], 0.0)
            self.assertEqual(p["pol"]["fest50"]["held"], 1.0)              # Grundregeln laufen weiter
            t.close("a", p, now + 1)
            t.log_f.flush()
            rec = json.loads(open(os.path.join(out, "trades.jsonl")).readline())
            self.assertEqual(rec["wal"]["konto"], "K1")
            self.assertEqual(rec["wal_raus"], [50, 0.5, 0.1])
            self.assertGreater(rec["pol"]["fest50+wal"]["ret"], 0.05)
            self.assertNotIn("wal_5", rec)
            self.assertEqual(rec["last_seen"], 60)                          # letzter Preis 60 s nach dem Einstieg


class WarteTest(unittest.TestCase):
    """Warte-Einstieg (Nachtrag 19.12.): 60 s warten, nur kaufen, wenn der größte Halter noch hält."""

    class Jup:
        def __init__(self):
            self.usd = 1.0

        def prices(self, mints):
            return {m: {"usd": self.usd, "liq": 8000.0} for m in mints}

        def quote(self, a, b, amount):
            if a == "So11111111111111111111111111111111111111112":      # Kauf: Token für den Einsatz
                return {"outAmount": str(int(amount / 1e9 * 1000 / self.usd / 0.1)), "priceImpactPct": "0"}
            return {"outAmount": str(int(amount * self.usd * 0.1e9 / 1000)), "priceImpactPct": "0"}

    def test_zuordnen_creates_waiting_rule(self):
        import autotrader as at
        with tempfile.TemporaryDirectory() as d:
            t, out = WalTest.trader(d)
            now = time.time()
            t.state["open"] = {"a": WalTest.pos("M1", now - 20)}
            self.assertNotIn(at.WARTE_POLICY, t.state["open"]["a"]["pol"])
            with open(os.path.join(out, "holder.jsonl"), "w") as f:
                f.write(json.dumps({"mint": "M1", "ts": now - 19, "top1_pct": 60.0, "top10_pct": 62.0,
                                    "top1_addr": "K1", "top1_amount": 600}) + "\n")
            t.wal_lesen()
            t.wal_zuordnen(now)
            self.assertTrue(t.state["open"]["a"]["pol"][at.WARTE_POLICY]["wartet"])

    def _run(self, wal_raus=None, geprueft=55, path=((30, 1.0), (61, 1.2), (120, 1.8))):
        import autotrader as at
        with tempfile.TemporaryDirectory() as d:
            t, out = WalTest.trader(d)
            jup = self.Jup()
            t.jup = jup
            t0 = time.time() - 1000
            p = WalTest.pos("M1", t0)
            WalTest.watch(p, "K1")
            p["pol"][at.WARTE_POLICY] = {"held": 1.0, "sol_back": 0.0, "peak": 0.0, "wartet": True}
            if wal_raus:
                p["wal_raus"] = wal_raus
            if geprueft is not None:
                p["wal_geprueft"] = geprueft
            t.state["open"] = {"a": p}
            t.last_wal = t0 + 10_000                                    # keine RPC-Abfrage in diesem Test
            for age, usd in path:
                jup.usd = usd
                t.step(t0 + age)
            st = p["pol"][at.WARTE_POLICY]
            for k, s in p["pol"].items():                               # alles andere schließen und protokollieren
                s["held"] = 0.0
            t.close("a", p, t0 + 2000)
            t.log_f.flush()
            rec = json.loads(open(os.path.join(out, "trades.jsonl")).readline())
            return st, rec["pol"][at.WARTE_POLICY], rec["pol"]["fest50"]

    def test_buys_after_wait_and_counts_from_new_price(self):
        st, res, base = self._run()
        self.assertEqual(st["t0"], 61)
        self.assertAlmostEqual(st["mid0"], 1.2)
        # ab dem späteren Kauf (1,2) bis 1,8 = +50 % -> festes Ziel, Gewinn etwa +50 % (fest50 vom Einstieg 1,0: +80 %)
        self.assertAlmostEqual(res["ret"], 0.5, delta=0.02)
        self.assertEqual(res["t0"], 61)
        self.assertEqual(res["exits"][0][0], 59)                        # Haltezeit ab dem späteren Kauf

    def test_no_buy_when_whale_sold(self):
        st, res, _ = self._run(wal_raus=[40, 0.5, 0.0])
        self.assertIsNone(res["ret"])
        self.assertIn("nicht gekauft", res["why"])

    def test_waits_for_fresh_balance_check_then_gives_up(self):
        st, res, _ = self._run(geprueft=20, path=((61, 1.0), (100, 1.0), (125, 1.0)))
        self.assertIsNone(res["ret"])
        self.assertIn("keine Bestandsabfrage", res["why"])


if __name__ == "__main__":
    unittest.main()
