# Meme-Coin-Tracker (für die Fomo-App)

Der Tracker sucht laufend Meme-Coins auf **Solana, Base, BNB Chain und Monad**, also den Chains, die
Fomo unterstützt. Er prüft jeden Kandidaten auf **Sicherheit** (Rug Pull, Honeypot, Holder-Verteilung)
und auf **Momentum** (Trend, Kaufdruck, Volumen). Für die besten Treffer gibt er ein **Kaufsignal** mit
Begründung aus. Ob du kaufst, entscheidest du: Die Contract-Adresse kopieren und in Fomo suchen.

**Neu: die iPhone-App „Meme Radar“.** Alle Signale, Details und Sicherheits-Checks aufs Handy, dazu
Push-Benachrichtigungen bei neuen Kaufsignalen. Die Einrichtung steht im Abschnitt
[iPhone-App](#iphone-app-mit-push-benachrichtigungen).

**Neu seit dem 12. Dezember** (Server einmal neu starten):
- **Auto-Trader in der App (Reiter „Auto“):** Der Server startet die Beobachtung von rund 350 KOL- und Fomo-Wallets
  und den Auto-Trader im Papiermodus mit. Die App zeigt das Ergebnis je Quelle, offene Positionen und die letzten
  Trades. Kein echtes Geld; er läuft nur, solange der Rechner an ist. Abschalten: in `config.json` unter
  `"autotrader"` den Wert `"enabled": false` setzen.
- **Push repariert:** Ohne eigene Absender-Adresse (`server.push_contact`) weist sich der Server bei Apple jetzt mit
  seiner HTTPS-Adresse aus; den Platzhalter `example.org` hat Apple abgelehnt. Die App meldet das iPhone beim Öffnen
  automatisch neu an, wenn nötig, und zeigt unter Einstellungen → „Letzte Zustellung“, ob Apple die Mitteilung
  angenommen hat oder mit welchem Fehler nicht.
- **Beim Aktualisieren nicht löschen:** `.memetracker_server.json` (Zugangsschlüssel und Push-Schlüssel),
  `push_subscriptions.json`, `config.json` und `autotrader_daten/`. Neue Dateien einfach darüber kopieren.

**Neu seit dem 4. Dezember** (nach dem Update den Server einmal neu starten, die App aktualisiert sich selbst):

- **Sicherer:** Rug-Risiko-Ampel, Sperre für verdächtig gleichmäßig verteilte Coins (FLAT), mindestens 1.000
  Holder, höchstens 2 % Token-Steuer.
- **Handeln nach Plan:** Kauf-Push mit Uhrzeit („Möglichst sofort kaufen, spätestens bis …“) und der bisherigen Bilanz nach Plan
  („📈 Bisher nach Plan: N Trades, Ø …“), Countdown in der App, Ausstiegsmeldungen für Ziel, Notbremse, Rug und Zeit,
  Push-Sperre 2 h pro Coin.
- **Mehr Hinweise:** [News-Radar](#news-radar-themen-mit-meme-potenzial) für Themen mit Meme-Potenzial,
  [Wallet-Radar](#wallet-radar-smart-money-das-mit-jedem-tag-dazulernt) für Smart Money (beides Hinweise, keine
  Kaufsignale).
- **Ehrlich messen:** Bilanz nach Handelsplan für jede Kauf-Push, Tagesbilanz um 21 Uhr, Fortschritt zum Nachweis
  („N von 370“) mit 95-%-Spanne und klarem Urteil („noch offen“, „im Minus“ oder erst bei einer Spanne ganz über
  null „Vorteil nachgewiesen“), [Trade-Tagebuch](#trade-tagebuch-was-bei-dir-wirklich-ankommt) mit „Du gegen den
  Plan“.
- **Lernt weiter:** Der Server sammelt Lerndaten und prüft jeden Abend die Kaufregel gegen Kandidaten. Er läuft
  jetzt auch über Wochen stabil (Speicher bleibt konstant, alte Lerntage werden komprimiert).

Was gemessen wurde und was nicht funktioniert hat, steht in [`ERKENNTNISSE.md`](ERKENNTNISSE.md).

**So geht es weiter (die nächsten 2–3 Wochen):**

1. Server dauerhaft laufen lassen. Er misst jedes Kaufsignal nach Plan, sammelt Lerndaten und prüft jeden Abend
   die Kaufregel gegen Kandidaten.
2. Jeden Abend die Tagesbilanz lesen (Push um 21 Uhr): Wichtig ist die Zeile „📈 Nachweis: N von 370 … → Urteil“.
   Solange dort „zu wenig Daten“ oder „noch offen“ steht, ist nichts bewiesen – weder Gewinn noch Verlust.
3. Wenn du handelst: bis zum Urteil „Vorteil nachgewiesen“ höchstens 5 € pro Trade (bei 15 € wäre das Budget in
   einer Simulation mit dem zuletzt gemessenen Vorteil von −3 % je Trade in 91 % der Fälle vor dem Nachweis weg, bei
   5 € in 9 %), nach der Push innerhalb der Frist kaufen, nach den Ausstiegsmeldungen verkaufen und beides im
   Tagebuch eintragen (am besten mit dem Erlös aus Fomo). Den Einsatz stellst du in `trade_plan.stake_eur` ein.
4. Die Kaufregel nur ändern, wenn der Lern-Check „Umstellung prüfen“ meldet (Kandidat auf mindestens 200 neuen
   Trades sicher besser). Nicht nach ein paar guten oder schlechten Tagen nachschärfen – das hat in den Tests auf neuen
   Daten nie zuverlässig geholfen.
5. Steht nach rund 370 Signalen „im Minus“, ist das auch ein Ergebnis: Dann bringt diese Strategie nach Kosten nichts.

> **Keine Anlageberatung.** Die Signale messen, was *jetzt gerade* passiert. Sie sagen keine Kurse voraus.
> Meme-Coins können jederzeit 90 % und mehr verlieren. Lies vorher [SICHERHEIT.md](SICHERHEIT.md).

## Installation

Du brauchst nur **Python 3.9 oder neuer**. Es gibt keine weiteren Abhängigkeiten und keine API-Keys.

- **Windows:** Python von [python.org](https://www.python.org/downloads/) installieren und beim
  Installieren „Add Python to PATH“ anhaken.
- **Mac:** `brew install python` oder ebenfalls über python.org.

Dann im Ordner `memecoin-tracker` ein Terminal öffnen (Windows: `py` statt `python3`):

```bash
python3 -m memetracker scan
```

## Befehle

| Befehl | Was passiert |
|---|---|
| `python3 -m memetracker scan` | Einmal scannen. Zeigt Kauf- und Beobachtungssignale und speichert das Dashboard `signale.html`. |
| `python3 -m memetracker scan --details` | Wie oben, plus ausführlicher Bericht für jedes Kaufsignal. |
| `python3 -m memetracker scan --alle` | Zeigt auch neutrale und gemiedene Tokens. |
| `python3 -m memetracker watch` | Scannt dauerhaft (Standard: alle 30 Sekunden), aktualisiert das Dashboard und schickt neue Kaufsignale an Telegram. Beenden mit Strg+C. |
| `python3 -m memetracker check <ADRESSE>` | Prüft einen bestimmten Token komplett, zum Beispiel einen, den du in Fomo gesehen hast. Bei EVM-Adressen wird die Chain automatisch gesucht, sonst `--chain base`. |
| `python3 -m memetracker bilanz` | Zeigt, wie sich alle bisherigen Kaufsignale entwickelt haben: seitdem und **nach Handelsplan** (Ziel, Notbremse oder Zeit, mit Fomo-Gebühr). |
| `python3 -m memetracker lerncheck` | Vergleicht die aktuelle Kaufregel mit Kandidaten auf den Lerndaten der letzten 14 Tage (wie die Pushs, mit Gebühr und 95-%-Spanne). |
| `python3 -m memetracker wallets` | Zeigt, was der Wallet-Radar gelernt hat: wie viele Wallets bewertet sind und welche als Smart Money gelten. |
| `python3 -m memetracker news` | Zeigt die aktuellen **Meme-Themen in den News** (Google News, CoinTelegraph, Decrypt, Wikipedia, CoinGecko). Mit `--coins` zusätzlich ein Scan und die Coins, deren Name zu einem Thema passt. |
| `python3 -m memetracker telegram-test` | Schickt eine Test-Nachricht an Telegram. |
| `python3 -m memetracker server` | Startet die **iPhone-App** samt Push-Benachrichtigungen. Scannt dabei dauerhaft wie `watch` (siehe unten). |
| `python3 -m memetracker papiertest --minuten 120` | Live-Test ohne Geld: scannt alle 30 Sekunden, zeichnet alle Coins und ihre Kurse auf (Ordner `papiertest/`). Mit `--breit` werden auch sehr junge Coins tief geprüft. |
| `python3 -m memetracker auswertung --bericht bericht.md` | Wertet den Papiertest aus: Wie liefen die Signale nach 5–30 min, welche Regel und welcher Ausstieg wären besser, was wäre mit 100 € Startbudget passiert. Ergebnisse in [`PAPIERTEST.md`](PAPIERTEST.md). |
| `python3 -m memetracker link` | Zeigt den iPhone-Link, den Zugangsschlüssel und den QR-Code an, auch wenn der Server unsichtbar im Hintergrund läuft. |

## So nutzt du es mit Fomo

1. `watch` laufen lassen (oder `scan` ausführen) und `signale.html` im Browser öffnen. Die Seite lädt
   sich im Watch-Modus selbst neu.
2. Bei einem 🟢 Signal auf **„Kopieren“** tippen. Damit hast du die Contract-Adresse.
3. In Fomo die Suche öffnen, die Adresse einfügen und prüfen, dass **Name, Chain und Market Cap**
   übereinstimmen. So erwischst du keine Kopie mit gleichem Namen.
4. Die Begründung und die Sicherheits-Checks lesen. Die Punkte aus Abschnitt 4 in
   [SICHERHEIT.md](SICHERHEIT.md) selbst prüfen und dann entscheiden.

Mit Telegram kommt jedes neue Kaufsignal direkt aufs Handy. Auf die Adresse tippen, dann ist sie
kopiert, und du kannst sie in Fomo einfügen.

## Die Signale

Jedes Signal beruht auf **drei Säulen**: **Sicherheit**, **Momentum** und **Aufmerksamkeit**.
Ein Kaufsignal gibt es nur, wenn **alle** Punkte der Checkliste erfüllt sind. In der App, im Dashboard und
bei `check` siehst du die Liste mit ✅/❌, also genau, was erfüllt ist und was fehlt.

| Kriterium | Kaufsignal 🟢 | Starkes Kaufsignal 🟢🟢 |
|---|---|---|
| Sicherheit | ≥ 65, kein ⛔-Punkt | ≥ 80 |
| Momentum | ≥ 70 | ≥ 75 |
| Aufmerksamkeit | ≥ 50 | ≥ 70 |
| Holder | ≥ 1.000 | ≥ 1.500 |
| Verschiedene Käufer in der letzten Stunde | ≥ 100 | ≥ 400 |
| Volumen (24h) | ≥ 100.000 $ | ≥ 300.000 $ |
| Echte Käufe statt Bots | ≥ 25 $ pro Käufer | ≥ 25 $ pro Käufer |
| Trend (1h) | im Plus, mehr Käufer als Verkäufer | im Plus, mehr Käufer als Verkäufer |
| Nicht überhitzt | höchstens +100 % in 1h | höchstens +100 % in 1h |
| Nicht gerade fallend | in 5 min nicht mehr als −5 % | in 5 min nicht mehr als −5 % |
| Alter (Rug-Phase vorbei) | mindestens 60 min | mindestens 3 Stunden |
| Liquidität (kein dünner Pool) | ≥ 25.000 $ | ≥ 25.000 $ |
| Token-Steuer (Kauf + Verkauf) | höchstens 2 % zusammen | höchstens 2 % zusammen |
| Marktampel | nicht 🔴 rot | 🟢 grün |

**Marktampel:** Bei jedem Scan schaut der Bot, wie sich alle etablierten Coins (älter als 1 Stunde,
mindestens 10.000 $ Liquidität) in der letzten Stunde entwickelt haben, und nimmt den Median.
Fällt der Meme-Markt im Median um mehr als 2 % pro Stunde, ist die Ampel 🔴 rot. Dann gibt es keine
Kaufsignale, weil im Papiertest in solchen Phasen fast alles weiter gefallen ist. Ab 0 % ist sie 🟢 grün.

**Warum mindestens 60 Minuten Alter?** Im Papiertest am 03.12.2026 wurden 2 von 3 Coins, die jünger
als 30 Minuten waren, innerhalb einer halben Stunde gerugged. Ab 60 Minuten Alter war es fast keiner mehr.
Ganz frühe Einstiege sehen verlockend aus (einzelne Coins machen +500 %), haben im Schnitt aber deutlich
verloren, auch mit Take-Profit. Details in [`PAPIERTEST.md`](PAPIERTEST.md).

**Warum Momentum ≥ 70, höchstens +100 %/h und nicht fallend?** Im zweiten Papiertest lagen ältere Coins
mit starkem, aber noch nicht überhitztem Momentum am besten. Coins, die schon über +100 % in der Stunde
gelaufen waren oder in den letzten 5 Minuten fielen, haben danach meist verloren.

**Warum mindestens 25.000 $ Liquidität?** Die schlimmsten Abstürze im Papiertest (−27 % bis −44 % in
10 Minuten) kamen aus dünnen Pools. Dort kostet auch jeder Kauf und Verkauf mehr Slippage.

**Warum höchstens 2 % Token-Steuer?** Manche Tokens ziehen bei jedem Kauf und Verkauf selbst eine Steuer ab,
zusätzlich zur Fomo-Gebühr. In den Papiertests hatten rund 40 % der geprüften BNB-Coins und 17 % der Base-Coins
eine, Solana-Coins praktisch nie. Beispiel NaiWa am 4. Dezember: 4 % beim Kauf und 4,1 % beim Verkauf, zusammen mit
Fomo rund 12 % Kosten pro Trade. Aus +10,8 % im Papiertest wären so nur etwa +2,7 % geworden. Ein Trade bringt im
Schnitt weniger, als so eine Steuer kostet. Die Auswertung rechnet Token-Steuern als Kosten mit
(`signals.max_token_tax_pct`, `null` schaltet die Grenze ab).

**Warum mindestens 1.000 Holder?** Unter 1.000 Holdern folgte im Papiertest in allen vier Phasen mit Rugs etwa
dreimal so oft binnen 30 Minuten ein Rug (7,6 % statt 2,7 %). Auch $QFUD vom 3. Dezember hatte nur 876 Holder.

**Warum kein Kaufsignal bei sehr gleichmäßiger Verteilung (⛔ FLAT)?** Hält der größte Wallet weniger als 2 % und
halten die Top-10 zusammen weniger als 15 % (bei Solana-Coins unter 1 Mio. $ Market Cap), hat sehr wahrscheinlich jemand
seinen Bestand auf viele Wallets verteilt, damit alle Prüfungen grün sind. Im Papiertest folgte dann in 20,7 % der
Fälle binnen 30 Minuten ein Rug, sonst in 1,6 %. Die drei Rugs vom 3. Dezember sahen so aus: Liquidität verbrannt,
Sicherheit 100 und trotzdem binnen einer halben Stunde ausgeräumt. Mehr dazu in [`ERKENNTNISSE.md`](ERKENNTNISSE.md).

**Rug-Risiko-Ampel 🟢🟡🔴:** Jeder tief geprüfte Coin bekommt eine Einschätzung, wie wahrscheinlich ein Rug ist,
in der App, im Telegram-Alarm und in der Push-Nachricht. **Hoch:** ein ⛔-Punkt der Sicherheitsprüfung (z. B.
FLAT) oder 3 und mehr Rug-Warnzeichen. **Mittel:** 1–2 Warnzeichen oder unter 1.000 Holder. **Niedrig:** nichts
davon. Im Papiertest (6 Phasen, 2.666 Messpunkte, 232 Coins) folgte binnen 30 Minuten ein Rug bei „hoch“ in 11,9 %
der Fälle, bei „mittel“ in 3,9 %, bei „niedrig“ nie, und das in allen sechs Phasen. Die Ampel sagt etwas über das Risiko,
nicht über den Gewinn: Auch „niedrig“ lag im Schnitt nach Gebühren nicht im Plus.

**Rug-Warnzeichen (Hinweis, kein Verbot):** Mehr als 2,8 Käufe pro Käufer in der letzten Stunde, über 60 % Käufer,
ein Stundenvolumen über dem Vierfachen der Liquidität oder ein Alter unter 2 Stunden. Bei diesen Merkmalen folgte im
Papiertest 4- bis 5-mal so oft ein Rug (9–11 % statt rund 2 %). Sie stehen in der App unter „Markt-Warnungen“.
Einzelne Warnzeichen hat fast jedes Kaufsignal (ein hoher Käuferanteil gehört zum Momentum). Erst ab 3 Warnzeichen
steht ein Hinweis in der Push-Nachricht, solche Kaufsignale liefen im Backtest am schlechtesten (−12,8 %, nur 3 Fälle).
Ob du trotzdem kaufst, entscheidest du.

**Handelsplan bei jedem Kaufsignal** (für 100 € Startbudget, in `trade_plan` einstellbar):
15 € Einsatz pro Trade, höchstens 4 gleichzeitig, **nur innerhalb von 60 Sekunden nach dem Signal kaufen**,
**Ziel +50 %**, **spätestens nach 10 Minuten verkaufen**, Stop-Loss −25 % nur als Notbremse. Auf den
wenigen Trades der Kaufregeln lag ein Einstieg nach 90–120 Sekunden deutlich schlechter; über alle 211 passenden
Einstiege der Papiertests war bis 2 Minuten aber kein Unterschied messbar, erst nach 3 Minuten tendenziell. Schnell
kaufen schadet also nicht, und so ist der Plan getestet. Der Bot scannt alle 30 Sekunden. Im
Papiertest hielt das Momentum älterer Coins nur kurz: 10 Minuten halten war besser als 30 Minuten, und ein enger
Take-Profit (+20 % oder +30 %) hat mehr gekostet als gebracht. Der Plan steht im Dashboard, in der App, in der
Push-Nachricht und bei Telegram. Weil der Einstieg schnell gehen muss, gilt: Push kommt → innerhalb von einer
Minute kaufen oder auslassen.

**Ausstiegsmeldungen:** Fomo bietet für Memecoins nach unserem Stand (Dez. 2026) nur Marktorders an, also kein
automatisches Kursziel und keinen Stop-Loss. Deshalb meldet der Bot jeden Ausstieg selbst, per Push und Telegram, je Signal einmal:
„🎯 Ziel +50 % erreicht“, „🛑 Notbremse −25 %“, „🚨 Rug-Alarm“ (Liquidität seit dem Signal um 40 % gefallen oder
Pool leer) und „⏱️ 10 Minuten um“. Schnell verkaufen ist vor allem bei den seltenen Spitzen wichtig: Auf den
Regel-Trades brachte Verkauf 60 statt 30 Sekunden nach dem Auslöser aus 100 € nur 47,65 € statt 67,78 €, weil Spitzen
in Sekunden abbröckeln; über alle 211 Einstiege (meist Zeit-Ausstiege) war der Unterschied nicht messbar. Abschaltbar mit `exit_alerts` in `trade_plan`, die
Rug-Schwelle mit `rug_alert_liq_drop_pct`. In der App stehen laufende Kaufsignale oben unter „⏱️ Laufende
Kaufsignale nach Plan“: seit wann, Stand seit dem Signal und wie lange noch bis zum Verkauf.

**Tagesbilanz:** Jeden Abend ab 21 Uhr kommt eine Nachricht, wie die Kaufsignale des Tages nach Handelsplan
ausgegangen wären, z. B. „📊 Tagesbilanz: 3 Kaufsignale · Nach Plan: 🎯 Ziel 1 · 🛑 Notbremse 1 · ⏱️ Zeit 1 · Mit
15 € je Trade: +2,37 €“, mit Fomo-Gebühr. So siehst du über Wochen ehrlich, ob die Signale etwas taugen. Uhrzeit
mit `daily_report_hour`, `null` schaltet sie ab.

**Kursziel +50 %:** Steigt ein Coin innerhalb der 10 Minuten um 50 % über den Kurs beim Signal, schickt der Bot
eine eigene Nachricht „🎯 Ziel +50 % erreicht“ (Push und Telegram). Laut Plan wird dann verkauft. Was darüber
geht, entscheidest du selbst, z. B. einen Teil laufen lassen. Im Papiertest wurde das Ziel selten erreicht, hat dann
aber Spitzen gesichert, die sonst in den 10 Minuten wieder abbröckelten (v4 über 10 Stunden: 100 € → 69,29 € statt
64,32 €). Einstellbar mit `take_profit_pct` in `trade_plan`, `null` schaltet das Ziel ab.

**Gebühren bei Fomo:** Auf Solana kostet eine Order zwischen 5 und 47,50 USDC laut CryptoSlate (Stand Okt. 2026)
2 % Gebühr, von 47,50 bis 190 USDC pauschal 0,95 USDC, darüber 0,5 %. Bei 15 € Einsatz sind das zusammen etwa
4 % für Kauf und Verkauf. Dazu kommt die Gebühr der Börse im Pool: PumpSwap staffelt sie nach Market Cap von 1,25 %
bis 0,30 % je Kauf bzw. Verkauf; gemessen lag der Kaufpreis im selben Block im Median 1,05 % über dem Verkaufspreis.
Zusammen mit der Slippage kostet ein Trade bei 15 € also rund 5 %. So viel muss er steigen, bevor er Gewinn bringt. Größere Einsätze senken
die Gebühr in Prozent, erhöhen aber das Risiko pro Trade. Prüf die Gebühr vor dem Kauf in der App.

> **Stand 5. Dezember (neun Papiertests, gut 19 Stunden):** Nachgerechnet mit Minutenkursen der Blockchain für jedes
> Push-Signal (erstes Kaufsignal je Coin in 2 Stunden, Kauf 60 s und Verkauf 30 s nach der Meldung zum echten Kurs,
> Fomo-Gebühr, Pool-Gebühr der Börse, Token-Steuer), wurden aus 100 € mit der aktuellen Regel v5 über alle neun
> Phasen 100,59 € (26 Trades). Auf den wirklich neuen Daten vom 4. und 5. Dezember lag v5 bei −2,2 % je Trade
> (19 Trades, Spanne −7,2 bis +3,0 %), die früheren Versionen v1 bis v4 bei −3 bis −10 %. Frühere Zahlen hier
> beruhten auf den Kursen von DexScreener, die rund 45 Sekunden hinterherhinken, und ließen Signale aus Datenlücken weg
> (Details in [`ERKENNTNISSE.md`](ERKENNTNISSE.md), Abschnitt 8). **Ein Vorteil ist damit nicht bewiesen**, dafür
> braucht es rund 370 bewertete Kaufsignale (2–3 Wochen Dauerbetrieb). Gut belegt ist die Rug-Erkennung (Ampel, FLAT, Holder-Grenze) und dass die Kosten (Fomo rund 4 %,
> Börse rund 1 %, Token-Steuern) die größte Hürde sind.
> Alles Gemessene steht in [`ERKENNTNISSE.md`](ERKENNTNISSE.md) und [`PAPIERTEST.md`](PAPIERTEST.md).

| Signal | Bedeutung |
|---|---|
| 🟢🟢 **STARKES KAUFSIGNAL** | Alle Kriterien inklusive der starken Schwellen erfüllt |
| 🟢 **KAUFSIGNAL** | Alle Kriterien erfüllt. Was zum starken Signal fehlt, steht dabei. |
| 🟡 **BEOBACHTEN** | Sicher genug und in Bewegung, aber mindestens ein Kriterium fehlt. Welches, steht dabei. |
| ⚪ **NEUTRAL** | Zu wenig Momentum, oder **unter 150 Holder**. Solche Coins tauchen in den Signalen gar nicht auf. |
| 🔴 **MEIDEN** | K.-o.-Kriterium (Honeypot, Mint/Freeze aktiv, Steuer ≥ 10 % …) oder Sicherheit unter 40 |
| ⚫ **UNGEPRÜFT** | Sicherheitsdaten waren nicht abrufbar, deshalb nie ein Kaufsignal |

- **Sicherheit (0–100):** 100 minus Punktabzüge für jede Warnung. Alle Prüfpunkte sind in
  [SICHERHEIT.md](SICHERHEIT.md) erklärt.
- **Momentum (0–100):** Trend, Kaufdruck, Volumen-Beschleunigung, Aktivität und Luft nach oben.
- **Aufmerksamkeit (0–100):** Holderzahl (30 %), verschiedene Käufer in der letzten Stunde (25 %),
  Volumen (20 %), Präsenz mit Website, X und Telegram (15 %) und Buzz, also trending oder beworben (10 %).
  Viele Mini-Käufe von wenigen Dollar (typisch für Bots, die Aktivität vortäuschen) drücken den Score.
- **Chance (0–100):** 45 % Momentum + 30 % Sicherheit + 25 % Aufmerksamkeit. Das ist der Rohwert zum
  Sortieren. Das Signal kommt allein aus der Checkliste.

> **Ehrlich:** Die Werte beschreiben den Coin, sie sind keine Prognose. Verglichen mit anderen Coins zur selben
> Zeit liefen solche mit höherem Momentum, mehr Aufmerksamkeit oder höherer Sicherheit in den nächsten 10 Minuten
> nicht besser (Papiertests vom 3. und 4. Dezember, rund 1.300 Messpunkte). Was nachweislich hilft, sind die
> Rug-Filter: Holder-Grenze, FLAT-Prüfung, Rug-Ampel und Marktampel.

Die Schwellen lassen sich in `config.json` unter `attention` und `signals` anpassen.

**Ablauf eines Scans:** Kandidaten sammeln (DexScreener-Boosts, Profile und Community-Takeovers,
GeckoTerminal-Trending und neue Pools, RugCheck meistgesehen) → Marktdaten laden → Vorfilter
(Liquidität, Market Cap, Alter, Volumen, Stablecoins und Aktien-Token raus) → Momentum berechnen → die
Top 30 tief prüfen (RugCheck bzw. GoPlus + Honeypot.is, Holderzahl) und die verschiedenen Käufer bei
GeckoTerminal nachladen → Aufmerksamkeit berechnen → Signal per Checkliste.

## News-Radar: Themen mit Meme-Potenzial

Memecoins entstehen oft zu Themen, die gerade in den Nachrichten sind. Am 3. Dezember zum Beispiel warnte die NSA
vor Quantencomputern, die Verschlüsselung brechen könnten, und innerhalb von Stunden gab es Dutzende Coins mit
„Quantum“ im Namen. Der News-Radar erkennt solche Themen automatisch:

1. **Sammeln:** alle 15 Minuten die Schlagzeilen von Google News, CoinTelegraph und Decrypt, dazu die
   meistgelesenen Wikipedia-Artikel des Vortags und die CoinGecko-Trends.
2. **Bewerten (0–100 Punkte):** In wie vielen Schlagzeilen und Quellen taucht ein Begriff auf? Hat er Meme-Nähe
   (Tiere, Promis, Hype-Technik wie AI oder Quantum)? Steht er bei Wikipedia oder CoinGecko im Trend? Wie viele neue
   Coins tragen ihn schon im Namen? Für die besten Kandidaten prüft eine Google-News-Suche, ob das Thema **gerade
   hochkocht** (Schlagzeilen der letzten 24 h im Vergleich zum Tagesschnitt der Woche davor).
3. **Abgleichen:** Coins, deren Name zum Thema passt, bekommen in der App „📰 In den News: Quantum“, auch im
   Telegram-Alarm und in der Push-Nachricht.
4. **Melden:** Wird ein Thema neu heiß (ab 70 Punkten und hochkochend oder schon mit 3 neuen Coins), kommt
   „📰 Meme-Thema in den News“ per Push und Telegram, mit den passenden Coins. Je Thema höchstens alle 12 Stunden.

In der App stehen die Themen oben auf der Signal-Seite unter „Heiße Themen in den News“. **Der News-Indikator ist
kein Kaufsignal und ändert die Signale nicht.** Rückwirkend über die 5 Papiertest-Phasen vom 3. Dezember
(27 Coins mit News-Thema, fast alle „Quantum“, gegen 44 ohne): Coins mit News-Thema schwankten stärker (Ø Hoch in
10 Minuten +11,8 % statt +7,9 %, öfter über +4 %), wurden aber dreimal so oft binnen 30 Minuten ausgeräumt
(7,1 % statt 2,3 %) und lagen nach 10 Minuten im Schnitt nicht besser (−2,8 % statt −1,2 %). Der Papiertest schreibt das News-Thema jedes
Coins mit, damit sich später messen lässt, ob Coins mit News-Thema besser laufen. Einstellungen unter `news`
(`enabled: false` schaltet den Radar ab).

## Wallet-Radar: Smart Money, das mit jedem Tag dazulernt

Erfahrene Memecoin-Trader schauen, **welche Wallets** kaufen. Manche Wallets steigen immer wieder früh in Coins ein,
die danach steigen. Der Wallet-Radar lernt das selbst:

1. Für interessante Coins holt er laufend die letzten Trades (Wallet, Kauf oder Verkauf, Größe, Kurs).
2. 30 Minuten nach jedem Kauf ab 50 $ prüft er den Kurs. Mindestens +10 % zählt als Treffer für die Wallet.
3. Bots (sehr viele Trades, fast immer nach Sekunden wieder verkauft) zählen nicht.
4. Hat eine Wallet mindestens 3 bewertete Käufe in verschiedenen Coins, eine vorsichtig geschätzte Trefferquote ab
   55 % und im Schnitt Gewinn, gilt sie als **Smart Money**. Kauft sie gerade einen Coin, steht in der App, im
   Telegram-Alarm und in der Push-Nachricht „🐋 Smart Money kauft“.

Das Gedächtnis liegt in `.memetracker_wallets.json` und wächst, solange der Server oder ein Papiertest läuft. In den
ersten Tagen kennt der Radar kaum Wallets. Schon in der ersten Stunde des Papiertests vom 4. Dezember kauften
aber 486 Wallets in mindestens zwei, 38 sogar in fünf oder mehr Coins, Stoff zum Lernen gibt es also. **Ob der
Indikator hilft, ist noch nicht bewiesen.** Er ändert die Signale nicht und wird im Papiertest mitgeschrieben.
`python3 -m memetracker wallets` zeigt, was der Radar bisher gelernt hat.

## Dauer-Lernen: Der Bot sammelt Lerndaten, während er läuft

Der Server schreibt nebenbei kompakte Lerndaten in den Ordner `lerndaten/` (ein Unterordner pro Tag): jeden tief
geprüften Coin mit allen Kennzahlen, Sicherheitsprüfung, News-Thema und Smart-Money-Indikator (je Coin höchstens
alle 2 Minuten, Kaufsignale immer) und alle 30 Sekunden die Kurse dieser Coins. Das ist dasselbe Format wie beim
Papiertest. So entsteht mit jedem Tag Dauerbetrieb ein größerer Datensatz, ohne dass du extra etwas startest.

Auswerten, über alle Tage zusammen oder für einen Tag:

```
python3 -m memetracker auswertung --ordner lerndaten --bericht lernbericht.md
python3 -m memetracker auswertung --ordner lerndaten --tage 14
python3 -m memetracker auswertung --ordner lerndaten/2026-12-05
```

Standardmäßig rechnet die Auswertung die letzten 7 Tage (`--tage 0` = alle). Alle Tage auf einmal brauchen nach
einigen Wochen mehrere GB Arbeitsspeicher; der Lern-Check am Abend liest die Daten dagegen schrittweise.

Der Bericht zeigt dann zum Beispiel, wie die Kaufregeln „wie die Pushs“ abgeschnitten haben, ob Coins mit
News-Thema besser liefen und wie Holder-Verteilung und Rugs zusammenhängen. Etwa 30 MB pro Tag. Abgeschlossene Tage
werden stündlich komprimiert (gzip, rund 4–5 MB pro Tag), Tagesordner älter als 60 Tage gelöscht – auch ohne
Neustart. Die Auswertung liest die komprimierten Tage direkt. Einstellungen unter `learning` (`enabled: false`
schaltet es ab).

**Für den Dauerbetrieb über Wochen** hält der Server seinen Speicher klein: Zwischengespeicherte API-Antworten
werden jede Minute aufgeräumt (vorher blieb jede Antwort im Speicher, über Tage wäre der Server vollgelaufen), und
der Wallet-Radar vergisst die Trade-Listen von Coins, die er seit 6 Stunden nicht mehr abgefragt hat. Das
Wallet-Gedächtnis selbst bleibt.

**Lernkreislauf:** Jeden Abend vergleicht der Bot mit den Lerndaten der letzten 14 Tage die aktuelle Kaufregel (v5)
mit Kandidaten (zurzeit „v6?“: v3 ohne Rug-Risiko „hoch“), so gerechnet, wie die Pushs kommen. Das Ergebnis steht
mit 95-%-Spanne in der Tagesbilanz. Ein Kandidat gilt erst als besser, wenn er auf mindestens 200 neuen Trades sicher
vorne liegt. Dann meldet der Bot „Umstellung prüfen“, entscheiden tust du. Von Hand: `python3 -m memetracker
lerncheck`. In der App zeigt die Bilanz unter „🧠 Was der Bot lernt“, wie weit der Bot auf dem Weg zum Nachweis ist.

**Lernprotokoll:** Jeden Abend schreibt der Server eine Momentaufnahme nach `lerndaten/lernprotokoll.csv` (öffnet in
Excel): je Regel Trades, Ø netto und 95-%-Spanne aus dem Lern-Check, den Stand des Nachweises (Bilanz nach Plan
über alle Signale) und deine Tagebuch-Trades. So siehst du über Wochen, ob sich ein Vorteil herausbildet oder
wieder verschwindet. Die App zeigt die letzten 7 Abende unter „Verlauf des Lern-Checks“, `lerncheck` die letzten 14.

## Trade-Tagebuch: Was bei dir wirklich ankommt

Der Backtest nimmt an, dass du 60 Sekunden nach der Push kaufst und 30 Sekunden nach der Ausstiegsmeldung verkaufst.
Wie schnell du wirklich bist und was nach Fomo-Gebühr und Slippage übrig bleibt, misst das Tagebuch in der App:

1. Nach dem Kauf in Fomo im Coin-Detail auf **„✅ Gekauft – ins Tagebuch“** tippen und den Einsatz bestätigen
   (Standard 15 €). Der Bot holt den aktuellen Kurs. Ab jetzt kommen die Ausstiegsmeldungen (Ziel +50 %,
   Notbremse −25 %, Rug-Alarm, 10 Minuten um) passend zu **deinem** Kaufkurs und Kaufzeitpunkt, auch für Coins
   ohne Kaufsignal und an alle angemeldeten Geräte.
2. Nach dem Verkauf auf **„💰 Verkauft“** tippen. Am genauesten ist es, wenn du den Erlös in € aus Fomo einträgst:
   Dann sind alle Kosten exakt drin. Lässt du das Feld leer, schätzt der Bot das Ergebnis aus den Kursen beim Tippen
   plus Fomo-Gebühr, Pool-Gebühr der Börse und Slippage. Danach kommen für den Coin keine Ausstiegsmeldungen mehr.
3. In der **Bilanz** zeigt „📓 Dein Tagebuch“: abgeschlossene Trades, Ø Ergebnis netto, Summe in €, wie viele
   Sekunden nach der Push du im Median gekauft hast (und wie oft später als 60 s), Haltedauer und Trefferquote.
   Vertippt? Der neueste Eintrag lässt sich zurücknehmen.
4. **„Du gegen den Plan“:** Für Trades zu einer Kauf-Push vergleicht die Bilanz dein Ergebnis mit dem Ergebnis nach
   Plan für dieselbe Push. Liegt dein Ergebnis deutlich darunter, kostet die Ausführung (Zeitpunkt, Slippage,
   Bauchgefühl) Geld, nicht die Signale.

Warum das wichtig ist: Der Backtest rechnet mit Kauf nach 60 Sekunden, Verkauf 30 Sekunden nach der Meldung und
geschätzter Slippage. Erst das Tagebuch zeigt, ob der Plan bei dir so funktioniert wie im Backtest und was nach
allen Kosten wirklich übrig bleibt. Die
Einträge liegen in `.memetracker_journal.json` (bleibt auf deinem Rechner).

## iPhone-App mit Push-Benachrichtigungen

Die App heißt **Meme Radar**. Sie ist eine Web-App: Du fügst sie über Safari zum Home-Bildschirm hinzu,
danach hat sie ein eigenes Icon, läuft im Vollbild und bekommt **echte Push-Mitteilungen**, wie eine
App aus dem App Store. Ein Mac, Xcode oder ein Apple-Developer-Account sind nicht nötig.

**Was die App kann:**
- **Signale:** alle Kauf- und Beobachtungssignale live, mit Filter. Sie aktualisiert sich alle 30 Sekunden.
- **Details zu jedem Token:** Scores, Kurse, Holder, alle Sicherheits-Checks, Links und ein großer Button
  **„Adresse kopieren“**, um die Adresse direkt in Fomo einzufügen.
- **Prüfen:** Adresse einfügen (z. B. aus Fomo) und den kompletten Check bekommen.
- **Bilanz:** wie sich die bisherigen Signale entwickelt haben, mit Trefferquote.
- **Push:** Mitteilung bei jedem neuen Kaufsignal, wahlweise nur bei starken. Ein Tipp auf die
  Mitteilung öffnet direkt den Token. Das App-Icon zeigt als Badge die Zahl der aktuellen Kaufsignale.

**So funktioniert es:** Der Tracker läuft als Server auf einem Rechner, der an bleibt (PC, Mac,
Raspberry Pi oder kleiner Cloud-Server). Er scannt, liefert die App aus und schickt die Pushes.
Das iPhone verbindet sich über eine **HTTPS-Adresse**. Ohne HTTPS erlaubt iOS keine Push-Mitteilungen.

### Schnellstart auf dem Laptop (2 Schritte)

Vorher den Code auf den Laptop holen: auf GitHub im Repository den richtigen Branch wählen, dann
**Code → Download ZIP** und entpacken (oder `git clone`).

1. **[Tailscale](https://tailscale.com/download) installieren und anmelden.** Das ist kostenlos und liefert
   die HTTPS-Adresse. Auf dem iPhone brauchst du **kein** Tailscale.
2. Im Ordner `memecoin-tracker` doppelklicken:
   - **Mac:** `Meme-Radar-starten.command`. Blockiert macOS die Datei, öffne das Terminal, tippe `bash `
     (mit Leerzeichen), zieh die Datei ins Fenster und drück Enter.
   - **Windows:** `Meme-Radar-starten.bat`
   - Linux: `bash Meme-Radar-starten.command`

Beim ersten Start richtet das Skript alles ein (eigene Python-Umgebung, Push- und QR-Pakete). Danach
schaltet es Tailscale Funnel ein und zeigt im Fenster **den iPhone-Link als QR-Code** an. Beim allerersten
Mal zeigt Tailscale evtl. einen Link, um Funnel freizuschalten: einmal öffnen und bestätigen.
Das Fenster muss offen bleiben, solange der Radar laufen soll.

<details><summary>Manuell statt per Doppelklick</summary>

```bash
pip install -r requirements.txt   # cryptography (Push) + qrcode (QR-Code)
python3 -m memetracker server --tailscale
```

Ohne `--tailscale` startet nur der Server. Die HTTPS-Adresse richtest du dann selbst ein, z. B. mit
`tailscale funnel --bg 8080`, und trägst sie in `config.json` unter `server.public_url` ein.
Am Laptop kannst du die App jederzeit unter `http://localhost:8080/?key=DEIN-SCHLÜSSEL` ansehen.
</details>

Im Fenster erscheint auch dein **Zugangsschlüssel** (z. B. `FQWE-G2EZ-HXDU`). Nur wer ihn kennt, sieht
die Daten und kann sich für Push anmelden.

Alternative mit eigenem Cloud-Server und eigener Domain: `caddy reverse-proxy --from deine-domain.de --to localhost:8080`.
Nimm keine Adresse, die sich bei jedem Start ändert (z. B. Cloudflare-„Quick Tunnels“). App und Push hängen
an der Adresse.

### Auf dem iPhone installieren (iOS 16.4 oder neuer)

1. Den **QR-Code mit der iPhone-Kamera scannen** und in **Safari** öffnen (oder den Link
   `https://deine-adresse/?key=DEIN-SCHLÜSSEL` aufrufen).
2. **Teilen** (Quadrat mit Pfeil) → **„Zum Home-Bildschirm“**. Achte darauf, dass „Als Web-App öffnen“
   eingeschaltet ist, dann auf **Hinzufügen** tippen.
3. **Meme Radar vom Home-Bildschirm öffnen** und den Zugangsschlüssel eingeben. iOS trennt den Speicher
   der installierten App von Safari, deshalb fragt die App einmal nach dem Schlüssel.
4. **Einstellungen → Push-Benachrichtigungen → Aktivieren** und Mitteilungen erlauben.
5. Mit **„Test-Push“** prüfen, ob alles ankommt.

> Hast du „Nicht erlauben“ getippt, fragt iOS kein zweites Mal. Freigeben kannst du es dann unter
> iPhone-Einstellungen → Mitteilungen → Meme Radar.

### Dauerbetrieb

Der Radar läuft nur, solange der Rechner **an und online** ist. Ist er aus oder im Energiesparmodus, gibt
es keine Scans und keine Pushes. Die App zeigt dann die letzten Daten und „Server nicht erreichbar“.

**Variante A: auf dem Laptop, automatisch bei jedem Start (Windows)**
1. Einmal `Meme-Radar-starten.bat` ausgeführt haben, damit Python und Tailscale eingerichtet sind.
   Danach das Fenster schließen.
2. Doppelklick auf **`Autostart-einrichten.bat`**. Ab jetzt startet der Radar bei jeder Anmeldung
   unsichtbar im Hintergrund. Auf Wunsch stellt das Skript den Laptop so ein, dass er am Netzteil nicht
   mehr in den Energiesparmodus geht, auch bei zugeklapptem Deckel. Der Akku-Betrieb bleibt unverändert.
   Den laufenden Laptop nicht in die Tasche stecken.
3. Den iPhone-Link zeigt jederzeit `python -m memetracker link` an (oder das Ende von
   `Autostart-einrichten.bat`). Was der Server tut, steht in `meme-radar.log`.
4. Abschalten: **`Autostart-entfernen.bat`**.

Tailscale Funnel bleibt nach einem Neustart aktiv, weil es mit `--bg` eingerichtet wurde.

**Variante B: rund um die Uhr, auch wenn der Laptop aus ist**

Dafür braucht es ein Gerät, das immer läuft:
- einen **Raspberry Pi** zu Hause (einmalig ca. 50–80 €, braucht nur wenige Watt), oder
- einen kleinen **Cloud-Server** (VPS, ab ca. 4 € im Monat, z. B. mit Ubuntu).

Dort den Code ablegen und im Ordner `memecoin-tracker` einmal ausführen:

```bash
bash linux-server-einrichten.sh
```

Das Skript installiert alles und richtet den Radar als **Dienst** ein, der nach jedem Neustart und nach
Abstürzen automatisch wieder startet. Dazu schaltet es Tailscale Funnel ein (beim ersten Mal den
Anmelde-Link öffnen) und zeigt am Ende den iPhone-Link mit QR-Code an. Den Status siehst du mit
`systemctl status meme-radar`, das Live-Log mit `journalctl -u meme-radar -f`.

> Ziehst du vom Laptop auf einen Server um, bekommt die App eine neue Adresse. Dann auf dem iPhone die
> App einmal neu zum Home-Bildschirm hinzufügen und Push wieder aktivieren.

### Gut zu wissen

- **Telegram** kann parallel laufen. Sind die Telegram-Variablen gesetzt, schickt der Server beides.
- **Schlüssel neu erzeugen:** Server stoppen und `.memetracker_server.json` löschen. Danach gibt es einen
  neuen Zugangsschlüssel und neue Push-Schlüssel, und die Geräte müssen Push einmal neu aktivieren.
- `--host 0.0.0.0` macht den Server auch im WLAN erreichbar. Zum Anschauen reicht das, für Push braucht
  das iPhone trotzdem HTTPS.

## Telegram-Alarme einrichten (optional, 3 Minuten)

1. In Telegram **@BotFather** öffnen, `/newbot` schicken und einen Namen vergeben. Du bekommst einen
   **Token** wie `123456:ABC...`.
2. Deinem neuen Bot einmal „Hallo“ schreiben.
3. Im Browser `https://api.telegram.org/bot<TOKEN>/getUpdates` öffnen. Bei `"chat":{"id": ...}` steht
   deine **Chat-ID**.
4. Beides als Umgebungsvariablen setzen (oder in `config.json` unter `telegram` eintragen):

   ```bash
   # Mac/Linux
   export TELEGRAM_BOT_TOKEN="123456:ABC..."
   export TELEGRAM_CHAT_ID="987654321"
   # Windows (PowerShell)
   $env:TELEGRAM_BOT_TOKEN="123456:ABC..."; $env:TELEGRAM_CHAT_ID="987654321"
   ```

5. `python3 -m memetracker telegram-test`, danach `python3 -m memetracker watch`.

Pro Token kommt höchstens alle 2 Stunden ein Kauf-Alarm, auch nicht bei einer Hochstufung zu „stark“ (`alert_cooldown_hours`). Im Papiertest verloren Wiedereinstiege kurz nach einem Trade im Schnitt 5–7 %, eine Sperre von 1–2 Stunden war am besten, 6 Stunden blockierten gute neue Anläufe.

> Den Bot-Token nie in ein öffentliches Repository committen. `config.json` steht deshalb in `.gitignore`.

## Einstellungen anpassen

`config.example.json` nach `config.json` kopieren und die Werte ändern. Alles, was du nicht einträgst,
behält den Standardwert. Trag nur ein, was du wirklich ändern willst: Abschnitte wie `signals` oder
`trade_plan`, die in deiner `config.json` stehen, überschreiben die Werte aus neuen Papiertests.
Häufige Anpassungen:

- `"chains": ["solana"]`: nur Solana scannen (dort ist am meisten los, und der Scan ist schneller).
- `filters.min_liquidity_usd` / `max_mcap_usd`: wie riskant oder groß die Coins sein dürfen.
- `filters.include_bonding_curve: true`: auch Coins, die noch auf der pump.fun-Bonding-Curve sind.
  Das ist extrem früh und extrem riskant.
- `signals.buy` / `signals.strong`: Schwellen für die Kaufsignale.
- `signals.min_age_minutes`, `signals.market.red_below_h1_pct`: Mindestalter und Marktampel.
- `trade_plan`: Budget, Einsatz, Take-Profit (`null` = keiner), Stop-Loss und Haltedauer für den Handelsplan.
- `alert_min_signal: "STRONG_BUY"`: Telegram nur bei starken Signalen.

## Dateien, die der Tracker anlegt

| Datei | Inhalt |
|---|---|
| `signale.html` | Dashboard mit allen geprüften Tokens (Filter: Kaufsignale / Beobachten / Alle) |
| `signal_log.csv` | Logbuch aller Kaufsignale (Zeit, Preis, Scores). Grundlage für `bilanz`, lässt sich in Excel öffnen. |
| `.memetracker_state.json` | Merkt sich, welche Signale schon gemeldet wurden |
| `signal_log_plan.json` | Gespeicherte Ergebnisse der Bilanz nach Handelsplan (je Signal einmal berechnet) |
| `.memetracker_news.json` | Merkt sich, welche News-Themen schon gemeldet wurden |
| `.memetracker_wallets.json` | Gedächtnis des Wallet-Radars (bewertete Käufe je Wallet) |
| `.memetracker_journal.json` | Dein Trade-Tagebuch (echte Käufe und Verkäufe aus der App) |
| `lerndaten/` | Lerndaten des Servers, ein Ordner pro Tag, abgeschlossene Tage komprimiert (`.jsonl.gz`) |
| `signale.json` | Letzter Scan für die App, damit nach einem Neustart sofort Daten da sind |
| `.memetracker_server.json` | **Geheim:** Zugangsschlüssel und Push-Schlüssel des Servers. Nicht weitergeben. |
| `push_subscriptions.json` | Für Push angemeldete Geräte |
| `meme-radar.log` | Ausgabe des Servers, wenn er per Autostart unsichtbar läuft (Windows) |

## Grenzen (ehrlich)

- **Noch kein nachgewiesener Vorteil.** Auf den wirklich neuen Daten des sechsten Papiertests lag die aktuelle
  Regel bei 5 Trades und −5,0 % je Trade. Ob sie nach Kosten im Plus ist, zeigt erst die Bilanz nach rund 370
  Kaufsignalen (2–3 Wochen Dauerbetrieb).
- **Keine Vorhersage.** Der Tracker erkennt Momentum, also Coins, die gerade laufen. Ob sie weiterlaufen,
  weiß niemand. Messbar ist, wie stark sich ein Coin bewegt und wie hoch das Rug-Risiko ist, nicht die Richtung.
- **Die Kosten sind die größte Hürde.** Bei 15 € Einsatz kostet Fomo rund 4 % pro Trade (Kauf + Verkauf), dazu
  rund 1 % Pool-Gebühr der Börse und Slippage – ein Trade muss also erst einmal gut 5 % steigen. Auch außerhalb dieser Tests machten Fomo-Gebühren rund
  ein Drittel der Gewinner-Wallets zu Verlierern.
- **Am Ausstieg lässt sich wenig drehen.** Über 211 passende Einstiege war keine Ausstiegsregel messbar besser als
  der Plan; 93 % der Trades enden durch die 10-Minuten-Grenze.
- **Base, BNB und Monad:** Die freien Datenquellen liefern dort weniger Meme-Kandidaten als auf Solana.
  Coins, die du in Fomo entdeckst, kannst du mit `check <ADRESSE>` trotzdem voll prüfen.
- **Kostenlose APIs:** Die Quellen haben Rate-Limits. Fällt eine aus, wird der Token als „ungeprüft“
  markiert und bekommt kein Kaufsignal. Ein Scan dauert etwa 30–60 Sekunden.
- **Momentaufnahme:** Contracts können sich ändern (EVM-Proxy, Owner-Rechte). Kurz vor dem Kauf lohnt sich
  ein frisches `check`.
- **Auch ein grüner Sicherheits-Check ist keine Garantie.** Ein Team kann seine Tokens auch ganz legal
  verkaufen (Slow Rug).

## Entwicklung

```bash
python3 -m unittest -v      # Offline-Tests mit echten API-Antworten in tests/fixtures
```

Aufbau: `sources.py` (APIs) → `scanner.py` (Ablauf) → `safety.py` (Sicherheit) + `scoring.py`
(Momentum/Signal) → `output.py` (Terminal/HTML) und `alerts.py` (Telegram/Logbuch).
iPhone-App: `server.py` (Scan-Schleife, JSON-API, Push-Verwaltung), `webpush.py` (Web-Push-Verschlüsselung
nach RFC 8291/8292, nur mit `cryptography`) und `webapp/` (App-Oberfläche, Service Worker, Icons).
