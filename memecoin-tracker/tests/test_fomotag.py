import importlib.util
import os
import unittest

_P = os.path.join(os.path.dirname(__file__), "..", "tools", "autotrader", "fomotag.py")
_spec = importlib.util.spec_from_file_location("fomotag", _P)
ft = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ft)


def tr(src, mint, t, r, dauer=300):
    return {"src": src, "mint": mint, "entry_ts": t, "close_ts": t + dauer, "pol": {"nachziehen": {"ret": r}}}


class FomoTagTest(unittest.TestCase):
    def test_bilanz_counts_each_coin_once_and_ignores_other_sources(self):
        t0 = ft.TAG_AB + 3600
        rows = [tr("fomo", "A", t0, 0.5), tr("fomo-konsens", "A", t0 + 10, 0.4), tr("fomo-schnell", "A", t0 - 120, 0.6),
                tr("fomo-schnell", "B", t0 + 50, -0.2), tr("konsens", "C", t0, -0.9), tr("fomo", "D", ft.TAG_AB - 5, 1.0)]
        out = "\n".join(ft.bericht(rows, [], ft.TAG_AB, ft.TAG_BIS))
        self.assertIn("Fomo gesamt       2 Trades", out)           # A und B, C ist keine Fomo-Quelle, D ist von gestern
        self.assertIn("1 Coins zusätzlich", out)                    # B nur über fomo-schnell
        self.assertIn("+2.0 min früher", out)                       # A: fomo-schnell 120 s vor fomo

    def test_realistisch_max_four_open(self):
        rows = [tr("fomo", str(i), 100 + i, 0.1, dauer=1000) for i in range(6)]
        self.assertEqual(len(ft.realistisch(rows)), 4)


if __name__ == "__main__":
    unittest.main()
