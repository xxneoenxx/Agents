---
type: prozess
tags: [novaria/prozess, novaria/sales, novaria/paket-finder]
stand: 2026-12-01
aliases: ["Paket-Finder"]
---
# Paket-Finder – Entscheidungslogik

Interaktiver Fragebogen auf novaria.de (öffnet sich bei Thema „Weiß ich noch nicht“). Einleitung: *„Kein Problem, dafür gibt es den Paket-Finder. Ein paar kurze Fragen, dann schlagen wir Ihnen ein Paket vor.“*
→ Auch als **Gesprächsleitfaden im Erstgespräch** nutzbar.

## Fragen & Antwortoptionen
1. **Was soll sich für Sie ändern?** (`ziel`)
   - Mehr Anfragen über eine gute Website → *web*
   - Weniger Büroarbeit, Abläufe laufen von selbst → *auto*
   - Beides → *beides* (beide Fragestränge, Ergebnis: zwei Pakete)
2. *(web)* **Wie viel soll auf die Website?** (`umfang`)
   - Eine Seite reicht: wer wir sind, was wir machen, Kontakt
   - Mehrere Seiten, z. B. Leistungen, Team und Jobs
3. *(web)* **Wie soll die Seite wirken?** (`wirkung`)
   - Klar und aufgeräumt
   - Mit Bewegung beim Scrollen, die im Kopf bleibt
   - Wie ein Erlebnis, mit eigener 3D-Szene
4. *(auto)* **Was kostet im Büro gerade am meisten Zeit?** (`aufgabe`)
   - Eine Aufgabe, die sich ständig wiederholt (z. B. Rechnungen ablegen)
   - Immer wieder die gleichen Fragen von Kunden
   - Anfragen bearbeiten, von der Mail bis zum Termin
   - Etwas ganz Eigenes (z. B. Angebote nach dem Aufmaß)
5. *(auto)* **Womit arbeiten Sie heute vor allem?** (`werkzeuge`)
   - Mail und Kalender (Outlook, Gmail)
   - Eine Branchensoftware
   - Vieles noch auf Papier

## Entscheidungsbaum
```mermaid
flowchart TD
  Z{Ziel?} -->|Website| W1{Wirkung = 3D?}
  Z -->|Automatisierung| A1{Aufgabe?}
  Z -->|Beides| W1 & A1
  W1 -->|ja| P3D[Premium mit 3D]
  W1 -->|nein| W2{Umfang?}
  W2 -->|mehrere Seiten| PU[Website mit Unterseiten]
  W2 -->|eine Seite| W3{Wirkung?}
  W3 -->|Bewegung| PC[Cinematic-Onepager]
  W3 -->|klar| PS[Start-Onepager]
  A1 -->|wiederkehrende Aufgabe| PE[Einzel-Automation]
  A1 -->|gleiche Kundenfragen| PK[KI-Assistent]
  A1 -->|Anfragen bis Termin| B1{Branchensoftware?}
  A1 -->|etwas Eigenes| PI[Individuelles Projekt]
  B1 -->|ja| PI
  B1 -->|nein| PA[Automations-Paket]
```

## Regeln im Detail
- **3D schlägt alles:** Wirkung „3D“ → [[Novaria – Premium mit 3D|Premium mit 3D]], unabhängig vom Umfang.
- Sonst **mehrere Seiten** → [[Novaria – Website mit Unterseiten|Website mit Unterseiten]].
- Sonst eine Seite: **Bewegung** → [[Novaria – Cinematic-Onepager|Cinematic-Onepager]], **klar** → [[Novaria – Start-Onepager|Start-Onepager]].
- Aufgabe → Paket: einzel → [[Novaria – Einzel-Automation|Einzel-Automation]] · fragen → [[Novaria – KI-Assistent|KI-Assistent]] · anfragen → [[Novaria – Automations-Paket|Automations-Paket]] · eigenes → [[Novaria – Individuelles Projekt|Individuelles Projekt]]
- **Branchensoftware + Anfragen** → Upgrade auf [[Novaria – Individuelles Projekt|Individuelles Projekt]]. Hinweis: *„Weil eine Branchensoftware dazukommt, passt ein individuelles Projekt meist besser als das Standard-Paket.“*
- **Branchensoftware + anderes Paket** → Hinweis: *„Ob und wie wir Ihre Branchensoftware anbinden, klären wir im Erstgespräch.“*
- **Vieles auf Papier** → Hinweis: *„Wir fangen mit dem an, was schon digital ist, meist mit Ihrem Postfach.“*
- Abschluss immer: *„Das ist ein Vorschlag. Den festen Preis nennen wir Ihnen nach dem Erstgespräch.“* → Button „Mit diesem Paket anfragen“ füllt das Formular inkl. der Finder-Antworten.

## Begründungstexte je Paket (Ergebniskarten)
| Paket | Begründung |
|---|---|
| Start-Onepager | Eine Seite mit allem Wichtigen, klar gestaltet. Der schnellste Weg zu einer guten Website. |
| Cinematic-Onepager | Eine Seite, die beim Scrollen eine kleine Geschichte erzählt. Sie fällt auf und bleibt im Kopf. |
| Website mit Unterseiten | Genug Platz für Leistungen, Team und Jobs, mit einem Menü, das auch auf dem Handy gut funktioniert. |
| Premium mit 3D | Eine eigene 3D-Szene wie auf dieser Seite, für Betriebe, die richtig herausstechen wollen. |
| Einzel-Automation | Ein Ablauf, der Ihnen genau diese eine Aufgabe abnimmt. Klein anfangen und schnell merken, was es bringt. |
| KI-Assistent | Ein Chatbot oder eine KI-Telefonannahme beantwortet die Standardfragen, auch abends. Alles Unklare geht an Sie. |
| Automations-Paket | Mehrere Schritte greifen ineinander: Anfrage erkennen, Termin finden, Antwort vorbereiten. Sie geben nur noch frei. |
| Individuelles Projekt | Ein Ablauf, der genau zu Ihrem Betrieb passt, zum Beispiel zusammen mit Ihrer Branchensoftware. |
