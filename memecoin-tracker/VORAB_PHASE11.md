# Vorab festgelegt: Phase 11 und KOL-Wallet-Test (9.12.2026, 17:31 UTC)

Festgelegt, bevor Live-Ergebnisse angesehen wurden. Zeitraum: Papiertest ab 9.12.2026 17:17 UTC, KOL-Live-Beobachtung
ab 9.12.2026 ~17:35 UTC; Zwischenstand am 16.12., Ende spätestens am 23.12. Alle Ergebnisse nach allen Kosten
(Fomo-Gebühr, Pool-Gebühr, Preis-Impact, Token-Steuer), 15 € je Trade, Minutenkerzen der Blockchain (GeckoTerminal).

## A. Kaufregeln des Bots (Papiertest, Pushs 1× je Coin / 2 h, Kerzenmodell wie Phase 10)

| # | Regel | Beschreibung |
|---|---|---|
| A0 | v5 | Referenz (Kaufregel im Bot); dazu die Zufalls-Basis (sichere Coins ab 60 min, ab 25.000 $ Liquidität) |
| A1 | v5+SM? | v5 nur, wenn der Wallet-Radar in den letzten 10 min mind. eine Smart-Money-Wallet kaufen sah |
| A2 | SM2 | Sicherheit ≥ 65, kein ⛔, nicht FLAT, Steuer ≤ 2 %, und mind. **2 verschiedene** Smart-Money-Wallets in 10 min |
| A3 | v5+SM2 | v5 und mind. 2 verschiedene Smart-Money-Wallets in 10 min |
| A4 | v5+SM-streng | v5 und mind. eine Smart-Money-Wallet mit mind. 8 bewerteten Käufen und Ø ≥ +10 % (Feld `buyers` im Papiertest) |

Eine Regel gilt nur dann als Kandidat für echtes Geld, wenn alle Bedingungen erfüllt sind:
1. Mindestens 50 Trades in Phase 11.
2. Im Schnitt nach allen Kosten über 0.
3. Untere Grenze der 95-%-Spanne über −3 %.
4. Besser als v5 und als die Zufalls-Basis im selben Zeitraum.

Zusätzlich wird immer das Ergebnis ohne den besten Trade angegeben. Ist es negativ, gilt der Befund als von einem Ausreißer getragen.

## B. KOL-Wallets (119 Wallets: 91 von kolscan.io, Rangliste 1/7/30 Tage vom 9.12.; 28 aus dem eigenen Radar)

Daten: genaue Trades aus der Vergangenheit (`kolwatch.py backfill`, Signaturen der Wallet), live erkannte Käufe und
Verkäufe über die Bestände alle 2 min (`kolwatch.py watch`, Zeitpunkt = Erkennung, so wie ein Nachkäufer sie sieht).
Auswertung mit `koleval.py`. Gerechnet werden vier Varianten:
- **Hand/Plan:** Kauf in Fomo 60 s nach der Erkennung (live) bzw. 135 s nach dem Kauf der Wallet (Vergangenheit), dann Plan +50 % / −25 % / 10 min.
- **Hand/Spiegeln:** Verkauf, nachdem die Wallet selbst verkauft, spätestens nach 6 h.
- **Auto/Plan** und **Auto/Spiegeln:** wie oben, aber automatisch über eine eigene Wallet (5–20 s, 0,1 % Gebühr). Nur zur Information.

1. **Vorauswahl nur auf der Vergangenheit** (Trades vor Beginn der Live-Beobachtung): Es zählen nur Wallets mit
   mindestens 8 bewerteten Käufen. Vorausgewählt werden die 10 besten nach Ø Hand/Plan und die 10 besten nach
   Ø Hand/Spiegeln. Die Liste wird gespeichert, bevor Live-Ergebnisse ausgewertet werden.
2. **Bestätigung nur live.** Gezählt werden erkannte Käufe mit mindestens 50 $ Gegenwert in Pools mit mindestens 10.000 $ Liquidität.
   - „Geht in die richtige Richtung“: mindestens 15 Käufe und im Schnitt über 0 (Hand/Plan oder Hand/Spiegeln).
   - „Belegt“: mindestens 30 Käufe und die untere Grenze der 95-%-Spanne über 0.
3. **Mehrfachtest:** Bei 119 Wallets sehen einige allein durch Zufall gut aus. Eine Wallet, die nicht vorausgewählt war, aber live
   gut läuft, ist nur ein Kandidat für eine weitere Runde, kein Befund.
4. **KOL-Konsens** (live): Kauf, wenn mindestens 2 der beobachteten Wallets denselben Coin binnen 30 min kaufen.
   Gerechnet wird ab der zweiten Erkennung, Hand/Plan und Hand/Spiegeln.
5. **Neue Wallets** (weitere Listen) dürfen hinzukommen. Für sie gilt dieselbe Trennung: Vorauswahl auf ihrer
   Vergangenheit, Bestätigung ab ihrem Beobachtungsbeginn.

Keine Regel und keine Wallet wird mit echtem Geld gehandelt, bevor sie die Bedingungen oben erfüllt. Die Entscheidung
über echtes Geld und den Handelsplan liegt beim Nutzer.

## C. Auto-Trader im Papiermodus (Nachtrag 10.12.2026, vor dem Start)

Auf Wunsch des Nutzers: Automatisch handeln, und ab +50 % selbst entscheiden, ob noch mehr drin ist. Das Höchstziel
liegt bei +150 %, früher raus ist erlaubt. Gerechnet wird nur auf Papier, aber zu echten Live-Preisen von Jupiter:
- Kauf: echtes Kaufangebot für 15 €, inklusive Pool-Gebühren und Preis-Auswirkung.
- Verlauf: alle 5 s.
- Verkauf: echtes Verkaufsangebot.

Kandidaten: Kaufsignale des Bots, Käufe der 17 vorausgewählten Wallets, Fomo-Trader, Konsens (mindestens 2
beobachtete Wallets binnen 30 min). Filter: Wallet-Kauf mindestens 50 $, Pool mindestens 3.000 $, Preis-Auswirkung
höchstens 5 %.

Vier Ausstiegsregeln, gleichzeitig auf denselben Einstiegen gerechnet:

| Regel | Beschreibung |
|---|---|
| fest50 | +50 % oder −25 % oder nach 10 min |
| **nachziehen** (Hauptregel) | −25 % Notbremse. Wird +50 % nicht erreicht, raus nach 10 min. Ab +50 % Stopp 20 % unter dem Hoch, nie unter +30 %. Spätestens bei +150 % oder nach 30 min raus |
| halb+nachziehen | Bei +50 % die Hälfte verkaufen, den Rest wie „nachziehen“ (Boden +25 %) |
| schwung | Wie „nachziehen“, aber der Abstand zum Hoch hängt vom Tempo ab: 30 %, wenn +50 % binnen 2 min erreicht wurde, sonst 15 % |

Rückblick auf 1.522 vergangene KOL-Käufe (Minutenkerzen, grob): „nachziehen“ war +1,3 Prozentpunkte (+0,2..+2,5)
besser als fest +50 %. Feste Ziele von +100 % oder +150 % waren um 6–8 Prozentpunkte schlechter.

Ausgewertet wird je Quelle und Regel: Ø je Trade nach allen Kosten mit 95-%-Spanne, Anteil im Plus, Ergebnis ohne den besten
Trade und Kontoverlauf (100 €, 15 € je Trade, höchstens 4 Positionen). Getrennt ausgewiesen werden Pools ab 10.000 $ Liquidität. Die
Bedingungen für echtes Geld sind dieselben wie in Teil A:
1. Mindestens 50 Trades.
2. Im Schnitt nach Kosten über 0.
3. Untere Grenze der Spanne über −3 %.
4. Ohne den besten Trade nicht negativ.

### Nachtrag 10.12.2026 07:52 UTC: zusätzliche Quellen im Auto-Trader (Nutzerwunsch: möglichst viele Varianten)

Diese Quellen gelten erst ab diesem Zeitpunkt. Sie laufen neben den bestehenden Quellen und ändern diese nicht. Ausstiegsregeln und
Bedingungen sind dieselben wie in Teil C.

| Quelle | Kauf, wenn … |
|---|---|
| fomo-konsens | mindestens 2 Fomo-Trader denselben Coin binnen 30 min kaufen (Idee aus dem ersten Zwischenstand: drei +150-%-Treffer, die @pointfarmcap und @tvmx gleichzeitig kauften) |
| konsens3 | mindestens 3 beobachtete Wallets denselben Coin binnen 30 min kaufen |
| frueh-konsens | mindestens 2 Frühkäufer denselben Coin binnen 30 min kaufen |
| alle-kol | irgendeine beobachtete Wallet kauft (Vergleichsmaßstab: so viel bringt blindes Nachkaufen) |

### Nachtrag 10.12.2026 13:39 UTC: Verzögerungstest im Auto-Trader

Zusätzliche Messung, keine neue Regel: Zu jedem Verkauf holt der Bot 10 s später ein zweites Verkaufsangebot. Daraus
ergibt sich, wie viel Prozentpunkte je Trade eine langsamere echte Ausführung kostet. Beim Zwischenstand und am Ende
wird das Ergebnis jeder Quelle zusätzlich um diesen Wert verringert ausgewiesen. Hintergrund: Das bisherige Plus kommt
vor allem aus sehr kleinen Pools, in denen echte Ausführung langsamer und teurer sein kann.

### Nachtrag 10.12.2026 15:51 UTC: Tageszeit im Auto-Trader

Beobachtung im Zwischenstand: Am Vormittag des 10.12. lagen die Trades deutlich besser als am Nachmittag (Hauptregel
bis 13:31 Uhr Ø +6,9 %, danach 100 Trades Ø +1,3 %). Ab diesem Zeitpunkt werden die Trades zusätzlich getrennt nach
Einstiegszeit ausgewertet (6–14 Uhr deutscher Zeit gegen die übrige Zeit). Es gilt nur, was sich ab jetzt zeigt. Die
Regeln des Auto-Traders bleiben unverändert.

### Nachtrag 10.12.2026 19:51 UTC: Markt-Bremse im Auto-Trader (nachträglich berechnet)

Beobachtung: Am Abend des 10.12. kippte das Ergebnis deutlich. Von 17 bis 21 Uhr gab es 242 Trades mit Ø −9,6 %, vorher
lagen sie bei +4 bis +7 %. Weil der Papier-Trader jeden Kandidaten handelt, lässt sich eine Bremse nachträglich aus den
Ergebnissen rechnen, ohne den Bot zu ändern: Neue Einstiege werden ausgesetzt, solange die letzten 20 abgeschlossenen
Trades (alle Quellen, Hauptregel) im Schnitt unter −5 % liegen. Die Messung läuft ab diesem Zeitpunkt, je Quelle und
gesamt, gegen das Ergebnis ohne Bremse.

### Nachtrag 11.12.2026 06:10 UTC: Kombi-Quelle „fomo + konsens3 (Pools ab 10k $)“ (nachträglich berechnet)

Beobachtung im Zwischenstand (Daten bis 11.12. 06:02 UTC, Hauptregel): Nur zwei Quellen liegen im Plus, „fomo“
(24 Trades, Ø +23,6 %) und „konsens3“ (129 Trades, Ø +1,7 %, in Pools ab 10k $ 28 Trades Ø +4,6 %). Die Ausstiegsregel
„schwung“ war über alle Quellen die beste (Ø −1,3 % gegen −2,2 % bei „nachziehen“). Daraus wird eine zusätzliche
Variante, kein Ersatz: Einstieg nur bei Quelle „fomo“ oder bei „konsens3“ in Pools ab 10.000 $ Liquidität, jeder Coin
einmal. Sie wird mit „nachziehen“ und mit „schwung“ ausgewiesen. Berechnet wird sie aus den Papier-Trades, der Bot bleibt
unverändert. Es zählen nur Einstiege ab diesem Zeitpunkt, mit denselben Kriterien wie Teil A (mindestens 50 Trades,
Ø > 0, untere Grenze des Vertrauensbereichs > −3 %, ohne den besten Trade nicht negativ). Die bisherigen Zahlen, aus
denen die Idee stammt, zählen nicht mit.

### Nachtrag 12.12.2026 04:10 UTC: „alle-kol“ nach Wallet-Gruppe und Variante „ohne kolscan“ (nachträglich berechnet)

Beobachtung im Zwischenstand (Daten bis 12.12. 03:50 UTC, Hauptregel, Quelle „alle-kol“, Gruppe laut wallets.json):
Die Verluste kommen vor allem aus den Wallets der kolscan-Rangliste (510 Trades, zusammen −655 €, nachts Ø −10,5 %).
Die selbst gefundenen Frühkäufer von Gewinner-Coins lagen im Plus (195 Trades, +133 €), Radar-Wallets leicht im Minus
(287 Trades, −121 €). Die Nacht vom 11. auf den 12.12. war die bisher schlechteste (303 Trades, Ø −10,6 %), vor allem in
Pools unter 10.000 $ Liquidität. Ab diesem Zeitpunkt wird „alle-kol“ zusätzlich je Wallet-Gruppe (kolscan, radar,
fomo, fruehkaeufer) ausgewiesen. Dazu kommt eine zusätzliche Variante, kein Ersatz: „alle-kol ohne kolscan-Wallets“,
jeder Coin einmal, mit „nachziehen“ und „schwung“. Berechnet wird sie aus den Papier-Trades, der Bot bleibt unverändert.
Es zählen nur Einstiege ab diesem Zeitpunkt, mit denselben Kriterien wie Teil A. Die bisherigen Zahlen, aus denen die
Idee stammt, zählen nicht mit.

### Nachtrag 12.12.2026 06:40 UTC: Neue Quelle „fomo-neu“ aus den Fomo-Ranglisten des Nutzers

Der Nutzer hat am 12.12. um 07:05 Uhr Screenshots der Fomo-Ranglisten geschickt (Trader 24 h, 7 Tage, 30 Tage, Alle sowie
Clans). 11 der Namen sind schon in der Gruppe „fomo“ (aus FomoRadar, Stand 3.12.): unipcs, 0xavast, pointfarmcap, tvmx,
kv4rl, leo, milliardi, pikachu34, gtsb, deliveryydriver, monke365. Sie bleiben unverändert in „fomo“. Alle übrigen
Namen bekommen die Gruppe „fomo-neu“ und im Auto-Trader eine eigene Quelle „fomo-neu“ (jeder Coin einmal). Sie zählen
nicht zu „fomo“ oder „fomo-konsens“, damit diese Messungen sauber bleiben. Wie jede neue Wallet fließen sie zusätzlich
in „konsens“, „konsens3“ und „alle-kol“ ein. Jede Wallet zählt erst ab dem Zeitpunkt ihrer Aufnahme (Feld „added“).
Bewertet wird mit denselben Kriterien wie Teil A.

Adressen: FomoRadar zeigt bei diesen Tradern nur gekürzte Solana-Adressen (erste und letzte 4 Zeichen). Die volle Adresse
wird nur übernommen, wenn sie in öffentlichen On-Chain-Daten genau dazu passt: in den eigenen Daten oder als
Mitunterzeichner einer Fomo-Transaktion (Werkzeug tools/kol/fomowallets.py). Clans (Mitglieder nicht sichtbar), Trader
ohne Solana-Wallet (basketbasket, Temurhan) und auf FomoRadar nicht gefundene Namen (BabyPepe, fireant_korea, minebuu,
frogmanhaha, 397397, kyle) werden vorerst nicht aufgenommen. Erste aufgenommene Wallet: tibbiracer.
Ergänzung 12.12. 08:00 UTC: Fomo-Käufe führt ein eigenes Fomo-Konto aus, ohne Unterschrift der Nutzer-Wallet. Das
Werkzeug prüft deshalb auch die Besitzer der Token-Bestände, die sich in einer Fomo-Transaktion ändern. An den
Kriterien ändert das nichts.

### Nachtrag 12.12.2026 11:00 UTC: Variante „alle Fomo-Quellen, jeder Coin einmal“ (nachträglich berechnet)

Beobachtung (12.12. 09:35–09:54 UTC): unipcs, leo und frankdegods kauften innerhalb von 20 Minuten dieselben 4 frischen
Coins (Pools 5–6k $). Alle stiegen in Minuten um rund 150 %. Die Quellen „fomo“, „fomo-konsens“ und „fomo-neu“ zählten
dieselben 4 Coins dreifach (12 Trades). Damit die Fomo-Ergebnisse nicht durch solche Häufungen größer wirken, als sie für
einen echten Käufer wären, kommt eine zusätzliche Variante dazu: „fomo-alle“ = Vereinigung von „fomo“, „fomo-konsens“ und
„fomo-neu“, jeder Coin höchstens einmal in 2 Stunden (der erste Einstieg zählt), mit „nachziehen“ und „schwung“.
Berechnet aus den Papier-Trades, der Bot bleibt unverändert. Es zählen nur Einstiege ab diesem Zeitpunkt, mit denselben
Kriterien wie Teil A. Beim Zwischenstand wird für die Fomo-Quellen zusätzlich angegeben, wie viele verschiedene Coins
hinter den Trades stehen.

### Nachtrag 12.12.2026 14:15 UTC: Zusatzvariante „fomo-roh“ (Fomo-Käufe ohne 50-$-Mindestkauf)

Beobachtung (Daten bis 12.12. 14:00 UTC): Die Fomo-Quellen sind bisher die einzigen klar positiven (fomo 44 Trades
Ø +42,5 %, fomo-konsens 18 Trades Ø +77,9 %, fomo-neu 4 Trades Ø +91,9 %, Hauptregel). Von den Fomo-Signalen wurden
aber 17 übersprungen, weil der Kauf der Wallet unter 50 $ lag, 12 wegen zu wenig Liquidität, 5 ohne Jupiter-Preis und
1 wegen zu hoher Preis-Auswirkung. Fomo-Trader kaufen oft kleine Beträge. Ob der 50-$-Filter bei ihnen gute Trades
wegfiltert, ist offen.

Zusätzliche Quelle, kein Ersatz: „fomo-roh“ = jeder erkannte Kauf eines neuen Coins durch eine Wallet der Gruppen „fomo“
oder „fomo-neu“, ohne den Mindestkauf von 50 $. Alle anderen Filter bleiben gleich (Liquidität mind. 3.000 $,
Preis-Auswirkung höchstens 5 %, je Coin 1× pro 2 h), ebenso die Ausstiegsregeln. „fomo-roh“ zählt nicht in die
Gesamtwertung „alle“, damit diese vergleichbar bleibt. Die Quellen „fomo“, „fomo-konsens“ und „fomo-neu“ bleiben
unverändert. Es zählen nur Einstiege ab dem ersten Auto-Trader-Abschnitt mit dem neuen Code (Neustart nach 14:15 UTC,
genauer Zeitpunkt in auto/chunks.txt). Bewertet wird mit denselben Kriterien wie Teil A. Beim Zwischenstand wird
zusätzlich angegeben, wie viele „fomo-roh“-Trades einen Wallet-Kauf unter 50 $ hatten und wie diese abschnitten.
Ergänzung: Der erste Auto-Trader-Abschnitt mit dem neuen Code startete am 12.12.2026 um 14:31:36 UTC (1797085896).
Ab diesem Zeitpunkt zählt „fomo-roh“.

### Nachtrag 12.12.2026 16:00 UTC: Zusatzvariante „Mindest-Liquidität 5.000 $“ (nachträglich berechnet)

Beobachtung (Daten bis 12.12. 15:50 UTC, Hauptregel „nachziehen“, jeder Coin einmal, ohne „fomo-roh“): Fast der gesamte
Verlust kommt aus Pools mit 3.000–5.000 $ Liquidität: 859 Trades, Ø −8,1 %, zusammen −1.042 €. Davon endeten 144 Trades
schlechter als −40 % (meist Liquiditätsabzug). Pools mit 5.000–10.000 $ lagen bei Ø −1,8 % (550 Trades, −148 €),
10.000–20.000 $ bei Ø +1,1 % (150 Trades). Über 10.000 $ gab es nur noch 5 Trades schlechter als −40 %.

Zusätzliche Varianten, kein Ersatz: „alle ab 5k“ (jeder Coin einmal, nur Einstiege in Pools ab 5.000 $ Liquidität beim
Einstieg) und „konsens3 ab 5k“, jeweils mit „nachziehen“ und „schwung“. Die Fomo-Quellen werden zusätzlich getrennt nach
unter und ab 5.000 $ ausgewiesen, weil ihre bisherigen Gewinne oft aus Pools um 5.000–6.000 $ kamen. Berechnet aus den
Papier-Trades (Liquidität beim Einstieg laut Jupiter), Bot und Auto-Trader bleiben unverändert. Es zählen nur Einstiege
ab diesem Zeitpunkt, mit denselben Kriterien wie Teil A. Die Zahlen oben, aus denen die Idee stammt, zählen nicht mit.

### Nachtrag 12.12.2026 15:59 UTC: Nutzerwunsch „Depot nur mit den Plus-Quellen“ von 17:00 bis 21 Uhr

Der Nutzer möchte bis zum 21-Uhr-Einblick nur die Quellen testen, die bisher im Plus liegen: fomo, fomo-konsens,
fomo-neu und konsens3. Die drei schlechtesten Quellen (frueh-konsens, konsens, vorauswahl) sowie bot und alle-kol
bleiben draußen. Danach gilt wieder alles wie vorher. Umsetzung: Im Papier-Auto-Trader beeinflussen sich die Quellen
nicht (kein gemeinsames Budget, Sperre je Quelle und Coin). Die übrigen Quellen laufen deshalb im Hintergrund weiter,
damit die Auswertung am 16.12. keine Lücke hat. Das Depot wird aus den Papier-Trades berechnet:
Einstiege vom 12.12. 16:00:00 bis 19:49:59 UTC (17:00 bis 20:50 Uhr deutscher Zeit), jeder Coin einmal, mit
„nachziehen“ und „schwung“. Zum Vergleich: alle Quellen im selben Zeitraum, beides zusätzlich mit dem Plan des
Nutzers (höchstens 4 Positionen gleichzeitig, je 15 €). „fomo-roh“ wird getrennt geführt.
Das ist ein kurzer Test über rund 4 Stunden. Sein Ergebnis beweist nichts und ändert keine bestehende Regel.

### Nachtrag 13.12.2026 04:00 UTC: Zusatzvariante „Fomo nur 5.000–10.000 $ Liquidität“ (nachträglich berechnet)

Beobachtung (Daten bis 13.12. 03:50 UTC, Fomo-Quellen fomo, fomo-konsens und fomo-neu, jeder Coin einmal, Hauptregel
„nachziehen“): Der gesamte Fomo-Gewinn kommt aus Pools mit 5.000–10.000 $ Liquidität beim Einstieg: 28 Trades,
Ø +101,6 %, 22 im Plus, zusammen +427 €. Außerhalb davon lag kein Bereich im Plus: unter 5.000 $ 4 Trades
(Ø −26,7 %), 10.000–20.000 $ 7 Trades (Ø −11,3 %, keiner im Plus), ab 20.000 $ 9 Trades (Ø −6,6 %).
Vermutung: Bei 5–10k sind die Coins noch ganz am Anfang, größere Pools haben den Anstieg schon hinter sich.
Das sind nur 48 Coins und die Idee stammt aus genau diesen Zahlen, sie kann also Zufall sein.

Zusätzliche Variante, kein Ersatz: „Fomo 5–10k“ (Fomo-Quellen wie oben, jeder Coin einmal, nur Einstiege bei
5.000–9.999 $ Liquidität laut Jupiter) gegen „Fomo übrige“ (alle anderen Fomo-Einstiege), jeweils mit „nachziehen“
und „schwung“. Berechnet aus den Papier-Trades, Bot und Auto-Trader bleiben unverändert. Es zählen nur Einstiege ab
13.12.2026 04:00:00 UTC (1797134400), mit denselben Kriterien wie Teil A. Die Zahlen oben zählen nicht mit.

### Nachtrag 13.12.2026 16:40 UTC: Zusatzvariante „migriert“ (Frühsignal frisch migrierter Coins), Nutzerwunsch

Anlass: Der Nutzer möchte Signale früher bekommen (Punch am 13.12.: Pump ab 16:00 Uhr, starkes Signal erst 16:20 Uhr)
und schlug die Fomo-Tabs „Migriert“ und „Trending“ vor. Fomos eigene Listen sind von hier nicht abrufbar
(fomo.family im Netz dieser Umgebung gesperrt, keine öffentliche Schnittstelle). Migrationen von pump.fun zu PumpSwap
erscheinen aber als neue Pools bei GeckoTerminal, die der Tracker schon heute liest (Quelle „gt-neu“).

Vorher geprüft und verworfen (keine Variante): „Ruhephase, dann Ausbruch“. Auf den 30-s-Kursen des Papiertests
(580 Solana-Coins, 9.–13.12.): 60 min Spanne ≤ 35 %, dann Kurs ≥ 20 % über dem Median und über dem Hoch: 193 Signale,
Ø −4,8 % (Plan 10 min) bis −8,9 % je Trade bei 2 % Kosten. Bei 111 der 193 stieg der Kurs danach nicht mehr über +10 %.
Alle 9 geprüften Einstellungen negativ, mit gleichzeitigem Wallet-Kauf nicht besser.

Rückblick „frisch migriert“ (Daten 9.–13.12., Einstieg beim ersten Auftauchen im Tracker, Kosten 5 % je Trade):
178 Coins mit PumpSwap-Pool ≤ 30 min alt und ≥ 5.000 $ Liquidität. Plan (+50 %/−25 %, 10 min): Ø +7,2 %
(95-%-Spanne −0,3 … +15,0 %), Ziel 59×, Stopp 63×; mit 60 min Haltezeit Ø +11,3 %. Einstieg 60 s später: Ø +5,0 %,
120 s später: Ø −0,6 %. Pool 0–10 min alt: 143 Coins, Ø +7,8 %; 10–30 min: 35 Coins, Ø +4,6 %. 4 von 5 Tagen im Plus.
Die Idee stammt aus diesen Zahlen, sie zählen nicht mit.

Zusätzliche Quelle im Papier-Auto-Trader, kein Ersatz: „migriert“. Kandidat ist eine neue Zeile des Papiertests
(beobachtungen.jsonl) mit einem Solana-Coin, Börse PumpSwap, Pool beim Auftauchen höchstens 10 Minuten alt
(Zeitpunkt der Zeile minus Pool-Erstellung), Liquidität laut Tracker mindestens 5.000 $; die Zeile darf beim Einlesen
höchstens 120 s alt sein. Danach gelten die üblichen Filter des Auto-Traders (Jupiter-Liquidität ≥ 3.000 $,
Preis-Auswirkung ≤ 5 %, je Coin 1× in 2 h). Kein Sicherheitsfilter, wie im Rückblick. Gerechnet mit allen vier
Ausstiegsregeln; Hauptregel dieser Variante ist „fest50“ (= Plan des Nutzers: +50 %, −25 %, nach 10 min raus),
daneben „nachziehen“. „migriert“ zählt nicht in „alle“ und ändert keine bestehende Quelle oder Regel.
Es zählen Einstiege ab 13.12.2026 17:30:00 UTC (1797183000), der Code greift ab dem nächsten Neustart des Auto-Traders.

Bewertung am 16.12. (Zwischenstand) und spätestens 23.12. (Schluss), jeder Coin einmal, Regel „fest50“:
bestätigt, wenn mindestens 40 Trades vorliegen, Ø > 0 % und die untere Grenze der 95-%-Spanne > 0 %;
„nicht widerlegt, weiter testen“, wenn Ø > 0 % aber die Spanne 0 einschließt; verworfen bei Ø ≤ 0 %.
Ein Push in der App folgt nur, wenn der Nutzer es ausdrücklich will, und dann als „Test, noch nicht bewiesen“ markiert.

### Nachtrag 14.12.2026 04:00 UTC: Robustheitsprüfung „unplausible Verkaufsangebote“

Anlass: Der beste Trade der Variante „migriert“ (WEIGHTS, 2UPCFtgW…pump, 14.12. 03:15 UTC, fest50 +364 %) ist ein
Messfehler. Der Mittelkurs fiel um 75 %, aber das Jupiter-Verkaufsangebot für dieselbe Menge lag beim 4,6-Fachen des
Einsatzes. Fünf Positionen auf diesen Coin wurden in derselben Sekunde verkauft, mit Angeboten zwischen −6 % und +364 %.
Solche Angebote kommen in sehr dünnen Pools vor und wären real kaum zu bekommen.

Festlegung: Ein Trade gilt als „verdächtig“, wenn er unter fest50 in einem Schritt ganz verkauft wurde und das
Verkaufsangebot (zurückerhaltene SOL ÷ Einsatz − 1) mehr als 50 Prozentpunkte über dem Mittelkurs-Ergebnis im selben
Moment liegt. Stand 14.12. 03:50 UTC trifft das auf 44 von 4.511 Trades zu (1 %). Alle lagen in Pools unter 7.000 $
Liquidität, davon 19 alle-kol, 11 konsens, 8 konsens3, 4 migriert, 2 frueh-konsens; die Fomo-Quellen haben keinen.

Bei den Auswertungen am 16.12. und 23.12. weise ich jede Quelle und jede Variante zusätzlich ohne die verdächtigen
Trades aus. Das Urteil nach den bisherigen Regeln bleibt unverändert. Hängt ein positives Urteil aber nur an
verdächtigen Trades, sage ich das ausdrücklich und empfehle die Variante nicht für Echtgeld oder einen Push.

Offenlegung: Festgelegt, nachdem ich die Wirkung auf „migriert“ gesehen habe (seit 13.12. 17:30 UTC 86 Trades,
fest50 Ø +3,3 % mit, −3,0 % ohne die 4 verdächtigen).

### Nachtrag 14.12.2026 08:20 UTC: Zeitfenster je Quelle (Nutzerwunsch)

Anlass: Der Nutzer möchte, dass ich den Migriert-Tab und alle anderen Quellen 1–2 Tage beobachte, danach je Quelle die
lohnenden Uhrzeiten bestimme und nur zu diesen Zeiten mit den Strategien handle. Damit das kein Heraussuchen im
Nachhinein wird, gilt Folgendes (Werkzeug: tools/autotrader/zeitfenster.py, Tests: tests/test_zeitfenster.py):

- **Blöcke:** 6 Blöcke zu 4 Stunden deutscher Zeit (0–4, 4–8, 8–12, 12–16, 16–20, 20–24 Uhr), nach Einstiegszeit.
- **Gezählt:** je Quelle jeder Coin einmal in 2 h, ohne „verdächtige“ Trades (Nachtrag 14.12. 04:00 UTC).
  Hauptregel „fest50“ für migriert, sonst „nachziehen“.
- **Lernzeit:** alle Trades vor dem 15.12.2026 18:00:00 UTC (1797357600, 19 Uhr deutscher Zeit). Für migriert sind das gut 2 Tage
  (ab 13.12. 17:30 UTC), für die übrigen Quellen alles seit ihrem Start.
- **Auswahlregel:** Ein Block mit mindestens 15 Trades ist „an“, wenn sein Ø > 0 % ist. Ein Block mit weniger als 15
  Trades ist „an“, wenn die Quelle insgesamt Ø > 0 % hat (zu wenig Daten für eine eigene Entscheidung). Die Auswahl wird
  am 15.12. kurz nach 18:00 UTC mit `zeitfenster.py ORDNER lernen --bis 1797357600 --aus zeitfenster.json` berechnet,
  gespeichert und dem Nutzer mitgeteilt. Danach wird sie nicht mehr geändert.
- **Handeln:** Ab 15.12. 18:00 UTC ist „mit Zeitfenster“ die Variante, die für den Nutzer zählt (Papier). Der
  Auto-Trader rechnet weiterhin rund um die Uhr, damit messbar bleibt, ob die Zeiten außerhalb wirklich schlechter
  sind. Ein Push oder echtes Geld kommt nur nach den bisherigen Regeln und nur, wenn der Nutzer es ausdrücklich will.
- **Prüfzeit:** nur Trades ab 15.12. 18:00 UTC (`zeitfenster.py ORDNER pruefen --fenster zeitfenster.json`).
  Beim Zwischenstand am 16.12. werden diese Zahlen nur gezeigt, nicht bewertet (unter 1 Tag).
- **Bewertung am 23.12.** je Quelle, nur auf der Prüfzeit:
  - „Zeitfenster lohnt sich“, wenn die Trades im Fenster die bisherigen Bedingungen der Quelle erfüllen (Teil C:
    mindestens 50 Trades, Ø > 0, untere Grenze > −3 %, ohne den besten nicht negativ; migriert: mindestens 40 Trades,
    Ø > 0, untere Grenze > 0) und ihr Ø nicht unter dem Ø ohne Zeitfenster liegt.
  - „hilft nachweisbar“, wenn zusätzlich die 95-%-Spanne des Unterschieds (im Fenster minus außerhalb) über 0 liegt.
  - Sonst gilt: kein Nachweis, das Zeitfenster wird nicht verwendet.
  - Eine Quelle, bei der kein Block „an“ ist, bleibt aus.

Offenlegung: Vor dieser Festlegung bekannt waren:
- migriert lag in der Nacht 13./14.12. im Minus und am Morgen des 14.12. (4:52–8:52 Uhr) bereinigt bei Ø +10,5 %;
- der Tageszeit-Vergleich 6–14 Uhr gegen die übrige Zeit (Nachtrag 10.12. 15:51 UTC) für alle Quellen.

Die Ergebnisse je Block habe ich vor der Festlegung nicht angesehen. Die Auswahl folgt allein der Regel oben, und
bewertet wird sie nur auf neuen Daten.

### Nachtrag 14.12.2026 11:00 UTC: Migriert ohne Großhalter (Zusatzvariante)

Anlass: Migriert ist am Vormittag des 14.12. gekippt (seit 8:52 Uhr 142 Trades, bereinigt Ø −8,9 %). Dahinter stehen
71 Totalverluste „kein Preis mehr“. Laut DexScreener ist die Liquidität dieser Coins wirklich auf 0 gefallen. Die
Pools waren zu 100 % gesperrt, also wurde nicht die Liquidität abgezogen. Rugcheck meldet bei den geprüften Fällen
„Single holder ownership“. Der Verdacht: Ein einzelner Großhalter verkauft alles in den Pool.

Neue Zusatzvariante, an den bestehenden Regeln ändert sich nichts (Werkzeug: tools/autotrader/holderlog.py,
Tests: tests/test_holderlog.py):

- **Messung:** `holderlog.py ORDNER messen --papiertest PAPIERTEST` liest dieselben Migriert-Signale wie der Auto-Trader
  (gleiche Auswahl). Für jeden Coin holt es höchstens einmal in 2 h den Rugcheck-Bericht. Gespeichert wird der Anteil
  des größten Halters, ohne die Konten der Pools. Einem Trade wird die Messung über Coin und Zeit zugeordnet. Der
  Auto-Trader handelt unverändert. (Die erste Fassung las die offenen Positionen; diese speichert der Auto-Trader aber
  nur etwa jede Minute, sodass schnell geschlossene Trades nie gemessen worden wären. Umgestellt am 14.12. um
  11:05 UTC, also vor dem Start.)
- **Variante:** „migriert ohne Großhalter“ kauft nur, wenn der größte Halter höchstens 20 % besitzt. Die Grenze ist vorab
  festgelegt und wird nicht nachträglich verschoben.
- **Gezählt:** wie bei Migriert: Hauptregel fest50, jeder Coin einmal in 2 h, ohne „verdächtige“ Trades.
  Eine Messung zählt nur, wenn sie höchstens 90 s vor oder nach dem Einstieg abgerufen wurde. Trades ohne gültige Messung werden
  getrennt gezeigt und zählen für keine der beiden Gruppen.
- **Start:** Es zählen nur Trades ab 14.12.2026 11:20 UTC (1797247200). Davor gab es keine Messung, also auch keine
  Rückrechnung.
- **Bewertung** am 16.12. nur zeigen. Am 23.12. gelten dieselben Bedingungen wie für migriert: mindestens 40 Trades,
  Ø > 0, untere Grenze der 95-%-Spanne > 0. „Hilft nachweisbar“ heißt zusätzlich, dass „ohne Großhalter“ im Ø über
  „mit Großhalter“ liegt und sich die 95-%-Spannen nicht überschneiden.

Offenlegung: Vorher bekannt waren die Ergebnisse von Migriert bis 14.12. 10:53 UTC und die Aufteilung nach der
Adress-Endung (pump/bonk/andere). Diese Aufteilung ist nachträglich angesehen und wird nicht als Regel verwendet.
Bei 8 rückblickend geprüften Coins lag die Pool-Sperre jeweils bei 100 %. Die Großhalter-Anteile von damals waren
nicht mehr abrufbar, also habe ich die Grenze nicht an alten Daten ausgerichtet.

### Nachtrag 14.12.2026 12:00 UTC: Fomo-Tag und Quelle „fomo-schnell“ (Nutzerwunsch)

Der Nutzer möchte, dass ich mich für den Rest des 14.12. (bis 0 Uhr deutscher Zeit, 23:00 UTC) nur mit den Fomo-Quellen
beschäftige. Ziel: mehr Fomo-Trades bekommen. Stehen sie am Ende des Tages mit Trades im Plus, wird als Nächstes daran
weitergearbeitet.

- **Berichte:** Die Einblicke am 14.12. um 15, 17 und 21 Uhr zeigen nur die Fomo-Quellen (fomo, fomo-konsens, fomo-neu,
  fomo-schnell). Um 0 Uhr kommt eine Tagesbilanz der Fomo-Quellen für den 14.12. (0–24 Uhr deutscher Zeit). Ab dem
  15.12. laufen die Einblicke wieder normal.
- **Andere Quellen:** Sie laufen im Hintergrund unverändert weiter. Die vorab festgelegten Prüfungen (16.12., 23.12.,
  Zeitfenster-Auswahl am 15.12.) brauchen lückenlose Daten. Der Nutzer bekommt diese Zahlen heute nicht gezeigt.
- **Neue Quelle „fomo-schnell“:** Eine zweite Wallet-Beobachtung prüft nur die 32 Fomo-Wallets (Gruppen fomo und
  fomo-neu) und liest nur deren genaue Käufe (`kolwatch.py watch ORDNER --nur-genau --intervall 15 --rate 2`). Eine Runde
  dauert etwa 20 s statt etwa 4 min. Der Auto-Trader handelt jeden solchen Kauf, der höchstens 10 min alt ist, als Quelle
  „fomo-schnell“ (`--schnell ORDNER`). Es gelten dieselben Filter (Mindestkauf der Wallet 50 $, Liquidität,
  Preis-Auswirkung) und dieselben Ausstiegsregeln, Hauptregel „nachziehen“. Die Quelle zählt nicht in „alle“. Die
  bisherigen Quellen fomo, fomo-konsens und fomo-neu bleiben unverändert, damit ihre Prüfung sauber bleibt.
- **Start fomo-schnell:** Es zählen nur Trades ab 14.12.2026 12:00 UTC.
- **Bewertung fomo-schnell:** Am 16.12. werden die Zahlen nur gezeigt. Am 23.12. gelten die Bedingungen aus Teil C:
  mindestens 50 Trades, Ø > 0, untere Grenze > −3 %, ohne den besten Trade nicht negativ. Zusätzlich wird gezeigt, wie
  viele Trades fomo-schnell gegenüber fomo und fomo-neu zusätzlich findet und wie viel früher es einsteigt.
- **Tagesbilanz 14.12.:** Sie ist eine Beobachtung und kein Urteil. „Im Plus“ heißt: Die Summe der Fomo-Trades des Tages
  (jeder Coin einmal, Hauptregel) liegt über 0. Ein echtes Geld-Urteil gibt es erst nach den Regeln oben.

Offenlegung: Bekannt waren die Fomo-Ergebnisse bis 14.12. 12:40 Uhr. Heute lagen alle 11 Fomo-Coins bis auf einen im
Plus. Mehrere Fomo-Wallets (@leo, @unipcs, @change) kaufen oft innerhalb weniger Minuten dieselben Coins in kleinen
Pools (5.000–8.000 $ Liquidität).

### Nachtrag 14.12.2026 13:45 UTC: fomo-schnell liest auch Bestände (Fehler in der ersten Fassung)

Die erste Fassung von fomo-schnell las nur genaue Käufe aus der Transaktionsliste der Wallets. Ein Vergleich nach
knapp 2 Stunden zeigt: Die meisten Fomo-Käufe tauchen dort gar nicht auf. Sichtbar werden sie nur über die Bestände der
Wallet, so wie bei der Quelle „fomo“. Fomo handelt vermutlich über einen eigenen Dienst. Ein Beispiel: @unipcs, @leo
und @change kauften um 14:07–14:12 Uhr denselben Coin, und die erste Fassung fand keinen dieser Käufe. Insgesamt fand
sie 4 Käufe, die langsame Bestandsabfrage im selben Zeitraum über 40.

Neu ab 14.12.2026 13:35 UTC (1797255316):
- Die schnelle Beobachtung der 32 Fomo-Wallets fragt die Bestände und die genauen Käufe ab
  (`kolwatch.py watch ORDNER --intervall 15 --rate 3`). Eine Runde dauert etwa 33 s statt etwa 3,5 min.
- fomo-schnell handelt neue Bestände nach derselben Regel wie „fomo“: neuer Coin in der Wallet, höchstens 10 min alt,
  Mindestkauf 50 $. Zusätzlich handelt sie wie bisher genaue Käufe. Jeder Coin zählt einmal in 2 h.
- Für die Bewertung am 23.12. zählen nur Trades ab 13:35 UTC. Den einen Trade davor rechne ich nicht mit.
- Alles Übrige aus dem Nachtrag 12:00 UTC gilt unverändert.

### Nachtrag 14.12.2026 14:20 UTC: echter Kleinst-Test mit 30 € (Entscheidung des Nutzers)

Der Nutzer hat ausdrücklich entschieden, die Fomo-Quellen für den Rest des 14.12. mit echtem Geld zu testen. Er hat
29,80 USDC auf ein eigenes Test-Wallet geschickt, das nur für diesen Test angelegt wurde. Der Schlüssel liegt nur in
der Arbeitsumgebung, nicht im Repo.

- **Ablauf:** Die USDC wurden über Jupiter Ultra ohne SOL-Gebühren in 0,5172 SOL getauscht. Ein Probetausch mit
  0,002 SOL hin und zurück hat das Signieren und Senden bestätigt. Werkzeug: tools/autotrader/echt.py, Tests:
  tests/test_echt.py.
- **Regeln:** Gehandelt wird wie im Papier: dieselben Kandidaten (fomo, fomo-konsens, fomo-neu, fomo-schnell),
  dieselben Filter und die Ausstiegsregel „nachziehen“.
  - Einsatz 15 €, höchstens 2 Positionen gleichzeitig, je Coin einmal in 2 h.
  - Kein neuer Kauf unter 15 € Kontostand und nicht nach 23:30 Uhr.
  - Ab 0 Uhr wird alles verkauft. Danach wird das Guthaben als USDC an die Herkunftsadresse zurückgeschickt, aber
    nur, wenn der Nutzer diese Adresse bestätigt hat.
- **Bedeutung:** Der Test ist keine Bewertung im Sinne dieser Vorab-Festlegung. Wenige Stunden mit höchstens 2
  Positionen beweisen nichts. Er zeigt aber, wie weit echte Ausführung (Verzögerung, Gebühren, Ausführungspreis) vom
  Papier abweicht. Dafür werden die echten Trades den Papier-Trades derselben Coins gegenübergestellt.

### Nachtrag 14.12.2026 14:35 UTC: echter Test gestoppt – beide Käufe waren Honeypots

- **Was passiert ist:** Der echte Test kaufte um 14:13 und 14:14 UTC die Coins FhpJE6gc… (0,2817 SOL) und
  32o6aR8P… (0,2242 SOL). Danach wurden die Token-Konten aller Käufer eingefroren, also auch unsere und die der Fomo-
  Wallets @leo, @unipcs, @change und @AvgJoesCrypto. Jeder Verkauf scheiterte mit „AccountFrozen“ (Custom 17). Bei
  FhpJE6gc gab der Ersteller das Einfrier-Recht danach ab, die Sperre ist damit endgültig. Verlust: etwa 0,506 SOL
  (rund 27 €). Frei verfügbar blieben 0,0107 SOL. Der Bot wurde um 14:24 UTC gestoppt und nicht wieder gestartet.
- **Fehler:** Vor dem Kauf wurde die Freeze-Authority nicht geprüft. Behoben in echt.py (`mint_danger`): Coins mit
  Freeze-Authority, Mint-Authority oder gefährlichen Token-2022-Erweiterungen werden nicht mehr gekauft.
- **Folge für die Papier-Auswertung (Messfehler, kein Regelwechsel):** Papier-Quotes sehen eingefrorene Konten nicht.
  Diese beiden Coins stehen im Papier mit etwa +45 € Gewinn, obwohl man sie nicht verkaufen kann. Für die Auswertungen
  am 16.12. und 23.12. gilt daher in allen Quellen: Ein Trade zählt als −100 %, wenn das Token-Konto der kopierten Wallet
  für diesen Coin eingefroren ist oder der Coin beim Einstieg nachweislich eine Freeze-Authority hatte. Beide Zahlen
  werden gezeigt, mit und ohne diese Korrektur.
  Stand 14.12. für die Fomo-Quellen: 19 der 21 Coins hatten keine Freeze-Authority, im Papier +168 €. 2 Coins waren
  Honeypots, im Papier +45 €, korrigiert −30 €.

### Nachtrag 14.12.2026 14:50 UTC: Varianten „fomo-sicher“ und „fomo-sicher-lp“ und Entscheidungsregel für neues echtes Geld

Der Nutzer möchte 2–3 Tage weiter auf Papier testen. Liegen die Fomo-Quellen dann weiter im Plus, will er wieder echtes
Geld einsetzen. Dafür gilt ab jetzt:

- **Neue Papier-Quellen** (tools/autotrader/autotrader.py, Tests in tests/test_autotrader.py). Sie nehmen dieselben
  Kandidaten wie fomo, fomo-konsens, fomo-neu und fomo-schnell, jeder Coin einmal in 2 h, mit denselben Filtern und
  Ausstiegsregeln, Hauptregel „nachziehen“. Gekauft wird nur, wenn die Prüfung **im Moment des Einstiegs** besteht:
  - **fomo-sicher:** Der Coin hat keine Freeze-Authority, keine Mint-Authority und keine gefährliche
    Token-2022-Erweiterung (permanentDelegate, transferHook, pausableConfig, defaultAccountState, nonTransferable,
    transferFeeConfig, confidentialTransferMint).
  - **fomo-sicher-lp:** wie fomo-sicher. Zusätzlich müssen laut Rugcheck im größten Pool mindestens 90 % der
    Liquidität gesperrt oder verbrannt sein. Ist Rugcheck nicht erreichbar oder kennt den Pool nicht, wird nicht
    gekauft.
  - Beide zählen nicht in „alle“. Es zählen nur Trades ab 14.12.2026 14:50 UTC (1797259800).
- **Beobachtung:** Bei beiden Honeypots wurde die Freeze-Authority nach dem Einfrieren abgegeben. Darum muss die Prüfung
  beim Einstieg stattfinden, eine spätere Prüfung erkennt sie nicht mehr. Beide hätten auch die LP-Prüfung nicht
  bestanden, denn ihr Pool war ein meteora_damm_v2 mit 0 % gesperrter Liquidität.
- **Entscheidung am 17.12.2026 um 18:00 UTC (19 Uhr deutscher Zeit).** Am 16.12. wird nur ein Zwischenstand gezeigt.
  Je Variante gelten diese Bedingungen:
  1. mindestens 30 Trades seit Start;
  2. Ø je Trade minus 3 Prozentpunkte Abschlag für echte Ausführung (Verzögerung, Gebühren, schlechtere Kurse) > 0;
  3. Summe ohne den besten Trade > 0;
  4. Honeypot-Korrektur angewendet (Nachtrag 14:35 UTC: eingefrorenes Konto der kopierten Wallet → −100 %);
  5. die Rechnung mit 30 € Budget, höchstens 2 Positionen und 15 € Einsatz endet über 30 €.
  Erfüllt eine Variante alle fünf Bedingungen, empfehle ich einen neuen echten Versuch mit genau dieser Variante. Die
  Prüfungen sind dann im echten Händler eingebaut, die LP-Prüfung kommt bei Bedarf dazu. Wie viel Geld er einsetzt und
  wie hoch der Einsatz pro Trade ist, entscheidet der Nutzer. Erfüllt keine Variante die Bedingungen, rate ich davon
  ab. Fließt neues echtes Geld, dann nur mit ausdrücklicher Zustimmung des Nutzers.

Offenlegung: Vorher bekannt waren die Fomo-Ergebnisse bis 14.12. 14:45 UTC und der Rückblick: Von 89 Fomo-Trades seit dem
10.12. hatten 11 heute eine Freeze- oder Mint-Authority. Die übrigen lagen im Papier bei etwa +700 €, darunter aber
Coins, deren Authority erst nachträglich abgegeben wurde. Die neuen Varianten werden nur auf neuen Trades bewertet.

### Nachtrag 14.12.2026 15:10 UTC: Rückblick mit Honeypot-Korrektur – die Fomo-Gewinne waren größtenteils nicht echt

Werkzeug: tools/autotrader/sicher_eval.py, Tests: tests/test_sicher_eval.py. Die Korrekturregel aus dem Nachtrag 14:35
UTC wurde auf alle Fomo-Trades seit dem 10.12. angewendet. Ist das Token-Konto der kopierten Wallet für den Coin
eingefroren, zählt der Trade −100 %.

| Quelle | Trades | davon Honeypots | Summe korrigiert (15 €/Trade) | vorher (Papier) |
|---|---|---|---|---|
| fomo | 78 | 38 | −619 € | +484 € |
| fomo-konsens | 39 | 34 | −503 € | +417 € |
| fomo-neu | 30 | 25 | −372 € | +225 € |
| fomo-schnell | 9 | 4 | −55 € | – |

- **Zeitpunkt des Einfrierens:** Bei unserem echten Kauf fror der Bot des Ersteller 1 s nach dem Kauf ein. Bei 4 von 6
  Stichproben älterer Fomo-Trades (11.–13.12.) wurde das Konto der Fomo-Wallet 5–7 s nach ihrem Kauf eingefroren
  (@leo, @unipcs, @change, @frankdegods). Unser Papier-Einstieg kam immer später und wäre ebenso eingefroren worden.
  Die Korrektur ist also kein Rechentrick, diese Trades hätten wirklich nicht verkauft werden können.
- **Folgerung:** Der scheinbare Vorsprung der Fomo-Quellen ist größtenteils ein Messfehler. Die Papier-Quotes haben
  eingefrorene Konten nicht erkannt. Mehrere der meistkopierten Fomo-Wallets kaufen regelmäßig Honeypots. Ihre Gewinne
  in der Fomo-Rangliste beruhen vermutlich auf eingefrorenen Beständen, deren Kurs weiter hochgetrieben wird.
- **Weiter:** Die Varianten fomo-sicher und fomo-sicher-lp laufen wie festgelegt ab 14:50 UTC und werden am 17.12. nach
  der Regel oben bewertet. Bei den Auswertungen am 16.12. und 23.12. wird die Honeypot-Korrektur in **allen** Quellen
  angewendet, mit und ohne Korrektur gezeigt.

### Nachtrag 15.12.2026 07:55 UTC: Honeypot-Prüfung muss die Konten prüfen, nicht den Coin

Bei der Prüfung aller 548 Coins vom 15.12. (0–8 Uhr deutscher Zeit) waren 5 Coins Honeypots (eingefrorene Konten der
kopierten Wallets). Bei 3 davon hatte der Ersteller die Freeze-Authority **nach** dem Einfrieren abgegeben. Eine
spätere Prüfung des Coins (mint_danger) sieht dann einen sauberen Coin, die Konten bleiben aber für immer eingefroren.
Beim Kauf war die Authority noch gesetzt, deshalb hat fomo-sicher alle 5 aussortiert.

Festlegung für die Auswertungen am 16.12. und 23.12.:
- Wallet-Quellen: Korrektur wie im Nachtrag 14.12. 14:35 UTC über das Token-Konto der kopierten Wallet (nicht über die
  heutige Authority des Coins). Dieselben Honeypots stecken auch in konsens, konsens3 und alle-kol.
- Quellen ohne kopierte Wallet (migriert, bot): Top-Halter laut Rugcheck (bis 20 Konten) per getMultipleAccounts auf
  "frozen" prüfen. Ist mindestens ein Halter eingefroren, wird der Trade als Honeypot (−100 %) gezeigt. Am 15.12. traf
  das bei 1 von 310 Migriert-Coins zu (1 von 14 Haltern eingefroren). getTokenLargestAccounts ist auf beiden
  öffentlichen RPCs gesperrt, deshalb der Weg über Rugcheck.
- Gezeigt wird immer mit und ohne Korrektur. An den Kauf- und Ausstiegsregeln ändert sich nichts.

### Nachtrag 15.12.2026 11:00 UTC: Zusatzvariante „migriert unter 20.000 $ Liquidität“ (nachträglich bemerkt)

Beim 12-Uhr-Einblick fiel auf, dass fast der ganze Migriert-Verlust aus Pools mit mindestens 20.000 $ Liquidität beim
Einstieg (laut Jupiter) kommt. Zahlen seit 13.12., Hauptregel fest50, jeder Coin einmal:

| Liquidität beim Einstieg | Coins | Ø je Trade | Summe bei 15 € | Totalverluste (≤ −90 %) |
|---|---|---|---|---|
| unter 5.000 $ | 349 | +1,8 % | +95 € | 48 |
| 5.000–10.000 $ | 433 | −1,6 % | −102 € | 104 |
| 10.000–20.000 $ | 346 | −0,2 % | −9 € | 84 |
| ab 20.000 $ | 205 | −48,0 % | −1.475 € | 104 |

Das Muster ist an allen drei Tagen gleich (ab 20.000 $: 13.12. Ø −37 %, 14.12. Ø −47 %, 15.12. Ø −50 %). Vermutlich
legen Ersteller viel Liquidität an, damit der Pool seriös wirkt, und ziehen sie kurz danach wieder ab. Das ist eine
nachträgliche Beobachtung an denselben Daten und beweist nichts.

Zusätzliche Variante, kein Ersatz: „migriert unter 20k“ = Migriert-Trades mit Jupiter-Liquidität beim Einstieg unter
20.000 $. Es zählen nur Signale ab 15.12.2026 11:00 UTC (1797332400). Verglichen wird mit „migriert“ (alle) über
denselben Zeitraum, Hauptregel fest50, mit der Honeypot-Prüfung über die Top-Halter wie im Nachtrag 15.12. 07:55 UTC.
Am Auto-Trader und an den bestehenden Regeln ändert sich nichts. Gezeigt am 16.12. als Zwischenstand, Urteil frühestens
am 23.12.

### Nachtrag 15.12.2026 16:30 UTC: Gesamt-Überprüfung (Nutzerwunsch) – Befunde, neue Messungen, keine Regeländerung

Der Nutzer hat um eine Überprüfung der ganzen bisherigen Arbeit gebeten, mit Recherche und Umbau, wo es sinnvoll ist.
Die Befunde stammen aus den Papier-Trades bis 15.12. 16:00 UTC (Hauptregel „nachziehen“, migriert „fest50“). Das sind
nachträgliche Auswertungen, keine neuen Regeln.

1. **Honeypots stecken auch in den KOL-Quellen, nicht nur bei Fomo.** Geprüft wurde, ob das Token-Konto der kopierten
   Wallet eingefroren ist (wie im Nachtrag 15.12. 07:55 UTC), für alle 2.134 Wallet/Coin-Paare außerhalb von
   pump.fun/letsbonk. Davon waren 164 (7,7 %) eingefroren. Bei Coin-Adressen auf „pump“ war in den bisherigen Prüfungen keines
   von 393 Paaren eingefroren. Diese werden deshalb nicht abgefragt. Eingefrorene Coins sehen auf Papier wie Gewinner
   aus, weil Jupiter weiter ein Verkaufsangebot liefert. Ergebnisse nach Korrektur:

   | Quelle (Hauptregel, seit 10.12.) | Trades | Papier | Honeypots | nach Korrektur | dazu Fomo-Gebühr |
   |---|---|---|---|---|---|
   | alle (jeder Coin einmal) | 4.125 | −3.019 € | 57 | −4.907 € (Ø −7,9 %) | −7.382 € |
   | alle-kol | 3.075 | −2.071 € | 48 | −3.588 € | −5.433 € |
   | konsens | 1.402 | −923 € | 51 | −2.517 € | −3.358 € |
   | konsens3 | 905 | −138 € | 47 | −1.332 € | −1.875 € |
   | fomo | 105 | +880 € | 51 | −796 € | −859 € |
   | fomo-schnell | 70 | +330 € | 17 | −256 € | −298 € |
   | fomo-sicher | 26 | −5 € | 0 | −5 € | −21 € |
   | fomo-sicher-lp | 16 | −3 € | 0 | −3 € | −12 € |
   | bot | 133 | −32 € | nicht prüfbar | −32 € | −111 € |
   | migriert (fest50) | 1.572 | −2.078 € | nicht prüfbar | −2.078 € | −3.021 € |

   „Nicht prüfbar“ heißt: Es gibt keine kopierte Wallet. Die bisherigen Top-Halter-Prüfungen bei migriert fanden keine
   eingefrorenen Halter, das sind fast nur pump.fun-Coins.

   Die vorab festgelegte Variante „konsens3 ab 5k“ (Nachtrag 12.12. 16:00 UTC) lag auf Papier bei +153 € (262 Trades).
   Nach der Korrektur liegt sie bei −741 € (33 Honeypots, Ø −18,9 %). Ab jetzt wird jede Quelle und jede Zusatzvariante mit dieser Korrektur
   bewertet. Das Werkzeug dafür ist `tools/autotrader/ehrlich.py`, das die bisherigen Einzel-Skripte ersetzt. Es
   speichert die Antworten zwischen und rechnet zusätzlich den Kontoverlauf mit 100 € Budget, 15 € Einsatz und höchstens
   4 Positionen.
2. **Fomo-Gebühren fehlen in der Papier-Rechnung.** Die Papier-Rechnung enthält Pool-Gebühren, Preis-Auswirkung und
   0,0001 SOL Netzwerkgebühr. Mehrere Quellen nennen für Fomo zusätzlich Folgendes (Fomo-Vergleichsseite, eine
   CryptoSlate-Auswertung von 829.539 Wallets, Testberichte):
   - 0,5 % je Trade mit einer Mindestgebühr bis 0,95 USDC;
   - auf der günstigsten Solana-Route 2 % für Trades von 5 bis 47,5 USDC.

   Bei 15 € je Trade kommen also je Kauf und je Verkauf etwa 2 % bis 5,6 % dazu, zusammen 4 bis 11 Prozentpunkte je
   Trade. Hinzu kommt die Token-Konto-Hinterlegung beim ersten Kauf eines Coins. `ehrlich.py` zeigt deshalb zusätzlich
   „mit Fomo-Gebühr“ (−4 Prozentpunkte, günstigste Route). Für den echten Händler mit eigenem Wallet über Jupiter gilt
   das nicht. Dort bleibt es beim Abschlag von 3 Prozentpunkten aus dem Nachtrag 14.12. 14:50 UTC. Empfiehlt eine
   Auswertung, über die Fomo-App mit 15 € je Trade zu handeln, wird die Fomo-Gebühr abgezogen.
3. **Gute Vorbild-Wallets lassen sich nicht im Voraus erkennen.** Geprüft an alle-kol ohne Fomo-Wallets: Wallets, die in
   einer Lernzeit im Plus lagen, wurden in der Zeit danach verglichen. Sie waren dort nicht besser als die übrigen:

   | Lernzeit bis | Wallets aus dem Plus (danach) | übrige Wallets (danach) |
   |---|---|---|
   | 13.12. | Ø −8,2 % | Ø −7,2 % |
   | 14.12. | Ø −9,5 % | Ø −8,0 % |
   | 15.12. | Ø −9,4 % | Ø −11,1 % |

   Das passt zur Literatur: KOLs nutzen Nachkäufer als Ausstiegs-Liquidität, frühere Erfolge halten nicht an (arXiv
   2601.08641, Bitquery-Studie zu pump.fun). Die kolscan-Wallets sind mit Ø −8,8 % (1.532 Trades) die schlechtesten
   Vorbilder. Mehr Wallets bringen deshalb kaum etwas, sie verlängern nur die Runde des Watchers.
4. **Die Verzögerung erklärt die Verluste nicht.** Zwischen dem Kauf der Wallet (Blockzeit) und unserem Einstieg liegen
   im Median etwa 2 Minuten, bei fomo-schnell 30 Sekunden. Trades mit 0–30 s Verzögerung lagen bei Ø −7,7 % (120),
   solche mit 2–4 min bei −5,8 % (1.634). Ein schnellerer, aufwendiger Umbau (zum Beispiel über Websockets) lohnt
   sich nach diesen Daten nicht.
5. **Kosten und Kurslücken:** Fast die Hälfte der Trades wird nach 10 Minuten ohne +50 % verkauft. Diese Trades lagen
   im Schnitt bei −3 %, das sind die Kosten von Kauf und Verkauf. Die Notbremse bei −25 % wird wegen Kurslücken
   durchschnittlich erst bei −34 % ausgeführt.
6. **Technik:**
   - Die Schleife des Auto-Traders läuft wie geplant: Median 5,3 s je Durchlauf, 99 % unter 11 s.
   - Der KOL-Watcher konnte bei vielen Zeitüberschreitungen weit über das Abschnittsende hinauslaufen und wurde am
     15.12. nach 2 Stunden abgebrochen. Jetzt hört er spätestens 2 Minuten nach dem Ende auf. Nicht gelesene Signaturen
     holt der nächste Abschnitt, es geht keine verloren.
   - Die Wallet-Liste im Repo umfasst jetzt 436 Wallets.

**Neue Messungen im Auto-Trader seit 15.12.2026 16:15:55 UTC (1797351355).** Es sind nur Messungen, keine Regel ändert
sich:
- **Feld „gefahr“:** Für jeden Trade jeder Quelle wird das Ergebnis der Coin-Prüfung beim Einstieg gespeichert, wie bei
  fomo-sicher: Freeze-/Mint-Authority und gefährliche Token-2022-Erweiterungen.
  - Zusätzliche Variante je Quelle: „nur Coins ohne Gefahr beim Einstieg“. Es zählen nur Einstiege ab diesem Zeitpunkt.
  - Am 16.12. werden die Zahlen nur gezeigt. Am 23.12. gelten die Bedingungen aus Teil C, gerechnet nach
    Honeypot-Korrektur.
- **Einstiegs-Verzögerungstest:** Dieselbe Kaufanfrage wird 10 s später noch einmal gestellt, einmal je Coin und
  Minute. Gespeichert wird das in `delay_buy.jsonl`.
- **Zweiter RPC-Knoten:** Antwortet der erste Knoten nicht, fragt die Coin-Prüfung einen zweiten (publicnode).

**Folgen für die Bewertungen am 16.12. und 23.12.:** Alle Quellen und Zusatzvarianten werden mit `ehrlich.py`
ausgewertet, also mit Honeypot-Korrektur. Die Bedingungen selbst bleiben unverändert. Entscheidungen über echtes Geld
bleiben beim Nutzer.

**Zeitfenster-Auswahl heute um 18:05 UTC** (Nachtrag 14.12. 08:20 UTC): Sie hat noch nicht stattgefunden und rechnet
jetzt mit Honeypot-Korrektur. Dafür bekommt `zeitfenster.py` die Option `--honeypot-cache`. Sonst würden Uhrzeiten nach
Honeypot-Scheingewinnen gewählt. Zur Offenlegung wird auch die Auswahl ohne Korrektur notiert. Die Regel für die
Auswahl selbst bleibt unverändert.

### Nachtrag 15.12.2026 18:10 UTC: Zeitfenster gewählt (mit Honeypot-Korrektur)

Die Auswahl lief wie im Nachtrag 14.12. 08:20 UTC festgelegt: Trades bis 15.12. 18:00 UTC (1797357600), Regel `waehle()`.
Neu ist nur die Honeypot-Korrektur aus dem Nachtrag 16:30 UTC: 338 Trades mit eingefrorenem Konto der kopierten Wallet
zählen −100 %. Die gespeicherte Auswahl liegt in `tools/autotrader/zeitfenster_15-12.json`. Gewählte Blöcke (deutsche
Zeit):

| Quelle | Zeitfenster |
|---|---|
| bot | 00–04, 12–16 und 16–20 Uhr |
| fomo-sicher | rund um die Uhr (Quelle insgesamt im Plus, jeder Block unter 15 Trades) |
| fomo-sicher-lp | rund um die Uhr (Quelle insgesamt im Plus, jeder Block unter 15 Trades) |
| frueh-konsens | 00–04 Uhr |
| vorauswahl | 16–20 Uhr |
| alle übrigen | kein Fenster: alle-kol, fomo, fomo-konsens, fomo-neu, fomo-roh, fomo-schnell, konsens, konsens3, migriert |

Offenlegung: Ohne Korrektur wären fomo, fomo-konsens, fomo-neu und fomo-schnell rund um die Uhr gewählt worden,
fomo-roh in 5 Blöcken und konsens3 von 08–20 Uhr. Das lag nur an den Honeypot-Scheingewinnen. Geprüft wird ab jetzt nur
auf neuen Trades, mit `zeitfenster.py … pruefen --honeypot-cache`. Am 16.12. werden die Zahlen nur gezeigt, geurteilt
wird am 23.12.

Ergänzung 15.12. 20:40 UTC (Technik): Am Abend dauerte eine Runde des KOL-Watchers 38 Minuten, weil MAINNET vielen
Abfragen erst nach 60 s eine Zeitüberschreitung meldete und jede Abfrage bis zu 5 Mal wiederholt wurde. Im laufenden
Betrieb wartet der Watcher jetzt höchstens 25 s und versucht es 3 Mal. Eine fehlgeschlagene Abfrage holt die nächste
Runde nach. Das Nachholen der Vergangenheit (backfill) bleibt unverändert. An den Regeln ändert sich nichts.

Ergänzung 15.12. 22:50 UTC (Technik): Auch mit kürzerer Wartezeit blieben die Runden abends lang (KOL bis 19 min,
schnelle Fomo-Beobachtung 6 statt 0,5 min). Fast alle Fehler waren Zeitüberschreitungen von MAINNET bei
getSignaturesForAddress. Im laufenden Betrieb holen die Watcher die Signaturen jetzt bevorzugt über PUBLICNODE, wie
schon die Transaktionen, und weichen bei Problemen auf MAINNET aus. Für die Abfragen des laufenden Betriebs reicht die
Historie von PUBLICNODE. Eine Stichprobe lieferte dieselben Signaturen wie MAINNET. Nachholen und Spam-Prüfung bleiben
bei MAINNET. An den Regeln ändert sich nichts.

### Nachtrag 16.12.2026 04:40 UTC: Großhalter-Messung geprüft – neue Zusatzvariante „Großhalter 20–90 %“

Anlass: Im 5-Uhr-Einblick lag bei Migriert „mit Großhalter“ (303 Trades, Ø −1,7 %) deutlich vor „ohne Großhalter“
(1.253 Trades, Ø −12,0 %). Das ist umgekehrt als im Nachtrag 14.12. 11:00 UTC vermutet. Mein Verdacht war, dass der
„Großhalter“ oft ein Pool-Konto ist, das Rugcheck beim Messen noch nicht als Pool kannte.

Prüfung an einer Stichprobe von 30 gemessenen Coins, deren größter Halter über 50 % besaß, mit dem aktuellen
Rugcheck-Bericht. Ob der Eigentümer eine normale Wallet ist, zeigt die ed25519-Kurve: Programm-Adressen (PDA) liegen
absichtlich nicht auf der Kurve.

- 21 von 30: Eine normale Wallet besitzt 73–100 % des Coins.
- 3: Programm-Konten. 2 davon erkennt Rugcheck inzwischen als Pool, 1 Meteora-Konto nicht.
- 6: Heute besitzt niemand mehr über 20 %.

Der Verdacht war also größtenteils falsch. Auffällig: Mehrere Wallets besitzen in verschiedenen Coins jeweils rund
77 %, eine davon in 6 der 30 Coins. Das passt zu einem Muster, bei dem ein einzelner Käufer fast die ganze
Bonding-Curve kauft (pump.fun verkauft rund 79 % des Angebots über die Kurve), sodass der Coin sofort migriert.

Ergebnis nach Stufen. Gezählt sind alle gemessenen Migriert-Trades seit 14.12. 11:20 UTC, wie im Nachtrag 14.12.
11:00 UTC. Die Aufteilung ist nachträglich angesehen:

| größter Halter | Trades | Ø | 95-%-Spanne | Totalverluste |
|---|---|---|---|---|
| bis 20 % | 1.270 | −12,1 % | −16..−9 | 334 |
| 20–50 % | 67 | +5,9 % | −6..+18 | 2 |
| 50–90 % | 126 | +7,3 % | −4..+18 | 20 |
| über 90 % | 118 | −15,7 % | −27..−5 | 34 |

20–90 % zusammen: 193 Trades, Ø +6,8 % (95-%-Spanne −1,8..+15,0), mit Fomo-Gebühr etwa +2,8 %. An allen drei Tagen
lag die Stufe im Plus (14.12. +5,4 %, 15.12. +7,0 %, 16.12. bis 04:40 UTC +8,1 %). Bewiesen ist damit nichts: Die
Spanne reicht unter 0, und die Obergrenze 90 % habe ich erst nach Ansicht der Ergebnisse gewählt.

Neue Zusatzvariante. An den bestehenden Regeln ändert sich nichts, auch „ohne Großhalter“ wird am 23.12. wie
festgelegt bewertet.

- **„migriert Großhalter 20–90 %“** kauft nur, wenn der größte Halter (ohne Pool-Konten) über 20 % und höchstens
  90 % besitzt. Messung, Zuordnung (Abruf höchstens 90 s vom Einstieg entfernt) und Zählweise wie im Nachtrag 14.12.
  11:00 UTC, Hauptregel fest50.
- **Start:** Es zählen nur Trades ab 16.12.2026 06:00 UTC (1797400800). Alles davor ist schon angesehen und zählt
  nicht.
- **Bewertung am 23.12.:** dieselben Bedingungen wie für migriert: mindestens 40 Trades, Ø > 0, untere Grenze der
  95-%-Spanne > 0. Gezeigt wird auch das Ergebnis mit Fomo-Gebühr.
- **Werkzeug:** `holderlog.py ORDNER auswerten` zeigt jetzt zusätzlich die Stufen (nur zur Information) und die
  neue Variante mit ✓/✗. Tests: tests/test_holderlog.py.

Offenlegung: Beim Festlegen bekannt waren alle Migriert-Trades bis 16.12. 04:40 UTC und ihre Aufteilung nach Stufen.
Die Stufengrenzen 50 % und 90 % habe ich aus der Verteilung der Messungen gewählt, bevor ich die Ergebnisse je Stufe
sah. Die Wahl von „20–90 %“ als Variante kam erst nach den Ergebnissen. Eine Wallet kann in mehreren Coins
gleichzeitig Großhalter sein, deshalb sind die Trades nicht unabhängig, und die Spanne ist eher zu eng.

### Nachtrag 16.12.2026 04:50 UTC: Ideen aus Grok-Memecoin-Bots geprüft – Zusatzvariante „migriert Namens-Welle“

Anlass: Der Nutzer wollte wissen, wie Grok-Bots für Memecoins arbeiten und was wir davon übernehmen können. Angesehen
habe ich zwei öffentliche Projekte, beide nur im Simulationsmodus ohne veröffentlichte Ergebnisse: zostaff/grokbot-pumpfun
(Pipeline aus dem Artikel „Five Grok Agents on Pump.fun“) und AtenovD/grokbot-pumpfun („PumpGuard AI“). Zwei ihrer
Ideen, die ohne Grok und ohne X-Zugang auskommen, habe ich nachträglich auf unseren Papier-Trades geprüft
(ehrliche Korrektur wie ehrlich.py, Hauptregel je Quelle).

**Pause nach 3 Verlusten in Folge (30 min je Quelle, wie im zostaff-Bot):** Insgesamt −8.429 € statt −14.550 €.
Das liegt aber fast nur daran, dass weniger gehandelt wird. Je Trade ändert sich wenig, bei konsens wird es sogar
schlechter (−14,2 % statt −11,1 %). Ein Vorteil beim einzelnen Trade ist nicht zu sehen, also wird daraus keine
Variante. Als Schutzregel für echtes Geld (Tagesverlust begrenzen) bleibt die Idee sinnvoll.

**Namens-Kopien (beide Bots werten Kopien bekannter Namen als Warnzeichen):** Prüfbar war das nur bei migriert, weil
das Feld „name“ dort der Coin-Name ist (bei den KOL-Quellen steht dort der Name der Wallet). Ergebnis umgekehrt zur
Annahme der Bots: Migriert-Coins, deren Name vorher schon ein anderer Migriert-Coin hatte, lagen deutlich besser.

| | Name schon gesehen („Welle“) | neuer Name |
|---|---|---|
| alle Migriert-Trades | 1.260 Tr. Ø −3,5 % (−7..−0) = −667 € | 750 Tr. Ø −19,3 % (−23..−15) = −2.167 € |
| 14.12. (jeder Coin einmal in 2 h) | 478 Tr. Ø −6,1 % | 324 Tr. Ø −18,4 % |
| 15.12. | 630 Tr. Ø −2,7 % | 333 Tr. Ø −21,5 % |
| 16.12. bis 04:45 UTC | 126 Tr. Ø −0,9 % | 78 Tr. Ø −16,7 % |

Mögliche Erklärung: Mehrere Coins mit demselben Namen zeigen ein Thema, das gerade läuft. Bei unserer kurzen
Haltedauer hilft das, während ein ganz neuer Name öfter ohne Käufer stirbt. Bewiesen ist das nicht, und auch die
„Welle“ liegt noch im Minus.

Neue Zusatzvariante. An den bestehenden Regeln ändert sich nichts.

- **„migriert Namens-Welle“** kauft ein Migriert-Signal nur, wenn ein anderer Coin mit demselben Namen (ohne Groß- und
  Kleinschreibung, ohne Leerzeichen am Rand) schon früher als Migriert-Trade im Auto-Trader vorkam. Die Vorgeschichte
  umfasst alle Migriert-Trades in trades.jsonl, auch die vor dem Start.
- **Start:** Es zählen nur Signale ab 16.12.2026 06:00 UTC (1797400800), Hauptregel fest50, gezählt wie die Variante
  „migriert unter 20k“.
- **Bewertung am 23.12.** mit den Bedingungen aus Teil C (≥ 50 Trades, Ø > 0, untere 95-%-Spanne > −3 %, ohne
  besten Trade ≥ 0), gezeigt von `ehrlich.py` in der Liste der Zusatzvarianten (Funktion `name_copies`, Test in
  tests/test_ehrlich.py).

Offenlegung: Die Aufteilung habe ich nach Ansicht aller Migriert-Trades bis 16.12. 04:45 UTC gewählt. Vorher geprüft
hatte ich nur, dass das Feld „name“ bei migriert den Coin-Namen enthält. Die Pause-Regel ist ebenfalls nachträglich
gerechnet und wird nicht als Variante geführt. Nicht geprüft ist die dritte übertragbare Idee der Bots, das
„Gedächtnis für Ersteller“ (Coins von Erstellern sperren, die schon einmal einen Totalverlust gebracht haben). Dafür
fehlt in unseren Daten die Ersteller-Adresse.

Ergänzung 16.12. 05:05 UTC: Das „Gedächtnis für Ersteller“ ist inzwischen nachträglich geprüft. Die Ersteller stammen
aus dem pump.fun-Bonding-Curve-Konto jedes Coins und waren für 3.344 von 5.173 gehandelten Coins bekannt; alle
anderen Coins stammen nicht von pump.fun. Nur 50 von 3.215 Erstellern kamen mit mehr als einem Coin vor. Gesperrt
worden wären über alle Quellen 54 Trades (Ersteller hatte vorher schon einen Trade mit ≥ 60 % Verlust), zusammen
+80 €. Eine zweite gleichzeitige Position desselben Erstellers gab es 2-mal (−2 €). Die Sperre hätte also nichts
gespart, unsere Verluste kommen von immer neuen Erstellern. Daraus wird keine Variante.

### Nachtrag 16.12.2026 08:24 UTC: X-Link beim Einstieg – Zusatzvariante „alle mit X-Link beim Einstieg“

Anlass: Der Nutzer fragte, ob wir X auf einem anderen Weg auswerten können. Die offiziellen Wege kosten Geld: Die
X-API berechnet 0,005 $ je gelesenem Post, die X-Suche über Grok ebenso. Mitlesen ohne Erlaubnis (Scraping) verstößt
gegen die Regeln von X und kommt nicht in Frage. Kostenlos verfügbar ist, ob ein Coin ein X-Konto verlinkt hat: Der
Scanner des Papiertests speichert bei jeder Beobachtung die DexScreener-Angaben, darunter market.socials.

Nachträgliche Prüfung zum Kaufzeitpunkt. Maßgeblich ist die letzte Scanner-Beobachtung höchstens 60 min vor dem
Einstieg, gerechnet mit ehrlicher Korrektur:

| Quellen | X-Link beim Einstieg | kein X-Link | nicht beobachtet |
|---|---|---|---|
| KOL und bot | 1.065 Tr. Ø −2,8 % (−4..−1) | 1.620 Tr. Ø −11,5 % (−14..−9) | 4.281 Tr. Ø −9,5 % |
| Fomo-Quellen | 97 Tr. Ø +0,3 % (−5..+6) | 39 Tr. Ø −7,2 % (−28..+15) | 474 Tr. Ø −49,5 % |
| migriert | 86 Tr. Ø −15,5 % (−24..−7) | 2.052 Tr. Ø −8,7 % (−11..−6) | – |

Mit den heutigen DexScreener-Angaben statt der damaligen sah der Unterschied noch größer aus (KOL und bot +2,7 %
gegen −10,7 %). Das war zum Teil ein Rückschaufehler, denn erfolgreiche Coins tragen ihre Links oft erst später
nach. Gezählt wird deshalb nur der Stand beim Einstieg.

Neue Zusatzvariante. An den bestehenden Regeln ändert sich nichts.

- **„alle mit X-Link beim Einstieg“** umfasst die Quellen von „alle (jeder Coin einmal)“, also ohne fomo-roh,
  fomo-schnell, fomo-sicher, fomo-sicher-lp und migriert. Es zählen nur Trades, deren Coin der Scanner höchstens
  60 min vor dem Einstieg mit einem X- bzw. Twitter-Link in market.socials beobachtet hat. Hauptregel nachziehen,
  jeder Coin einmal in 2 h.
- **Start:** Einstiege ab 16.12.2026 09:00 UTC (1797411600).
- **Bewertung am 23.12.** mit den Bedingungen aus Teil C. Werkzeug: `ehrlich.py ORDNER … --papiertest
  papiertest/daten11` (Funktion `x_link_ids`, Test in tests/test_ehrlich.py).

Offenlegung: Die Aufteilung habe ich nach Ansicht aller Trades bis 16.12. 08:20 UTC gewählt. Migriert ist
ausgenommen, weil dort Coins mit X-Link schlechter lagen. Auch das ist nachträglich angesehen. Coins, die der Scanner
nicht beobachtet hat (rund 60 % der KOL-Trades), zählen für die Variante nicht.

### Nachtrag 16.12.2026 17:42 UTC: Leiter-Ausstieg für +200 % und +300 % (Nutzerwunsch)

Anlass: Der Nutzer möchte, dass Trades auch +200 % oder +300 % mitnehmen können, aber abgesichert. Die bisherigen
Regeln verkaufen spätestens bei +150 % und halten höchstens 30 min. Bisher erreichten den Höchststand (ohne
Honeypots, nur innerhalb dieser Beobachtungszeit) ≥ +100 % bei 7,3 % der KOL- und Bot-Trades und bei 15,9 % der
Migriert-Trades, ≥ +150 % bei 4,2 % bzw. 10,2 %. Was danach kam, ist nicht gemessen.

Zwei neue Ausstiegsregeln, parallel auf denselben Papier-Trades gerechnet (die übrigen Regeln bleiben unverändert):

- **leiter200 / leiter300:** Notbremse −25 %. Wird +100 % nicht innerhalb von 10 min erreicht, geht alles raus (wie
  bei den anderen Regeln). Bei +100 % wird die Hälfte verkauft, damit ist der Einsatz zurück. Der Rest läuft bis
  +200 % (leiter200) bzw. +300 % (leiter300) weiter. Er wird mit einem Stopp 35 % unter dem Höchststand gesichert und
  nie unter dem Einstiegskurs verkauft. Längste Haltezeit 60 min. Werkzeug: `POLICIES` in autotrader.py, Tests in
  tests/test_autotrader.py.
- **Gezählt:** nur Positionen, die die neuen Regeln mitführen, also aus Auto-Trader-Abschnitten ab 16.12.2026
  19:00 UTC (1797447600; der laufende Abschnitt wird nicht abgebrochen). Vier Zusatzvarianten in `ehrlich.py`:
  „alle Leiter +200 %“ und „alle Leiter +300 %“ (Quellen von „alle“, jeder Coin einmal) sowie „migriert Leiter
  +200 %“ und „migriert Leiter +300 %“. Dazu ein direkter Vergleich mit der Hauptregel auf denselben Trades.
- **Bewertung am 23.12.** mit den Bedingungen aus Teil C. Weil es vier Varianten sind, reicht eine knapp erfüllte
  Bedingung nicht als Beleg. Entscheidend ist der Vergleich mit der Hauptregel auf denselben Trades.

Offenlegung: Die Grenzen (+100 % für die Hälfte, 35 % Abstand, 60 min) sind vorab gewählt, nicht an Daten angepasst.
Der Abstand 35 % stammt aus dem zostaff-Grok-Bot (Nachtrag 04:50 UTC). Wie oft Coins nach +150 % weiter steigen, war
vorher nicht messbar. Risiko: Wer länger hält, ist länger Rugs und Abstürzen ausgesetzt. Die Absicherung greift erst
ab +100 %, davor gilt wie bisher die Notbremse bei −25 %.

### Nachtrag 16.12.2026 17:46 UTC: Zwischenstand nach einer Woche (nur gezeigt, Urteil am 23.12.)

Daten bis 16.12. 17:43 UTC, ehrlich gerechnet (`ehrlich.py`, Honeypot-Korrektur), 15 € je Trade, Hauptregel
nachziehen, migriert fest50.

**Teil C (Auto-Trader), Quellen seit 10.12.:**

| Quelle | Trades | korrigiert | mit Fomo-Gebühr |
|---|---|---|---|
| alle (jeder Coin einmal) | 5.123 | Ø −8,1 % (−9..−7) = −6.201 € | −9.275 € |
| bot | 150 | Ø −1,5 % (−4..+1) = −33 € | −123 € |
| fomo-sicher | 60 | Ø −2,2 % (−8..+4) = −20 € | −56 € |
| fomo-sicher-lp | 38 | Ø −1,5 % (−11..+9) = −9 € | −31 € |
| vorauswahl | 445 | Ø −6,6 % (−10..−3) = −443 € | −710 € |
| frueh-konsens | 262 | Ø −8,6 % (−17..−0) = −337 € | −494 € |
| konsens3 | 1.110 | Ø −10,9 % (−14..−8) = −1.811 € | −2.477 € |
| konsens | 1.728 | Ø −11,9 % (−14..−10) = −3.082 € | −4.119 € |
| alle-kol | 3.879 | Ø −7,9 % (−9..−7) = −4.604 € | −6.932 € |
| migriert | 2.550 | Ø −9,4 % (−12..−7) = −3.610 € | −5.140 € |
| fomo-schnell | 127 | Ø −25,1 % (−33..−17) = −479 € | −555 € |
| fomo-roh | 223 | Ø −31,0 % (−38..−25) = −1.038 € | −1.172 € |
| fomo | 128 | Ø −51,3 % (−60..−42) = −985 € (64 Honeypots) | −1.062 € |
| fomo-neu | 74 | Ø −70,5 % (−80..−60) = −783 € (51 Honeypots) | −827 € |
| fomo-konsens | 67 | Ø −88,8 % (−97..−80) = −893 € (60 Honeypots) | −933 € |

Keine Quelle erfüllt die Bedingungen aus Teil C. Auf Papier ohne Honeypot-Korrektur lagen fomo, fomo-konsens,
fomo-neu, fomo-roh und fomo-schnell im Plus, korrigiert sind alle im Minus.

**Zusatzvarianten (jeweils ab ihrem Start):**

| Variante | Trades | korrigiert | mit Fomo-Gebühr | Bedingungen |
|---|---|---|---|---|
| alle-kol ohne kolscan | 1.500 | Ø −8,8 % = −1.971 € | −2.871 € | ✓✗✗✗ |
| alle ab 5k | 1.783 | Ø −7,6 % = −2.041 € | −3.111 € | ✓✗✗✗ |
| konsens3 ab 5k | 383 | Ø −18,4 % = −1.058 € | −1.288 € | ✓✗✗✗ |
| fomo-sicher | 58 | Ø −3,2 % (−9..+3) = −28 € | −63 € | ✓✗✗✗ |
| fomo-sicher-lp | 38 | Ø −1,5 % (−11..+9) = −9 € | −31 € | ✗✗✗✗ |
| migriert unter 20k | 1.021 | Ø −4,8 % (−8..−1) = −734 € | −1.346 € | ✓✗✗✗ |
| migriert Namens-Welle (ab 06:00) | 323 | Ø −2,9 % (−9..+3) = −142 € | −336 € | ✓✗✗✗ |
| alle mit X-Link (ab 09:00) | 55 | Ø −6,0 % (−12..+1) = −50 € | −83 € | ✓✗✗✗ |
| migriert Großhalter 20–90 % (ab 06:00, holderlog) | 51 | Ø +29,9 % (+16..+43) = +229 € | +198 € | ✓✓✓ |
| Leiter +200 % / +300 % (ab 19:00) | – | noch keine Trades | – | – |

Die Variante „Großhalter 20–90 %“ erfüllt nach elf Stunden ihre Bedingungen (≥ 40 Trades, Ø > 0, untere Spanne
> 0). Das ist ein einziger Nachmittag, geurteilt wird wie festgelegt am 23.12. Migriert insgesamt nach Großhalter:
ohne Großhalter 1.713 Tr. Ø −12,7 % (−3.272 €), mit Großhalter 404 Tr. Ø +1,1 % (+65 €).

**Messungen:** Coin-Prüfung beim Einstieg: mit Warnung 175 Tr. Ø −61,5 % (−1.615 €), ohne Warnung 2.501 Tr.
Ø −8,5 %. Einstieg 10 s später: Median +0,04 % teurer. Verkauf 10 s später: −0,1 Prozentpunkte je Trade.
Zeitfenster (nur Trades ab 15.12. 18:00 UTC): bot im Fenster 4 Tr. −7 €, außerhalb 10 Tr. −1 €; frueh-konsens im
Fenster 12 Tr. +23 €, außerhalb 32 Tr. −75 €; vorauswahl im Fenster 16 Tr. −9 €, außerhalb 49 Tr. −91 €.

**Teil B (KOL-Wallets):** Live abgebildet über den Auto-Trader: vorauswahl (die vorab gewählten Wallets) 445 Tr.
Ø −6,6 % (−10..−3), Konsens 1.728 Tr. Ø −11,9 %. Keine Bestätigung. Die Auswertung mit `koleval.py` (Hand/Plan,
Hand/Spiegeln) folgt in der Schlussauswertung.

**Teil A (Kaufregeln des Bots):** Die Rohdaten des Papiertests sind inzwischen 4,4 GB groß. Die bisherige
Auswertung (`memetracker auswertung`) lädt alles in den Speicher (15 GB) und würde die laufenden Messungen
gefährden. Teil A wird deshalb mit einer speicherschonenden Auswertung als Ergänzung nachgereicht.

**Entscheidung über neues echtes Geld (17.12. 18:00 UTC):** Nach der Regel aus dem Nachtrag 14.12. 14:50 UTC
zählen fomo-sicher und fomo-sicher-lp. Beide erfüllen die Bedingungen derzeit nicht.

Ergänzung 16.12. 18:35 UTC, Teil A (Kaufregeln des Bots): Gerechnet mit einer speicherschonenden Fassung derselben
Auswertung (`analysis.py`-Funktionen; Rohdaten gestreamt statt ganz geladen). Daten 9.12. bis 16.12., Pushs 1× je
Coin in 2 h, Einstieg 60 s nach dem Signal, Verkauf 30 s nach der Meldung, Plan +50 % / −25 % / 10 min, 5,2 % Kosten
plus Token-Steuer.

| Regel | Trades | Ø netto | 95-%-Spanne | ohne besten | Summe bei 15 € | Vorsprung vor Zufall (brutto) |
|---|---|---|---|---|---|---|
| A0 v5 | 182 | −5,3 % | −9..−2 | −6,0 % | −145 € | +0,8 % (−2,4..+4,1) |
| A1 v5+SM? | 76 | −5,3 % | −10..−1 | −6,8 % | −60 € | ±0,0 % (−4,4..+4,9) |
| A2 SM2 | 204 | −6,4 % | −10..−3 | −6,9 % | −197 € | −0,9 % (−4,1..+2,2) |
| A3 v5+SM2 | 26 | −3,2 % | −13..+10 | −7,7 % | −12 € | +3,6 % (−6,1..+16,1) |
| A4 v5+SM-streng | 9 | −3,9 % | −14..+6 | −7,4 % | −5 € | +1,8 % (−9,0..+12,6) |

Keine Regel erfüllt die Bedingungen aus Teil A. Brutto liegen alle Regeln etwa bei ±0 %, wählen also nicht besser
als der Zufall zur selben Zeit. Die Kosten machen sie negativ. A3 und A4 haben zu wenige Trades für eine Aussage.
Skript: tmpscripts/teil_a.py im Scratchpad (nicht im Repo, nur Auswertung).

Ergänzung 16.12. 18:43 UTC (Technik): Der KOL-Watcher ist um 18:41 UTC abgestürzt, weil eine RPC-Antwort mitten im
Lesen abbrach (`IncompleteRead`) und dieser Fehler nicht abgefangen war. Die Lücke bis zum Neustart betrug etwa
6 Minuten. Solche Antworten zählen jetzt als fehlgeschlagener Versuch (Test in tests/test_kolwatch_rpc.py). Außerdem
haben die Abschnitts-Protokolle (`… ; echo "end $(date -u +%s) rc=$?"`) bisher immer rc=0 eingetragen, weil
$(date) den Rückgabewert überschreibt. Ab jetzt wird er vorher gesichert. An den Regeln ändert sich nichts.

Ergänzung 16.12. 23:10 UTC (Technik): Zwischen etwa 21 und 23 UTC lieferte die Preisabfrage von Jupiter
(price/v3) für viele Coins keinen Preis. Der Auto-Trader hat diese Kandidaten deshalb ausgelassen („kein
Jupiter-Preis“ 99 und 120 Mal je Stunde statt sonst 7–25). Er eröffnete in diesen zwei Stunden nur etwa halb so viele
Papier-Trades wie in den Abenden davor (56 und 47 statt 80–116). Offene Positionen wurden dadurch nicht vermehrt als
Totalverlust geschlossen. Ab 23 UTC lieferte Jupiter wieder Preise. Die Lücke wird bei den Auswertungen erwähnt, an
den Regeln ändert sich nichts.

Ergänzung 17.12. 02:25 UTC (Technik): Die Jupiter-Preislücke kam in der Nacht ein zweites Mal, zwischen etwa
00 und 02 UTC („kein Jupiter-Preis“ 80 und 64 Mal je Stunde, ab 02 UTC wieder 4). Der Auto-Trader eröffnete in
diesen zwei Stunden 115 Papier-Trades statt 207 (15.12.) und 228 (16.12.) zur selben Zeit. Nur 1 Trade wurde mit
„kein Preis mehr“ geschlossen (sonst 13–15), Verluste wurden also nicht künstlich erhöht. Um 00:27 UTC wurde
außerdem der Container neu gestartet; alle Programme liefen nach etwa einer Minute wieder. An den Regeln ändert
sich nichts; beide Lücken werden in der Schlussauswertung genannt.

Nachtrag 17.12. 04:46 UTC (Nutzerwunsch: heute Fokus auf die Großhalter-Regel, verbessern und einbauen): Neue
Zusatzvariante „Großhalter allein“. Sie zählt erst ab 17.12. 05:00 UTC (6 Uhr deutscher Zeit); die bisherige Variante
„Großhalter 20–90 %“ bleibt unverändert und wird weiter gezählt.
Regel: Migriert-Coin, größter Halter (ohne Pool) über 20 % und höchstens 90 % UND die übrigen Top-10-Halter (Top 10
ohne den größten) besitzen zusammen höchstens 20 %. Gezählt wie bisher (jeder Coin einmal je 2 h, „verdächtige“ Trades
ausgeschlossen, Messung höchstens 90 s vom Einstieg). Hauptregel fest50, zusätzlich als zweite Zeile nachziehen auf
denselben Trades. Bedingungen wie bei „Großhalter 20–90 %“: ≥40 Trades, Ø>0, untere Spanne >0. Urteil frühestens am
23.12.; wegen der vielen Varianten wird dort auch genannt, wie viele Varianten insgesamt geprüft wurden.
Grundlage (nachträglich angesehen, deshalb nur Anlass, kein Beweis), Großhalter-20–90-%-Trades mit fest50:
14.12. 11:20–16.12. 06:00 UTC: Rest ≤20 %: 139 Tr. Ø +10,0 % (+208 €), Rest >20 %: 63 Tr. Ø +2,3 % (+22 €).
Ab 16.12. 06:00 UTC: Rest ≤20 %: 52 Tr. Ø +18,4 % (+144 €), Rest >20 %: 42 Tr. Ø −7,3 % (−46 €).
Mit nachziehen statt fest50 (Rest ≤20 %): Ø +19,3 % bzw. +20,7 %. Die Verluste der Nacht zum 17.12. kamen
überwiegend von Coins mit größtem Halter um 31 % und weiteren Top-10-Haltern mit zusammen 39–46 % (Markennamen wie
NVIDIA, Anthropic, Samsung, BTC; Muster gebündelter Wallets). Drei Totalverluste derselben Nacht (größter Halter
77–88 %, Rest unter 2 %) wären auch in der neuen Variante gewesen.
Zusätzliche Messung (ändert keine Regel): holderlog speichert ab dem nächsten Abschnitt auch Konto, Eigentümer, Art
(CREATOR/LOCKER/AMM/unbekannt), Insider-Kennzeichen und Bestand des größten Halters, die Top 5, den Anteil des
Erstellers, erkannte Insider, LP-Sperre, Startplattform und Rugcheck-Note. Damit soll später geprüft werden, ob z. B. ein
gesperrter Bestand (Locker) oder der Ersteller als größter Halter einen Unterschied macht und ob der größte Halter
während des Trades verkauft.

Nachtrag 17.12. 04:52 UTC (Fortsetzung Fokus Großhalter): Wal-Ausstieg. Ab dem Auto-Trader-Abschnitt, der um etwa
06:15 UTC beginnt (gezählt ab 06:15 UTC = 7:15 Uhr deutscher Zeit), wird bei Migriert-Positionen mit Großhalter
20–90 % (Messung von holderlog, höchstens 90 s vom Einstieg) das Token-Konto des größten Halters alle 10 s abgefragt
(ein RPC-Aufruf getMultipleAccounts für alle beobachteten Konten). Hat er mindestens 20 % seines beim Einstieg
gemessenen Bestands abgegeben (verkauft, verschoben oder Konto geschlossen), verkaufen die neuen Regeln fest50+wal und
nachziehen+wal sofort alles; bis dahin verhalten sie sich genau wie fest50 bzw. nachziehen (ihr Zustand wird beim
Zuordnen kopiert). Zusätzlich wird der Zeitpunkt einer Abgabe ab 5 % mitgeschrieben (nur Information). Die bestehenden
Regeln und Quellen ändern sich nicht.
Neue Zusatzvarianten (nur Trades mit Wal-Beobachtung, ab 06:15 UTC): „Großhalter 20–90 % mit Wal-Ausstieg“ und
„Großhalter allein mit Wal-Ausstieg“, jeweils fest50+wal als Hauptregel; nachziehen+wal und der Vergleich mit
fest50/nachziehen auf denselben Trades zur Information. Bedingungen wie oben (≥40 Trades, Ø>0, untere Spanne >0).
Begründung: Die Verluste der Großhalter-Coins entstehen durch schnelle Abstürze (Stopp −25 % brachte seit 14.12. im
Schnitt −55 %, dazu 28 Totalverluste von 296 Trades). Wenn der größte Halter in Teilen verkauft, kann ein früher
Ausstieg einen Teil davon vermeiden; verkauft er alles auf einmal, hilft die Regel nicht. Welcher Fall häufiger ist,
zeigt erst die Messung.

Nachtrag 17.12. 04:55 UTC (Fortsetzung Fokus Großhalter): Zusatzvariante „Großhalter allein, LP gesperrt“, gleicher
Start wie „Großhalter allein“ (17.12. 05:00 UTC). Regel: „Großhalter allein“ und zusätzlich ohne den Rugcheck-Hinweis
„Large Amount of LP Unlocked“ (die Liquidität ist gesperrt oder verbrannt und kann nicht abgezogen werden). Hauptregel
fest50, nachziehen als zweite Zeile; Bedingungen wie oben, Urteil frühestens am 23.12.
Grundlage (nachträglich angesehen): In der Gruppe „Großhalter allein“ kamen seit 14.12. alle 28 Totalverluste ohne
Verkaufspreis (Liquidität abgezogen) von Coins mit ungesperrter Liquidität (145 Trades, Ø +10,5 %, 19 % Totalverluste);
mit gesperrter Liquidität 46 Trades, Ø +18,0 %, kein Totalverlust (14.12.–16.12. 06:00: 35 Tr. Ø +17,3 %; danach
11 Tr. Ø +19,9 %). Die Zahl ist klein; der Mechanismus (nur ungesperrte Liquidität kann abgezogen werden) ist aber
bekannt. Damit gibt es heute drei neue Großhalter-Varianten (allein, allein mit LP gesperrt, Wal-Ausstieg); in der
Schlussauswertung werden alle zusammen mit der ursprünglichen Variante gezeigt.

Ergänzung 17.12. 08:15 UTC (nur Messung): Der Auto-Trader schreibt ab seinem nächsten Abschnitt je Trade zusätzlich
"last_seen" (Sekunden nach dem Einstieg, zu denen zuletzt ein Jupiter-Preis kam). Bei Trades, die mit „kein Preis mehr“
als Totalverlust enden, zeigt das, wann die Liquidität abgezogen wurde. Anlass: Die Totalverluste der Großhalter-Coins
mit ungesperrter Liquidität am Morgen des 17.12. (EUCAPS, Ordinals, DOEGO) waren laut DexScreener echte Rug-Pulls
(Liquidität jetzt 0 $); der Wal-Ausstieg kann solche Fälle nicht erkennen. An den Regeln ändert sich nichts.

Ergänzung 17.12. 12:40 UTC (Technik, Großhalter-Messung): Seit etwa 10 UTC liefert Rugcheck für frisch migrierte Coins
oft leere Berichte (keine Halter, kein Pool, nur „Low Liquidity“); die Daten erscheinen erst nach etwa 10 Minuten.
holderlog hat diese Coins bis 12:40 UTC mit größtem Halter 0 % geschrieben, also fälschlich als „ohne Großhalter“
(10 UTC: 14, 11 UTC: 52, 12 UTC: 27 Messungen; vorher nur 3 Einzelfälle). Ab jetzt: Ein leerer Bericht (Halterzahl 0)
zählt in allen Auswertungen als „nicht gemessen“ – das gilt auch rückwirkend für diese Zeilen –, und holderlog fragt
einen leeren Bericht bis zu zweimal neu ab (nach 20 und 45 s, also noch innerhalb der 90 s). Der Auto-Trader ordnet
leeren Berichten keinen Wal zu. Eine Ersatzmessung über öffentliche Solana-Knoten ist nicht möglich
(getTokenLargestAccounts wird dort abgelehnt). Folge: Solange die Störung anhält, bekommen die Großhalter-Varianten
weniger Trades; die Regeln selbst ändern sich nicht. „Großhalter allein, LP gesperrt“ zählt nur Messungen mit
Rugcheck-Risikoliste.

Ergänzung 17.12. 14:33 UTC (Technik, Großhalter-Messung): Die Rugcheck-Störung hält an (seit 13:37 UTC fast alle
Berichte leer). Ersatz gefunden: Über getProgramAccounts (öffentlicher Solana-Knoten, mit Filter auf den Coin) lassen
sich alle Token-Konten mit Eigentümer und Bestand lesen; Konten, deren Eigentümer einem Pool-/Kurvenprogramm gehört
(PumpSwap, pump.fun, Raydium, Meteora, Orca), zählen wie bei Rugcheck nicht. Probe an einem Coin mit vollständigem
Rugcheck-Bericht: größter Halter 10,52 % in beiden Messungen, Top 10 45,9 % gegen 45,7 %. Ist der Rugcheck-Bericht leer,
schreibt holderlog ab jetzt diese Messung (Feld "quelle": "rpc"; Risikoliste, LP-Sperre und Ersteller-Angaben fehlen
dann). Die Regeln bleiben gleich: „Großhalter 20–90 %“, „Großhalter allein“ und der Wal-Ausstieg nutzen größten Halter,
Top 10 und Konto; „Großhalter allein, LP gesperrt“ zählt RPC-Messungen nicht (LP-Sperre unbekannt). Die
Ergänzung von 12:40 UTC („keine Ersatzmessung möglich“) ist damit überholt.

Ergänzung 17.12. 16:33 UTC (Technik, Wallet-Beobachtung): Zwischen etwa 15:08 und 15:50 UTC hingen beim öffentlichen
Solana-Knoten mainnet-beta die Abfragen getSignaturesForAddress (Zeitüberschreitung; einfache Abfragen und
getProgramAccounts antworteten normal). Die KOL-Beobachtung brauchte je Runde etwa 11 statt 4,5 Minuten, die schnelle
Fomo-Beobachtung etwa 110 statt 34 Sekunden; Käufe der Wallets wurden in dieser Zeit später erkannt, die KOL-Quellen
stiegen entsprechend später ein. Ab 15:50 UTC wieder normal. An den Regeln ändert sich nichts; die Lücke wird bei der
Schlussauswertung genannt.

Ergänzung 17.12. 20:21 UTC (Technik, Großhalter-Messung): Die Ersatzmessung über die Blockchain liefert jetzt auch die
LP-Sperre. Im PumpSwap-Pool-Konto steht die LP-Mint; sind keine LP-Tokens mehr im Umlauf (verbrannt, wie bei echten
Pump.Fun-Migrationen), kann niemand die Liquidität abziehen → „gesperrt“; gibt es LP-Tokens, gilt sie als nicht gesperrt
(entspricht dem Rugcheck-Hinweis „Large Amount of LP Unlocked“). Gegenprobe: 6 von 6 Pools, die Rugcheck als gesperrt
meldete, sind auch so erkannt; die 10 von Rugcheck heute früh als ungesperrt gemeldeten Coins ohne Plattform sind
inzwischen alle leer (Liquidität abgezogen). „Großhalter allein, LP gesperrt“ zählt damit auch Blockchain-Messungen mit
bekannter LP-Sperre (Rugcheck-Angabe hat Vorrang, unbekannt zählt nicht). Die Regel selbst ändert sich nicht.

Ergänzung 17.12. 20:46 UTC (Technik, Wallet-Beobachtung): Zweite Störung von getSignaturesForAddress bei mainnet-beta
etwa 18:25–20:25 UTC (KOL-Runden bis 14 statt 4,5 Minuten, schnelle Fomo-Beobachtung ~110 statt 34 Sekunden). Seit etwa
20:30 UTC wieder normal. Wie bei der ersten Störung: KOL-Quellen stiegen in dieser Zeit später ein; Migriert,
Großhalter-Messung und Auto-Trader waren nicht betroffen. An den Regeln ändert sich nichts.

### Nachtrag 18.12.2026 06:19 UTC: Großhalter mit Rug-Sperre und Ausstieg nach LP (Nutzerwunsch: weiter Fokus Großhalter)

Zwei neue Zusatzvarianten. Sie zählen erst ab **18.12. 07:00 UTC** (8 Uhr deutscher Zeit). Alle bisherigen
Großhalter-Varianten bleiben unverändert und werden weiter gezählt.
Regeln (beide Varianten gleich, einmal auf „Großhalter 20–90 %“, einmal auf „Großhalter allein“):
1. **Rug-Sperre:** kein Kauf, wenn die Liquidität nicht nachweislich gesperrt ist (Rugcheck-Hinweis „Large Amount of LP
   Unlocked“, Blockchain-Messung „nicht gesperrt“ oder unbekannt) und die Liquidität beim Einstieg (DexScreener, wie
   beim Signal) mindestens 20.000 $ beträgt.
2. **Ausstieg nach LP:** Liquidität bekannt offen → nachziehen; gesperrt oder unbekannt → fest50.
Zählweise wie bisher (jeder Coin einmal je 2 h, „verdächtige“ Trades ausgeschlossen, Messung höchstens 90 s vom
Einstieg). Bedingungen: ≥40 Trades, Ø>0, untere Spanne >0. Urteil frühestens am 23.12. Zusätzlich (nur Information)
zeigt holderlog ab demselben Start, wie viele gemessene Migriert-Trades das Rug-Muster hatten und was sie brachten.
Es wird nur ausgewertet; der Auto-Trader und seine Regeln ändern sich nicht (fest50 und nachziehen laufen schon für
jeden Trade mit).
Grundlage (nachträglich angesehen, deshalb nur Anlass, kein Beweis), alle gemessenen Migriert-Trades seit 14.12.
11:20 UTC, fest50, 15 € je Trade:
- Rug-Muster (LP nicht gesperrt, Liquidität ≥20k $): Großhalter 20–90 % 5 Tr., 5 Totalverluste (−75 €; je einer am
  14.12. und 17.12. früh, drei am 17./18.12.; größter Halter genau 30,0/40,0/50,0 %, Liquidität 38–40k $, was nach
  einem Skript aussieht). Ohne Großhalter (≤20 %) 393 Tr., 246 Totalverluste (63 %), −3.556 € – das ist die größte
  einzelne Verlustquelle der Quelle Migriert. Zum Vergleich LP nicht gesperrt, Liquidität <20k $: Großhalter
  203 Tr., 17 % Totalverluste; ohne Großhalter 1.681 Tr., 27 %. Mechanismus: Nur ungesperrte Liquidität kann abgezogen
  werden, und hohe Liquidität lässt den Coin für Filter (auch unsere Mindestliquidität) sicher aussehen.
- Ausstieg nach LP (Großhalter 20–90 % ohne Rug-Muster), fest50 / nachziehen / nach LP:
  14.12. 11:20–16.12. 06:00 UTC: +245 / +450 / +414 €; 16.12. 06:00–17.12. 05:00 UTC: +89 / +117 / +150 €;
  17.12. 05:00–18.12. 06:15 UTC: +234 / +108 / +259 €. Nach LP war in zwei Zeiträumen am besten und im ersten
  zweitbester. Coins mit offener Liquidität (fast alle „allein“, meist Pools ohne Plattform) lagen in allen drei
  Zeiträumen mit nachziehen vorn (+287/+163/+134 € gegen fest50 +117/+102/+109 €). 57 % erreichten +50 %, im Median nach
  278 s; Rugs kamen 135–556 s nach dem Kauf, meist bei Höchstständen von +13 bis +53 %. Coins mit gesperrter Liquidität
  (echte Pump.Fun-Migrationen) und Großhalter laufen seltener weit; dort war fest50 zuletzt klar besser (17.12./18.12.
  +55 € gegen −66 € bei „nicht allein“).
Nicht eingebaut, weil nicht stabil: Tageszeit. 16.–18.12. war 8–18 Uhr klar besser als die Nacht (+338 € gegen −75 €),
14.–16.12. waren die Nächte aber im Plus und der Tag des 14.12. im Minus.
Mit diesen zwei gibt es elf Großhalter-Zeilen mit Bedingungen (20–90 %; allein fest50 und nachziehen; allein LP
gesperrt fest50 und nachziehen; Wal-Ausstieg vier Zeilen; die zwei neuen). Das wird in der Schlussauswertung genannt.

### Nachtrag 18.12.2026 12:03 UTC: Echt-Test am Abend mit der Großhalter-Regel (Nutzerwunsch)

Der Nutzer möchte die Regel heute Abend mit echtem Geld ausprobieren, vor allem um Praxiserfahrung zu sammeln.
Echtes Geld wird erst eingesetzt, wenn er die Einzahlung gemacht und im Chat „Start“ geschrieben hat. Bis dahin läuft
nur ein Trockenlauf (alles wie echt, aber nichts wird gesendet).
Regeln, vorab festgelegt:
- **Zeit:** frühestens ab 17:00 Uhr deutscher Zeit (16:00 UTC). Kein neuer Kauf nach 23:50 Uhr. Um 24:00 Uhr
  (23:00 UTC) wird alles verkauft.
- **Geld:** 40 € auf dem bekannten Test-Wallet (4LPY…5dh). 4 Plätze à 10 € (der letzte etwas weniger wegen der
  Reserve von 0,012 SOL für Gebühren). Kein neuer Kauf, wenn Guthaben plus offene Positionen unter 28 € liegen.
- **Auswahl:** Zusatzvariante „Großhalter 20–90 %“ (Quelle migriert, größter Halter ohne Pool über 20 % und höchstens
  90 %, Messung der laufenden Großhalter-Messung, höchstens 90 s vom Signal, höchstens 30 s warten) mit Rug-Sperre
  (kein Kauf bei nicht nachweislich gesperrter Liquidität ab 20.000 $). Jeder Coin höchstens einmal in 2 Stunden.
- **Schutz:** kein Kauf, wenn der Ersteller Bestände einfrieren oder nachdrucken kann oder der Coin Token-2022-
  Sonderfunktionen hat (seit dem Honeypot-Verlust am 14.12.); Pool ≥ 3.000 $.
- **Ausstieg:** fest50 (alles bei +50 %, Notbremse −25 %, spätestens nach 10 min), Kurs von DexScreener.
- **Vergleich:** Jeder echte Trade wird mit dem Papier-Trade desselben Coins (fest50) verglichen. Gemeldet werden
  Einsatz, Ergebnis in €, Gebühren und der Unterschied zum Papier. Der Abend ist kein Urteil über die Regel (zu wenige
  Trades); das Urteil bleibt beim 23.12.
- **Danach:** Das Restguthaben bleibt auf dem Test-Wallet, bis der Nutzer sagt, was damit passieren soll.
Technik: echt.py mit `--strategie grosshalter --holder auto/holder.jsonl --einsatz 10 --plaetze 4 --stopp 28`
(mit Tests). Die bisherige Fomo-Strategie von echt.py bleibt unverändert, wird aber nicht benutzt.

Ergänzung 18.12.2026 14:09 UTC (Echt-Test am Abend): Der Nutzer hat entschieden, den Echt-Test heute **nicht** zu
starten (Möglichkeit C: weiter nur auf Papier). Anlass: Nach dem Einblick um 15 Uhr lag „Großhalter 20–90 %“ seit 12 Uhr
bei −41 € (27 Trades) und erfüllte die dritte Bedingung nicht mehr (untere Spanne −1 %); der Trockenlauf 13:07–14:52 Uhr
hätte bei 10 € je Trade −43 € ergeben (Abbruchgrenze nach etwa einer Stunde). Es wurde kein Geld eingezahlt und nichts
gesendet. Die vorab festgelegten Regeln für den Echt-Test (Nachtrag 12:03 UTC) bleiben für einen späteren Termin
gültig; neuer Start nur, wenn die Regel wieder alle drei Bedingungen erfüllt und der Nutzer es ausdrücklich will.
Der Trockenlauf läuft bis 16:45 Uhr zu Ende und wird dann nicht neu gestartet.

### Nachtrag 18.12.2026 19:53 UTC: Zusatzvariante „Echt-Regel“ (Großhalter 20–90 % mit Rug-Sperre, fest50)

Damit die Regel des vorbereiteten Echt-Tests (Nachtrag 12:03 UTC) auch auf Papier mitgezählt wird, gibt es ab
**18.12. 20:00 UTC** (21 Uhr deutscher Zeit) eine eigene Zeile: „Großhalter 20–90 %“ ohne Rug-Muster (Liquidität nicht
nachweislich gesperrt und ≥ 20.000 $), Ausstieg fest50. Zählweise und Bedingungen wie bei den anderen
Großhalter-Varianten (≥40 Trades, Ø>0, untere Spanne >0); Urteil frühestens am 23.12. Zur Information zeigt holderlog
dieselbe Auswahl mit Wal-Ausstieg (fest50+wal), ohne eigene Bedingungen.
Anlass: Die Rug-Sperre hat sich seit ihrem Start bestätigt (alle gemessenen Migriert-Trades mit Rug-Muster seit 18.12.
07:00 UTC: 58 Trades, 35 Totalverluste, −505 €). Der zweite Teil der Variante vom Morgen, der Ausstieg nach LP
(nachziehen bei offener Liquidität), hat dagegen bisher geschadet: „mit Rug-Sperre, Ausstieg nach LP“ steht bei −12 €
(86 Trades), „Großhalter 20–90 %“ mit fest50 im selben Zeitraum deutlich höher. Die Variante vom Morgen läuft
unverändert weiter. Damit sind es zwölf Großhalter-Zeilen mit Bedingungen; das wird in der Schlussauswertung genannt.

### Nachtrag 19.12.2026 07:56 UTC: Zusatzvariante „Großhalter 20–90 % ohne Pump.Fun“

Ab **19.12. 09:00 UTC** (10 Uhr deutscher Zeit) gibt es eine eigene Zeile: „Großhalter 20–90 %“, aber kein Kauf, wenn
Rugcheck als Plattform Pump.Fun nennt. Coins mit anderer oder unbekannter Plattform (auch Ersatzmessung über die
Blockchain) zählen mit. Ausstieg fest50; zur Information zeigt holderlog dieselbe Auswahl mit Wal-Ausstieg (fest50+wal),
ohne eigene Bedingungen. Zählweise und Bedingungen wie bei den anderen Großhalter-Varianten (≥40 Trades, Ø>0, untere
Spanne >0); Urteil frühestens am 23.12.
Anlass (nachträglich angesehen, daher nur ein Hinweis): Seit 17.12. 06:15 UTC lagen die Großhalter-Trades mit
Plattform Pump.Fun bei −69 € (101 Trades, fest50), alle anderen bei +207 € (168 Trades). Am Morgen des 19.12. (4–8 UTC)
kam der größte Teil des Rückgangs ebenfalls von Pump.Fun-Coins (−65 € von −94 €). Weil die Aufteilung aus denselben
Daten stammt, kann sie Zufall sein; deshalb zählt nur, was ab dem Start passiert. Damit sind es dreizehn
Großhalter-Zeilen mit Bedingungen; das wird in der Schlussauswertung genannt. Bestehende Regeln bleiben unverändert.

### Nachtrag 19.12.2026 10:22 UTC: Zusatzvariante „Großhalter 20–90 % mit Tages-Bremse“ (Nutzerwunsch)

Der Nutzer möchte eine Bremse, damit ein schlechter Tag nicht immer weiter abrutscht. Ab **19.12. 11:00 UTC** (12 Uhr
deutscher Zeit) gibt es dafür eine eigene Zeile: „Großhalter 20–90 %“, aber sobald die an diesem Tag (deutsche Zeit)
schon geschlossenen Trades der Variante zusammen **45 € (drei Einsätze) oder mehr verloren** haben, gibt es bis
Mitternacht keine neuen Käufe; offene Positionen laufen normal zu Ende. Ausstieg fest50; zur Information zeigt
holderlog dieselbe Bremse mit Wal-Ausstieg (fest50+wal), ohne eigene Bedingungen. Zählweise und Bedingungen wie bei den
anderen Großhalter-Varianten (≥40 Trades, Ø>0, untere Spanne >0); Urteil frühestens am 23.12.
Anlass: Am 19.12. lag „Großhalter 20–90 %“ bis 11 Uhr bei −215 € (75 Trades, 31 % Totalverluste gegenüber 20–22 % an
den Vortagen), während der Anteil der Totalverluste bei allen Migriert-Coins mit 28 % so hoch war wie an jedem anderen
Tag. Kein einzelnes Merkmal (Plattform, LP, Band, Halterzahl) erklärt den Anstieg. Nachträglich gerechnet (16.–19.12.,
nur geschlossene Trades zum Zeitpunkt der Entscheidung) hätte ein Tageslimit von −45 € fest50 von +137 € auf +189 €
und fest50+wal von +78 € auf +185 € verbessert; Pausen nach mehreren Totalverlusten in kurzer Zeit (3 in 2–3 h) hätten
dagegen geschadet. Das sind wenige Tage und dieselben Daten, aus denen die Regel stammt; deshalb zählt nur, was ab dem
Start passiert. Damit sind es vierzehn Großhalter-Zeilen mit Bedingungen; das wird in der Schlussauswertung genannt.
Geprüft und verworfen (nur Hinweis, keine Variante): Eine Sperre für Coins, deren Name in den Stunden davor schon einmal
mit Totalverlust endete, hätte geschadet (die gesperrten Trades lagen seit 16.12. bei +106 €).

### Nachtrag 19.12.2026 18:32 UTC: Zusatzvarianten „ohne Serien-Muster“ und „Warte-Einstieg 60 s“ (Nutzerwunsch)

Anlass: Am 19.12. um 17:42 UTC (18:42 Uhr) wurde die vereinbarte Alarmgrenze erreicht: „Großhalter 20–90 %“ lag am Tag
bei −276 € (fest50), mit 6 Totalverlusten zwischen 17:07 und 17:18 Uhr. Der Nutzer hat beide vorgeschlagenen Varianten
freigegeben. Beide starten am **19.12. um 19:00 UTC** (20 Uhr deutscher Zeit) und zählen nur Trades ab diesem Start;
Bedingungen wie bei den anderen Großhalter-Varianten (≥40 Trades, Ø>0, untere Spanne >0), Urteil frühestens am 23.12.

- **A) Großhalter 20–90 % ohne Serien-Muster:** kein Kauf bei Pump.Fun-Coins, bei denen der größte Halter 35–45 % und
  die übrigen Top 10 zusammen 28–45 % halten. Nachträglich angesehen: Das Muster tauchte erst ab dem 18.12. auf
  (20 Trades, −7 €), am 19.12. 39 Trades mit 12 Totalverlusten und −144 € (fest50). Ausstieg fest50, zur Information
  dieselbe Auswahl mit fest50+wal.
- **B) Großhalter 20–90 % mit Warte-Einstieg 60 s:** neue Regel „warte60“ im Papier-Auto-Trader für dieselben
  Großhalter-Positionen: 60 s warten, nur kaufen, wenn der größte Halter bis dahin nicht 20 % oder mehr abgegeben hat
  (mindestens eine Bestandsabfrage ab 50 s), dann mit demselben Einsatz zum Kaufangebot in diesem Moment kaufen und wie
  fest50 aussteigen (Zeiten und Gewinn ab diesem Kauf). Sonst kein Kauf (zählt nicht als Trade, wird aber gezählt).
  Nachträglich angesehen: Seit dem 17.12. gab der größte Halter bei 24 Trades schon in den ersten 60 s ab (8 Totalverluste,
  −87 €), die übrigen 299 Trades mit Wal-Beobachtung lagen bei +45 €. Wie sich der spätere Einstiegskurs auswirkt, ist
  unbekannt und wird erst gemessen. Die Regel gilt ab dem ersten Auto-Trader-Abschnitt nach 18:55 UTC.

Beide Ideen stammen aus denselben Daten, die sie erklären sollen; deshalb zählt nur, was ab dem Start passiert. Damit
sind es sechzehn Großhalter-Zeilen mit Bedingungen; das wird in der Schlussauswertung genannt. Bestehende Regeln bleiben
unverändert.

### Nachtrag 20.12.2026 08:08 UTC: Zusatzvariante „Großhalter 20–90 % nur werktags 8–20 Uhr“ (Frage des Nutzers)

Anlass: Der Nutzer fragt, ob der Einbruch von „Großhalter 20–90 %“ (16.–18.12.: +193, +19, +140 €; Sa 19.12.: −312 €;
So 20.12. bis 9 Uhr: rund −77 €, fest50) am Wochenende liegen könnte. Die nachträgliche Aufteilung (gleiche Daten, also
nur Hinweis, kein Beleg):
- Trefferquote (+50 % erreicht) Mi–Fr 46/39/45 %, Sa/So 30/36 %; Totalverluste Mi–Fr 7/22/20 %, Sa/So 30/25 %.
- Anteil Pump.Fun unter den Großhalter-Trades am 18.12. 30 %, am Wochenende 57–58 %.
- Auch im ganzen Markt (alle Migriert, fest50) mehr Totalverluste am Wochenende (30/31 % statt 26–28 %).
- Nach Tageszeit (deutsche Zeit): Mi–Fr 8–20 Uhr zusammen +401 €, nachts (20–8 Uhr) −50 €; am Wochenende fast alle
  Blöcke im Minus, am stärksten 4–8 Uhr (−244 €).

Zusatzvariante: wie „Großhalter 20–90 %“, aber nur Käufe Montag bis Freitag zwischen 8 und 20 Uhr deutscher Zeit (UTC+1).
Ausstieg fest50, zur Information fest50+wal auf derselben Auswahl und die übrigen Großhalter-Trades im selben Zeitraum
(nachts). Start Montag 21.12.2026 8:00 Uhr (07:00 UTC); nur Trades ab dann zählen. Bedingungen wie bei den anderen
Zeilen (≥40 Trades, Ø>0, untere Spanne >0).

Grenze dieses Tests: Bis zur Schlussauswertung am 23.12. liegen nur Werktage (Mo–Mi) im Messzeitraum. Geprüft wird damit
nur der Tageszeit-Teil (tagsüber gegen nachts an Werktagen) und ob die Regel an Werktagen wieder trägt. Der
Wochenend-Teil wäre erst am 26./27.12. messbar; das wird in der Schlussauswertung so genannt. Damit sind es siebzehn
Großhalter-Zeilen mit Bedingungen. Bestehende Regeln bleiben unverändert.
