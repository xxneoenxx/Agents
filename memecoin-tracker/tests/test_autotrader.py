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

if __name__ == "__main__":
    unittest.main()
