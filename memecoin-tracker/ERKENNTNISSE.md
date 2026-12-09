# Erkenntnisse: Worauf es bei Memecoins wirklich ankommt

Stand: 4. Dezember 2026. Grundlage: fünf Live-Papiertests vom 3. Dezember (10 Stunden, rund 9.800 verfolgte Coins,
17.456 tief geprüfte Entscheidungspunkte), eine Untersuchung der drei Rugs vom 3. Dezember auf Wallet-Ebene und
aktuelle Forschung zu Solana-Rugs. Der sechste Papiertest (4. Dezember, 06:29–08:17 und 11:41–14:05 Uhr, dazwischen
und danach fiel die Testumgebung aus), der siebte (16:46–18:59 Uhr mit zwei Ausfällen, danach stand die
Testumgebung still) und der nachgeholte achte (21:49–23:53 Uhr, mit einer Pause) dienen als Tests auf neuen Daten.

Dieses Dokument ist das Gedächtnis des Bots: Was hier steht, wurde gemessen, nicht vermutet. Wo die Datenbasis
dünn ist, steht das dabei.

## Kurzfassung

1. **Rugs lassen sich teilweise vorhersagen, Gewinne kaum.** Ein Modell, das auf vier Phasen lernt und auf der
   fünften testet, erkennt Rugs gut (AUC 0,90–0,97 in drei von vier Phasen). Für „wird dieser Trade die Gebühr
   schlagen?“ liegt dasselbe Modell bei AUC 0,50–0,58, kaum besser als Münzwurf.
2. **Das stärkste Rug-Warnzeichen ist eine zu gleichmäßige Verteilung**, nicht eine zu starke Konzentration.
   Größter Wallet unter 2 % und Top-10 unter 15 %: Dann folgte in 20,7 % der Fälle binnen 30 Minuten ein Rug,
   sonst in 1,6 %. 9 von 16 solcher Coins wurden ausgeräumt. Das widerspricht gängigen Checklisten
   („Top-10 unter 25 % ist gut“).
3. **Die Gebühr entscheidet.** Die Trades der besten Regel liegen vor Gebühren leicht im Plus. Fomo-Gebühr,
   Pool-Gebühr der Börse und Slippage kosten bei 15 € Einsatz rund 5,2 % pro Trade, mehr als die Regel im Schnitt
   verdient. Dazu kommen bei
   vielen BNB- und Base-Coins Token-Steuern (z. B. 4 % + 4,1 %), die der Bot jetzt ausschließt.
4. **Der Ausstieg ist nicht der Hebel.** Über 211 passende Einstiege aus allen Phasen endeten 93 % durch die
   10-Minuten-Grenze; keine Ausstiegsregel (engeres Ziel, Nachziehen, in Sprünge verkaufen, 5 oder 15 min) war
   messbar besser als der Plan. Auch die Verzögerung beim Kauf (bis 2 min) und beim Verkauf (30 oder 60 s) machte auf
   breiter Basis keinen messbaren Unterschied. Die früheren Befunde dazu hingen an wenigen Trades mit Kursspitzen.
5. **Auf neuen Daten hat keine Regel einen Vorteil gezeigt – v5 liegt bei etwa null.** Maßgeblich ist seit dem
   5.12. die Nachrechnung mit Minutenkursen der Blockchain (GeckoTerminal) für jedes Push-Signal (Abschnitt 8):
   Sie kennt keine Datenlücken und keinen Verzug. Auf den neuen Daten vom 4. und 5.12. (Phase 6–9) lagen v1 und v2
   klar im Minus (−9,7 % und −9,3 % je Trade), v3 bei −7,2 %, v4 bei −3,4 % und **v5 bei −2,2 % (19 Trades, Spanne
   −7,2 bis +3,0 %)**. Über alle neun Phasen: v5 26 Trades, aus 100 € werden 100,59 €. Ein Vorteil ist damit nicht
   nachgewiesen, ein klarer Verlust aber auch nicht. Die früheren Zahlen aus den 30-s-Kursen von DexScreener
   (zuletzt „v5 auf neuen Daten −5,4 %, ganze Spanne unter null“) waren in zwei Richtungen verzerrt: DexScreener
   hinkt rund 45 Sekunden hinterher (der Backtest „kaufte“ zu veralteten, meist günstigeren Kursen), und die wegen
   Ausfällen verworfenen Signale waren zufällig gute. Momentum, Aufmerksamkeit und Sicherheit sortierten die Coins
   nicht; die Gewinne vom 3.12. waren auf diesen Tag zugeschnitten.

## 1. Wie Rugs heute ablaufen

**Die alten Rug-Arten erkennt der Bot zuverlässig:** aktive Mint- oder Freeze-Authority, hohe Steuern, nicht
gesperrte Liquidität, Honeypots. Solche Coins bekommen „Meiden“ oder werden gar nicht erst gezeigt.

**Die neue Rug-Art läuft an allen Prüfungen vorbei.** Die Liquidität ist verbrannt, Mint und Freeze sind aus, es
gibt keine Steuer und keine erkennbaren Insider. Der Betreiber hält trotzdem einen großen Teil des Bestands,
verteilt auf viele Wallets, und verkauft koordiniert. Beispiele vom 3. Dezember:

- **$QFUD:** Um 19:09:48 UTC verkauften 20 verschiedene Wallets im selben Solana-Block. Die Liquidität fiel in
  30 Sekunden von 26.000 $ auf 1.600 $, der Kurs um 99 %. Eine Wallet, die vorher regelmäßig für je ~135 $ gekauft
  hatte (Aktivität vortäuschen), war der größte Verkäufer im Abverkaufs-Block.
- **$QLM:** 57 % aller Verkäufe über 100 $ waren fast exakt 335 $ groß, typisch für ein Verkaufsprogramm. Elf
  Mal kaufte eine Wallet für ~130 $ und verkaufte Sekunden später für ~330 $: Sie hatte die Tokens schon vorher.
- **$QMEOW:** Mehrere Verkäufe verschiedener Wallets im selben Block, schon Minuten vor dem endgültigen Abzug.

Alle drei hatten laut RugCheck verschiedene Ersteller. Eine Sperrliste nach Ersteller hätte nicht geholfen.

**Forschung bestätigt das Muster:** Rugs auf Solana laufen heute überwiegend über Liquiditäts-Manipulation und
soziale Dynamik, kaum noch über Hintertüren im Code ([Catching the Rug, 2026](https://arxiv.org/abs/2608.20271)).
Koordinierte Bundle-Wallets halten im Schnitt 36,5 % des Bestands, riskante Starts haben weniger Käufer, aber
größere Käufe pro Käufer ([MemeTrans, 2026](https://arxiv.org/abs/2602.13480)). Frühe Erkennung gelingt der
Forschung vor allem mit Wallet- und Transferdaten aus den ersten Minuten
([Early Rug Pull Detection on Solana](https://arxiv.org/abs/2611.13342)).

## 2. Kriterien, die nachweislich zählen

Alle tief geprüften Coins ab 15 Minuten Alter und 10.000 $ Liquidität, je Coin höchstens eine Entscheidung pro
5 Minuten (1.937 Entscheidungen, 71 Coins, 5 Phasen). Rug = binnen 30 Minuten ausgeräumt.

| Warnzeichen | Rug-Rate mit Warnzeichen | Rug-Rate ohne | In wie vielen Phasen bestätigt |
|---|---|---|---|
| Verteilung zu gleichmäßig (größter Wallet < 2 % und Top-10 < 15 %) | **20,7 %** | 1,6 % | 4 von 4 Phasen mit Rugs |
| Mehr als 2,8 Käufe pro Käufer in der letzten Stunde | 11,1 % | 1,6 % | 4 von 4 |
| Umschlag über 4× Liquidität pro Stunde | 10,6 % | 2,1 % | 3 von 4 |
| Käuferanteil über 60 % | 9,3 % | 2,3 % | 3 von 4 |
| Jünger als 2 Stunden | 9,0 % | 2,6 % | 4 von 4 |
| Momentum ≥ 70 | 8,7 % | 2,9 % | 4 von 4 |
| Weniger als 1.000 Holder | 7,6 % | 2,7 % | 4 von 4 |

**Bestätigt auf neuen Daten (Phase 6, 4.12., erste Beobachtung je Coin, Rug binnen 30 min):** Unter 1.000 Holdern
wurden 16 von 42 Coins ausgeräumt (38 %), ab 1.000 Holdern 4 von 32 (13 %), ab 3.000 keiner von 14. Bei Top-10 unter
12 % (extrem gleichmäßig verteilt) waren es 15 von 23 (65 %), bei Top-10 ab 15 % nur 4 von 48 (8 %). Beide Regeln
(FLAT und mindestens 1.000 Holder) wurden am Morgen auf den Daten vom 3.12. aufgestellt – Phase 6 gab es da noch
nicht. Das ist der belastbarste Befund dieser Tests.

Was die Zahlen bedeuten:

- **Gleichmäßige Verteilung ist verdächtig, nicht gut.** Natürlich gewachsene Coins haben ein paar größere
  Wallets. Wenn neun der Top-10-Wallets fast exakt gleich viel halten (z. B. je 1,24 %), hat sehr wahrscheinlich
  jemand mit vielen Wallets gleichzeitig gekauft. Der Bot warnt seit heute davor (Prüfung „FLAT“, siehe unten).
- **Ein hoher Sicherheitswert schützt nicht vor der neuen Rug-Art.** Die ausgeräumten Coins hatten im Median
  Sicherheit 90, die anderen 80. Die Betreiber bestehen die Prüfungen absichtlich.
- **Viele Käufe pro Käufer, hoher Umschlag und ein sehr hoher Käuferanteil** deuten auf Bots, die Aktivität
  vortäuschen.
- Die Merkmale überschneiden sich. Ein Modell mit allen zusammen war kaum besser als die einfache
  Verteilungsregel allein. Deshalb nutzt der Bot die einfache, erklärbare Regel.

### Welche Bedingungen der Kaufregel tragen

Jede Bedingung der aktuellen Regel (v5) einzeln weggelassen, alle 5 Phasen, 15 € Einsatz, Fomo-Gebühr. Mit allen
Bedingungen werden aus 100 € in der Simulation 85,13 €.

| Bedingung weggelassen | 100 € werden zu | Bedeutung |
|---|---|---|
| Momentum ≥ 70 | 49,87 € | trägt am meisten |
| Liquidität ≥ 25.000 $ | 60,19 € | dünne Pools stürzen stärker ab, mehr Slippage |
| mind. 25 $ pro Käufer | 68,41 € | filtert Bots mit Mini-Käufen |
| Verteilungs-Warnung (= v4) | 68,20 € | siehe oben |
| Marktampel nicht rot | 76,64 € | |
| Kurs 1 h im Plus | 78,59 € | |
| Sicherheit ≥ 65 | 79,76 € | |
| Kurs 1 h unter +100 % | 80,94 € | überhitzte Coins fallen danach |
| Aufmerksamkeit, Käuferzahl, 24h-Volumen, Käuferanteil, Alter ≥ 60 min | jeweils 85,13 € | ohne Wirkung: schon durch andere Bedingungen abgedeckt |

Die Unterschiede beruhen auf wenigen Trades (24–66), die Reihenfolge ist aber über die Phasen hinweg plausibel.

## 3. Was die Rendite bestimmt

- **Kein einzelnes Merkmal hebt den durchschnittlichen 10-Minuten-Ertrag über etwa +0,5 % vor Gebühren.** Bei
  rund 5 % Kosten pro Trade reicht das nicht.
- **Zerlegung der Verluste** (alle 5 Phasen, 15 € Einsatz, Fomo-Gebühr):

| Regel | Trades | Gebühr + Slippage | Rugs | übrige Trades | netto je Trade | 100 € werden zu |
|---|---|---|---|---|---|---|
| v4 mit Ziel +50 % | 39 | −4,2 % | −2,5 % | +1,2 % | −5,5 % | 68,20 € |
| v5 = v4 + Verteilungs-Warnung | 24 | −4,1 % | −4,1 % (ein Rug) | +4,0 % | −4,3 % | 85,13 € |

  Ohne den einen Rug ($QFUD, nicht gleichmäßig verteilt: größter Wallet 2,4 %, Top-10 17 %) wäre v5 nach
  Gebühren etwa bei null gewesen. Das sind aber nur 24 Trades.

- **Wie sicher ist das?** Kaum. Per Bootstrap liegt der Ertrag pro Trade vor Gebühren für v4 zwischen −9,6 % und
  +6,2 % (95 %), für v5 zwischen −13,1 % und +11,6 %. Ein echter Vorteil vor Gebühren ist von null nicht zu
  unterscheiden. Der Euro-Vorsprung von v5 vor v4 (85 € statt 68 €) stammt vor allem von einem einzigen Coin
  (KAZUNON, 13 Wiedereinstiege mit kleinen Verlusten) und den beiden Q-Rugs. Die Verteilungs-Warnung ist deshalb
  mit den Rug-Raten über alle beobachteten Coins begründet, nicht mit dem Euro-Ergebnis.
- **Die Kostenhürde in Zahlen (Backtest 4.12. abends):** Für einen Gewinn müsste ein 10-Minuten-Trade vor Kosten
  im Schnitt mehr als +5,2 % bringen. Auf breiter Basis (alle tief geprüften Coins ab 15 min Alter und 10.000 $
  Liquidität, je Coin höchstens alle 10 min ein Messpunkt) lag der Bruttoertrag am 3.12. bei −1,3 % (937 Messpunkte),
  an den neuen Tagen bei +0,6 % (396). Auch kein Profil kam in die Nähe: ruhige, ältere Coins −0,2 % / −0,7 %,
  Rücksetzer kaufen −1,7 % / +1,0 %, das Momentum-Profil des Bots −1,5 % / +3,9 % (nur 45 Messpunkte). Kein
  einzelnes Merkmal hing an beiden Tagen sicher gleich gerichtet mit dem Ertrag zusammen; am ehesten liefen ruhigere,
  ältere Coins und solche ohne starken Anstieg in der letzten Stunde etwas besser – kurzfristig drehen Kurse eher
  zurück –, aber jeweils nur um Bruchteile eines Prozents.
- **Im selben Zeitfenster verglichen (Querschnitt, Backtest 4.12. spät):** Die Aufgabe des Bots ist, jetzt den
  besseren Coin zu wählen. Deshalb wurden Kennzahl und 10-Minuten-Ertrag je 10-Minuten-Fenster in Ränge umgerechnet
  (das nimmt die Marktlage heraus; 919 Messpunkte am 3.12., 458 neu). Momentum, Aufmerksamkeit und Sicherheit
  sortierten an keinem der beiden Tage (Rangkorrelation −0,01/−0,06, −0,01/−0,05, 0,00/−0,03). Bis Phase 7 war
  die Schwankung der letzten 10 Minuten an beiden Tagen sicher gleich gerichtet (−0,12/−0,11) – stark schwankende
  Coins liefen danach schlechter, vor allem weil sie öfter ausgeräumt werden. Mit Phase 8 ist sie auf den neuen
  Daten nicht mehr sicher (−0,08, Spanne bis +0,01); eine an beiden Tagen sichere Kennzahl gibt es damit nicht. Unter den Coins, die die Rug-Filter schon
  bestehen, brachte sie keinen Gewinn (alle Drittel netto im Minus, mal das ruhige, mal das mittlere Drittel vorn).
  Sie ist ein Risikozeichen, kein Kaufsignal.
- **Regel gegen Zufall zur selben Zeit:** Je Push-Trade der Bruttoertrag gegen den Schnitt der anderen handelbaren
  Coins im selben 10-Minuten-Fenster (gleicher Ausstieg). Am 3.12., auf dem die Regeln eingestellt wurden, lagen v5
  und v6? vorn (+8,8 und +11,7 Prozentpunkte), auf den neuen Daten bis Phase 7 lagen alle Regeln hinten (v1 −8,4,
  v2 −7,9, v3 −7,9, v4 −4,6, v5 −0,9, v6? −7,2). Mit Phase 8 liegt v5 knapp vorn (+2,7, Spanne −3,5 bis +8,8), die
  anderen weiter hinten (−1,6 bis −9,3). Alle Spannen schließen null ein. Diese Prüfung steht jetzt in der
  Auswertung des Bots.
- **Länger halten?** 30 oder 60 statt 10 Minuten (breite sichere Basis, gepaart): am 3.12. sicher schlechter
  (−4,3 und −6,0 Prozentpunkte), auf den neuen Daten etwas besser (+4,3 und +2,5, nicht sicher). Die Richtung
  kippt; die 10 Minuten bleiben.
- **Neue Filter auf neuen Daten (Backtest 4.12. abends):** Bestätigung im nächsten Scan, Marktampel grün, nur Coins
  über 500.000 $ bzw. 1 Mio. $ Market Cap, Volumen-Beschleunigung, wachsende Liquidität, gleichmäßiger Trend und
  „ohne Abendstunden“ – entwickelt auf dem 3.12., geprüft auf Phase 6: Alle Varianten lagen auf den neuen Daten im
  Minus (−2 % bis −12 % je Trade bei 3–6 Trades), auch die, die am 3.12. stark aussahen (z. B. Market Cap ≥ 500.000 $:
  +13,7 % auf 3 Trades, dann −3,5 %). Strengere Rug-Regeln (mindestens 3.000 Holder, Top-10 immer ab 15 %) verbessern
  den 3.12. deutlich (v5 +23,6 % auf 6 Trades), ändern auf den neuen Daten aber nichts, weil deren Kaufsignale die
  Bedingungen ohnehin erfüllten – kein Nachweis. Nichts davon wurde eingebaut.
- **Die Stärke einer Bewegung lässt sich vorhersagen, die Richtung nicht.** Ob ein Coin in den nächsten 10 Minuten
  um mindestens 20 % steigt, sagt ein Modell mit AUC 0,69–0,83 voraus. Ob er um mindestens 20 % fällt, ebenso gut
  (AUC 0,76–0,83). Es sind dieselben Merkmale: Schwankung der letzten 10 Minuten, Umschlag im Verhältnis zur
  Liquidität und junges Alter. Deshalb hebt kein Filter den Durchschnitt: Wer die großen Gewinner auswählt, wählt
  die großen Verlierer mit. Auch der Plan mit Ziel +50 % und Notbremse −25 % ändert daran nichts: Stark schwankende
  Coins erreichen das Ziel viel öfter (8–12 % der Einstiege statt rund 1 %), aber genauso öfter die Notbremse – vor
  Kosten −3,6 % am 3.12. und +0,4 % an den neuen Tagen (Backtest 4.12. abends).
- **Marktumfeld:** Alle Tests liefen in einem fallenden Solana-Markt (SOL am 3.12. von 71 $ auf 63 $, am 4.12.
  um 66–67 $). In einem steigenden Markt können die Zahlen anders aussehen.

## 4. Gebühren und Ausführung

- **Fomo-Staffel:** unter 47,50 USDC 2 % pro Seite, bis 190 USDC pauschal 0,95 USDC, darüber 0,5 %. Bei 15 € sind
  das rund 4 % für Kauf und Verkauf, plus rund 1 % Pool-Gebühr der Börse (Nachtrag unten) und Slippage.
- **Andere Solana-Apps** verlangen laut Vergleichsseiten 0,5–1 % pro Seite (z. B.
  [Moby-Vergleich, Nov. 2026](https://moby.win/best/memecoin-trading-apps-2026/),
  [SolanaTools](https://solanatools-io.pages.dev/blog/solana-trading-bot-fees-compared)). Mit denselben Trades
  wären aus 100 € mit v4 bei 1 % pro Seite 79,60 € geworden, bei 0,5 % 85,30 €, mit Fomo 68,20 €. Auch das wäre
  noch ein Verlust gewesen.
- **Was-wäre-wenn mit günstigerer App (Backtest 4.12. abends, so wie die Pushs kommen, Pool-Gebühr und Slippage
  gleich, 6 Phasen, 100 € Start):**

  | Regel | Trades | Fomo (2 % je Seite) | 1 % je Seite | 0,5 % je Seite | neue Daten (P6) bei 0,5 % |
  |---|---|---|---|---|---|
  | v3 | 27 | 92,68 € | 100,78 € | 104,83 € | −1,6 % je Trade |
  | v4 | 19 | 91,34 € | 96,74 € | 99,44 € | −1,6 % je Trade |
  | v5 | 12 | 111,53 € | 115,13 € | 116,93 € | −2,9 % je Trade |
  | v6? (Kandidat) | 19 | 114,57 € | 120,27 € | 123,12 € | −2,9 % je Trade |

  Eine günstigere App bringt jeder Regel 2–3 Prozentpunkte je Trade. Auf den neuen Daten bleibt aber auch dann jede
  Regel im Minus – der Gebühren-Hebel ist wichtig, reicht allein in diesem Zeitraum aber nicht.
- **Größere Einsätze helfen kaum:** Ab 47,50 USDC sinkt die Fomo-Gebühr in Prozent, aber in Pools mit 25.000 $
  Liquidität steigt die Slippage fast im gleichen Maß.
- **Fomo hat für Memecoins vermutlich nur Marktorders.** Eine Vergleichsseite auf fomo.family und mehrere
  Rezensionen nennen Limit-, Stop-Loss- und Take-Profit-Orders nur für Perps, nicht für Tokens. Offiziell bestätigt
  ist das nicht (die Seite war von hier aus nicht erreichbar), ein Blick in den Verkaufen-Bildschirm der App klärt
  es. Das heißt: Jeder Ausstieg muss von Hand passieren. Auf den Regel-Trades kostete ein Verkauf 60 s statt 30 s nach
  dem Auslöser viel (v4: 47,65 € statt 67,78 € aus 100 €), weil die wenigen Spitzen in Sekunden wieder abbröckeln.
  Über alle 211 Einstiege (fast nur Zeit-Ausstiege) war kein Unterschied messbar. Die Push-Nachricht zu jedem Ausstieg
  hilft also vor allem bei den seltenen Spitzen.

**Nachtrag 4.12. abends – die Börse kassiert zusätzlich:** Neben der Fomo-Gebühr zahlt jeder Kauf und Verkauf die
Gebühr des Pools. PumpSwap, wo die meisten Solana-Memecoins nach dem Start handeln, staffelt sie nach Market Cap von
1,25 % bis 0,30 % je Swap (für Coins mit 100.000 $ bis 1 Mio. $ rund 1 %)
([Darkfibre](https://docs.darkfibre.dev/platforms/pumpswap/), [Coinpaprika](https://coinpaprika.com/education/launchpad-fees/),
[pumpfunreferral.com](https://pumpfunreferral.com/pumpfun-fees)). In den eigenen Trade-Daten lag der Kaufpreis im selben
Block im Median 1,05 % über dem Verkaufspreis (PumpSwap, 2.622 Blöcke; Raydium 1,27 %, PancakeSwap 0,56 %). Die
Kursreihen der Backtests zeigen den Mittelkurs, diese rund 1 % pro Trade fehlten also in allen bisherigen
Rechnungen. **Alle Netto-Zahlen in diesem Dokument, die vor diesem Nachtrag gerechnet wurden, sind deshalb um rund
1 Prozentpunkt je Trade zu gut.** Seit heute Abend rechnen Bot und Auswertung mit rund 5,2 % Kosten pro Trade bei
15 € (statt 4,2 %).

**Auch außerhalb unserer Tests fressen die Gebühren viele Gewinne:** Eine Bitquery-Auswertung von 829.539
Solana-Wallets, die über Fomo gekauft haben, fand vor Gebühren 15 % der Wallets im Plus, nach den Fomo-Gebühren nur
noch 10 % – rund ein Drittel der Gewinner wurde zu Verlierern
([CryptoSlate](https://cryptoslate.com/fomo-fees-erased-gains-for-32-of-its-pre-fee-winning-solana-wallets/)).
Vergleichsseiten nennen als Grundgebühr rund 0,5 % mit einem Mindestbetrag, der kleine Orders in Prozent teuer
macht ([Datawallet](https://www.datawallet.com/crypto/fomo-app-explained)); das passt zur Staffel oben.

### Token-Steuern: versteckte Kosten auf BNB und Base

Manche Tokens ziehen bei jedem Kauf und Verkauf selbst eine Steuer ab, zusätzlich zur Fomo-Gebühr. In allen
Papiertests hatten **40 % der tief geprüften BNB-Coins** (480 von 1.208) und **17 % der Base-Coins** (214 von 1.241)
zusammen mehr als 1 % Steuer, Solana-Coins praktisch nie. Unter den Kaufsignalen war es bisher ein Coin: NaiWa
(4. Dezember, BNB) mit 4 % beim Kauf und 4,1 % beim Verkauf. Mit Fomo zusammen sind das rund 12 % Kosten pro Trade.
Der Papiertest rechnete +10,8 % netto, nach Steuer wären es etwa +2,7 % gewesen. Weil ein Trade im Schnitt weniger
bringt, als so eine Steuer kostet, gibt es seit heute **über 2 % Steuer (Kauf + Verkauf) kein Kaufsignal**, und die
Auswertung zieht Steuern überall als Kosten ab.

Nebenbei: Die Verkaufs-Simulation von Honeypot.is kennt die Pools neuer BNB-Memecoins nicht (1.222 von 1.222
Prüfungen mit „pair not found“), für etablierte Paare wie CAKE funktioniert sie. Bisher bekam deshalb jeder BNB-Coin
10 Punkte Abzug, obwohl GoPlus den Verkauf schon simuliert. Das ist korrigiert.

### Wie schnell kaufen?

Auf den 11 Trades von v5 war Kauf nach 30 s nicht besser als nach 60 s (116,28 € gegen 117,00 € aus 100 €), nach
90 s schlechter (109,05 €, nach 120 s 102,74 €). Über alle 211 passenden Einstiege der sechs Phasen (Solana, ab 60 min
Alter, 25.000 $ Liquidität, 1.000 Holder, nicht FLAT) war bis 2 Minuten aber kein Unterschied messbar (±1 %, alle
95-%-Spannen über null hinweg). Erst nach 3 Minuten wurde es bei Coins mit Momentum ≥ 70 tendenziell schlechter
(−1,7 %, nicht sicher). Schnell kaufen schadet also nicht, und so ist der Plan getestet. Die Kauf-Push nennt die
Uhrzeit, bis zu der laut Plan gekauft wird („Kaufen nur bis 14:03:20“), und die App zählt das Kauf-Fenster herunter.

**Nachgerechnet mit Minutenkursen der Blockchain (5.12.):** Bei den Kaufsignalen zahlt sich Tempo aus, bei
zufälligen sicheren Coins nicht. v5 (20 Signale): Kauf nach 30 s +1,3 Prozentpunkte gegenüber 60 s, nach 120 s −1,9,
nach 180 s −3,1; v3 (39 Signale) in dieselbe Richtung (+0,5 / −1,1 / −1,8). Die breite sichere Basis (169 Einstiege)
zeigt bis 3 Minuten keinen Unterschied (0 bis −0,5). Die Signale haben in den Minuten danach also noch etwas Schwung,
zumal DexScreener ohnehin rund 45 s hinterherhinkt. Keine Spanne schließt null sicher aus, die Richtung ist aber
einheitlich: **so schnell wie möglich kaufen, spätestens nach 60 s**. Eine andere Haltedauer (5 oder 15 min) oder
der Verzicht auf Ziel und Notbremse brachten auch auf Blockchain-Kursen keinen verlässlichen Vorteil.

### Ausstiegsregeln auf breiter Basis

Dieselben 211 Einstiege mit verschiedenen Ausstiegen (Bruttoertrag, gepaart je Einstieg, 95-%-Spanne über Coins):

| Ausstieg | Ø brutto | gegen den Plan |
|---|---|---|
| Plan: Ziel +50 %, Notbremse −25 %, 10 min | −1,55 % | – |
| nur 10 min halten (kein Ziel, kein Stop) | −1,31 % | +0,25 % (−0,41 bis +1,29) |
| Ziel +20 % | −1,74 % | −0,20 % (−0,62 bis +0,10) |
| Notbremse −15 % | −1,49 % | +0,08 % (−0,44 bis +0,72) |
| 5 min halten | −0,99 % | +0,55 % (−0,57 bis +1,71) |
| 15 min halten | −1,48 % | +0,06 % (−0,69 bis +0,76) |
| in einen Sprung verkaufen (≥ +10 % in 60 s) | −1,72 % | −0,18 % (−0,93 bis +0,51) |
| nachziehen ab +15 %, 10 % Abstand | −1,48 % | +0,06 % (−0,03 bis +0,22) |
| Verkauf 60 s statt 30 s nach dem Auslöser | −1,13 % | +0,45 % (−0,18 bis +1,41) |

Von 211 Einstiegen endeten 196 durch die Zeit, 10 an der Notbremse, 3 am Ziel und 2 als Rug. Ausstiegsregeln
verschieben den Ertrag kaum, der Plan bleibt. Ein Vorteil muss aus der Auswahl der Coins oder aus niedrigeren Kosten
kommen.

## 5. Was getestet wurde und nicht funktioniert

| Idee | Ergebnis |
|---|---|
| Sniping ganz neuer Coins (7.232 Coins, Kauf 60 s nach dem ersten Sehen) | Ø −5 % vor, rund −12 % nach Gebühren. 2–25 % erreichen zwischendurch +50 %, die vielen Rohrkrepierer und Rugs fressen das auf. |
| Einbrüche kaufen (−20 % in 10 min, nur Coins ohne Warnzeichen) | 41 Trades, nach Gebühren −0,3 % pro Trade, in Phase 4 −13,7 %. Knapp, aber kein Vorteil. |
| Enge Kursziele (+20 %, +30 %) | auf den Regel-Trades schlechter als +50 % (schneiden die wenigen großen Gewinner ab); über 211 Einstiege nur −0,1 bis −0,2 %, nicht messbar |
| Länger halten (15–60 min) | auf den Regel-Trades schlechter als 10 min; über 211 Einstiege 15 min gleichauf (+0,06 %). 30 statt 10 min hängt am Markt: am fallenden 3.12. viel schlechter (Momentum-Profil −8,4 % statt −1,5 % vor Kosten), an den neuen Tagen im Schnitt besser (+6,9 % statt +3,7 %), aber mit Median −5,3 % (wenige Ausreißer) – kein stabiler Vorteil |
| Später einsteigen (90–120 s nach dem Signal) | auf den Regel-Trades deutlich schlechter, über 211 Einstiege bis 2 min kein messbarer Unterschied (siehe Abschnitt 4) |
| „Rug-Welle“ als Marktampel | Unter neuen Coins gibt es ständig 25–75 Rugs pro Stunde, das unterscheidet nichts |
| Nachziehender Stop (z. B. ab +20 % mit 15 % Abstand) oder Stop auf Einstand ab +10 % | auf den Regel-Trades schlechter als der Plan (v4: 60–66 € statt 68 €); über 211 Einstiege gleichauf (+0,06 %) |
| Wiedereinstieg kurz nach einem Trade (11–60 min nach dem vorigen Signal desselben Coins) | klar schlechter: v3 47 Trades, Ø rund −9 %, nur 10 im Plus. Deshalb jetzt 2 h Push-Sperre pro Coin |
| Holder-Wachstum als Indikator (wie schnell kommen neue Holder dazu?) | bei schnellem Wachstum (über +2,4 % in 30 min) öfter große Gewinner, aber auch die meisten Rugs (10,9 % statt rund 2 %), im Schnitt nicht besser |
| Rug-Warnzeichen als zusätzlicher Filter für Kaufsignale | bringt nichts: Fast jedes Kaufsignal hat 1–2 Warnzeichen (hoher Käuferanteil gehört zum Momentum). Deshalb nur als Hinweis, in der Push erst ab 3. |
| Coins mit „Q“ im Namen meiden (die drei Rugs vom 3.12.) | kein Betreiber-Muster, sondern ein Thema (Quantum): 9 von 20 solcher Coins wurden ausgeräumt, bei allen anderen tief geprüften Coins 83 von 170 |
| Koordinierte Verkäufe als Rug-Frühwarnung (≥ 3 Wallets verkaufen im selben Block, gleich große Verkäufe, Kauf→größerer Verkauf) | Phase 6, 216 Abruf-Fenster, 22 Coins: Die Muster kamen bei 9 von 21 Coins ohne Rug vor, beim einzigen Rug (SQI) nicht. Viele Fehlalarme, kein Treffer. SQI hatte der Bot schon vorher als Gefahr markiert (Insider-Netzwerke 49 %). |
| Gleich große Top-Wallets (Top-10 fast 10× der größte Wallet) als eigene Regel | Rechnet man die schon gefilterten FLAT-Coins heraus, bleiben 2,2 % Rugs (sonst 0–1,1 %), fast nur aus Phase 5. Keine eigene Regel, FLAT deckt es ab. |
| Kurze Haltedauer (5–7 min) oder anderes Ziel/Stop, neu geprüft mit Phase 6 | Plan bleibt: v5 mit 10 min, +50 %, −25 % 117,00 €; 5 min 112,34 €; Ziel +30 % 110,89 €; ohne Ziel 112,72 €; Stop −35 % 116,76 € (11 Trades) |

## 6. Was der Bot seit heute anders macht

- **Prüfung „FLAT“ (⛔ Gefahr):** Größter Wallet unter 2 % und Top-10 unter 15 % bei Solana-Coins unter
  1 Mio. $ Market Cap blockieren das Kaufsignal. Für Base und BNB sind die Holder-Daten (GoPlus) dafür zu
  unzuverlässig. Schwellen in `safety.flat_max_top1_pct`, `flat_max_top10_pct`,
  `flat_max_mcap_usd` (null schaltet ab). In der Auswertung heißt die Regel v5.
- **Ausstiegsmeldungen:** Push und Telegram bei Ziel +50 %, Notbremse −25 %, Rug-Alarm (Liquidität seit dem Signal
  um 40 % gefallen oder Pool leer) und „10 Minuten um“. Abschaltbar mit `trade_plan.exit_alerts`. Die Meldung
  „10 Minuten um“ sagt seit dem späten Abend auch, warum: Wer länger hält, erwischt deutlich öfter einen Rug (siehe
  „Was die Rug-Ampel in Euro bringt“ in Abschnitt 10).
- **Rug-Risiko-Ampel:** hoch (⛔ oder ≥ 3 Warnzeichen) / mittel (1–2 Warnzeichen oder < 1.000 Holder) / niedrig.
  Rug binnen 30 min: 11,9 % / 3,9 % / 0 % (6 Phasen bis zum Abend des 4.12., 2.666 Messpunkte, 232 Coins,
  „niedrig“ in allen Phasen ohne Rug; mit dem Zwischenstand am Mittag waren es 14,5 % / 2,7 % / 0 %). Mit Phase 7
  bestätigt: 11,8 % / 3,8 % / 0 % (7 Phasen, 2.832 Messpunkte, 246 Coins); in Phase 7 selbst 9 Rugs bei „hoch“,
  keiner bei „mittel“ und „niedrig“. Nach Phase 9: 11,4 % / 4,1 % / 0 % (9 Phasen, 3.128 Messpunkte, 271 Coins).
  Nach Phase 8: 11,6 % / 3,8 % / 0 % (8 Phasen, 2.939 Messpunkte, 258 Coins);
  die drei Rug-Coins der Phase 8 standen auf „hoch“ (zwei) und „mittel“ (einer), keiner war FLAT.
- **Rug-Warnzeichen als Hinweis:** viele Käufe pro Käufer, sehr hoher Käuferanteil, hoher Umschlag, jünger als
  2 Stunden. In der App unter „Markt-Warnungen“, in der Push-Nachricht ab 3 Warnzeichen.
- **News-Radar:** erkennt Themen mit Meme-Potenzial in Google News, Krypto-News, Wikipedia- und CoinGecko-Trends,
  markiert passende Coins und meldet neu heiße Themen per Push und Telegram.
- **Push-Sperre 2 h statt 6 h, keine Extra-Push bei Hochstufung:** Wiedereinstiege kurz nach einem Trade verloren im
  Schnitt 5–7 %. So, wie die Pushs kommen, war 1–2 h Sperre am besten (v5: 101,76 € statt 93,06 € mit 6 h und
  85,13 € mit Wiedereinstieg alle 10 min). Mit 7 Phasen und korrigierter Rechnung (Datenlücken, Verkauf 30 s nach
  der Meldung) bestätigt: 2 h bleibt für v3, v4 und v5 am besten (v5: 96,19 € gegenüber 70,53 € mit 11 min,
  94,53 € mit 4 h und 89,15 € mit 6 h).
- **Bilanz nach Handelsplan:** Die App zeigt für jedes echte Kaufsignal, was der Plan gebracht hätte (Ziel,
  Notbremse, Rug oder Zeit, mit Fomo- und Pool-Gebühr), aus Minutenkursen von GeckoTerminal, dazu eine 95-%-Spanne
  und ein Urteil („Vorteil nachgewiesen“ erst, wenn die ganze Spanne über null liegt). So misst sich der Bot im
  Alltag selbst, ohne extra Papiertest.
- **Realistischere Auswertung:** Der Papiertest-Bericht rechnet zusätzlich mit Verkauf 30 s nach der Nachricht und
  zeigt Tabellen zur Holder-Verteilung.
- **Token-Steuer höchstens 2 %** (Kauf + Verkauf) für ein Kaufsignal; Steuern zählen in der Auswertung als Kosten.
- **Trade-Tagebuch:** In der App „Gekauft“ und „Verkauft“ tippen. Der Bot misst die echte Verzögerung nach der Push,
  das echte Ergebnis nach Fomo-Gebühr (exakt, wenn der Erlös eingetragen wird) und schickt die Ausstiegsmeldungen ab
  dem echten Kaufkurs. Die Tagesbilanz zeigt die eigenen Trades.
- **Kauf-Frist in der Push und Countdown in der App** (siehe Abschnitt 4).
- **Ehrlichere Bilanz:** Jede Kauf-Push zählt als eigener Trade, und Rugs fallen nicht mehr heraus, wenn
  GeckoTerminal nach dem Rug keine Minutenkerzen mehr liefert (nach einem Rug wird nicht mehr gehandelt; vorher
  wäre so ein Signal als „keine Daten“ aussortiert worden – die Bilanz hätte zu gut ausgesehen).
- **Bisherige Bilanz in der Kauf-Push** („Bisher nach Plan: N Trades, Ø …“) und ein **Lernprotokoll**
  (`lerndaten/lernprotokoll.csv`), das jeden Abend den Regel-Check festhält.
- **Neustart-fest:** Nach einem Neustart laufen die Ausstiegsmeldungen für laufende Kaufsignale und offene
  Tagebuch-Käufe weiter.
- **Dauerbetrieb über Wochen:** Der Server lief vorher mit jedem Tag voller, weil er jede API-Antwort behielt (im
  Papiertest mit altem Code 63 → 134 MB in einer Stunde, in einer Simulation 98 MB nach 2 Stunden). Abgeschlossene
  Lerntage werden jetzt komprimiert, alte gelöscht. Mit dem neuen Code wuchs der Speicher im Abendtest noch um rund
  25–35 MB pro Stunde statt 100 MB (68 → 83 MB in 25 Minuten). Ein großer Teil davon war das Wallet-Gedächtnis:
  34.201 Wallets nach wenigen Stunden, davon nur 78 bewertet und neun von zehn ganz ohne bewerteten Kauf. Mit dem
  aufgeräumten Wallet-Gedächtnis (siehe nächster Punkt) wuchs der Speicher in Phase 8 nach dem Start nur noch um
  rund 12 MB pro Stunde (72 → 82 MB in 50 Minuten) und war am Ende fast flach. In Phase 9 (5.12., 2 Stunden,
  Gedächtnis aus Phase 8) waren es nach dem Start noch rund 5 MB pro Stunde (64 → 74 MB).
- **Wallet-Gedächtnis bleibt erhalten (abends):** Bisher wurden beim Kappen auf 50.000 Wallets die am längsten
  inaktiven vergessen, auch bewertete. Bei rund 10.000 neuen Wallets pro Stunde wäre eine Smart-Money-Wallet nach
  ein paar Stunden Pause verdrängt worden, der Radar hätte nie über Tage gelernt. Jetzt fliegen zuerst unbewertete
  Wallets raus, und Wallets ohne einen bewerteten Kauf werden nach 6 Stunden ohne Handel vergessen. Ob der Speicher
  damit über Tage flach bleibt, muss der Dauerbetrieb zeigen.
- **Auswertung ehrlicher (abends):** Trades, deren Kursverlauf eine Lücke hat, zählen nicht mehr; wie viele
  Kaufsignale deshalb nicht gewertet wurden, steht im Bericht und im Lern-Check. Neu ist der Vergleich jeder Regel
  mit dem Zufall zur selben Zeit (Abschnitt 3).

- **Fehleranalyse der letzten Scans (5.12.):** Phasen 6–8 auf Fehler und Datenlücken durchgesehen.
  - *Honeypot.is* antwortete bei jedem BNB-Coin und bei rund einem Drittel der Base-Coins „pair not found“: Diese
    Coins handeln in Pools von Uniswap V4 bzw. Pancake Infinity, die Honeypot.is nicht kennt (direkt nachgefragt
    bestätigt; GoPlus simuliert den Verkauf). Der Bot fragte trotzdem bei jedem Scan zweimal und die App zeigte
    „Quelle nicht erreichbar“. Jetzt merkt er sich das 30 Minuten und zählt es nicht als Fehler.
  - Eine mitten in der Antwort abgebrochene Verbindung (*IncompleteRead*, einmal in Phase 7) rutschte an der
    Fehlerbehandlung vorbei und konnte eine ganze Prüfung abbrechen. Jetzt wird erneut versucht.
  - *Token-2022-Transfergebühr:* BURN (Phase 9) zieht bei jeder Übertragung 5 % ab, RugCheck meldete im Feld
    „transferFee“ aber 0 %. Der Bot hätte den Coin als steuerfrei behandelt. Jetzt liest er auch die
    Token-Erweiterung und zählt den höheren Satz. Ein Abgleich der Rohberichte von 40 weiteren Solana-Coins fand
    keine weitere Lücke.
  - *Bilanz:* Der Pool jedes Kaufsignals wird jetzt beim Signal ins Logbuch geschrieben. Vorher fiel ein Coin, den
    DexScreener nicht mehr führt (oft nach einem Rug), still aus der Bilanz.
  - *Datenlage in der App:* Fällt eine Prüfquelle für mehrere Coins aus oder fehlen die Käuferzahlen von
    GeckoTerminal, steht das jetzt in der Statuszeile (gelber Punkt). Bisher fiel nur ein ganz gescheiterter Scan auf.
  - *Gegenprobe:* Die echten Kaufsignale des Bots stimmten in Phase 7 und 8 exakt mit der Backtest-Regel v5 überein.
    Kein Kaufsignal des aktuellen Codes wurde in den Phasen 6–8 ausgeräumt; alle 30 Rug-Coins dieser Phasen hatten die
    Ampel „hoch“ (24) oder „mittel“ (6). Die „verpassten“ großen Gewinner waren meist Minuten alte Coins mit wenigen
    Holdern, viele davon wurden später selbst ausgeräumt. Drei oder mehr Rug-Warnzeichen erhöhten das Rug-Risiko bei
    Coins, die überhaupt ein Kaufsignal bekommen können (ab 60 min, 25.000 $, 1.000 Holder), nicht (0 Rugs in 37
    Messpunkten) – deshalb sperren sie das Kaufsignal weiterhin nicht.

## 7. News-Themen: Was sie bedeuten

Memecoins entstehen oft zu Nachrichten-Themen. Am 3. Dezember warnte die NSA vor Quantencomputern, Coinbase rief
„Code Red“ aus, die Schlagzeilen zu „quantum“ verdoppelten sich binnen eines Tages, und Dutzende Coins mit
„Quantum“ im Namen entstanden. Der Bot erkennt solche Themen jetzt automatisch (News-Radar, siehe README).

Rückwirkend über die 5 Phasen (27 Coins mit News-Thema, fast alle „Quantum“, gegen 44 ohne):

| | Mit News-Thema | Ohne |
|---|---|---|
| Ø höchster Stand in 10 min | +11,8 % | +7,9 % |
| Anteil Trades über +4 % | 33 % | 26 % |
| Rug binnen 30 min | 7,1 % | 2,3 % |
| Ø nach 10 min | −2,8 % | −1,2 % |

Heißt: Coins zu News-Themen bewegen sich stärker, nach oben wie nach unten, und werden öfter ausgeräumt. Im Schnitt
waren sie nicht besser. Das passt zum Befund aus Abschnitt 3: Aufmerksamkeit sagt die Stärke einer Bewegung
voraus, nicht die Richtung. Deshalb ist der News-Indikator ein Hinweis, kein Kaufsignal. Mit nur einem großen Thema
ist das eine dünne Grundlage; der Papiertest schreibt das News-Thema ab jetzt mit.

## 8. Lernen über das Lernen: Was trägt, was nicht

Nach jeder 2-Stunden-Phase wurden die Schwellen der Kaufregel nachgeschärft (v1 → v5). Fair ist nur ein Test, bei
dem jede neue Version auf den Phasen **nach** ihrer Entstehung gegen die Vorgängerin antritt (live-nah: erstes
Signal je Coin in 2 h, Verkauf 30 s nach der Meldung, Fomo- und Pool-Gebühr, ohne Trades mit Datenlücke; Stand
nach Phase 7):

| Schritt | getestet auf | alte Version | neue Version | Ergebnis |
|---|---|---|---|---|
| v1 → v2 (nach Phase 1) | Phasen 2–7 | 49 Trades, Ø −7,0 % | 34 Trades, Ø −10,9 % | schlechter |
| v2 → v3 (nach Phase 2) | Phasen 3–7 | 28 Trades, Ø −10,4 % | 20 Trades, Ø −9,8 % | kaum besser |
| v3 → v4 (nach Phase 3) | Phasen 4–7 | 16 Trades, Ø −8,4 % | 13 Trades, Ø −17,6 % | schlechter |
| v4 → v5 (nach Phase 5) | Phasen 6–7 | 8 Trades, Ø −9,7 % | 6 Trades, Ø −7,6 % | kaum besser |

Jede Version lag auf den Phasen nach ihrer Entstehung deutlich im Minus; das Nachschärfen hat in zwei von vier
Schritten geschadet und in den anderen beiden nur wenig geändert. (Diese Tabelle beruht auf den 30-s-Kursen von
DexScreener; die Nachrechnung mit Minutenkursen der Blockchain unten ersetzt sie.)

**Nachrechnung mit Minutenkursen der Blockchain (5.12.).** Für jedes Push-Signal aller Regeln (115 Signale aus
8 Phasen, nur eines ohne Kurse) wurden die Minutenkerzen des Pools von GeckoTerminal geholt. Bewertet wird so, wie
du es erlebst: Kauf 60 s nach dem Signal zum echten Kurs; die Ausstiegsmeldungen beziehen sich wie beim Bot auf den
DexScreener-Kurs beim Signal und werden alle 30 s mit rund 45 s Verzug geprüft; Verkauf 30 s nach der Meldung zum
echten Kurs; alle Kosten. Zwei Fehlerquellen der bisherigen Backtests fallen damit weg:

- **DexScreener hinkt hinterher:** Die abgefragten Kurse lagen im Median 45 s hinter den Minutenkursen der
  Blockchain (41 Signale, 0–75 s). Der Papiertest „kaufte“ 60 s nach dem Signal also zu einem Kurs, der eigentlich
  rund 15 s nach dem Signal galt. Bei denselben Trades war er dadurch rund 4 Prozentpunkte zu optimistisch.
  Beispiel S-CLAUDIA (3.12.): DexScreener zeigte zum Kaufzeitpunkt +7 %, die Blockchain schon +23 bis +27 %; aus dem
  „Ziel +50 %“ im Backtest werden realistisch +17 %.
- **Keine Datenlücken:** Die Minutenkurse decken auch die Ausfälle der Testumgebung ab. Die 7 v5-Signale, die der
  Papiertest deshalb nicht werten konnte, lagen im Schnitt bei +16,5 % (z. B. QEPE +25,7 % am Ziel).

| Regel | 3.12. (eingestellt) | neue Daten 4.12. | 95-%-Spanne neu | 100 € werden zu (alle 8 Phasen) |
|---|---|---|---|---|
| v1 | 41 Trades, Ø −6,1 % | 33 Trades, Ø −8,6 % | −15,0 bis −2,4 % | 18,79 € |
| v2 | 29 Trades, Ø −12,4 % | 19 Trades, Ø −8,0 % | −15,5 bis 0,0 % | 26,13 € |
| v3 | 22 Trades, Ø −6,7 % | 17 Trades, Ø −4,1 % | −12,4 bis +3,5 % | 67,50 € |
| v4 | 13 Trades, Ø −13,0 % | 16 Trades, Ø −2,1 % | −8,6 bis +4,5 % | 69,65 € |
| **v5 (im Bot)** | 7 Trades, Ø +6,7 % | 13 Trades, Ø −0,1 % | −6,2 bis +6,4 % | **106,79 €** |
| v6? (Kandidat) | 14 Trades, Ø −5,0 % | 14 Trades, Ø −2,8 % | −9,9 bis +4,7 % | 83,66 € |

**Mit Phase 9 (Samstag, 5.12., 9:23–11:21 Uhr):** v5 hatte 6 Kaufsignale, im Schnitt −6,9 % (darunter drei
„Quantum“-Coins mit −9 bis −16 %). Neue Daten insgesamt (Phase 6–9): v1 42 Trades −9,7 %, v2 24 −9,3 %, v3 25
−7,2 %, v4 22 −3,4 %, **v5 19 Trades −2,2 % (−7,2 bis +3,0 %)**, v6? 22 −6,8 %; über alle neun Phasen wird aus 100 €
mit v5 100,59 €. Die Reihenfolge der Versionen bleibt.

Auf den neuen Daten wurde jede strengere Version besser (v1 −8,6 % → v5 −0,1 %); die Rug-Filter (Liquidität,
FLAT, Holder, Steuer) wirken also auch auf das Ergebnis. Die Spannen überlappen aber stark, und v5 liegt nach Kosten
bei null: Brutto bringt ein v5-Trade auf den neuen Daten rund +5 %, genau so viel, wie die Kosten fressen. Das
Ergebnis hängt kaum am angenommenen Verzug (v5 neu −0,4 % bis +0,5 % bei 0 bis 90 s).

**Die Bilanz der App rechnet richtig.** Sie bewertet echte Kaufsignale ebenfalls aus Minutenkerzen. Über die 43
echten Kauf-Pushs aller Phasen lag sie im Schnitt bei −10,6 %, das realistische Modell bei −9,5 % und der Papiertest
(37 wertbare) bei −13,3 %. Je Trade weichen die Verfahren im Mittel um rund 9 Prozentpunkte voneinander ab (vor
allem wegen Einbrüchen innerhalb einer Minute), im Schnitt aber kaum. Die App ist eher etwas vorsichtig, weil sie
kurze Ausschläge nach unten als Notbremse zählt, die der Bot mit seinen 30-s-Abfragen nicht gemeldet hätte. Für ein
Werkzeug, das einen Vorteil nachweisen soll, ist das die richtige Richtung.

**Phase 6 als Test auf neuen Daten (06:29–08:17 und 11:41–14:05 Uhr):** v5 kam wie die Pushs auf 5 Trades mit
im Schnitt −5,0 % nach Kosten (100 € → 96,36 €; mit Pool-Gebühr −5,9 %), alle durch die 10-Minuten-Grenze beendet.
Über alle sechs Phasen stand v5 bei 12 Trades und +7,4 % je Trade (113,33 €; mit Pool-Gebühr +6,4 %, 111,53 €),
aber dieser Gewinn stammte aus den Phasen, auf denen die Regel eingestellt wurde. Ein Vorteil auf neuen Daten ist
damit **nicht** gezeigt. **Korrektur (abends):** Mit der Prüfung auf Datenlücken (siehe unten) sind es über die
sechs Phasen nur noch 10 Trades mit −0,9 % je Trade (98,63 €). Bestätigt hat sich dagegen die Rug-Erkennung: Ampel „hoch“ 54 Coins mit 16 Rugs, „mittel“
24 mit 3, „niedrig“ 11 ohne Rug.

**Woran das Plus hing:** Über alle sechs Phasen (wie die Pushs, alle Kosten) kam v5 auf 12 Trades mit
zusammen +77 Prozentpunkten – davon +105 aus nur zwei Trades (+56 % und +49 %, beide am 3.12. am Kursziel). Ohne
diese zwei lag v5 bei −2,8 % je Trade, der Kandidat v6? bei −0,5 %, v3 bei −6,2 %.

**Korrektur: Datenlücken im Kursverlauf.** Wenn die Aufzeichnung pausiert (Ende einer Testphase, Ausfall der
Testumgebung), nahm die Simulation den ersten Kurs nach der Pause als Verkaufskurs. Seit dem Abend wird ein Trade
nicht gewertet, wenn sein 10-Minuten-Fenster eine Lücke von mehr als 3 Minuten enthält. Anders als zuerst notiert
ändert das auch den 3.12.: Bei v5 fallen zwei Kaufsignale heraus. Bei **q/acc** (+29,9 %) lag der Verkauf in der
Pause zwischen Phase 2 und 3, der Kurs dafür war erst 10 Minuten später gemessen. Bei **PQC** (+56 %) waren Ziel
und Verkauf sogar vor der Pause erreicht. Die Prüfung verwirft trotzdem jedes Fenster mit Lücke gleich, denn
behielte sie nur die früh beendeten Trades, blieben vor allem Ziel- und Notbremsen-Treffer übrig (Verzerrung). Alle
vier bisher so verworfenen Signale (zwei am 3.12., zwei über die Ausfälle in Phase 7) wären ohne Prüfung im Plus
gewesen: Coins, die in einer Pause abstürzen, fallen eher aus der Beobachtung, steigende bleiben drin. Außerdem
rückte in meinen Hilfsskripten nach einem nicht wertbaren Signal ein späteres Signal desselben Coins nach, das es
live wegen der 2-Stunden-Sperre nie gegeben hätte (die offizielle Auswertung zählte schon richtig). Beides
korrigiert: **v5 über sechs Phasen 10 Trades, −0,9 % je Trade (98,63 €)**, am 3.12. 5 Trades mit +4,0 %, getragen
von einem einzigen Treffer (S-CLAUDIA +49 %). Die Regeln leben von seltenen
großen Treffern; auf breiter Basis erreichen nur rund 1,5 % der Einstiege das Ziel +50 %. Zwei solche Treffer in
12 Trades sind eher Glück als Können. In der Zerlegung (mit Wiedereinstiegen, 6 Phasen) kosten Gebühren und
Slippage rund 5,8 % je Trade, Rugs rund 2 %, die übrigen Trades liegen um null.

**Obergrenze im Nachhinein:** Die Regelsuche der Auswertung über alle sechs Phasen zusammen (mit Wiedereinstiegen,
Plan-Ausstieg, 5,2 % Kosten und Token-Steuer) startet bei v5 mit 30 Trades und −3,3 % je Trade. Schärft sie Schwellen
nach, kommt sie bei 20 Trades auf +0,1 %, bei 15 auf +0,7 % und erst bei 10 Trades mit sieben zugeschnittenen
Schwellen auf +7,2 %. Selbst wer die Regel im Nachhinein auf die Daten zuschneidet, findet mit einer sinnvollen
Zahl an Trades also nur etwa ±0 % nach Kosten – höhere Werte sind Rauschen auf wenigen Trades.

**Folgerung:** Schwellen auf wenigen Trades nachzuschärfen hat auf neuen Daten nicht zuverlässig geholfen. Belastbar
sind die grundsätzlichen Erkenntnisse, die sich über alle Phasen und Regeln gezeigt haben:

- Fomo-Gebühr, Pool-Gebühr und Slippage kosten bei 15 € rund 5 % pro Trade.
- Rugs folgen erkennbaren Mustern (zu gleichmäßige Verteilung, wenige Holder, Bot-Aktivität).
- Schnelle Wiedereinstiege in denselben Coin verlieren.
- Der Ausstieg verschiebt wenig: Die meisten Trades enden durch die 10-Minuten-Grenze, keine Ausstiegsregel war auf
  breiter Basis besser als der Plan (Abschnitt 4).
- Aufmerksamkeit (News, Holder-Wachstum, Volumen) sagt die Stärke der Bewegung voraus, nicht die Richtung.

Robustheit der zwei wichtigsten Änderungen von heute (Phasen 1000-mal zufällig neu gezogen): Die FLAT-markierten
Coins hatten in 100 % der Ziehungen die höhere Rug-Rate. Die 2-h-Sperre war pro Trade in 85 % (v3) bzw. 68 % (v4)
der Ziehungen besser als Wiedereinstiege und spart dazu Gebühren.

**Kandidat unter Beobachtung (v6?):** v3 ohne Rug-Risiko „hoch“ (und ohne Token-Steuer über 2 %) kam am Mittag
live-nah auf 16 Trades mit +7,8 % je Trade (100 € → 118,69 €, im Plus in 4 von 6 Phasen), v5 auf 9 Trades mit
+10,8 % (114,60 €); in Phase 6 lagen beide gleichauf (dieselben Trades). Weil der Kandidat auf denselben Daten
ausgesucht wurde, bleibt die Live-Regel v5. Die Auswertung (`auswertung`) rechnet „v6?“ bei jedem
Papiertest und mit den Lerndaten des Servers automatisch mit.

Für neue Schwellen braucht es künftig deutlich mehr Trades, also Papiertests über mehrere Tage oder Wochen echter
Signale in der neuen Bilanz nach Handelsplan. Die heute geänderte Holder-Grenze (1.000) ist durch die Rug-Raten über
alle Coins begründet, steht aber genauso unter Beobachtung.

## 9. Fahrplan zur Profitabilität

**Wie viele Trades braucht ein Beweis?** Ein einzelner Trade schwankt um rund 29 % (Standardabweichung, v5
live-nah). Um einen Vorteil von +3 % pro Trade mit 95 % Sicherheit nachzuweisen, braucht es rund 370 Trades, für
+5 % rund 130. v5 liefert bei Dauerbetrieb etwa 20 Kaufsignale am Tag. Ein belastbares Urteil braucht also
**1–3 Wochen** echter Signale, nicht ein paar Stunden. Auch mit einer lockereren Regel (18 erste Signale) trennte
kein Merkmal gute von schlechten Trades zuverlässig: Was auf den Phasen 1–4 gut aussah, kippte auf 5–6.

**Der Plan:**

1. **Messen statt raten:** Server dauerhaft laufen lassen. Die Bilanz nach Handelsplan und die Tagesbilanz um
   21 Uhr zeigen für jedes echte Kaufsignal, was der Plan mit Gebühr gebracht hätte. Nach 2–3 Wochen
   (300+ Signale) gibt es ein ehrliches Urteil. Die Auswertung vergleicht jede Regel zusätzlich mit dem Zufall zur
   selben Zeit; das nimmt die Marktlage heraus und zeigt schneller, ob die Auswahl überhaupt etwas taugt.
   Kaufsignale, deren Kursverlauf eine Lücke hat, zählen nicht, werden aber offen genannt.
2. **Neue Informationen sammeln:** Der Wallet-Radar baut sein Gedächtnis auf (welche Wallets kaufen früh in
   später steigende Coins), der News-Radar schreibt die Themen mit. Beide werden in den Auswertungen erst nach ein
   paar Tagen aussagekräftig. Die bisherigen Merkmale sagen nur die Stärke einer Bewegung voraus, nicht die
   Richtung. Ein Vorteil muss also aus neuen Daten kommen, am ehesten aus dem Verhalten der Käufer.
3. **Kosten im Blick behalten:** Bei 15 € fressen Fomo und die Börse rund 5 % pro Trade. Jeder Prozentpunkt weniger Kosten zählt
   so viel wie ein Prozentpunkt mehr Vorteil. Coins mit Token-Steuer sind deshalb raus.
4. **Die eigene Ausführung messen:** Das Trade-Tagebuch zeigt, ob du wirklich in 60 s kaufst und was nach allen
   Kosten bei dir ankommt. Liegt dein Ergebnis klar unter der Bilanz nach Plan, liegt es an der Ausführung, nicht an
   den Signalen.
5. **Risiko klein halten – lieber 5 € als 15 €:** Simulation von 370 Trades mit 100 € Budget und der gemessenen
   Streuung (rund 27 % je Trade): Bei 15 € Einsatz ist das Budget vor dem Nachweis aufgebraucht in 91 % der Fälle,
   wenn der wahre Vorteil −3 % je Trade beträgt (so etwa lag er auf den neuen Daten), und selbst bei einem Vorteil
   von 0 % in 27 % der Fälle – nur durch die Schwankung. Mit 5 € Einsatz sind es 9 % bzw. 0 %; die Fomo-Gebühr ist
   bei 5 € prozentual gleich hoch. Empfehlung: bis die Bilanz „Vorteil nachgewiesen“ zeigt, nur beobachten oder
   höchstens 5 € pro Trade. Erst danach den Einsatz erhöhen (`trade_plan.stake_eur`). Rug-Filter (FLAT,
   Holder ≥ 1.000) und schnelle Ausstiegsmeldungen begrenzen die großen Verluste.
6. **Nicht mehr nachschärfen auf wenigen Trades:** Neue Schwellen erst, wenn sie sich auf neuen Daten mit
   genügend Trades bestätigen.

## 10. Offene Fragen

- **Wallet-Daten:** Gleichblock-Verkäufe und gleich große Verkäufe waren bei den Rugs vom 3.12. deutlich zu sehen,
  kamen in Phase 6 aber genauso bei Coins ohne Rug vor (siehe Abschnitt 5). Als Frühwarnung taugen sie bisher nicht.
  Mit mehr Rugs in den Lerndaten lohnt ein zweiter Blick.
- **Smart Money:** Der Wallet-Radar braucht Tage, bis er genug Wallets bewertet hat. In Phase 6 gab es im Testteil
  erst 2 Beobachtungen mit Smart-Money-Käufen (1 Coin), keine Aussage möglich. In Phase 7 (live, mit dem Gedächtnis
  aus Phase 6) liefen Coins nach Smart-Money-Käufen in den nächsten 10 Minuten im Schnitt −0,2 % statt −3,2 %
  (12 Messpunkte, 5 Coins; Spanne des Unterschieds −8,0 bis +11,6 Prozentpunkte). Zwischendurch sah es nach
  +8 Punkten aus, mit jedem neuen Messpunkt schrumpfte der Vorsprung; ganz Phase 6 zeigte sogar in die andere
  Richtung (−4,8 % gegen −0,6 %), Phase 8 wieder in die erwartete (+1,5 % gegen −2,8 %, nur 5 Messpunkte bei
  3 Coins). Phase 9 (Gedächtnis aus Phase 6–8): +1,6 % gegen −2,0 % (31 Messpunkte, 9 Coins, Spanne des Unterschieds
  −1,6 bis +8,8 Punkte) – drei von vier Phasen zeigen in dieselbe Richtung, belegt ist es noch nicht. Damit das Gedächtnis über Tage wachsen kann,
  verdrängen neue Wallets seit dem Abend keine bewerteten mehr (Abschnitt 6).
- **Börsen-Listings** (Binance, Upbit) sind die greifbarsten Aufmerksamkeits-Ereignisse für Memecoins: MOODENG stieg
  nach der Binance-Futures-Meldung binnen Minuten um über 100 %
  ([Crypto Briefing](https://cryptobriefing.com/moo-deng-jumps-binance-futures-listing)), PONKE gab +12 % aber gleich
  wieder ab ([BeInCrypto](https://beincrypto.com/ponke-binance-listing-price-impact)), und eine Auswertung von 127
  Listings fand für Käufe am ersten Handelstag im Schnitt −70 % (Four Pillars, nur über
  [MEXC News](https://www.mexc.com/news/908357) gefunden). Eine Studie im Minutentakt gibt es nicht, die
  Börsen-Schnittstellen waren von der Testumgebung aus gesperrt. Nicht gebaut; ein Kandidat für später, mit eigenen
  Messungen.
- **Marktlage:** Über alle sechs Phasen (erste Beobachtung je Coin, 30 min halten) wurden bei fallendem Meme-Markt
  (Median unter −2 %/h) 42 von 95 Coins binnen 30 min ausgeräumt, im Schnitt −48 %; bei −2 bis 0 %/h −14 %, bei
  0 bis +2 %/h −19 %, über +2 %/h −10 % (29 Coins, 2 Rugs). Die rote Marktampel, die dann alle Kaufsignale sperrt,
  ist damit einer der wertvollsten Filter; die App nennt diese Zahl jetzt in der Warnung.
  Auf breiter Basis (239 passende Einstiege, Solana) lagen Einstiege bei fallendem Meme-Markt
  (Median unter −2 %/h) nach 10 min im Schnitt bei −7,2 % (17 Einstiege), bei stark steigendem Markt (über +2 %/h)
  bei +6,6 % (8 Einstiege), dazwischen um null. Das stützt die Marktampel (rot = kein Kaufsignal). Ob sich ein
  strengerer Filter lohnt, zeigen erst mehr Daten – stark steigende Märkte waren an diesen zwei Tagen selten.
  Relative Stärke (Coin steigt stärker als der Markt) zeigte keinen Zusammenhang.
- **Was die Rug-Ampel in Euro bringt (Backtest 4.12. spät):** Breite Basis aller Coins, die man in der App sehen
  kann (tief geprüft, ab 15 min Alter und 10.000 $ Liquidität, je Coin ein Einstieg pro 30 min, 559 Einstiege aus
  7 Phasen), Plan-Ausstieg und alle Kosten bei 15 €. Mit 10 Minuten Haltezeit liegen alle Ampelstufen gleich
  schlecht, rund −1 € je Trade (hoch −6,8 %, mittel −7,2 %, niedrig −6,6 %), denn ein Rug traf in den ersten
  10 Minuten nur 0,4 % der Einstiege. „Niedrig“ hatte aber viel seltener einen Verlust über 20 % (7 % der Trades
  statt 16–25 %). Wer 30 Minuten hält, erwischt in 4,3 % der Fälle einen Rug – bei Ampel „hoch“ in 6,5 %, bei
  „niedrig“ in keinem. Die 10-Minuten-Regel ist damit selbst der stärkste Rug-Schutz; die Ampel zählt vor allem für
  alle, die länger halten. Bei roter Marktampel lag der 10-Minuten-Trade bei −9,9 % statt −6,8 % (nur am 3.12.
  gemessen, am 4.12. gab es keine rote Phase). Die Prüfung auf Datenlücken verwirft Rug-Coins dabei nicht häufiger
  als andere (6–7 % nicht wertbar).
- **Tageszeit:** Der Abend des 3.12. (17:30–20:00 UTC) war mit Abstand am schlechtesten (9 % Rugs gegenüber
  0–4 %). Der Abend des 4.12. (Phase 7) bestätigte das nicht: Die breite sichere Basis lag bei −3,6 % je Trade nach
  Kosten (am Abend des 3.12. −6,5 %, am Morgen des 4.12. −7,9 %), unter den tief geprüften Coins wurden 12,5 % binnen
  30 min ausgeräumt (3.12. abends 23,9 %, 4.12. morgens 26,9 %). Der späte Abend (Phase 8, 21:49–23:53 Uhr) sah
  ähnlich aus wie Phase 7 (−3,3 % je Trade, 10 % Rugs). Kein Abendmuster; die Marktlage zählt mehr als die Uhrzeit.
- **Datenmenge:** 10 Stunden an einem Tag sind wenig. Jede Regel hier kann sich mit mehr Daten noch ändern.

## 11. Signal-Gruppen, Calls und KOL-Wallets (Recherche 6.12.)

Frage: Gibt es Telegram-Gruppen oder Discord-Server profitabler Trader, deren Memecoin-Signale („Calls“) man nutzen
oder von denen der Bot lernen kann? Ergebnis der Recherche (öffentliche Quellen, keine eigene Messung):

- **Belegte Erfolgsbilanzen fehlen.** Die gängigen „Beste Gruppen 2026“-Listen sind Werbung ohne Methode; die
  Gewinnquoten großer Server (z. B. „The Alpha Club“, rund 18.000 Mitglieder, oder „MemeCoinSignals“) stammen von den
  Gruppen selbst ([Discord](https://discord.com/servers/the-alpha-club-1209647535472513134),
  [Coinspot-Liste](https://coinspot.io/en/cryptocurrencies/memecoins/best-solana-meme-coin-telegram-groups/)).
  Mitgliederzahlen lassen sich kaufen. Eine unabhängige Studie zur Rendite von Signal-Abonnenten gibt es nicht.
- **Was gemessen wurde, spricht gegen das Folgen:** Nach Krypto-Tweets von Influencern im Schnitt +1,8 % am ersten
  Tag, dann −2,2 % nach 10 und −6,5 % nach 30 Tagen, −19 % nach drei Monaten; am schlechtesten bei selbst ernannten
  Experten mit vielen Followern ([Harvard Business School](https://hbswk.hbs.edu/item/when-celebrity-crypto-influencers-rake-in-cash-investors-lose-big),
  [Indiana University](https://blog.kelley.iu.edu/?p=4898)). Von 1.567 Memecoins, die 377 Influencer bewarben, gelten
  rund zwei Drittel als tot; bei Accounts über 200.000 Follower lagen 89 % nach drei Monaten im Minus, bezahlt wurden
  im Schnitt 399 $ je Tweet ([Benzinga zum CoinWire-Bericht](https://benzinga.com/z/42169183)).
- **„Top-Wallets“ sind oft nicht kopierbar:** Bitquery prüfte 3.170 Positionen mit je mindestens 100.000 $ Gewinn auf
  Pump.fun (752,5 Mio. $, Okt. 2025–Aug. 2026): Nur 26 % der Gewinne bestanden normale Handels-Checks; 51 % stammten
  von Wallets, die übertragene Tokens verkauften, also nie selbst gekauft hatten
  ([CryptoSlate](https://cryptoslate.com/pump-funs-biggest-winners-may-be-impossible-to-copy-as-752-million-study-exposes-hidden-trading-gap/)).
  Bots nutzen naive Copy-Trader gezielt aus ([arXiv 2601.08641](https://arxiv.org/html/2601.08641v2)).
- **Pump-and-Dump über Telegram ist gut belegt:** rund 100 organisierte Kanäle mit im Schnitt 2 Pumps pro Tag
  (2018, [arXiv 1811.10109](https://arxiv.org/pdf/1811.10109)), 2.469 Pumps auf Telegram und 952 auf Discord in sechs
  Monaten ([NSF](https://par.nsf.gov/servlets/purl/10098691)).
- **Werkzeuge statt Gruppen:** KOL-Tracker zeigen die Käufe bekannter Wallets on-chain: Kolscan (2025 von Pump.fun
  übernommen, [Kalkine](https://kalkinemedia.com/education/guides/kolscan-how-solanas-smart-money-gets-ranked)),
  GMGN mit Telegram-Bot ([Datawallet](https://www.datawallet.com/crypto/gmgn-explained); 1 % Gebühr je Trade),
  Solana Tracker und MadeOnSol mit KOL-Ranglisten per API (MadeOnSol kostenlos 200 Abfragen/Tag,
  [Preise](https://madeonsol.com/pricing)). Caller-Ranglisten (TraderRanker, Corvus, Sect Bot) messen Calls, aber mit
  eigener Definition von „Gewinn“.
- **Grok:** Einen offiziellen Grok-Signalkanal gibt es nicht. Grok kann Stimmungen auf X auswerten, xAI empfiehlt
  selbst, die Signale vorher zu testen ([Cointelegraph](https://cointelegraph.com/news/grok-4-to-predict-altcoin-pumps-early));
  der „GrokCoin“, den Grok nach Suggestivfragen „vorschlug“, kauften vor allem Sniper zuerst
  ([ForkLog](https://forklog.com/en/elon-musks-ai-bot-grok-promotes-memecoin-named-after-itself/)).

**Wie man einen Caller fair bewertet** (deckt sich mit unseren Messungen): Einstieg zum Kurs bei der öffentlichen
Meldung plus der eigenen Verzögerung, nicht zum Einstieg des Callers (der kauft vorher); vollständige Call-Liste ohne
gelöschte Verlierer; Profit-Faktor (Summe Gewinne / Summe Verluste) statt Gewinnquote, denn 80 % Gewinnquote mit
Profit-Faktor 0,9 verliert Geld ([MadeOnSol](https://madeonsol.com/blog/how-to-evaluate-solana-signal-callers-win-rate-roi));
Gebühren wie bei Fomo abziehen. Genau so rechnet die Bilanz des Bots (Minutenkurse der Blockchain, Kauf 60 s nach
der Meldung, alle Kosten). Unser eigener Smart-Money-Radar zeigte bisher in drei von vier Phasen in die richtige
Richtung, belegt ist auch er nicht.

**Folgerung:** Keine Gruppe ungeprüft übernehmen und für keine VIP-Gruppe bezahlen. Sinnvoll wäre ein „Caller-Check“:
Calls einer öffentlichen Gruppe mitschreiben und mit derselben Methode wie die Bilanz bewerten, bevor man ihnen folgt.

**Drei Kanäle nachgerechnet (6.12.).** Öffentliche Telegram-Kanäle, jeder Call mit den Minutenkursen der Blockchain
nachgerechnet: Kauf 60 s nach dem Post zum echten Kurs, Kosten wie bei Fomo mit 15 €, nur der erste Post je Coin zählt.

| Kanal | Art | Calls | Plan 10 min | 1 h halten | 24 h halten | Hoch binnen 24 h |
|---|---|---|---|---|---|---|
| Solana Early Trending (@solearlytrending, 102.000 Abonnenten) | Automatischer Trend-Alarm eines Sniper-Bot-Anbieters | 188 (48 h) | Ø −17 % | Median −57 %, 65 von 151 nach 1 h ohne Handel | Ø −65 %, Median −100 %, 5 von 188 im Plus | Median 1,9x; 17 von 88 ≥ 5x, max. 97x |
| MEME CALLS - SOL (@SolanaScanner, 13.000) | Caller mit Premium-Kanal | 16 (Sept.–Nov.) | Ø −18 %, 1 von 16 im Plus | Ø +23 % (Spanne −15 bis +65), Median −1 % | Ø −38 %, 6 von 16 ≤ −80 % | Median 2,0x, nie ≥ 5x |
| Signal calls (@SIGNALCALLS, 35.000) | VIP-Werbekanal, meist nur Ticker | 5 mit Adresse (7 Tage) | Ø −19 %, 0 von 5 im Plus | Ø −5 % | – | – |

- **Keine Verkaufsregel rettet den Trend-Kanal:** Ziel 2x mit oder ohne Stop −24 bis −25 %, Ziel 3x −38 %, Ziel 5x −45 bis
  −52 %, Ziel +50 % mit Stop −30 % in 1 h −18 %, unser Plan −17 % (alle Spannen klar unter null). Er bewarb 44 % seiner
  Calls später mit „is up 2X“-Posts (gemessen ab seinem eigenen Signalkurs), die übrigen 56 % erwähnte er nie wieder.
- **MEME CALLS - SOL:** Mit „bei 2x verkaufen, ohne Stop“ etwa ±0 (+4 %, Spanne −34 bis +45 %) – bei 16 Calls kein
  Beleg. Die beworbenen „4,5x“, „6x“ und „10x“ beziehen sich auf den Einstieg im bezahlten Premium-Kanal, der vor dem
  öffentlichen Post kauft.
- **Signal calls:** Behauptungen wie „ANOTHER 66X FOR VIP“ oder „77x“ gelten ab einem VIP-Einstieg; öffentlich
  nachprüfbar waren nur 5 Calls mit Adresse, alle mit dem Plan im Minus.
- **Muster bei allen drei:** Die Gewinne entstehen bei denen, die vor dem öffentlichen Post kaufen (Premium, VIP, eigener
  Sniper-Bot). Wer der öffentlichen Meldung folgt, kauft in die Bewegung hinein, die die anderen verkaufen.
- **Live beobachtet (6.12., 9:20–11:05 Uhr):** 8 neue Calls im Trend-Kanal, mit dem Plan im Schnitt rund +29 %, 6 von 8
  im Plus; nach 1 Stunde aber teils −75 bis −100 % (ELFONT, QI). Ein einzelner Call in „Signal calls“ (FOLD, gepostet
  nachdem der Trend-Kanal ihn schon mit „7,6X“ beworben hatte) lag mit dem Plan bei −22 %. Zwei gute Stunden ändern
  nichts an den 188 Calls davor (−17 %); genau solche Fenster landen als Screenshots in der Werbung.

**Was die Calls für den Bot bedeuten (7.12.).** Der Trend-Kanal veröffentlicht zu jedem Call die Kennzahlen eines
Scanners (Alter, Market Cap, Liquidität, Fake-Volumen, Holder, Bundles, Sniper, die ersten 20 Käufer, Anteil und
Verkäufe des Entwicklers). 471 Calls vom 4. bis 7.12. wurden mit diesen Kennzahlen und den Minutenkursen der
Blockchain ausgewertet (Plan Ø −15,5 %, nach 10 min halten −17,7 %, nach 1 h −33 %):

- **Keine Kennzahl sagt den 10-Minuten-Trade voraus** (alle Rangkorrelationen unter 0,12, in beiden Hälften der
  Daten). Für die erste Stunde warnen am deutlichsten: hoher Bundle-Anteil des Entwicklers (−0,31), viele Holder je
  1.000 $ Market Cap (−0,30, aufgeblähte Holderzahl), rote Sicherheitsampel des Kanals (−0,24). Das hilft beim
  längeren Halten, nicht beim 10-Minuten-Plan.
- **Die Notbremse schützt bei so jungen Coins nicht:** Ausgelöst lag der Verkauf im Schnitt bei −63 % statt −25 %
  (Kurssprünge zwischen Meldung und Verkauf). Bei den älteren, liquideren Coins des Bots ist das deutlich milder.
- **Der Bot sortiert diese Coins schon aus:** Er sah rund 60 % der Trend-Calls selbst, oft vor dem Call, aber keiner
  erfüllte die Kaufregel v5 (meist zu jung, zu wenig Liquidität oder Holder). Das ist richtig so.
- **Bundles als Warnzeichen übertragen sich nicht:** Auf den Bot-Daten (361 Einstiege, Phase 1–9) liefen Coins mit
  höherem Insider-/Bundle-Anteil laut RugCheck im 10-Minuten-Fenster eher besser (oberes Drittel −3,3 % gegen −14,8 %).
  Kein neuer Filter.
- **Tageszeit:** Calls zwischen 8 und 16 Uhr UTC (9–17 Uhr bei uns) lagen bei −4 bis −8 %, sonst bei −15 bis −21 %.
  Ob das auch für die Bot-Signale gilt, zeigt Phase 10 (läuft über alle Tageszeiten).
- **Marktthermometer aus dem Kanal:** Liefen die Calls der letzten 3 Stunden schlecht, waren auch die Bot-Einstiege
  schlechter (Rangkorrelation 0,24, nur Phase 6–9). Wird auf Phase 10 geprüft, bevor daraus ein Filter wird.

**Live-Beobachtung über drei Tage (6.12. 08:00 – 9.12. 12:15 UTC, 76 h, 14 Läufe).** Alle Posts der drei Kanäle
mitgeschrieben, jeder Call wie oben nachgerechnet (Kauf 60 s nach dem Post, Minutenkurse der Blockchain, Fomo-Kosten bei
15 €), und bei jedem Lauf geprüft, ob alte Posts verschwunden sind.

| Kanal | Calls | Plan 10 min | 1 h halten | 24 h halten | Hoch binnen 24 h | gelöscht |
|---|---|---|---|---|---|---|
| Solana Early Trending | 485 (475 bewertet) | Ø −11,4 %, Median −10,2 %, 175 im Plus (37 %), Profit-Faktor 0,56 | Ø −37 %, Median −82 %; 202 nach 1 h ohne Handel oder tot | Ø −59 %, Median −100 %, 21 von 309 im Plus, Profit-Faktor 0,24 | Median 1,9x; ≥ 2x 147 von 304, ≥ 5x 50, ≥ 10x 32, max. 122x | 0 |
| MEME CALLS - SOL | 1 | – (Pool nicht automatisch gefunden) | – | – | – | 0 |
| Signal calls | 4 mit Adresse (3 bewertet) | Ø −10,7 %, 0 von 3 im Plus | Ø −18 % | Ø −40 % (2) | 1,2x | 0 |

- **Vergleich mit dem 6.12.:** Der Trend-Kanal liegt mit dem Plan etwas weniger tief (−11,4 % statt −17 %), beim
  Halten genauso schlecht (24 h Median −100 %, 7 % im Plus statt 3 %). Die Tage schwanken stark: 6.12. −0,5 %,
  7.12. −19,9 %, 8.12. −13,2 %, 9.12. (bis Mittag) −3,1 %. Auch der beste Tag war nach Kosten nicht im Plus.
- **Tageszeit (nur Kanal-Calls):** 8–16 Uhr UTC Plan Ø −6,8 % (141 Calls) gegen −13,3 % in der übrigen Zeit; nach
  24 h −47 % gegen −65 %. Bestätigt die Beobachtung vom 7.12., gilt aber nicht für die Bot-Signale (Phase 10: zufällige
  sichere Coins in jeder Stunde im Minus, tagsüber eher schlechter).
- **MEME CALLS - SOL** postete in 76 Stunden einen einzigen öffentlichen Call (9.12. 07:47 UTC): „Called $FOREFork in
  my premium at 126k, current Mc at 280k“. Öffentlich kam der Call also erst nach einer Verdopplung. Nachgerechnet
  (Kauf 60 s nach dem Post): nach 10 min −26 % (Tief −38 %, die Notbremse hätte gegriffen), nach 1 h −50 %, gut vier
  Stunden später −70 %.
- **Signal calls:** 4 Posts mit Adresse in drei Tagen (FOLD, MEME, WEIRDCORE, einer ohne handelbaren Pool), alle im
  Minus – wie am 6.12. (5 Calls, Ø −19 %).
- **Gelöschte Posts: keine**, in keinem der drei Kanäle. Verlierer werden nicht gelöscht, sondern einfach nicht wieder
  erwähnt; beworben werden nur die Gewinner (beim Trend-Kanal „is up 2X“ ab dem eigenen Signalkurs, bei den anderen
  der Einstieg im bezahlten Kanal).
- **Folgerung (endgültig):** Öffentlichen Calls zu folgen verliert Geld – mit unserem Plan rund 11 % je Trade, beim
  Halten deutlich mehr. Dass jeder sechste Coin binnen 24 h einmal ≥ 5x erreicht, hilft nicht, weil man vorher nicht
  weiß, welcher, und der typische Call nach 24 h wertlos ist. Kein Kanal taugt als Signalquelle; der Bot sortiert diese
  Coins zu Recht aus. Die Beobachtung ist beendet.

## 12. Verbesserungssuche 7.–9.12.: was getestet wurde, was eingebaut ist, was es bringt

Grundsatz: Eingebaut wird nur, was sich auf Daten bewährt, die bei der Auswahl noch nicht bekannt waren. Deshalb
wurden die Kandidaten am 7.12. vor Phase 10 festgelegt und werden erst auf Phase 10 (7.–9.12., durchgehend über alle
Tageszeiten) entschieden. Alle Zahlen: Minutenkurse der Blockchain, Kauf 60 s nach dem Signal, Meldungen mit dem
Verzug von DexScreener, Verkauf 30 s nach der Meldung, Fomo-Kosten bei 15 €.

| Idee | Was sie macht | Gemessen (Phase 1–9) | Entscheidung |
|---|---|---|---|
| Andere Ausstiege (früher raus, nachgezogener Stopp, Gewinn absichern, Ziel +20/+30/+80 %, 5/7/15 min) | Andere Verkaufsregel statt Plan | v5 (26 Signale): keine Variante sicher besser, 15 min +1,2 PP (−1,8 bis +4,7), alles andere ±0 oder schlechter | **Plan bleibt** (+50 %, −25 %, 10 min) |
| „Nach 3 min unter −8 % raus“ | Verluste früh kappen | alle Regel-Signale +1,7 PP (+0,4 bis +3,2), bei v5 ±0, zufällige sichere Coins −0,5; Phase 10 gesamt: v5 −0,1 PP (−0,6..+0,4), alle Regel-Signale +0,3 PP (−0,5..+1,2) | **nicht eingebaut** (bringt auf Phase 10 nichts) |
| Engere Stopps (−15 %, −10 %), Stopp auf 0 ab +10 %, nachgezogener Stopp | Verluste begrenzen | Phase 10, v5 (62 Trades): −0,4 / −0,2 / +0,1 / −1,4 PP. Die Verluste entstehen langsam über die 10 min (die meisten Verlierer enden beim Zeitausstieg bei −5 bis −25 %), ein Stopp greift selten; wenn doch, rutscht er durch Meldeverzug und Verkaufszeit durch (XStrategy: Stopp −25 %, verkauft bei −33,5 %) | Plan bleibt |
| Nur 3 min halten (statt 10) | Weniger vom typischen Abwärtstrend nach dem Signal mitnehmen | v5: 3.12. −4,8 PP (7 Tr.), 4./5.12. −1,7 PP (19), Phase 10 +4,1 PP (+1,0..+7,3; 33 Tr., Ø −11,1 % → −7,0 %, Trades unter −10 %: 17 → 7); alle Regel-Signale in allen drei Zeiträumen besser (+2,6 / +4,0 / +4,3 PP). Nachteil: +50 % wird in 3 min kaum erreicht, am 3.12. kostete es die Gewinner | nachträglich gefunden → am 8.12. 08:20 UTC festgelegt; auf den Signalen danach (28 v5-Trades) **−3,6 PP** (−12,2..+2,8), alle Regel-Signale +1,4 PP (−2,2..+5,1) → **nicht übernommen**, Plan bleibt |
| Pechsträhnen-Pause | Kein Kauf, wenn die letzten 3 abgeschlossenen v5-Signale im Schnitt unter −5 % lagen | v5 in Euro (15 € je Trade): 3.12. gleich (+6,9 €), 4./5.12. −5,8 → −10,2 €, Phase 10 −54,8 → −17,1 €. Ø je Trade bleibt gleich: macht Trades nicht besser, nur weniger in schlechten Phasen (Risikobremse) | nachträglich gefunden → auf den Signalen danach: 28 v5-Signale −14,97 €, mit Pause 13 Trades −11,77 €, Ø je Trade schlechter (−6,0 % statt −3,6 %) → **nicht übernommen** (3 € Unterschied sind Zufall) |
| Ausstiegsmeldung ohne 45 s Verzug | Schnellere Kursquelle für die Meldungen | v5 −0,4 PP (−2,1 bis +1,0) | nicht nötig |
| Bundles-/Insider-Filter (aus dem Trend-Kanal) | Coins mit hohem Bundle-Anteil meiden | Bot-Coins mit mehr Insidern liefen eher besser | nicht eingebaut |
| Markt-Thermometer (eigene Coins) | Keine Signale, wenn die zuletzt geprüften Coins nach 10 min im Schnitt unter −3 % lagen | 3.12.: −18,0 % gegen −8,2 %; 4./5.12.: kein Unterschied (−7,2 % gegen −8,2 %) | Phase 10: −8,1 % gegen v5 −7,5 % → **nicht übernommen** |
| Smart Money als Bedingung | v5 nur mit Smart-Money-Kauf im selben Scan | Phase 7–9: 7 Trades Ø −3,8 % (v5: −2,0 %) | Phase 10: +0,8 % gegen v5 −7,5 %, aber gegen die Richtung von 4./5.12. und von einem Trade (+122 %) getragen → **nicht übernommen, bleibt Kandidat** (siehe unten) |
| Wiederholte Signale | v5 nur, wenn der Coin die Regel schon 2–24 h vorher erfüllte | erstes Signal Ø −1,3 % (17), Wiederholung +3,3 % (9) | Phase 10: −10,4 % gegen v5 −7,5 % → **nicht übernommen** |
| Trend-Kanal als Marktthermometer | Keine Signale, wenn die Calls der letzten 3 h schlecht liefen | Rangkorrelation 0,24 mit den Bot-Einstiegen (Phase 6–9) | Phase 10: −0,09 (alle Regel-Signale, 166 Tr.), −0,23 (v5) – Zusammenhang umgedreht → **nicht übernommen** |
| Tageszeit | Nur 8–16 Uhr UTC handeln | Trend-Calls dann −4 bis −8 % statt −15 bis −21 %; Bot-Phasen zeigten bisher kein Muster | Phase 10: zufällige sichere Coins in jeder Stunde im Minus (−2,6 bis −11,2 %), 8–16 Uhr UTC eher schlechter (Ø ≈ −7,9 % gegen −6,2 %) → **nicht übernommen** |
| Schnellerer Scan | Push früher verschicken | Vom Abruf der Marktdaten bis zum Versand vergehen im Normalbetrieb nur 3,7 s (Median, 10 Runden), davon rund 3 s Wallet-Radar; Gewinn durch Umbau höchstens ~0,1 PP | nicht nötig |
| Frischere Kursquelle (GeckoTerminal statt DexScreener) | Signal früher auslösen | 11 aktive Pools, 20 min alle 30 s: DexScreener im Median 30 s hinter der Blockchain, GeckoTerminal 45 s | nicht frischer, kein Umbau |
| Bilanz: Ergebnis ohne Fomo-Gebühr | Die App zeigt unter „Nach Handelsplan“ zusätzlich, was die Signale vor der Fomo-Gebühr bringen (bei 15 €: 4 % je Trade für Kauf und Verkauf) | v5 auf den Daten vom 4./5.12.: −2,0 % nach allen Kosten, ohne Fomo-Gebühr +2,0 % | **eingebaut** (Anzeige, ändert keine Signale) |
| Obergrenze für den 5-min-Anstieg | Nicht direkt nach einem Kurssprung kaufen | v5 ab +10 % in 5 min: 3.12. +2,4 %, 4./5.12. +0,2 %, Phase 10 −12,4 % (je 3–4 Trades) – kein einheitliches Muster | nicht eingebaut |
| Günstigere Fomo-Gebühr | Weniger Kosten je Trade | Fomo (Solana): 5–47,50 USDC je Order 2 % je Seite, darüber pauschal 0,95 USDC; ein Empfehlungscode gibt nur bei Neuanmeldung 10 % Rabatt (2 % → 1,8 %, 0,4 PP je Trade) | kein Hebel bei 15 € Einsatz |
| Große Börse statt Fomo (Binance, Bybit, Kraken …) | Viel niedrigere Gebühren | Kosten je Trade ca. 0,2–0,8 % (Kauf + Verkauf) statt ~5 %. Aber die Coins des Bots sind dort nicht gelistet; die gelisteten Memecoins bewegen sich viel weniger: WIF, PEPE, TRUMP (Minutenkerzen ihres größten Pools, 8.12., je 1–2 Tage) typisch 0,4–0,5 % in 10 min, 95 % der Fenster unter 1,2–2 %, +5 % binnen 10 min nur bei WIF in 0,3 % der Fenster, +50 % nie. v5-Coins (59 Signale): typisch 7,2 %, Hoch ≥ +5 % in 54 %, ≥ +50 % in 3,4 % | Plan (+50 %/10 min) passt dort nicht; bräuchte eigene Signale und einen eigenen Plan (Stunden statt Minuten), neu zu testen |
| „Insider“ nutzen (Frage 8.12.) | Echtes Insider-Wissen (nicht öffentliche Infos, Pump-Gruppen, vor Calls kaufen): kommt nicht in Frage – je nach Fall strafbar, und man ist dabei meist der Käufer, an den die Insider verkaufen (Kanäle: 24 h Ø −55 %). Erlaubt ist nur, öffentliche Blockchain-Daten zu lesen: (a) Wallet-Radar folgt Wallets mit guter Trefferquote („Smart Money“), (b) rugcheck-Insider-/Bundle-Netzwerke ≥ 20 % = ⛔ | Radar nach 4 Tagen: 49.772 Wallets, 1.576 bewertbar, 363 „Smart“. v5 mit Smart-Money-Kauf: 4./5.12. 4 Tr. Ø −3,3 %, P10 5 Tr. Ø −8,3 % (1 im Plus) gegen v5 ohne −11,6 %. Insider-Anteil bei v5-Signalen: 0 % → P10 Ø −12,1 % (17 Tr.), 5–20 % → −6,7 % (4 Tr.) – kein Hinweis, dass ein strengerer Insider-Filter hilft. Grenzen: Insider kaufen im ersten Block, wir sehen Käufe 30–60 s später und kaufen weitere 60 s danach; bekannte Smart-Wallets werden von vielen Bots kopiert | ⛔-Filter bleibt. v5+SM? und „Smart Money allein“ (am 8.12. 15:56 UTC vorab festgelegt): Ergebnis siehe unten |
| Schneller kaufen / automatisch über eigene Wallet (Schätzung 9.12., nachträglich) | Kauf 15 s oder 5 s statt 60 s nach dem Signal, Ausstieg direkt nach Blockchain-Kurs; zusätzlich ohne Fomo-Gebühr (eigene Wallet über Jupiter, 0,1 % je Seite) | Phase 10, v5 (62 Tr.): heute −7,2 %, Kauf nach 15 s −8,8 %, automatisch mit Fomo-Gebühr −8,1 %, automatisch ohne Fomo-Gebühr −4,3 % (−7,9..−0,3). v5+SM (23 Tr.): +0,8 / −1,9 / −0,3 / +3,5 % (−3,3..+11,0); 4./5.12. −3,8 / −5,7 / −5,3 / −1,5 %. Tempo allein bringt nichts: Das Signal kommt aus DexScreener-Daten, die ~30 s hinter der Blockchain liegen – die Bewegung ist schon gelaufen. Nur die Gebühr ist ein Hebel (~4 PP) | kein Umbau: macht v5 nicht positiv; automatischer Handel mit eigener Wallet erst, wenn eine Regel vor Kosten belegt im Plus ist |
| Direkter Link zum Coin in Fomo | Push öffnet den Coin in Fomo | Linkformat von Fomo nicht dokumentiert und nicht prüfbar | nicht gebaut; „Adresse kopieren“ bleibt |

### Ergebnis Phase 10 (7.12. 09:20 – 9.12. 09:56 UTC, 48,5 h über alle Tageszeiten)

Neun Kandidaten waren vorab festgelegt (#1–#6 am 7.12. vor Phase 10, #7–#9 während Phase 10, entschieden nur auf den
Signalen danach). Regel: übernommen wird nur, was auf den neuen Daten besser als v5 ist und in dieselbe Richtung wie
vorher zeigt. Zahlen nach allen Kosten (Fomo-Gebühr, Pool-Gebühr, Slippage, Token-Steuer), Pushs 1× je Coin / 2 h.

| # | Kandidat | Phase 10 | Entscheidung |
|---|---|---|---|
| – | **v5 (Kaufregel im Bot)** | 62 Trades, Ø −7,5 % (−12,0..−2,0), 13 im Plus; 100 € Startkapital, 15 € je Trade, max. 4 Positionen → **34,62 €** | bleibt Kaufregel |
| 1 | v5+SM? (nur mit Smart-Money-Kauf) | 23 Trades, Ø **+0,8 %** (−9,4..+14,2), 9 im Plus, 100 € → 102,59 €. Ohne den besten Trade (RUMORS +122 %) Ø −4,8 %. Erste 16 Trades Ø ≈ −7 %, letzte 7 (ab 8.12. 15:56) Ø +18,9 %. 4./5.12.: −3,8 % gegen v5 −2,0 % | nicht übernommen (Richtung vorher anders, ein Ausreißer trägt das Plus); **bleibt der einzige Kandidat, der weiter beobachtet werden sollte** – der Radar lernt mit jedem Tag dazu |
| 2 | v5+Thermo? | Ø −8,1 % (56 Tr.) | nicht übernommen |
| 3 | v6? | Ø −7,1 % (67 Tr.); 3.12. und 4./5.12. schlechter als v5 | nicht übernommen |
| 4 | Trend-Kanal als Thermometer | Rangkorrelation −0,09 / −0,23 statt +0,24 | nicht übernommen |
| 5 | nach 3 min unter −8 % raus | v5 −0,1 PP | nicht übernommen |
| 6 | v5-Wdh? | Ø −10,4 % (28 Tr.) | nicht übernommen |
| 7 | nur 3 min halten | v5 −3,6 PP (28 Tr. nach Festlegung) | nicht übernommen |
| 8 | Pechsträhnen-Pause | v5 −14,97 € → −11,77 €, Trades im Schnitt schlechter | nicht übernommen |
| 9 | Smart Money allein (ohne v5-Schwellen) | 48 Trades, Ø −9,4 % (−15,1..−3,3), 11 im Plus; v5 im selben Zeitraum −3,6 %, zufällige sichere Coins −6,2 % | nicht übernommen |

**Vergleich mit dem Zufall:** Zufällig gezogene sichere Coins (tief geprüft, ab 60 min alt, ab 25.000 $ Liquidität) lagen
in Phase 10 bei Ø −6,8 % (1.004 Einstiege), v5 im gleichen Modell bei −8,9 %. Die Kaufregel war in Phase 10 also nicht
besser als ein zufälliger sicherer Coin. Die Kosten allein machen bei 15 € rund −4 bis −5 % je Trade aus.

**Ehrliches Fazit nach drei Tagen:** Keine Regel ist belegt profitabel. v5 verliert auf den neuen Daten im Schnitt
7,5 % je Trade; der einzige Lichtblick (v5+SM?, ±0) beruht auf 23 Trades und einem Ausreißer. Mit echtem Geld nach den
Signalen zu handeln, ist deshalb nicht zu empfehlen. Was der Bot zuverlässig kann: Betrugs- und Rug-Risiken aussortieren
(unter den 62 v5-Trades von Phase 10 kein Rug, schlechtester Trade −34 %), Signale, Ausstiegsmeldungen und eine ehrliche Bilanz nach allen Kosten
liefern. Um ins Plus zu kommen, bräuchten die Signale vor Kosten mehr als +5 % je Trade; gemessen sind derzeit etwa −3 %.
Nächster sinnvoller Schritt: v5+SM? (und den lernenden Wallet-Radar) weitere Tage nur auf Papier laufen lassen und erst
handeln, wenn es auf neuen Daten über mindestens 50 Trades im Plus bleibt.
