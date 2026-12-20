import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "vault"))
import vault  # noqa: E402


HOLDER = """  Zusatzvariante Großhalter 20–90 % (ab 16.12. 07:00 Uhr, Bedingungen: ≥40 Trades, Ø>0, untere Spanne >0): 529 Tr. Ø -0.5 % (-6..+5), Summe -36 €, mit Fomo-Gebühr -353 €, Bedingungen ✓✗✗
    gleiche Trades: fest50 Ø -1.7 % = -109 €
  Zusatzvariante Großhalter 20–90 % nur werktags 8–20 Uhr, fest50 (ab 21.12. 08:00 Uhr): noch keine Trades
"""


class BlockTest(unittest.TestCase):
    def test_block_ersetzen_idempotent(self):
        t = "a\n<!-- AUTO:X START -->\nalt\n<!-- AUTO:X END -->\nb\n"
        t1 = vault.block_ersetzen(t, "X", "neu")
        self.assertIn("neu", t1)
        self.assertNotIn("alt", t1)
        self.assertTrue(t1.startswith("a\n") and t1.endswith("b\n"))
        self.assertEqual(vault.block_ersetzen(t1, "X", "neu"), t1)

    def test_block_anhaengen(self):
        t1 = vault.block_ersetzen("kopf\n", "Y", "inhalt")
        self.assertIn("<!-- AUTO:Y START -->\ninhalt\n<!-- AUTO:Y END -->", t1)

    def test_abschnitt_setzen(self):
        t = "# T\n\n## 9 Uhr\n\nalt\n\n## 12 Uhr\n\nbleibt\n"
        t1 = vault.abschnitt_setzen(t, "9 Uhr", "neu")
        self.assertIn("neu", t1)
        self.assertNotIn("alt", t1)
        self.assertIn("bleibt", t1)
        t2 = vault.abschnitt_setzen(t1, "15 Uhr", "dazu")
        self.assertTrue(t2.rstrip().endswith("dazu"))

    def test_varianten_tabelle(self):
        tab = vault.varianten_tabelle(HOLDER)
        self.assertIn("| Großhalter 20–90 % (ab 16.12. 07:00 Uhr, Bedingungen: ≥40 Trades, Ø>0, untere Spanne >0) | 529 |", tab)
        self.assertIn("-36 €", tab)
        self.assertIn("noch keine Trades", tab)
        self.assertIn("- *Großhalter 20–90 %*: gleiche Trades: fest50", tab)


class GeheimTest(unittest.TestCase):
    def _vault(self, text):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "a.md"), "w").write(text)
        return d

    def test_sauber(self):
        self.assertEqual(vault.geheim_pruefen(self._vault("Großhalter 20–90 %: −36 € aus 529 Trades\n")), [])

    def test_email_und_adresse(self):
        f = vault.geheim_pruefen(self._vault("mail jemand@example.com\nwallet 4LPY5P8S65yQBydvyw8FjBoyHjx7oKK78UeEeUWsu5dh\n"))
        self.assertEqual(len(f), 2)

    def test_schluessel_bytes(self):
        f = vault.geheim_pruefen(self._vault("[" + ",".join(["12"] * 64) + "]\n"))
        self.assertTrue(any("Schlüssel-Bytes" in x for x in f))


class EinblickTest(unittest.TestCase):
    def test_einblick_schreibt_alles(self):
        v = tempfile.mkdtemp()
        o = tempfile.mkdtemp()
        json.dump({"mode": "Großhalter", "since": "2026-12-16", "total": -38, "trades": 532, "fee": -358, "open": 1,
                   "zweite": {"name": "Allein + Wal", "since": "2026-12-17", "total": 119, "trades": 260, "fee": -37},
                   "neu": "Neu: ohne Muster -15 € (83)", "note": "Bremse", "running": True},
                  open(os.path.join(o, "data.json"), "w"))
        open(os.path.join(o, "holder_20-12_09.txt"), "w").write(HOLDER)
        open(os.path.join(o, "ehrlich_20-12_09.txt"), "w").write(
            "  alle (jeder Coin einmal): 8351 Tr. | Papier Ø -5.1 % = -6378 € | Honeypots 95 | korrigiert Ø -7.5 % "
            "(-8..-7) = -9439 € | mit Fomo-Gebühr -14450 € | 100-€-Konto → 3 €\n")
        vault.main(["--vault", v, "einblick", "--tag", "20-12_09", "--ordner", o, "--neu", "Werktags-Variante",
                    "--idee", "schnellere Bremse"])
        start = open(os.path.join(v, "00 Start.md")).read()
        self.assertIn("-38 €", start.replace("+-", "-"))
        self.assertIn("8351 Trades, -9439 €", start)
        tag = sorted(os.listdir(os.path.join(v, "Einblicke")))[0]
        self.assertTrue(tag.endswith("-12-20.md"))
        notiz = open(os.path.join(v, "Einblicke", tag)).read()
        self.assertIn("## 9 Uhr", notiz)
        self.assertIn("- Werktags-Variante", notiz)
        self.assertIn("**Könnte man ändern**", notiz)
        self.assertIn("| 529 |", open(os.path.join(v, "Strategien", "Varianten.md")).read())
        # zweiter Lauf ersetzt den Abschnitt statt ihn zu verdoppeln
        vault.main(["--vault", v, "einblick", "--tag", "20-12_09", "--ordner", o])
        notiz = open(os.path.join(v, "Einblicke", tag)).read()
        self.assertEqual(notiz.count("## 9 Uhr"), 1)
        self.assertNotIn("Werktags-Variante", notiz)


if __name__ == "__main__":
    unittest.main()
