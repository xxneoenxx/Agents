"""Echter Kleinst-Test (echt.py): Entscheidungen mit Attrappen statt Chain/Jupiter."""
import argparse
import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest

_D = os.path.join(os.path.dirname(__file__), "..", "tools", "autotrader")
sys.path.insert(0, _D)
_spec = importlib.util.spec_from_file_location("echt", os.path.join(_D, "echt.py"))
echt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(echt)


class FakeChain:
    def __init__(self, lamports):
        self.lam, self.tokens, self.freeze = lamports, {}, set()

    def call(self, method, params):
        assert method == "getAccountInfo"
        info = {"freezeAuthority": "X" if params[0] in self.freeze else None, "mintAuthority": None}
        return {"value": {"data": {"parsed": {"info": info}}}}

    def balance(self, owner):
        return self.lam

    def token_accounts(self, owner):
        return [{"mint": m, "raw": r, "decimals": 6, "account": "A" + m, "program": "P"} for m, r in self.tokens.items()]

    def token_raw(self, owner, mint):
        return self.tokens.get(mint, 0)

    def token_balance(self, owner, mint):
        return self.tokens.get(mint, 0), 6


class FakeWallet:
    pubkey = "W"


class FakeJup:
    def __init__(self, usd=0.001, liq=8000.0):
        self.usd, self.liq = usd, liq

    def prices(self, mints):
        out = {m: {"usd": self.usd, "liq": self.liq} for m in mints}
        out[echt.SOL] = {"usd": 150.0, "liq": 1e9}
        return out


class EchtTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        kol, pt, out = (os.path.join(self.d.name, x) for x in ("kol", "pt", "out"))
        for x in (kol, pt, out):
            os.makedirs(x)
        json.dump({}, open(os.path.join(kol, "wallets.json"), "w"))
        now = time.time()
        self.a = argparse.Namespace(folder=out, kol=kol, papiertest=pt, schnell=None, wallet=None, bis=now + 3600,
                                    kauf_bis=now + 1800, stopp=15.0, minuten=1, trocken=False)
        self.chain = FakeChain(int(0.2 * 1e9))                  # 0,2 SOL ≈ 27,8 € bei 150 $
        self.e = echt.Echt(self.a, chain=self.chain, wallet=FakeWallet())
        self.e.cands.jup = FakeJup()
        self.swaps = []

        def fake_swap(chain, wallet, i, o, amount, slip, log=print):
            self.swaps.append((i, o, amount, slip))
            if i == echt.SOL:
                chain.lam -= amount
                chain.tokens[o] = chain.tokens.get(o, 0) + 1000
            else:
                chain.tokens[i] -= amount
                chain.lam += int(0.05 * 1e9)
            return {"quote": {"priceImpactPct": "0.01"}, "sig": "S", "ok": True, "err": None}
        self._orig = (echt.swap, echt.dex_prices, echt.time.sleep)
        echt.swap, echt.dex_prices, echt.time.sleep = fake_swap, (lambda mints: {}), (lambda s: None)

    def tearDown(self):
        echt.swap, echt.dex_prices, echt.time.sleep = self._orig
        self.d.cleanup()

    def cand(self, src, mint, tokens=100000):
        return {"src": src, "mint": mint, "ts": time.time() - 20, "tokens": tokens, "wallet": "X", "name": "n"}

    def test_only_fomo_sources_and_max_two_open(self):
        now = time.time()
        for src, m in (("konsens", "K"), ("fomo", "A"), ("fomo-schnell", "A"), ("fomo-neu", "B"), ("fomo", "C")):
            self.chain.lam = int(0.5 * 1e9)
            self.e.maybe_buy(self.cand(src, m), now, {})
        self.assertEqual(sorted(p["mint"] for p in self.e.state["open"].values()), ["A", "B"])
        self.assertEqual(len(self.swaps), 2)

    def test_small_wallet_buy_and_stop_rule(self):
        self.e.maybe_buy(self.cand("fomo", "A", tokens=10), time.time(), {})   # Kauf der Wallet nur 0,01 $
        self.assertEqual(self.swaps, [])
        self.a.stopp = 40.0                                                       # Konto ≈ 27,8 € < 40 €
        self.e.maybe_buy(self.cand("fomo", "B"), time.time(), {})
        self.assertEqual(self.swaps, [])

    def test_stake_capped_by_balance_minus_reserve(self):
        self.e.maybe_buy(self.cand("fomo", "A"), time.time(), {})
        lam = self.swaps[0][2]
        self.assertLessEqual(lam / 1e9, 0.2 - echt.RESERVE_SOL + 1e-9)
        self.assertAlmostEqual(lam / 1e9, min(15 * echt.EUR_USD / 150.0, 0.2 - echt.RESERVE_SOL), places=6)

    def test_stop_loss_and_day_end_sell(self):
        self.e.maybe_buy(self.cand("fomo", "A"), time.time(), {})
        pos = next(iter(self.e.state["open"].values()))
        pos["mid_at_entry"] = 1.0
        self.e.step(time.time(), {"A": 0.70})                                     # −30 % → Notbremse
        self.assertEqual(self.e.state["open"], {})
        self.assertEqual(self.swaps[-1][0], "A")
        self.e.state["lock"] = {}
        self.chain.lam = int(0.5 * 1e9)
        self.e.maybe_buy(self.cand("fomo", "B"), time.time(), {})
        self.a.bis = time.time() - 1
        self.e.step(time.time(), {"B": 1.0})
        self.assertEqual(self.e.state["open"], {})
        rows = [json.loads(l) for l in open(os.path.join(self.a.folder, "trades.jsonl"))]
        self.assertEqual([r["why"] for r in rows][-1], "Tagesende")

    def test_error_in_round_does_not_stop(self):
        calls = []

        def boom(n):
            calls.append(n)
            raise RuntimeError("RPC 429")
        self.e.loop_once = boom
        self.a.minuten = 0.0005                                                   # 0,03 s
        self.e.run()
        self.assertTrue(calls)
        logs = open(os.path.join(self.a.folder, "log.jsonl")).read()
        self.assertIn("Fehler in der Runde", logs)

    def test_second_trader_refuses_to_start(self):
        with open(os.path.join(self.a.folder, "lock.pid"), "w") as fh:
            fh.write("1")                                                       # PID 1 läuft immer
        ran = []
        self.e.loop_once = lambda n: ran.append(n)
        self.e.run()
        self.assertEqual(ran, [])

    def test_never_buys_freezable_coin(self):
        self.chain.freeze.add("F")
        self.e.maybe_buy(self.cand("fomo", "F"), time.time(), {})
        self.assertEqual(self.swaps, [])
        logs = open(os.path.join(self.a.folder, "log.jsonl")).read()
        self.assertIn("einfrieren", logs)

    def test_old_read_offsets_are_dropped(self):
        st = os.path.join(self.a.folder, "kandidaten", "state.json")
        json.dump({"offsets": {"obs": 5, "hold": 7}, "open": {}, "lock": {}, "recent": {}}, open(st, "w"))
        e = echt.Echt(self.a, chain=self.chain, wallet=FakeWallet())
        self.assertEqual(e.cands.state["offsets"], {})

    def test_no_buy_after_buy_deadline(self):
        self.a.kauf_bis = time.time() - 1
        self.e.maybe_buy(self.cand("fomo", "A"), time.time(), {})
        self.assertEqual(self.swaps, [])


class GrosshalterTest(unittest.TestCase):
    """Strategie grosshalter (Abendtest 18.12.): nur migriert, Messung von holderlog, 20–90 %, Rug-Sperre, fest50."""
    cand = EchtTest.cand
    tearDown = EchtTest.tearDown

    def setUp(self):
        EchtTest.setUp(self)
        self.holder_f = os.path.join(self.d.name, "holder.jsonl")
        open(self.holder_f, "w").close()
        self.a.strategie, self.a.holder, self.a.einsatz, self.a.plaetze = "grosshalter", self.holder_f, 10.0, 4
        self.e = echt.Echt(self.a, chain=self.chain, wallet=FakeWallet())
        self.e.cands.jup = FakeJup()
        self.chain.lam = int(1.0 * 1e9)

    def messung(self, mint, top1, risks=(), ts=None, **kw):
        rec = {"mint": mint, "ts": ts or time.time() - 18, "top1_pct": top1, "top10_pct": top1 + 2, "holders": 80,
               "risks": None if risks is None else list(risks), **kw}
        with open(self.holder_f, "a") as f:
            f.write(json.dumps(rec) + "\n")

    def logs(self):
        return " ".join(json.loads(l)["msg"] for l in open(os.path.join(self.a.folder, "log.jsonl")))

    def run_round(self, cands):
        self.e.cands.candidates = lambda now: cands
        self.e.cands.save = lambda: None
        self.e.loop_once(1)

    def test_buys_only_migriert_with_grosshalter_20_bis_90(self):
        self.messung("A", 45.0)
        self.messung("B", 12.0)
        self.messung("C", 95.0)
        self.messung("D", 60.0, ts=time.time() - 400)                        # Messung zu alt (> 90 s)
        self.run_round([self.cand("migriert", m) for m in "ABCD"] + [self.cand("fomo", "E")])
        self.assertEqual([p["mint"] for p in self.e.state["open"].values()], ["A"])
        self.assertEqual(self.e.state["open"][next(iter(self.e.state["open"]))]["top1_pct"], 45.0)
        self.assertIn("D", self.e.wartend)                                    # wartet noch auf eine Messung
        logs = self.logs()
        self.assertIn("größter Halter 12.0 %", logs)
        self.assertIn("größter Halter 95.0 %", logs)

    def test_waits_for_measurement_then_skips(self):
        self.run_round([self.cand("migriert", "A")])
        self.assertEqual(self.swaps, [])
        self.assertIn("A", self.e.wartend)
        self.messung("A", 50.0)                                               # Messung kommt eine Runde später
        self.run_round([])
        self.assertEqual(len(self.swaps), 1)
        self.e.wartend["Z"] = (self.cand("migriert", "Z"), time.time() - echt.GH_WARTEN_S - 1)
        self.run_round([])
        self.assertNotIn("Z", self.e.wartend)
        self.assertIn("keine Großhalter-Messung", self.logs())

    def test_rug_sperre(self):
        self.e.cands.jup = FakeJup(liq=40000.0)
        self.messung("A", 30.0, risks=[echt.hl.LP_OFFEN])                     # LP offen + 40k → gesperrt
        self.messung("B", 30.0, risks=[])                                     # LP gesperrt + 40k → kaufen
        self.messung("C", 30.0, risks=None)                                   # LP unbekannt + 40k → gesperrt
        self.run_round([self.cand("migriert", m) for m in "ABC"])
        self.assertEqual([p["mint"] for p in self.e.state["open"].values()], ["B"])
        self.assertIn("Rug-Muster", self.logs())

    def test_four_places_ten_euro_and_fest50(self):
        for m in "ABCDE":
            self.messung(m, 70.0)
        self.run_round([self.cand("migriert", m) for m in "ABCDE"])
        self.assertEqual(len(self.e.state["open"]), 4)
        self.assertAlmostEqual(self.swaps[0][2] / 1e9, 10 * echt.EUR_USD / 150.0, places=6)
        pos = next(iter(self.e.state["open"].values()))
        pos["mid_at_entry"] = 1.0
        self.e.step(time.time(), {pos["mint"]: 1.55})                         # +55 % → fest50 verkauft alles
        self.assertEqual(len(self.e.state["open"]), 3)
        self.assertEqual(self.e.policy, echt.POLICIES["fest50"])

    def test_freezable_coin_never_bought(self):
        self.chain.freeze.add("A")
        self.messung("A", 50.0)
        self.run_round([self.cand("migriert", "A")])
        self.assertEqual(self.swaps, [])


if __name__ == "__main__":
    unittest.main()
