# Papiertest: Wie gut sind die Signale wirklich?

Der Bot wurde live gegen den echten Markt getestet, ohne echtes Geld. Jede Minute ein Scan, alle 30 Sekunden
die Kurse aller gesehenen Coins. Danach wurde für jedes Signal ausgerechnet, was passiert wäre:
Einstieg **60 Sekunden nach dem Signal** (Reaktionszeit), Kosten für Gebühr und Slippage, Ausstieg nach 30 Minuten
oder nach Take-Profit/Stop-Loss.

Selbst nachrechnen: `python3 -m memetracker papiertest --minuten 120 --breit`, danach
`python3 -m memetracker auswertung --bericht bericht.md`.

## Phase 1 (03.12.2026, 05:27–07:22 UTC, Strategie v1)

112 Scans · 2.280 Coins beobachtet · 119 tief geprüft · 174.679 Kurspunkte.

### Wie liefen die Signale?

| Signal | Coins | Ø nach 30 min | Median | Gewinnquote | Rugs |
|---|---|---|---|---|---|
| 🟢🟢 Stark | 2 | −20,0 % | −20,0 % | 0 % | 0 |
| 🟢 Kauf | 11 | −39,8 % | −33,1 % | 9 % | 2 |
| 🟡 Beobachten | 39 | −22,1 % | −9,8 % | 36 % | 6 |
| ⚪ Neutral | 39 | −34,4 % | −31,6 % | 23 % | 13 |
| 🔴 Meiden | 32 | −39,8 % | −92 % | 6 % | 29 |

**Was gut war:** „Meiden“ stimmt. 29 von 32 gemiedenen Coins wurden innerhalb von 30 Minuten gerugged.

**Was schlecht war:** Die Kaufsignale von v1 haben verloren. Sie sind fast immer Coins hinterhergelaufen, die schon
stark gestiegen waren.

### Die wichtigsten Muster

| Muster | Daten | Bedeutung |
|---|---|---|
| Alter unter 30 min | 49 von 72 gerugged, Median −100 % | Rug-Phase. Hier verliert man meistens alles. |
| Alter 30–60 min | 1 von 5 gerugged | |
| Alter ab 60 min | 0 von 26 gerugged | Die Rug-Gefahr fällt stark. |
| Kurs +100 bis +300 % in 1h | 34 von 44 gerugged, Ø −72 % | Überhitzt, man kauft das Top. |
| Momentum ≥ 70 (alle Alter) | 47 von 71 gerugged | Hohes Momentum allein heißt oft Pump vor dem Dump. |
| Marktampel unter −2 %/h | Coins ab 60 min: Ø −17 %, 29 % Gewinner | Fällt der ganze Meme-Markt, fällt fast alles mit. |
| Marktampel ab −2 %/h | Coins ab 60 min: Ø +4,5 %, 50 % Gewinner | |
| 300+ verschiedene Käufer/h (ab 60 min) | Median +0,7 %, 50 % Gewinner | Echte Nachfrage. |
| 100–300 Käufer/h (ab 60 min) | 0 % Gewinner | |

### Frühester Einstieg: Lohnt sich das Sniping ganz neuer Coins?

Das war die wichtigste Frage. Die Antwort ist eindeutig **nein**, jedenfalls nicht automatisch:

- 97 Coins sind innerhalb von 30 Minuten um mindestens +50 % gestiegen, einzelne um +500 bis +1.400 %.
  Fast alle waren beim ersten Auftauchen erst **1–5 Minuten alt**.
- Raketen und Rugs sehen in den ersten Minuten **gleich aus**: gleiche Liquidität, gleiche Market Cap,
  gleich viele Trades. Viele Raketen wurden nach dem Hoch selbst gerugged (Beispiel: +380 %, dann −100 %).
- Wer alle jungen, handelbaren Coins (PumpSwap, PancakeSwap, Meteora …) früh gekauft hätte, hätte im Schnitt
  **−17 % bis −76 % pro Trade** verloren. Das galt für jede getestete Variante, auch mit Take-Profit +20/30/50/100 %,
  Stop-Loss und Bestätigung im zweiten Scan.
- Coins auf der pump.fun-Bonding-Curve bewegten sich fast nie (Median −2 %, also nur Kosten).

### Datenfehler, die korrigiert wurden

- Einige „Raketen“ mit +700.000 % waren leergezogene Pools: Die Liquidität fiel auf fast 0, und der Anzeigekurs
  sprang. So einen Kurs kann niemand verkaufen. Kurse aus Pools unter 1.000 $ Liquidität zählen jetzt nicht mehr,
  und ein Rug wird mit mindestens −90 % gewertet.
- Das Alter eines Coins kam vom liquidesten Pool. Ein alter Coin mit neuem Pool wirkte dadurch jung. Jetzt zählt
  der älteste Pool.
- Die Regel-Suche bewertet jetzt mit gedeckeltem Durchschnitt (Gewinne über +100 % zählen als +100 %). So kann
  eine einzelne Rakete keine schlechte Regel gut aussehen lassen.

### Daraus entstanden: Strategie v2

| Änderung | v1 | v2 |
|---|---|---|
| Mindestalter für Kaufsignal | – | 60 min (stark: 3 h) |
| Marktampel | – | bei 🔴 (Markt unter −2 %/h) keine Kaufsignale, stark nur bei 🟢 |
| Verschiedene Käufer/h | ≥ 100 (stark 300) | ≥ 200 (stark 400) |
| Überhitzt ab | +300 %/h | +200 %/h |
| Handelsplan | – | 15 € Einsatz, max. 4 gleichzeitig, TP +20 %, SL −15 %, max. 30 min |

**Wichtig:** Phase 1 lief komplett in einem fallenden Markt (Median aller etablierten Coins in jedem Scan im Minus)
und zu einer ruhigen Uhrzeit. Die Muster stammen aus 2 Stunden Daten. Ob v2 besser ist, zeigt erst der Test
auf neuen Daten (Phase 2).

## Phase 2 (03.12.2026, ab 07:32 UTC, Strategie v2)

Läuft. Ergebnisse folgen.
