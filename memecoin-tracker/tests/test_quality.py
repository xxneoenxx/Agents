"""Datenlage je Scan: ausgefallene Prüfquellen sollen in der Statuszeile auffallen."""
from __future__ import annotations

import unittest

from memetracker.safety import SafetyReport
from memetracker.scanner import data_quality
from tests.test_tracker import make_market


def market(i, buyers=True):
    m = make_market(address=f"Tok{i:040d}"[-44:])
    if not buyers:
        m.buyers, m.sellers = {}, {}
    return m


class DataQualityTest(unittest.TestCase):
    def test_all_fine_gives_no_warning(self):
        deep = [market(i) for i in range(8)]
        reports = [SafetyReport(checked=True) for _ in deep]
        q = data_quality(deep, reports)
        self.assertEqual((q["checked"], q["unchecked"], q["warning"]), (8, 0, ""))

    def test_source_outage_is_summarized(self):
        deep = [market(i) for i in range(8)]
        reports = []
        for i in range(8):
            rep = SafetyReport(checked=i >= 3)
            if i < 4:
                rep.errors.append("GET https://api.rugcheck.xyz/v1/tokens/x/report fehlgeschlagen: timed out")
            reports.append(rep)
        q = data_quality(deep, reports)
        self.assertEqual(q["unchecked"], 3)
        self.assertEqual(q["source_errors"], {"RugCheck": 4})
        self.assertIn("3 von 8 Coins ohne Sicherheitsdaten", q["warning"])
        self.assertIn("RugCheck bei 4 von 8 Prüfungen nicht erreichbar", q["warning"])

    def test_single_error_and_unknown_pool_do_not_warn(self):
        deep = [market(i) for i in range(8)]
        reports = [SafetyReport(checked=True) for _ in deep]
        reports[0].errors.append("Honeypot.is: GET https://api.honeypot.is/v2/IsHoneypot fehlgeschlagen: timed out")
        self.assertEqual(data_quality(deep, reports)["warning"], "")

    def test_missing_buyer_counts_are_reported(self):
        deep = [market(i, buyers=i >= 5) for i in range(8)]
        q = data_quality(deep, [SafetyReport(checked=True) for _ in deep])
        self.assertEqual(q["buyers_estimated"], 5)
        self.assertIn("Käuferzahlen bei 5 von 8 Coins nur geschätzt", q["warning"])


if __name__ == "__main__":
    unittest.main()
