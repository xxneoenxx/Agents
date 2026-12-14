import importlib.util
import os
import unittest

_P = os.path.join(os.path.dirname(__file__), "..", "tools", "autotrader", "sicher_eval.py")
_spec = importlib.util.spec_from_file_location("sicher_eval", _P)
se = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(se)


def tr(i, mint, t, r, wallet="W", dauer=300):
    return {"id": str(i), "src": "fomo-sicher", "mint": mint, "wallet": wallet, "entry_ts": t, "close_ts": t + dauer,
            "pol": {"nachziehen": {"ret": r}}}


class SicherEvalTest(unittest.TestCase):
    def test_honeypot_correction_and_conditions(self):
        rows = [tr(i, f"M{i}", 1000 + 400 * i, 0.2) for i in range(30)] + [tr(99, "HP", 99999, 1.0)]
        r = se.bewerten(rows, lambda w, m: m == "HP")
        self.assertEqual(r["honeypots"], 1)
        self.assertEqual(r["n"], 31)
        self.assertTrue(r["bed"]["1 mind. 30 Trades"])
        self.assertAlmostEqual(r["sum_eur"], 15 * (30 * 0.2 - 1.0))
        self.assertTrue(r["ok"])

    def test_too_few_trades_fail(self):
        r = se.bewerten([tr(i, f"M{i}", 1000 + 400 * i, 0.5) for i in range(10)], None)
        self.assertFalse(r["ok"])
        self.assertFalse(r["bed"]["1 mind. 30 Trades"])

    def test_budget_sim_max_two_open(self):
        rows = [tr(i, f"M{i}", 1000 + i, 1.0, dauer=1000) for i in range(3)]     # 3 gleichzeitig, nur 2 passen
        self.assertAlmostEqual(se.budget_sim(rows, {r["id"]: 1.0 for r in rows}), 60.0)


if __name__ == "__main__":
    unittest.main()
