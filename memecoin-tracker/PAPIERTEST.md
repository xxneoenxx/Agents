# Papiertest: Wie gut sind die Signale wirklich?

Der Bot wurde live gegen den echten Markt getestet, ohne echtes Geld. Jede Minute ein Scan (ab Phase 4 alle
30 Sekunden), alle 30 Sekunden die Kurse aller gesehenen Coins. Danach wurde für jedes Signal ausgerechnet, was passiert wäre:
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

## Phase 2 (03.12.2026, 07:32–09:32 UTC, Strategie v2)

120 Scans · 1.918 Coins beobachtet · 165.656 Kurspunkte. Die Marktampel war nie rot (zwischen −1,9 und
+0,3 %/h, in 14 von 120 Scans grün).

### Wie liefen die v2-Signale? (30 Minuten halten)

| Signal | Coins | Ø nach 30 min | Median | Gewinnquote | Rugs |
|---|---|---|---|---|---|
| 🟢🟢 Stark | 1 | +4,2 % | +4,2 % | 100 % | 0 |
| 🟢 Kauf | 7 | −9,1 % | −5,4 % | 43 % | 0 |
| 🟡 Beobachten | 17 | −15,6 % | −4,1 % | 35 % | 2 |

Besser als v1 in Phase 1 (−39,8 %), und kein einziger Kauf-Coin wurde gerugged. Im Plus war v2 aber auch nicht.

### Was Phase 2 gezeigt hat

- **30 Minuten halten ist zu lang.** Ältere Coins erreichten innerhalb von 30 Minuten im Schnitt ein Hoch von
  etwa +17 %, endeten aber im Minus. Das Momentum hält ungefähr 10 Minuten.
- **Enge Take-Profit/Stop-Loss kosten.** Die Kurse schwanken so stark, dass ein Stop bei −15 % oft auslöst,
  kurz bevor der Kurs dreht. Ein Take-Profit schneidet die wenigen großen Gewinner ab.
- **200 Käufer pro Stunde (v2) brachten nichts.** In Phase 2 lagen Coins mit 100–200 Käufern sogar besser
  (64 % Gewinner) als mit 200–400 (29 %).
- **Die beste Regel aus der Suche auf Phase 1** (Momentum ≥ 70, höchstens +100 %/h, in den letzten 5 Minuten
  nicht gefallen) war auch auf den neuen Daten die beste.
- **Frühester Einstieg / Sniping:** auch in Phase 2 klar negativ. 87 neue junge Coins: 30 Minuten halten
  gedeckelt −26,5 % pro Trade, beste Variante (Take-Profit +20 %) −8 bis −9 % pro Trade.

### Datenfehler, die korrigiert wurden

- Ein gefälschter „USDT“ (mit ähnlich aussehenden Buchstaben) sprang angeblich um +291 Milliarden %.
  Kurssprünge über das 50-Fache innerhalb von 30 Sekunden gelten jetzt als manipulierter Anzeigekurs.

### Daraus entstanden: Strategie v3

| Änderung | v2 | v3 |
|---|---|---|
| Momentum für Kaufsignal | ≥ 60 (stark 72) | ≥ 70 (stark 75) |
| Überhitzt ab | +200 %/h | +100 %/h |
| Kein Kauf, wenn in 5 min gefallen um | −15 % | −5 % |
| Verschiedene Käufer/h | ≥ 200 | ≥ 100 (stark weiter 400) |
| Handelsplan | TP +20 %, SL −15 %, max. 30 min | **nach 10 min verkaufen**, kein TP, SL −25 % als Notbremse |

Unverändert: mindestens 60 Minuten Alter, Marktampel, 500 Holder, Aufmerksamkeit ≥ 50, 15 € Einsatz,
höchstens 4 Trades gleichzeitig.

### Alle drei Regeln mit dem neuen Handelsplan

Nach 10 Minuten verkaufen, Notbremse −25 %, 2 % Kosten pro Trade. Ein Coin darf nach dem Verkauf erneut
gekauft werden, wenn er noch alle Punkte erfüllt.

| Regel | Phase 1 | Phase 2 | Beide Phasen | Gewinnquote |
|---|---|---|---|---|
| v1 | 34 Trades, Ø −6,9 % | 34 Trades, Ø +1,1 % | 68 Trades, Ø −2,9 % | 40 % |
| v2 | 17 Trades, Ø +0,1 % | 28 Trades, Ø −4,7 % | 45 Trades, Ø −2,9 % | 40 % |
| v3 | 11 Trades, Ø +1,0 % | 21 Trades, Ø −0,3 % | 32 Trades, Ø +0,1 % | 50 % |

Innerhalb der 10 Minuten Haltedauer wurde bei keiner Regel ein Coin gerugged.

### Mit 100 € Startbudget (v3, Plan: 15 € pro Trade, max. 4 gleichzeitig, nach 10 min verkaufen)

Kosten wie bei Fomo: 0,5 % Gebühr pro Kauf und Verkauf plus Slippage passend zu Ordergröße und Liquidität.

| Zeitraum | Trades | Gewonnen | Endkapital | Größter Rückgang |
|---|---|---|---|---|
| Phase 1 (2 h) | 11 | 6 | 102,76 € | 8,96 € |
| Phase 2 (2 h) | 21 | 12 | 101,52 € | 9,85 € |
| Beide (4 h) | 32 | 18 | **104,28 €** | 12,73 € |

Zum Vergleich mit demselben Plan über 4 Stunden: v1 75,53 €, v2 93,37 €.

### Ehrliche Einordnung

- v3 liegt **nur knapp über null**: pro Trade im Schnitt ±0 % nach 2 % Kosten, mit den echten Fomo-Kosten etwa
  +0,5 bis +1 %. Der Fortschritt ist vor allem, dass die Verluste der früheren Regeln weg sind.
- Die Schwellen von v3 wurden mit Blick auf beide Phasen gewählt. Ein sauberer Test auf ganz neuen Daten
  steht noch aus.
- Beide Phasen liefen am europäischen Morgen in einem ruhigen bis leicht fallenden Meme-Markt. Am Abend
  (US-Handelszeit) kann es anders aussehen.
- 32 Trades sind eine kleine Stichprobe. Ein paar Ausreißer können das Ergebnis drehen.

## Phase 3 (03.12.2026, 09:42–11:33 UTC, Strategie v3, ganz neue Daten)

112 Scans · 1.683 Coins beobachtet · 121.484 Kurspunkte. Der Markt war schwächer als in Phase 2: Marktampel im
Median −1,4 %/h, in 17 von 112 Scans rot, nur einmal grün. Der Lauf wurde nach 55 Minuten durch einen Neustart
des Servers unterbrochen und im selben Ordner fortgesetzt.

### Ergebnis mit dem Handelsplan (nach 10 min verkaufen, Notbremse −25 %, 2 % Kosten, Wiedereinstieg)

| Regel | Trades | Ø netto | Gewinnquote | 100 € (Plan 15 €, Fomo-Kosten) |
|---|---|---|---|---|
| v1 | 26 | −3,0 % | 46 % | 91,38 € |
| v2 | 12 | −13,9 % | 25 % | 76,45 € |
| v3 | 14 | −5,9 % | 36 % | 89,20 € |

**v3 hat den Test auf neuen Daten nicht bestanden.** 8 der 14 Trades waren derselbe Coin (KAZUNON, ungefähr
±0), und vier Trades fielen innerhalb von 10 Minuten durch die Notbremse (−27 % bis −44 %). Zwei davon waren
Coins mit wenig Liquidität (14.000–18.000 $), die kurz vorher in 5 Minuten um mehr als 10 % gestiegen waren.

## Fazit nach 6 Stunden (3 Phasen)

Alle Regeln mit demselben Handelsplan (10 min halten, Notbremse −25 %, 2 % Kosten, Wiedereinstieg):

| Regel | Phase 1 | Phase 2 | Phase 3 | Gesamt | Gewinnquote |
|---|---|---|---|---|---|
| Zufällig: alle Coins ab 60 min ohne ⛔ | −3,5 % | −1,6 % | −4,7 % | 353 Trades, Ø −3,3 % | 33 % |
| v1 | −6,9 % | +1,1 % | −3,0 % | 94 Trades, Ø −3,0 % | 41 % |
| v2 | +0,1 % | −4,7 % | −13,9 % | 57 Trades, Ø −5,2 % | 37 % |
| v3 | +1,0 % | −0,3 % | −5,9 % | 46 Trades, Ø −1,7 % | 46 % |

Mit 100 € und dem Plan zusammengezählt über alle drei Phasen: v3 −6,52 €, v1 −33,09 €, v2 −30,18 €.

**Was sicher ist:**
- **„Meiden“ stimmt.** In Phase 1 und 2 wurden 39 von 44 gemiedenen Coins gerugged.
- **Mindestens 60 Minuten Alter schützt vor Rugs.** Bei v2 und v3 (beide erst ab 60 Minuten Alter) wurde in
  103 Trades kein Coin innerhalb der Haltedauer gerugged.
- **Ganz neue Coins früh kaufen (Sniping) verliert** in jeder getesteten Variante, auch mit Take-Profit.
- **Kurz halten ist besser als lang.** Über alle Phasen zusammen waren alle Regeln mit 30 Minuten Haltedauer
  deutlich schlechter als mit 10 (v3: −7,0 % statt −1,7 % pro Trade).

**Was nicht erreicht ist:**
- **Keine Regel hat in allen drei Phasen Gewinn gemacht.** v3 verliert am wenigsten und ist etwa 1,5 Prozentpunkte
  pro Trade besser als zufällig gekaufte ältere Coins, liegt nach Kosten aber im Minus (mit echten Fomo-Kosten
  etwa −1 % pro Trade).
- Varianten, die über alle Daten leicht im Plus lagen (z. B. v3 nur mit Liquidität ab 25.000 $ oder Alter ab 3 h),
  waren in Phase 3 ebenfalls im Minus. Solche Schwellen jetzt einzubauen, hieße dem Zufall hinterherzulaufen.
- Alle drei Phasen liefen am selben Vormittag (europäische Zeit) in einem ruhigen bis fallenden Meme-Markt.

**Empfehlung:** Die Kaufsignale sind ein Filter, der die schlimmsten Fehler vermeidet, aber noch keine
Gewinnmaschine. Echtes Geld höchstens in kleinen Beträgen, die du verlieren kannst. Für bessere Regeln braucht es
einen längeren Papiertest über mehrere Tage, inklusive Abend und Wochenende (US-Handelszeit), damit genug Trades
in verschiedenen Marktphasen zusammenkommen.

## Verbesserungssuche nach Phase 3 → Strategie v4

Auf den 6 Stunden Kursdaten aus Phase 1–3 getestet, **ohne stabilen Vorteil** über alle Phasen:

- **Trailing-Stop** (verkaufen, wenn der Kurs 5–20 % unter sein Hoch fällt): jede Variante schlechter als
  einfach nach 10 Minuten zu verkaufen.
- **Dips kaufen** bei Coins, die in 6 Stunden stark gestiegen sind: im Schnitt im Minus.
- **Neu in Trending, Boosts oder Profilen:** zu wenige Fälle, kein erkennbarer Vorteil.
- **Länger halten** (20, 30, 60 Minuten): jedes Mal schlechter.
- **Weitere Kennzahlen** (Kaufdruck der letzten 5 Minuten, Volumen-Beschleunigung, Ab- und Zufluss von
  Liquidität): kein stabiler Vorteil.

Gut belegt und als **v4** eingebaut:

1. **Echte Fomo-Gebühren.** Auf Solana kostet eine Order zwischen 5 und 47,50 USDC 2 % Gebühr, von 47,50 bis
   190 USDC pauschal 0,95 USDC, darüber 0,5 %
   ([CryptoSlate](https://cryptoslate.com/fomo-fees-erased-gains-for-32-of-its-pre-fee-winning-solana-wallets/)).
   Bei 15 € Einsatz sind das zusammen etwa 4 % für Kauf und Verkauf, plus Slippage. Die Auswertung rechnet
   seitdem mit dieser Staffel statt mit pauschal 2 %.
2. **Schnell kaufen.** Einstieg nach 60 Sekunden lag ungefähr bei null, nach 120 Sekunden im Schnitt 4–6 % pro
   Trade schlechter. Der Bot scannt deshalb alle 30 statt alle 60 Sekunden, und im Plan steht „nur innerhalb von
   60 s kaufen“.
3. **Mindestens 25.000 $ Liquidität.** Die schlimmsten Abstürze (−27 % bis −44 % in 10 Minuten) kamen aus dünnen
   Pools.

## Phase 4 (03.12.2026, 12:55–14:47 UTC, Strategie v4, Scan alle 30 Sekunden)

224 Scans, 1.908 Coins beobachtet, 141.954 Kurspunkte. Zusätzlich wurden junge Coins ab 3 Minuten tief geprüft,
um die Vermutung „junge Coins mit hoher Sicherheit laufen gut“ aus Phase 1–3 zu testen.

### Die drei v4-Trades (15 € Einsatz, nach 10 min verkaufen, Notbremse −25 %)

| Einstieg (UTC) | Coin | Signal | Ergebnis brutto | Bester Stand |
|---|---|---|---|---|
| 13:00 | S-CLAUDIA | 🟢 Kauf | +22,2 % | +60,9 % |
| 13:18 | S-CLAUDIA | 🟢🟢 Stark | −48,5 % (Notbremse rutschte durch) | ±0 % |
| 14:24 | SLOP | 🟢 Kauf | −26,6 % (Notbremse) | ±0 % |

Mit 100 € und dem Plan: **90,21 €** (−9,79 €). Das Starksignal kam 18 Minuten nach dem Kaufsignal, als der Coin
schon +65 % in der Stunde gestiegen war: genau am Hoch. Danach fiel er in 2 Minuten um fast die Hälfte, schneller
als die Notbremse greifen konnte. Ein Einzelfall, aber ein typisches Muster bei Momentum-Signalen.

Die Vermutung zu jungen Coins hat sich **nicht bestätigt**: Coins zwischen 15 und 60 Minuten mit Sicherheit
≥ 80 lagen in Phase 4 bei −11,6 % pro Trade (15 Trades). Die großen Raketen (+300 % bis +26.000 %) waren beim
ersten Auftauchen wieder 1–4 Minuten alt und noch auf der Bonding-Curve oder ohne Liquidität, also nicht sinnvoll
handelbar.

## Fazit nach 8 Stunden (4 Phasen)

Alle Regeln mit demselben Handelsplan (10 min halten, Notbremse −25 %, Einstieg nach 60 s, Wiedereinstieg) und
**echten Fomo-Kosten** bei 15 € Einsatz (Gebühr nach Staffel plus Slippage). Ø netto pro Trade:

| Regel | Phase 1 | Phase 2 | Phase 3 | Phase 4 | Gesamt | 100 € werden zu |
|---|---|---|---|---|---|---|
| Zufällig: alle Coins ab 60 min, ≥ 25.000 $ Liq., ohne ⛔ | −6,5 % | −3,7 % | −4,9 % | −5,2 % | 302 Trades, Ø −5,1 % | 14,23 € |
| v1 | −9,2 % | +0,1 % | −5,3 % | −10,9 % | 119 Trades, Ø −5,8 % | 9,03 € |
| v2 | −2,4 % | −4,6 % | −16,3 % | −12,7 % | 78 Trades, Ø −7,8 % | 16,14 € |
| v3 | −1,4 % | −1,4 % | −8,1 % | −9,8 % | 56 Trades, Ø −4,1 % | 65,39 € |
| **v4 (aktuell)** | +12,7 % | −1,4 % | −3,0 % | −21,8 % | 36 Trades, Ø −2,1 % | **88,68 €** |

**Scanzeit und Reaktionszeit** (v3, Ø netto pro Trade): Einstieg nach 15 s −4,1 %, 30 s −4,4 %, 60 s −4,1 %,
90 s −4,7 %, 120 s −8,4 %. Schneller als alle 30 Sekunden zu scannen bringt also nichts, langsamer als eine Minute
zu reagieren kostet deutlich. **Haltedauer** (v4): 3 min −3,9 %, 5 min −5,9 %, **10 min −2,1 %**, 15 min −5,8 %,
20 min −7,7 %.

**Einsatzgröße** (v4, alle 4 Phasen): 10 € → 92,66 € · 15 € → 88,68 € · 25 € → 80,12 € · 45 € (max. 2
gleichzeitig) → 65,09 € · 87 € (nur 1 Trade gleichzeitig) → 64,27 €. Größere Einsätze senken die Gebühr in Prozent,
verlieren aber mehr, weil die Regel vor Gebühren kaum im Plus ist.

**Was die Gebühr ausmacht** (v4, 15 € Einsatz, Gebühr je Seite): 0 % → 110,28 € · 0,5 % → 104,88 € ·
1 % → 99,48 € · **2 % (Fomo) → 88,68 €**. Vor Gebühren lag v4 bei +2,1 % pro Trade, bei 36 Trades schwankt dieser
Wert aber um ±3 Prozentpunkte. Von null ist er also nicht zu unterscheiden.

**Kennzahlen:** Von 18 Kennzahlen war nur ein Bereich in allen vier Phasen vor Gebühren im Plus: Sicherheit
80–95 mit Ø +1,2 % pro Trade. Das ist weniger als die Gebühr.

**Was sicher ist:**
- v4 verliert von allen Regeln am wenigsten und deutlich weniger als zufällig gekaufte Coins.
- 30-Sekunden-Scans und schneller Einstieg sind richtig, 10 Minuten halten ist die beste Haltedauer.
- „Meiden“, Mindestalter und Liquiditätsgrenze schützen vor den meisten Rugs.

**Was nicht erreicht ist:**
- **Mit Fomos Gebühren bei kleinen Orders (2 % je Seite) hat keine getestete Regel Gewinn gemacht.** Erst bei etwa
  1 % Gebühr je Seite wäre v4 auf null gekommen.
- v4 hat in Phase 4 nur 3 Trades gemacht. Die Zahlen beruhen auf 8 Stunden an einem einzigen Tag.

**Empfehlung:** Die Regel bleibt v4. Weitere Schwellen auf diese Daten anzupassen, hieße dem Zufall
hinterherzulaufen. Die Signale sind ein Filter gegen die schlimmsten Fehler, keine Gewinnmaschine. Echtes Geld
höchstens in Beträgen, die du verlieren kannst. Der größte Hebel ist die Gebühr. Prüf in der App, welche Gebühr bei
deinem Einsatz wirklich anfällt und ob Fomo selbst einen Rabatt anbietet.

## Kursziel +50 % (nach Phase 4)

Wunsch: ein festes Ziel von +50 % pro Trade. Was darüber hinausgeht, entscheidet man selbst. Getestet auf allen
4 Phasen mit v4, Wiedereinstieg, Einstieg nach 60 s, Notbremse −25 % und echten Fomo-Kosten (15 € Einsatz):

| Haltedauer | Ohne Ziel | Ziel +20 % | Ziel +30 % | Ziel +50 % |
|---|---|---|---|---|
| 10 min | 88,68 € | 81,03 € | 85,32 € | **93,65 €** |
| 20 min | 72,85 € | 77,38 € | 79,99 € | 81,60 € |
| 30 min | 78,28 € | 89,15 € | 94,14 € | 90,67 € |
| 60 min | 88,14 € | 97,20 € | 94,83 € | 98,97 € |

*Endkapital aus 100 €. Bei 30 und 60 Minuten Haltedauer gab es nur 13–16 Trades, die Werte schwanken stark.*

Mit 10 Minuten Haltedauer wurde +50 % in 2 von 36 Trades erreicht. Beide Male sicherte das Ziel einen Gewinn,
der bis zum Ende der 10 Minuten wieder geschrumpft wäre (S-CLAUDIA in Phase 4: Hoch +61 %, nach 10 Minuten nur
noch +22 %). Ein Ziel von +50 % kostet kaum etwas, weil es nur bei echten Spitzen greift. Engere Ziele (+20 %,
+30 %) schnitten bei 10 Minuten schlechter ab, weil sie die wenigen großen Gewinner zu früh abschneiden.

**Eingebaut:** Ziel +50 % im Handelsplan, Haltedauer bleibt 10 Minuten (spätestens dann verkaufen). Erreicht ein
Signal-Coin das Ziel, kommt eine eigene Push- und Telegram-Nachricht „🎯 Ziel +50 % erreicht“. Das Ziel ändert
nichts am Gesamtbild: Auch damit lag v4 über 8 Stunden mit Fomo-Gebühren im Minus (−6,35 €).

## Phase 5 (03.12.2026, 17:37–19:59 UTC, v4 mit Kursziel +50 %, Scan alle 30 Sekunden)

286 Scans, 2.402 Coins beobachtet, 64 davon tief geprüft, 191.028 Kurspunkte. Getestet wurde genau die Version,
die auch live läuft: v4, Ziel +50 %, spätestens nach 10 Minuten verkaufen, Notbremse −25 %.

### Die drei Kaufsignale (15 € Einsatz, Einstieg 60 s nach dem Signal, echte Fomo-Kosten)

| Signal (UTC) | Coin | Sicherheit | Liquidität | Bester Stand | Ergebnis netto | Ausstieg |
|---|---|---|---|---|---|---|
| 17:49 | QMEOW | 100 | 47.000 $ | +4,4 % | −32,9 % | Notbremse |
| 18:38 | QLM | 100 | 25.000 $ | ±0 % | −29,5 % | Notbremse |
| 19:04 | QFUD | 100 | 25.000 $ | +6,3 % | −103,3 % | Rug nach 6 Minuten |

Mit 100 € und dem Plan: **75,64 €** (−24,36 €). Das Ziel +50 % wurde nie erreicht, es wäre also keine
„Ziel erreicht“-Nachricht gekommen.

### Was passiert ist

Alle drei waren Pump.fun-Coins auf Solana mit „Q“ im Namen, und alle drei sahen sicher aus: Liquidität zu 100 %
verbrannt, Mint und Freeze deaktiviert, keine Steuer, Top-10-Wallets nur 2–17 %, keine Insider, Sicherheit 100.
Trotzdem fiel bei allen drei innerhalb von 6 bis 31 Minuten nach dem Signal die Liquidität auf rund 1.500 $ und
der Kurs um 99 % (QMEOW um 18:20, QLM um 19:01, QFUD um 19:10). Weil die Liquidität verbrannt war, wurde sie nicht
abgezogen. Wahrscheinlich haben viele Wallets gleichzeitig verkauft, die bei RugCheck nicht als zusammengehörig
auffallen. Laut RugCheck hatten die drei Coins verschiedene Ersteller. Mit den Daten, die der Bot hat (DexScreener,
RugCheck, GoPlus), war das vorher nicht zu erkennen. Die Notbremse half bei QFUD nicht, weil der Kurs in
30 Sekunden von +5 % auf −99 % fiel.

Der Abend war insgesamt schlecht: Von 51 Coins mit „Beobachten“ wurden 17 innerhalb von 30 Minuten zum Rug, und
zufällig gekaufte Coins (ab 60 min, ≥ 25.000 $ Liquidität) lagen bei −8,4 % pro Trade, schlechter als in jeder
Phase davor. Die großen Raketen waren wie immer beim ersten Auftauchen 1–3 Minuten alt und noch auf der
Bonding-Curve.

## Fazit nach 10 Stunden (5 Phasen)

Gleicher Handelsplan für alle Regeln (10 min halten, Notbremse −25 %, Einstieg nach 60 s, Wiedereinstieg), echte
Fomo-Kosten bei 15 € Einsatz. Ø netto pro Trade:

| Regel | Phase 1 | Phase 2 | Phase 3 | Phase 4 | Phase 5 | Gesamt | 100 € werden zu |
|---|---|---|---|---|---|---|---|
| Zufällig: alle Coins ab 60 min, ≥ 25.000 $ Liq., ohne ⛔ | −6,5 % | −3,7 % | −4,9 % | −5,7 % | −8,4 % | 363 Trades, Ø −5,7 % | 8,02 € |
| v1 | −9,2 % | +0,1 % | −5,3 % | −10,6 % | −17,3 % | 136 Trades, Ø −7,1 % | 9,03 € |
| v2 | −2,4 % | −4,6 % | −16,3 % | −12,4 % | −23,2 % | 90 Trades, Ø −9,7 % | 6,98 € |
| v3 | −1,4 % | −1,4 % | −8,1 % | −9,5 % | −24,2 % | 66 Trades, Ø −6,9 % | 32,12 € |
| v4 | +12,7 % | −1,4 % | −3,0 % | −21,8 % | −55,2 % | 39 Trades, Ø −6,2 % | 64,32 € |
| **v4 mit Ziel +50 % (aktuell)** | +14,0 % | −1,4 % | −3,0 % | −12,5 % | −55,2 % | 39 Trades, Ø −5,3 % | **69,29 €** |

*Die Werte für Phase 1–4 weichen leicht von früheren Tabellen ab, weil Kurse aus Phase 5 einige Trades am Ende von
Phase 4 vervollständigt haben.*

- **Vor Gebühren** lag v4 nach 4 Phasen bei +2,1 % pro Trade, nach 5 Phasen bei **−2,0 % ± 3,9** (mit Ziel −1,2 %).
  Der kleine Vorsprung von vorher ist weg. Ohne Gebühr wären aus 100 € 87,23 € geworden (mit Ziel 92,20 €).
- **Die Gebühr entscheidet über viele kleine Gewinner:** Vor Gebühren lagen 20 von 39 Trades im Plus, nach Fomo-Gebühr
  nur noch 12.
- **Das Ziel +50 %** wurde in 10 Stunden 2-mal erreicht (beide Male vor Phase 5). Es hat jedes Mal geholfen und nie
  geschadet: 69,29 € statt 64,32 €.
- **Haltedauer** (v4): 3 min −5,4 %, 5 min −8,6 %, 10 min −6,2 %, 15 min −10,3 %, 20 min −13,0 %. Bei 3 Minuten
  gibt es fast doppelt so viele Trades und damit doppelt so viel Gebühr (100 € → 40,05 €), 10 Minuten bleibt am
  besten. **Reaktionszeit** (v3): 15–60 s gleich (−6,8 bis −7,1 %), 90 s −7,5 %, 120 s −10,9 %.
- Die nach Phase 4 gefundene Suchregel (Sicherheit ≥ 90, Momentum ≥ 60, …) hatte in Phase 5 nur 2 Trades mit
  −15,9 %. Auch sie bestätigt sich auf neuen Daten nicht.

**Was sicher ist:** v4 verliert weiter am wenigsten von allen Regeln und deutlich weniger als zufällig gekaufte
Coins. Scan alle 30 Sekunden, Kauf innerhalb einer Minute und 10 Minuten halten bleiben richtig.

**Was nicht erreicht ist:** In 10 Stunden hat keine Regel nach Fomo-Gebühren Gewinn gemacht, und nach Phase 5 auch
vor Gebühren nicht mehr. Ein einziger Rug kostet den ganzen Einsatz, auch wenn alle Sicherheitsprüfungen grün sind.

**Empfehlung:** Die Regel bleibt v4 mit Ziel +50 %. Nach einem schlechten Abend die Schwellen zu verschärfen, hieße
wieder dem Zufall hinterherzulaufen. Die Signale sind ein Radar und ein Filter gegen die schlimmsten Fehler, keine
Gewinnmaschine. Echtes Geld höchstens in Beträgen, deren Totalverlust du verkraftest.

## Lerntag 4. Dezember: alle Versionen neu getestet

Grundlage: die fünf Phasen vom 3. Dezember (10 Stunden), dazu ab 06:30 Uhr ein sechster Papiertest als Test auf
neuen Daten. Alle Zahlen mit 15 € Einsatz, Fomo-Gebühr und Slippage.

### 1. Realistischer simulieren

Zwei Annahmen der bisherigen Backtests passten nicht zur Wirklichkeit:

- **Wiedereinstiege:** Der Backtest kaufte einen Coin nach jedem 10-Minuten-Trade erneut, solange er die Regel
  erfüllte (KAZUNON: 13 Trades). Der Bot schickt aber pro Coin nur eine Push-Nachricht je Sperrzeit. Die
  zusätzlichen Wiedereinstiege verloren im Schnitt 5–7 % (v4: 24 Stück, nur 6 im Plus).
- **Verkauf:** Fomo hat für Memecoins offenbar nur Marktorders. Verkauft wird von Hand nach der Push-Nachricht,
  also einige Sekunden nach dem Auslöser. Mit 30 s Verzögerung ändert sich wenig, mit 60 s viel (v4: 47,65 € statt
  67,78 €), weil Spitzen in Sekunden wieder abbröckeln. (Nachtrag: Über 211 passende Einstiege aller Phasen war der
  Unterschied zwischen 30 und 60 s nicht messbar; er hängt an den wenigen Trades mit Kursspitzen, siehe Abschnitt 5.)

**Sperrzeit pro Coin** (wie die Pushs kommen, 5 Phasen, 100 € Startbudget):

| Regel | 11 min | 30 min | 60 min | 120 min | 240 min | 360 min |
|---|---|---|---|---|---|---|
| v3 | 30,75 € | 70,97 € | 81,54 € | **93,29 €** | 90,57 € | 83,68 € |
| v4 | 68,20 € | 77,44 € | 90,70 € | **93,24 €** | 90,22 € | 83,33 € |
| v5 (v4 + FLAT) | 85,13 € | 93,14 € | 101,51 € | **101,76 €** | 99,95 € | 93,06 € |

→ Die Push-Sperre ist jetzt 2 h statt 6 h, und die Hochstufung „Kauf → Stark“ schickt keine zweite Kauf-Push mehr
(S-CLAUDIA: Hochstufung 18 min nach dem Kaufsignal, danach −52 %).

### 2. Alle Versionen live-nah

Erstes Signal je Coin in 2 h, Verkauf 30 s nach der Meldung:

| Regel | Trades | netto je Trade | 100 € werden zu |
|---|---|---|---|
| v1 | 40 | −5,3 % | 68,09 € |
| v2 | 28 | −6,0 % | 75,01 € |
| v3 | 21 | ±0,0 % | 99,97 € |
| v4 | 13 | −1,6 % | 97,28 € |
| v5 = v4 + FLAT-Prüfung | 9 | +2,8 % | 104,22 € |
| v5 mit mind. 1.000 Holdern (jetzt im Bot) | 7 | +16,2 % | 116,97 € |

Unter diesen Bedingungen bleibt der Handelsplan am besten (10 min halten, Ziel +50 %, Notbremse −25 %: kürzer,
länger, anderes Ziel oder kein Ziel schneiden auf diesen Trades schlechter ab), ebenso Momentum ≥ 70 und die
Marktampel bei −2. Auf breiter Basis sind die Ausstiegsvarianten allerdings gleichauf (Abschnitt 5).

**Ehrlich:** Das sind 7–9 Trades. Die 95-%-Spanne für v5 reicht von etwa −30 % bis +28 % pro Trade. Der Sprung von
104 € auf 117 € kommt von einem einzigen Trade ($QFUD, 876 Holder, Rug). Die Holder-Grenze ist trotzdem eingebaut,
weil unter 1.000 Holdern über alle beobachteten Coins in allen vier Phasen mit Rugs etwa dreimal so oft ein Rug
folgte (7,6 % statt 2,7 %).

### 3. Weitere Tests

- **Neue Rug-Warnung FLAT:** größter Wallet < 2 % und Top-10 < 15 % (Solana, Market Cap < 1 Mio. $): 20,7 % Rugs
  binnen 30 min statt 1,6 %, bestätigt in allen 4 Phasen mit Rugs. Details in [`ERKENNTNISSE.md`](ERKENNTNISSE.md).
- **Ausstiegsvarianten:** nachziehender Stop, Stop auf Einstand, engere oder weitere Notbremse: nicht besser.
- **Sniping neuer Coins:** 7.232 Coins, Ø −5 % vor und rund −12 % nach Gebühren.
- **Einbrüche kaufen:** knapp unter null nach Gebühren, nicht stabil.
- **News-Themen rückwirkend:** Coins mit News-Thema (fast alle „Quantum“) schwankten stärker, wurden dreimal so oft
  ausgeräumt und lagen im Schnitt nicht besser. Der neue News-Radar ist deshalb ein Hinweis, kein Kaufsignal.

> **Nachtrag (abends):** Alle Netto-Zahlen dieses Tages sind ohne die Pool-Gebühr der Börse gerechnet (PumpSwap
> 1,25–0,30 % je Swap; gemessen rund 1 % pro Trade). Mit ihr liegt jeder Trade um etwa 1 Prozentpunkt schlechter,
> z. B. v5 über alle sechs Phasen +6,4 % statt +7,4 % je Trade (100 € → 111,53 € statt 113,33 €). Details in
> [`ERKENNTNISSE.md`](ERKENNTNISSE.md), Abschnitt 4.

### 4. Phase 6: der Test auf neuen Daten

Laufzeit 06:29–08:17 und 11:41–14:05 Uhr (danach fiel die Testumgebung erneut aus), 460 Scans, 3.631 Coins
beobachtet, 73 tief geprüft. Alle Zahlen mit Fomo-Gebühr (4,2 % je Trade) und Token-Steuer.

- **v5 wie die Pushs: 5 Trades, im Schnitt −5,0 %, aus 100 € werden 96,36 €** (Emmy −6,8 %, Jesus +5,2 %, QEPE zweimal
  −9,0 % und −4,4 %, Jellykit −9,2 %; NaiWa fällt unter die neue Steuer-Grenze). Kein Ziel, keine Notbremse, kein Rug:
  alle fünf endeten durch die Zeit.
- **Fairer Vergleich v4 → v5 nur auf Phase 6:** v4 6 Trades Ø −3,6 %, v5 5 Trades Ø −4,9 %. Auf neuen Daten war das
  Nachschärfen also wieder nicht besser.
- **Rug-Ampel hält:** hoch 54 Coins mit 16 Rugs, mittel 24 mit 3, niedrig 11 ohne Rug.
- **News-Thema:** 16 Coins mit Thema, 3 Rugs, nach 30 min im Schnitt −36 % (ohne Thema −12 %). Kein Vorteil.
- **Smart Money (lernen auf der ersten, testen auf der zweiten Hälfte):** In den 10 Minuten nach Käufen bewerteter
  Smart-Money-Wallets im Schnitt +3,2 % (66 Messpunkte, nur 7 Coins, Median −2,9 %), sonst −0,8 %. Ein Hinweis, aber
  viel zu dünn für eine Aussage.
- **Alle 6 Phasen live-nah:** v5 12 Trades, +7,4 % je Trade nach Kosten, 100 € → 113,33 € (95-%-Spanne −5,8 bis
  +22,2 % je Trade). Der Gewinn stammt aus den Phasen 1–4, auf denen die Regel eingestellt wurde.
  **Korrigiert (abends):** Mit Pool-Gebühr und der Prüfung auf Datenlücken 10 Trades, −0,9 % je Trade,
  100 € → 98,63 €. Zwei Gewinner vom 3.12. (PQC +56 %, q/acc +29,9 %) lagen mit ihrem 10-Minuten-Fenster über der
  Pause zwischen zwei Phasen, siehe [`ERKENNTNISSE.md`](ERKENNTNISSE.md), Abschnitt 8.

### 5. Ausstieg und Einstieg auf breiter Basis

Die Regel-Trades sind zu wenige, um Ausstiegsregeln sicher zu vergleichen. Deshalb derselbe Vergleich auf allen
211 passenden Einstiegen der sechs Phasen (Solana, ab 60 min Alter, 25.000 $ Liquidität, 1.000 Holder, keine
FLAT-Verteilung, je Coin höchstens ein Einstieg pro 30 min), gepaart je Einstieg, 95-%-Spanne über Coins:

- **Ausstieg:** 196 von 211 Trades enden durch die 10-Minuten-Grenze, 10 an der Notbremse, 3 am Ziel, 2 als Rug.
  Engeres Ziel (+20 %, +30 %), engere Notbremse (−15 %), 5 oder 15 min, nachziehender Stop, „in einen Sprung
  verkaufen“ (≥ +10 % in 60 s) und Verkauf 60 statt 30 s nach dem Auslöser liegen alle zwischen −0,2 und +0,6 %
  vom Plan entfernt, keine Spanne schließt null aus.
- **Einstieg:** Kauf 30, 90 oder 120 s nach dem Signal statt 60 s: kein messbarer Unterschied. Erst nach 3 min wurde
  es bei Coins mit Momentum ≥ 70 tendenziell schlechter (−1,7 %, nicht sicher).

→ Der Plan bleibt, aber nicht weil er nachweislich der beste ist, sondern weil keine Alternative besser war. Ein
Vorteil muss aus der Auswahl der Coins oder aus niedrigeren Kosten kommen.


### 6. Phase 7 am Abend und eine Korrektur

Laufzeit 16:46–17:29, 18:07–18:20 und 18:29–18:59 Uhr (dazwischen zwei Ausfälle, danach stand die Testumgebung bis
21:40 Uhr still), 173 Scans, 1.480 Coins beobachtet. Der Wallet-Radar startete mit dem Gedächtnis aus Phase 6. Alle
Zahlen mit Fomo-Gebühr, Pool-Gebühr der Börse, Slippage und Token-Steuer.

**Korrektur: Datenlücken.** Pausiert die Aufzeichnung (Ende einer Phase, Ausfall), nahm die Simulation den ersten
Kurs nach der Pause als Verkaufskurs. In Phase 7 wurden so zwei Trades über die Ausfälle zu scheinbaren Gewinnern
(QEPE +47 %, QI +19 %). Seit dem Abend zählt ein Trade nicht, wenn sein 10-Minuten-Fenster eine Lücke von mehr als
3 Minuten enthält; der Bericht nennt, wie viele Kaufsignale deshalb nicht gewertet wurden. Das trifft auch zwei
Gewinner vom 3.12. (PQC +56 %, q/acc +29,9 %), deren Fenster über die Pause zwischen zwei Phasen ging. Alle bisher
so verworfenen Signale wären ohne Prüfung im Plus gewesen (Coins, die in einer Pause abstürzen, fallen eher aus
der Beobachtung). Die Tabellen in den Abschnitten 2 und 4 sind damit überholt; es gilt die folgende.

**Alle Versionen live-nah, 7 Phasen** (erstes Signal je Coin in 2 h, Verkauf 30 s nach der Meldung):

| Regel | 3.12. (Phasen 1–5) | neue Daten (Phasen 6–7) | 95-%-Spanne neu | 100 € werden zu (alle 7) |
|---|---|---|---|---|
| v1 | 39 Trades, Ø −6,4 % | 22 Trades, Ø −13,4 % | −26,3 bis −1,8 % | 17,55 € |
| v2 | 28 Trades, Ø −7,0 % | 12 Trades, Ø −12,7 % | −20,5 bis −5,6 % | 47,89 € |
| v3 | 19 Trades, Ø −5,6 % | 9 Trades, Ø −13,1 % | −22,7 bis −4,4 % | 66,30 € |
| v4 | 11 Trades, Ø −10,9 % | 8 Trades, Ø −9,7 % | −17,5 bis −3,0 % | 71,00 € |
| **v5 (im Bot)** | 5 Trades, Ø +4,0 % | 6 Trades, Ø −7,6 % | −12,1 bis −2,2 % | **96,19 €** |
| v6? (Kandidat) | 13 Trades, Ø +5,4 % | 7 Trades, Ø −11,3 % | −19,9 bis −4,0 % | 98,72 € |

Auf den neuen Daten liegt jede Version im Minus, die ganze 95-%-Spanne unter null. Die Spannen sind eher zu eng,
weil die Trades einer Phase vom selben Marktumfeld abhängen. In Phase 7 selbst gab es für v5 nur einen wertbaren
Trade (Jesus −16,3 %); zwei Kaufsignale fielen in die Ausfälle, zwei in die letzten Minuten vor dem Stillstand.

- **Zufall zur selben Zeit:** Je Push-Trade der Bruttoertrag gegen den Schnitt der anderen handelbaren Coins im
  selben 10-Minuten-Fenster (gleicher Ausstieg). Auf den neuen Daten wählten alle Regeln schlechter: v1 −8,4, v2 −7,9,
  v3 −7,9, v4 −4,6, v5 −0,9, v6? −7,2 Prozentpunkte (Spannen schließen null noch ein). Die Vergleichs-Coins lagen
  brutto bei rund +1 %, nach Kosten also auch bei etwa −4 %.
- **Querschnitt:** Momentum, Aufmerksamkeit und Sicherheit sortierten die Coins im selben Zeitfenster an keinem Tag.
  Einzige an beiden Tagen stabile Kennzahl: die Schwankung der letzten 10 Minuten (stark schwankende Coins liefen
  danach schlechter, Rangkorrelation −0,12 und −0,11). Unter den Coins, die die Rug-Filter bestehen, brachte sie
  keinen Gewinn (alle Drittel netto im Minus).
- **Länger halten:** 30 oder 60 statt 10 Minuten war am 3.12. sicher schlechter (−4,3 und −6,0 Prozentpunkte),
  auf den neuen Daten etwas besser (+4,3 und +2,5, nicht sicher). Die 10 Minuten bleiben.
- **Ausstieg und Einstieg (breite Basis, jetzt 243 Einstiege aus 7 Phasen):** weiterhin keine Variante messbar
  besser als der Plan.
- **Rug-Filter halten auch in Phase 7:** FLAT-Coins 9 Rugs in 28 Messpunkten, alle anderen 0 in 127. Rug-Ampel über
  alle 7 Phasen: hoch 11,8 %, mittel 3,8 %, niedrig 0 % (2.832 Messpunkte, 246 Coins).
- **Smart Money live:** Mit dem Gedächtnis aus Phase 6 liefen Coins nach Smart-Money-Käufen in den nächsten
  10 Minuten im Schnitt −0,2 % statt −3,2 % (12 Messpunkte, 5 Coins, Spanne −8,0 bis +11,6 Prozentpunkte).
  Zwischendurch sah es nach +8 Punkten aus, mit jedem neuen Messpunkt schrumpfte der Vorsprung; in Phase 6 zeigte
  er sogar in die andere Richtung. Kein Beleg.
- **Abend:** Breite sichere Basis in Phase 7 −3,6 % je Trade nach Kosten (24 Einstiege), 12,5 % Rugs binnen 30 min
  unter den tief geprüften Coins. Am Abend des 3.12. waren es −6,5 % und 23,9 %. Kein einheitliches Abendmuster.

→ Die Kaufregel hat auf neuen Daten keinen Vorteil gezeigt, nicht einmal gegenüber dem Zufall zur selben Zeit.
Belastbar bleiben die Rug-Filter und die Marktampel. Bis die Bilanz nach vielen echten Signalen etwas anderes zeigt,
sind die Kaufsignale Hinweise, kein Grund zu kaufen.

### 7. Phase 8 am späten Abend (nachgeholt)

Weil die Testumgebung von 19:00 bis 21:40 Uhr stillstand, lief ein achter Papiertest mit dem Code vom Abend
(Wallet-Gedächtnis aufgeräumt): 21:49–21:57 und 22:52–23:53 Uhr (dazwischen stand die Umgebung erneut still),
138 Scans, 1.247 Coins beobachtet. Der Wallet-Radar startete mit dem Gedächtnis aus Phase 6 und 7.

- **v5 wie die Pushs:** 2 Trades, STC +5,4 % und Jesus −2,6 % nach Kosten (100 € → 100,41 €); ein drittes
  Kaufsignal (OPCAT) fiel in den Stillstand und zählt nicht. v3 kaufte zusätzlich CHAD (+5,1 %): Der Coin wurde
  später ausgeräumt, aber erst nach den 10 Minuten.
- **Alle 8 Phasen live-nah:** v5 13 Trades, −1,7 % je Trade, 100 € → 96,60 €. Auf den neuen Daten (Phase 6–8)
  bleibt jede Version im Minus, die ganze 95-%-Spanne unter null: v1 −14,2 % (25 Trades), v2 −11,3 % (14), v3 −9,1 %
  (12), v4 −7,9 % (11), v5 −5,4 % (8, Spanne −9,9 bis −0,6 %), v6? −8,5 % (9).
- **Zufall zur selben Zeit (Phase 6–8):** v5 lag mit Phase 8 leicht vorn (+2,7 Prozentpunkte, Spanne −3,5 bis
  +8,8), alle anderen hinten (v1 −9,3, v2 −6,6, v3 −2,9, v4 −1,6, v6? −2,2). Kein Beleg in irgendeine Richtung.
- **Querschnitt:** Mit Phase 8 ist auch die Schwankung der letzten 10 Minuten auf den neuen Daten nicht mehr sicher
  (−0,08, Spanne bis +0,01). Damit gibt es keine Kennzahl mehr, die an beiden Tagen sicher gleich gerichtet ist.
  Momentum, Aufmerksamkeit und Sicherheit sortierten weiter nicht.
- **Rugs in Phase 8:** 3 Coins (MQIM, Qvault, CHAD), keiner davon FLAT. Die Ampel stand bei zweien auf „hoch“,
  bei einem auf „mittel“: hoch 5 Rugs in 47 Messpunkten, mittel 1 in 22, niedrig 0 in 22. Über alle 8 Phasen:
  hoch 11,6 %, mittel 3,8 %, niedrig 0 % (2.939 Messpunkte, 258 Coins). FLAT bleibt ein starkes Warnzeichen
  (24,6 % gegenüber 1,4 %), ist aber nicht die einzige Rug-Art.
- **Smart Money live:** +1,5 % gegenüber −2,8 % in 10 Minuten, aber nur 5 Messpunkte bei 3 Coins. Kein Beleg.
- **Später Abend:** breite sichere Basis −3,3 % je Trade nach Kosten (12 Einstiege), 10 % Rugs binnen 30 min unter
  den tief geprüften Coins – ähnlich wie Phase 7. Kein Tageszeit-Muster.
- **Speicher mit dem neuen Wallet-Code:** nach dem Start 72 → 82 MB in 50 Minuten, also rund 12 MB pro Stunde und
  am Ende fast flach (+0,2 MB in den letzten 5 Minuten). Mit dem alten Wallet-Code wuchs der Speicher im Abendtest um
  rund 36 MB pro Stunde.

→ An der Folgerung ändert Phase 8 nichts: Ein Vorteil der Kaufregel ist nicht belegt, die Rug-Ampel hält, und die
10-Minuten-Regel schützt vor Rugs, die erst später kommen.

### 8. Nachrechnung mit Minutenkursen der Blockchain (5.12.)

Für jedes Push-Signal aller Regeln (115 Signale aus 8 Phasen) wurden die Minutenkerzen des Pools von GeckoTerminal
geholt und so bewertet, wie du es erlebst (Kauf 60 s nach dem Signal zum echten Kurs, Ausstiegsmeldungen wie beim
Bot, Verkauf 30 s danach, alle Kosten). Das ersetzt die bisherigen Tabellen, denn es behebt zwei Fehlerquellen:

- **DexScreener hinkt rund 45 Sekunden hinter der Blockchain her** (Median aus 41 Signalen, 0–75 s). Der
  Papiertest „kaufte“ dadurch zu veralteten Kursen und war bei denselben Trades rund 4 Prozentpunkte zu optimistisch.
- **Keine Datenlücken:** Die Minutenkurse decken auch die Ausfälle ab. Die 7 v5-Signale, die der Papiertest
  deshalb verwarf, lagen im Schnitt bei +16,5 %.

| Regel | 3.12. (eingestellt) | neue Daten 4.12. | 95-%-Spanne neu | 100 € werden zu (alle 8) |
|---|---|---|---|---|
| v1 | 41 Trades, Ø −6,1 % | 33 Trades, Ø −8,6 % | −15,0 bis −2,4 % | 18,79 € |
| v2 | 29 Trades, Ø −12,4 % | 19 Trades, Ø −8,0 % | −15,5 bis 0,0 % | 26,13 € |
| v3 | 22 Trades, Ø −6,7 % | 17 Trades, Ø −4,1 % | −12,4 bis +3,5 % | 67,50 € |
| v4 | 13 Trades, Ø −13,0 % | 16 Trades, Ø −2,1 % | −8,6 bis +4,5 % | 69,65 € |
| **v5 (im Bot)** | 7 Trades, Ø +6,7 % | 13 Trades, Ø −0,1 % | −6,2 bis +6,4 % | **106,79 €** |
| v6? (Kandidat) | 14 Trades, Ø −5,0 % | 14 Trades, Ø −2,8 % | −9,9 bis +4,7 % | 83,66 € |

- Jede strengere Version schnitt auf den neuen Daten besser ab; v5 liegt nach Kosten bei null.
- **Die Bilanz der App stimmt:** Über die 43 echten Kauf-Pushs lag sie im Schnitt bei −10,6 %, das realistische
  Modell bei −9,5 %. Einzelne Trades weichen um rund 9 Prozentpunkte ab, der Durchschnitt kaum.
- **Der abendliche Lern-Check** lief auf allen 8 Phasen als Lerndaten in 10 Sekunden durch: v5 13 Trades, v6? 22,
  „noch kein Kandidat sicher besser als v5“, nicht wertbare Signale werden genannt.
- **Nachkaufen nach einem Anstieg:** Ob der Kurs zwischen Signal und echtem Kauf gestiegen oder gefallen war, machte
  keinen einheitlichen Unterschied (280 Einstiege). Kein neuer Hinweis in der Push.

### 9. Phase 9 am Samstagmorgen (5.12.)

Laufzeit 9:23–11:21 Uhr (nach 2 Stunden von der Testumgebung beendet, geplant waren 3), 240 Scans, 2.579 tiefe
Prüfungen, nur Solana-Coins, keine Prüffehler, kein ungeprüfter Coin. Code mit allen Korrekturen vom 5.12. außer der
Transfergebühr (die Prüfung lief schon vorher an).

- **v5:** 6 Kaufsignale, mit Minutenkursen der Blockchain im Schnitt −6,9 % (QAURA −11,6 %, QI −15,6 %, QBTC −9,1 %,
  OPCAT +1,5 %, Suzy +11,0 %, P=NIS −17,6 %). Die offizielle Auswertung aus den DexScreener-Kursen: 6 Trades,
  100 € → 91,86 €.
- **Neue Daten insgesamt (Phase 6–9), Minutenkurse:** v1 −9,7 %, v2 −9,3 %, v3 −7,2 %, v4 −3,4 %, **v5 −2,2 %
  (19 Trades, −7,2 bis +3,0 %)**, v6? −6,8 %. Über alle neun Phasen: v5 100 € → 100,59 €.
- **Rugs:** keiner unter den 17 erstmals tief geprüften Coins; Rug-Ampel über 9 Phasen: hoch 11,4 %, mittel 4,1 %,
  niedrig 0 %.
- **Smart Money live:** +1,6 % gegenüber −2,0 % in 10 Minuten (31 Messpunkte, 9 Coins), Unterschied +3,3 Punkte
  (−1,6 bis +8,8). Drei von vier Phasen zeigen in diese Richtung, belegt ist es nicht.
- **Speicher:** nach dem Start rund 5 MB pro Stunde (64 → 74 MB), weniger als in Phase 8 (12 MB) und 7 (36 MB).
- **Neuer Fehler gefunden:** Der Coin BURN zieht als Token-2022-Coin 5 % je Übertragung ab, RugCheck meldete 0 %.
  Behoben (siehe [`ERKENNTNISSE.md`](ERKENNTNISSE.md), Abschnitt 6).
