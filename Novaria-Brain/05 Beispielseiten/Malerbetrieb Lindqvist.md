---
type: referenz
tags: [novaria, beispiel, automatisierung, handwerk]
paket: ["[[Einzel-Automation]]", "[[Automations-Paket]]", "[[Individuelles Projekt]]"]
fiktiv: true
---
# Malerbetrieb Lindqvist · Beispiel für alle Automatisierungen

Der erfundene Malerbetrieb ist das durchgehende Beispiel für die Automatisierungs-Pakete. Alle Beispiele laufen im Browser nach – nichts wird gesendet.

## Anfrage-Demo
→ [[Demo – Anfrage-Automation Malerbetrieb]] ([[Automations-Paket]])

## Belege-Ablauf
`beispiele/belege.html` · [[Einzel-Automation]] · „Rechnungen, die sich selbst ablegen.“
1. **Postfach für Belege** – eigene Adresse oder Ordner; Lieferanten-PDFs, Kassenbons als Handyfoto
2. **KI liest den Beleg** – Lieferant, Nummer, Datum, Betrag; Gegenprüfung (Netto + Steuer = Brutto)
3. **Ablage** – fester Name nach Muster, Monatsordner in OneDrive/Google Drive/Nextcloud, optional ans Steuerbüro
4. **Unklare Belege** → Nachricht an den Inhaber (interaktiv: Betrag laut Bon bestätigen); nichts wird gelöscht
- Rechenbeispiel: 40 Belege × 2 Min. = gut 80 Min./Monat · Werkzeugkosten meist 20–30 €/Monat

## Angebot aus Sprachnachricht
`beispiele/angebot.html` · [[Individuelles Projekt]] · „Sprachnachricht rein, Angebot raus.“
1. **Sprachnachricht** nach dem Aufmaß (Beispiel 0:41) → Abschrift durch Sprachmodell
2. **Erkannt und gerechnet** – KI sortiert Räume, Maße, Wünsche; Flächen nach **VOB/C, DIN 18363** (Öffnungen bis 2,5 m² übermessen, größere abgezogen); Maße im Beispiel editierbar, Angebot rechnet live neu
3. **Angebot zum Freigeben** – Briefkopf, Einheitspreise, Textbausteine; unsichere Werte markiert; optional an Branchensoftware
