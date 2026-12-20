---
tags: [strategie, fokus]
---
# Großhalter 20–90 %

Zurück zu [[00 Start]] · alle Spielarten in [[Strategien/Varianten]]

## Regel
- **Quelle:** frisch migrierte Coins („migriert“, vom Auto-Trader auf Papier gekauft).
- **Auswahl:** Der größte Halter (ohne Pool- und Kurvenkonten) hält beim Einstieg mehr als 20 % und höchstens 90 %.
  Gemessen von `holderlog.py` über Rugcheck. Ist der Bericht leer, wird über die Blockchain gemessen (RPC).
- **Ausstieg fest50:** alles bei +50 % verkaufen, Notbremse bei −25 %, spätestens nach 10 min raus.
- **Start:** 16.12.2026 7 Uhr deutscher Zeit. Bedingungen: ≥40 Trades, Ø > 0, untere Spanne > 0.
- Herkunft: Nachtrag 16.12. 04:40 UTC in `VORAB_PHASE11.md`. Nachträglich war die Stufe 50–90 % die einzige mit Plus.

## Ergebnis je Tag
<!-- AUTO:TAGE START -->
| Tag | Trades | Summe | Totalverluste | im Plus |
|---|---|---|---|---|
| Mi 16.12. | 76 | +193 € | 4 | 54 |
| Do 17.12. | 88 | +19 € | 9 | 51 |
| Fr 18.12. | 148 | +140 € | 17 | 98 |
| Sa 19.12. | 151 | -312 € | 22 | 79 |
| So 20.12. | 75 | -124 € | 12 | 39 |

_fest50, 15 € je Trade, ohne Fomo-Gebühr; der laufende Tag ist unvollständig._
<!-- AUTO:TAGE END -->

## Was wir über den Einbruch wissen (Analyse 20.12.)
- Die Verluste am 19./20.12. kommen von **Rugs** (−95 bis −100 %), nicht vom Stop-Loss. Der Fokus oder die anderen
  Strategien haben damit nichts zu tun.
- Das **Wochenende** erklärt einen Teil:
  - Trefferquote (+50 % erreicht): Mi–Fr 46/39/45 %, Sa/So 30/36 %.
  - Totalverluste: Mi–Fr 7/22/20 %, Sa/So 30/25 %.
  - Anteil Pump.Fun-Coins: ~30 % (18.12.) gegenüber 57–58 % am Wochenende.
  - Auch im ganzen Markt gab es am Wochenende mehr Totalverluste (30–31 % statt 26–28 %).
- Die **Tageszeit** erklärt auch viel:
  - Mi–Fr 8–20 Uhr: **+401 €**. Nachts war es auch unter der Woche schon leicht im Minus (ca. −50 €).
  - Wochenende 4–8 Uhr: −244 €.
- Das ist **nicht bewiesen**: Es gibt nur ein Wochenende in den Daten.
- Was wir besser hätten machen können:
  - Nicht nach 3 guten Tagen vertrauen.
  - Die Zusammensetzung beobachten (Pump.Fun-Anteil).
  - Nachts getrennt auswerten.
  - Der Vorsprung je Trade ist dünn; die Fomo-Gebühr frisst ihn zum großen Teil.
- Nicht filterbar: Rug-Wellen wie P(DOOM) am 20.12. früh. Das waren 6 Coins mit nicht gesperrtem Pool und 6–8k $
  Liquidität; der Preis war nach 20–120 s weg. Eine Sperre „Pool offen + Liquidität < 10k“ hätte über alle Tage mehr
  gekostet (+136 € entgangen), als sie gespart hätte.

## Nächster Prüfpunkt
- **Mo 21.12. ab 8 Uhr:** Die Variante „nur werktags 8–20 Uhr“ läuft.
- Montagabend gibt es das erste Bild, ob die Regel unter der Woche wieder trägt.
- Bis 23.12. lässt sich nur der Tageszeit-Teil prüfen; den Wochenend-Teil frühestens am 26./27.12.
