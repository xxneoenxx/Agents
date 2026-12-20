---
tags: [erkenntnisse]
---
# Erkenntnisse (kurz, dauerhaft)

Zurück zu [[00 Start]] · Die lange Fassung bis Phase 10 steht in `memecoin-tracker/ERKENNTNISSE.md`.

## Markt und Coins
- **Honeypots verfälschen Papierzahlen** (14./15.12.): Die Fomo-Quellen sahen auf Papier stark aus (z. B. fomo
  +1.442 €). Mit Honeypot-Korrektur lagen sie deutlich im Minus (fomo −1.407 €). Seit 15.12. zählen nur die ehrlichen
  Zahlen (`ehrlich.py`). Eine Honeypot-Prüfung muss beim Einstieg passieren und die Konten prüfen, nicht nur den Coin.
  Die Freeze-Authority wird nach dem Einfrieren oft abgegeben.
- **Gesamtbild seit 10.12.:** Alle Quellen zusammen (jeder Coin einmal, ehrlich) liegen bei rund −9.400 €, mit
  Fomo-Gebühr bei −14.400 € (Papier, 15 € je Trade). Kein breiter Ansatz trägt.
- **Größter Halter als Merkmal** (Migriert, nachträglich angesehen):
  - bis 20 %: klar negativ (−13 % je Trade)
  - 50–90 %: als einzige Stufe im Plus (+8 %)
  - über 90 %: leicht negativ
- **Wochenende und Nacht** (20.12., nur ein Wochenende, also Hinweis und kein Beweis):
  - Am Wochenende mehr Pump.Fun-Coins und mehr Rugs.
  - Großhalter-Gewinne kamen fast nur werktags 8–20 Uhr zustande.
- **Rugcheck** liefert seit 17.12. für frische Coins oft erst nach Minuten Daten. Darum gibt es die Ersatzmessung über
  die Blockchain.

## Ausstieg
- **fest50** schlägt **nachziehen** bei den Großhalter-Coins klar.
- **Wal-Ausstieg** (verkaufen, wenn der größte Halter ≥ 20 % abgibt) ist auf denselben Trades etwas besser als fest50:
  - Großhalter allein: +112 € gegenüber +61 €
  - 20–90 %: −24 € gegenüber −109 €
- **Ausstieg nach LP** (nachziehen bei offener Liquidität) hat geschadet.

## Filter und Bremsen
- **Rug-Sperre** (Liquidität nicht gesperrt und ≥ 20k $) trifft echte Rugs (viele Totalverluste im Rug-Muster). Die
  Echt-Regel mit Rug-Sperre lag trotzdem im Minus.
- Eine Sperre **„Pool offen + Liquidität < 10k“** taugt nicht: Sie hätte über alle Tage +136 € gekostet.
- Die **Tages-Bremse −45 €** greift zu spät. Sie zählt nur geschlossene Trades, Rugs ohne Preis werden aber erst nach
  1 h als Verlust gebucht. Am 19.12. hat sie sogar geschadet (Stopp kurz vor der Erholung).
- **60 s warten vor dem Kauf** (B) bringt bisher nichts: −148 € gegenüber −134 € ohne Warten (seit 19.12. 20 Uhr).
- **Serien-Muster-Sperre** (A) sieht seit dem Start vielversprechend aus: −15 € gegenüber etwa −134 € für die
  Grundregel im selben Zeitraum. Sie ist aber noch nicht im Plus und noch kein Beweis.

## Gebühren
- Die Fomo-Gebühr kostet etwa 4 Prozentpunkte je Trade, mit Mindestgebühr bis 11. Bei Großhalter macht das aus
  −36 € auf Papier −353 €. Ein dünner Vorsprung reicht deshalb nicht.

## Technik
- Hintergrundprogramme ohne `timeout: 7200000` werden nach 30 min beendet (19.12.).
- Den Rückgabewert vor dem Protokollieren sichern, sonst steht wegen `$(date)` immer `rc=0` da.
