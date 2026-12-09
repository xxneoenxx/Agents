# Vorab festgelegt: Phase 11 und KOL-Wallet-Test (9.12.2026, ~17:40 UTC)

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
