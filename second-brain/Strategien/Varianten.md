---
tags: [strategie, varianten]
---
# Zusatzvarianten der Großhalter-Regel

Zurück zu [[00 Start]] · Grundregel in [[Strategien/Großhalter]]

Alle Varianten sind in `memecoin-tracker/VORAB_PHASE11.md` vorab eingetragen. Gezählt werden nur Trades ab dem eigenen
Start. Ein Urteil gibt es erst am 23.12. Zeiten in deutscher Zeit.

| Variante | Start | Idee |
|---|---|---|
| Großhalter 20–90 % | 16.12. 7:00 | Grundregel |
| Großhalter allein (Rest der Top 10 ≤ 20 %), fest50 und nachziehen | 17.12. 6:00 | nur ein dominanter Halter |
| Großhalter allein, LP gesperrt | 17.12. 6:00 | zusätzlich Liquidität gesperrt |
| Wal-Ausstieg (fest50+wal, nachziehen+wal), für 20–90 % und allein | 17.12. 7:15 | verkaufen, sobald der größte Halter ≥ 20 % abgibt |
| Rug-Sperre + Ausstieg nach LP (20–90 % und allein) | 18.12. 8:00 | kein Kauf bei Rug-Muster; offene LP: nachziehen |
| Echt-Regel (20–90 % mit Rug-Sperre, fest50) | 18.12. 21:00 | Regel des abgesagten Echt-Tests |
| ohne Pump.Fun | 19.12. 10:00 | Pump.Fun-Coins weglassen |
| Tages-Bremse −45 € | 19.12. 12:00 | keine Käufe mehr an einem Tag nach −45 € geschlossener Verluste |
| A: ohne Serien-Muster | 19.12. 20:00 | kein Kauf bei Pump.Fun mit größtem Halter 35–45 % und Rest-Top-10 28–45 % |
| B: Warte-Einstieg 60 s (warte60) | 19.12. 20:00 | 60 s warten, nur kaufen, wenn der größte Halter nicht abgibt |
| nur werktags 8–20 Uhr | 21.12. 8:00 | nur Mo–Fr tagsüber kaufen (Wochenend-Vermutung) |

Damit gibt es 17 Großhalter-Zeilen mit Bedingungen. Das muss in der Schlussauswertung genannt werden, weil bei so
vielen Zeilen eine auch zufällig gut aussehen kann.

## Aktueller Stand
<!-- AUTO:VARIANTEN START -->
_Stand 2026-12-20 9 Uhr, aus holderlog.py auswerten (15 € je Trade)_

| Variante | Trades | Ø (Spanne) | Summe | mit Fomo-Gebühr | Bedingungen |
|---|---|---|---|---|---|
| Großhalter 20–90 % (ab 16.12. 07:00 Uhr, Bedingungen: ≥40 Trades, Ø>0, untere Spanne >0) | 529 | -0.5 % (-6..+5) | -36 € | -353 € | ✓✗✗ |
| Großhalter allein, Rest ≤20 %, fest50 (ab 17.12. 06:00 Uhr) | 266 | +1.1 % (-6..+9) | +44 € | -116 € | ✓✓✗ |
| Großhalter allein, Rest ≤20 %, nachziehen (ab 17.12. 06:00 Uhr) | 266 | -1.8 % (-13..+9) | -73 € | -233 € | ✓✗✗ |
| Großhalter allein, LP gesperrt, fest50 (ab 17.12. 06:00 Uhr) | 67 | +2.2 % (-11..+15) | +22 € | -18 € | ✓✓✗ |
| Großhalter allein, LP gesperrt, nachziehen (ab 17.12. 06:00 Uhr) | 67 | +2.7 % (-17..+22) | +27 € | -13 € | ✓✓✗ |
| Großhalter 20–90 % mit Wal-Ausstieg, fest50+wal (ab 17.12. 07:15 Uhr) | 421 | -0.4 % (-6..+6) | -24 € | -277 € | ✓✗✗ |
| Großhalter 20–90 % mit Wal-Ausstieg, nachziehen+wal (ab 17.12. 07:15 Uhr) | 421 | -6.2 % (-14..+2) | -390 € | -642 € | ✓✗✗ |
| Großhalter allein mit Wal-Ausstieg, fest50+wal (ab 17.12. 07:15 Uhr) | 259 | +2.9 % (-4..+10) | +112 € | -44 € | ✓✓✗ |
| Großhalter allein mit Wal-Ausstieg, nachziehen+wal (ab 17.12. 07:15 Uhr) | 259 | -1.3 % (-11..+9) | -49 € | -204 € | ✓✗✗ |
| Großhalter 20–90 % mit Rug-Sperre, Ausstieg nach LP (ab 18.12. 08:00 Uhr) | 322 | -8.8 % (-17..-0) | -425 € | -618 € | ✓✗✗ |
| Großhalter allein mit Rug-Sperre, Ausstieg nach LP (ab 18.12. 08:00 Uhr) | 200 | -7.3 % (-18..+3) | -220 € | -340 € | ✓✗✗ |
| Echt-Regel: Großhalter 20–90 % mit Rug-Sperre, fest50 (ab 18.12. 21:00 Uhr) | 235 | -10.4 % (-19..-2) | -366 € | -507 € | ✓✗✗ |
| Großhalter 20–90 % ohne Pump.Fun, fest50 (ab 19.12. 10:00 Uhr) | 66 | -9.6 % (-27..+7) | -95 € | -134 € | ✓✗✗ |
| Großhalter 20–90 % mit Tages-Bremse −45 €, fest50 (ab 19.12. 12:00 Uhr) | 96 | -11.3 % (-24..+2) | -162 € | -220 € | ✓✗✗ |
| Großhalter 20–90 % ohne Serien-Muster, fest50 (ab 19.12. 20:00 Uhr) | 80 | -1.0 % (-15..+14) | -12 € | -60 € | ✓✗✗ |
| Großhalter 20–90 % mit Warte-Einstieg 60 s, fest50 (ab 19.12. 20:00 Uhr) | 86 | -11.0 % (-24..+3) | -142 € | -193 € | ✓✗✗ |

Infozeilen:
- *Großhalter 20–90 % mit Wal-Ausstieg, nachziehen+wal*: gleiche Trades: fest50 Ø -1.7 % = -109 € | fest50+wal Ø -0.4 % = -24 € | nachziehen Ø -7.4 % = -466 € | nachziehen+wal Ø -6.2 % = -390 € | größter Halter gab ≥20 % ab: 139
- *Großhalter allein mit Wal-Ausstieg, nachziehen+wal*: gleiche Trades: fest50 Ø +1.6 % = +61 € | fest50+wal Ø +2.9 % = +112 € | nachziehen Ø -1.8 % = -70 € | nachziehen+wal Ø -1.3 % = -49 € | größter Halter gab ≥20 % ab: 62
- *Echt-Regel: Großhalter 20–90 % mit Rug-Sperre, fest50*: gleiche Auswahl mit Wal-Ausstieg (fest50+wal, nur Trades mit Wal-Beobachtung): 235 Tr., Summe -308 €
- *Großhalter 20–90 % ohne Pump.Fun, fest50*: gleiche Auswahl mit Wal-Ausstieg (fest50+wal, nur Trades mit Wal-Beobachtung): 66 Tr., Summe -77 €
- *Großhalter 20–90 % mit Tages-Bremse −45 €, fest50*: gleiche Bremse mit Wal-Ausstieg (fest50+wal, nur Trades mit Wal-Beobachtung): 93 Tr., Summe -131 €
- *Großhalter 20–90 % ohne Serien-Muster, fest50*: gleiche Auswahl mit Wal-Ausstieg (fest50+wal, nur Trades mit Wal-Beobachtung): 80 Tr., Summe -20 €
- *Großhalter 20–90 % mit Warte-Einstieg 60 s, fest50*: ohne Kauf (größter Halter gab in 60 s ab o. Ä.): 10 | fest50 auf denselben Positionen: 96 Tr., Summe -132 €
- Rug-Muster (LP nicht gesperrt, Liquidität ≥20k $), alle gemessenen Migriert ab 18.12. 08:00 Uhr: 209 Tr., Totalverlust 135, Summe -1956 €
<!-- AUTO:VARIANTEN END -->
