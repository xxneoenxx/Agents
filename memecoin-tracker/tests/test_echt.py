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

    def test_no_buy_after_buy_deadline(self):
        self.a.kauf_bis = time.time() - 1
        self.e.maybe_buy(self.cand("fomo", "A"), time.time(), {})
        self.assertEqual(self.swaps, [])


if __name__ == "__main__":
    unittest.main()
