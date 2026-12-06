# KI-Sperren mit Rückfrage + feste Textregeln (05.12.2026)

## Warum
Im Profiltest (P15) hat das Ersatzmodell beim Groq-Limit „Kerzen“ gesperrt, obwohl die Kundin „mag Kerzen“ geschrieben hatte. Danach kamen gar keine Kerzen mehr. Außerdem vergisst die KI genannte Interessen wie Stricken oder Schallplatten manchmal (P07, P08, P10).

Luka am 05.12.2026: „Okay, ja, das erste können wir so machen. Das zweite vielleicht auch.“ Ausgewählt hat er dann „Frage im Chat“ und „Ja, bauen“.

## Ziele
1. Sperrt die KI etwas, das im Gespräch als Vorliebe steht, fragt die App im Chat nach, bevor das Profil fertig ist.
2. Weitere genannte Interessen werden sicher zum genauen Stichwort:
   - stricken → `stricken`
   - Chor/singen → `singen`
   - Werkstatt → `werkzeug`
   - Schallplatte → `vinyl`
   - Pflanzen → `pflanzen`
   - Journaling/Tagebuch → `journaling`
   - Brettspiele → `brettspiele`
   - „Rätsel“ ersetzt auch das allgemeine `spiele`, nicht nur `puzzle`.

## Nicht-Ziele
- Entsperren ohne Antwort des Kunden (Grundbaustein 3).
- Oberbegriffe: Sperrt die KI „Deko“ und der Kunde mag Kerzen, wird nicht gefragt. Gefragt wird nur bei `thema:X` oder `wort:X` für genau das Stichwort.
- Prüfen, ob die KI zu viele Farben sperrt. In P15 waren es alle Farben; das wäre eine eigene Frage für später.
- Rückfrage beim Ändern eines gespeicherten Profils. Es gibt sie nur beim ersten Profil aus dem Gespräch.

## Anti-Ziele
- Etwas zeigen, das der Kunde selbst abgelehnt hat.
- Rückfragen bei normalen Profilen. Gefragt wird nur bei einem echten Widerspruch.

## Ansätze
- **Frage im Chat** (gewählt): Der Kunde entscheidet. Die Sperre bleibt, bis er antwortet. Dafür braucht es Server und eine kleine iOS-Änderung.
- Markierung im Profil: mehr Oberfläche, der Kunde übersieht sie leichter.
- Nur Server, die KI prüft nach: Der Kunde wird nicht gefragt, und es kostet einen zweiten KI-Aufruf.

## Ablauf
1. **Server, `/profil/aus-gespraech`:** Ein Widerspruch liegt vor, wenn alle drei Bedingungen gelten:
   - Ein Stichwort aus den festen Textregeln steht als Vorliebe im Gespräch. Geprüft wird wie heute mit `_mag`: nicht verneint, nicht „Angst vor“, nicht „allergisch“.
   - Die KI sperrt es (`thema:X` oder `wort:X`).
   - Der Kunde hat es im Text nicht selbst abgelehnt.

   Dann bleibt die Sperre, und das Profil bekommt das neue Feld `rueckfrage`, z. B. „Kurz nachgefragt: Darf ich auch Kerzen vorschlagen?“. Bei mehreren Stichwörtern gibt es eine einzige Frage („… Kerzen und Katze …“).
2. **App:** Kommt eine `rueckfrage`, erscheint sie als Chat-Nachricht. Das Eingabefeld bleibt offen, das Profil wartet. Die Antwort geht zusammen mit der Frage an `/profil/aendern`. Danach geht es weiter wie heute (Stichwörter-Karte, Speichern).
3. **Server, `/profil/aendern`:** Neues optionales Feld `rueckfrage`.
   - Ist es gesetzt, sieht die KI Frage und Antwort.
   - „Nichts geändert“ gilt dann als gültige Antwort. Heute würde der Server sonst die ganze Ersatzmodell-Kette durchprobieren.
   - Gibt der Kunde frei, kommt das Stichwort als Wunsch dazu.
4. **Alte App-Versionen** ignorieren das neue Feld. Der Server kann also vor dem App-Update live gehen. Dann bleibt es wie heute: Sperre, keine Frage.

## Textregeln
- Neue Einträge in `_WUNSCH_IM_TEXT` (`app/profil.py`), mit denselben Grenzen wie heute:
  - nicht bei Verneinung,
  - nicht bei „Angst vor“, „hasst“, „allergisch“,
  - nur beim ersten Profil.
- Dieselbe Liste bestimmt, wann nachgefragt wird. Je mehr Regeln es gibt, desto mehr Widersprüche werden erkannt.

## Prüfen
- **Server:** testgetrieben. Abgedeckt werden:
  - der P15-Fall,
  - keine Frage bei Absage im Text,
  - keine Frage ohne Widerspruch,
  - Ändern mit `rueckfrage` ohne Durchlauf der Modellkette,
  - die Textregeln mit ihren Gegenbeispielen.
- **Danach:** ganze Suite und Nachspiel von P15 über den lokalen Server.
- **iOS:** Den Kern (`GeschenkeCore`, neues Feld) prüfe ich lokal mit Swift in Docker; das ist einmalig ein Download von etwa 1 GB. `ChatModell` (SwiftUI) lässt sich erst im TestFlight-Build prüfen, also erst nach einem Push. Den mache ich nicht ohne deine Freigabe.

## Dem Bauenden überlassen
- Regex-Details der Textregeln.
- Ob das allgemeine Stichwort einer Regel ein einzelnes bleibt oder eine Liste wird (wegen „Rätsel“ → `puzzle` und `spiele`).
- Wie die App Frage und Antwort an `/profil/aendern` übergibt.
