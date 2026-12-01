# DESIGN.md – Geschenke-App

Verbindliche Gestaltungsregeln für alle, die an der Oberfläche arbeiten (Menschen und
KI-Agenten). **Diese Datei hat Vorrang vor allgemeinen Design-Skills** wie
`swiftui-design-skill` oder `frontend-design`. Widerspricht ein Skill dieser Datei, gilt
diese Datei.

Stand 05.11.2026 · zuletzt umgesetzt: Runde 5 (`docs/superpowers/plans/2026-11-05-runde5.md`).
Was hier als **offen** markiert ist, ist noch nicht entschieden: nicht selbst festlegen,
sondern Luka fragen.

## 1. Gefühl und Welt

- Lukas Wortlaut: „wie die Umarmung welche man beim Geschenk geben bekommt. ein Gefühl
  von Geborgenheit, Sicherheit und Vertrauen“
- Moodboard: „Zuhause, ruhige Farben, Couch, heißer Kakao“ (`docs/design/moodboard.md`)
- **Eigene Welt:** ein gemütliches Zuhause am Abend, in dem Geschenke gesammelt werden.
  Vorbilder mit eigener Welt: Forest, Waterllama, How We Feel, stoic.
- Verspielt und lebendig statt edel. Warm, nie kühl glänzend.

## 2. Farben

Einzige Quelle für alle Werte: `docs/design/palette-zuhause.md` (Abendlicht und Hell,
Oberfläche und Illustrationsfarben). Werte nie frei erfinden.

- Zwei Farbwelten: **Abendlicht** (dunkel, Standard am Abend) und **Hell**. Wechsel
  automatisch nach dem iPhone-Dunkelmodus, dazu ein Schalter in den Einstellungen.
- „Zuhause“ ist das einzige Design der App (Luka, 05.11.2026: „alle anderen Designs entfernen
  und Zuhause das neue Standarddesign“). Eine Design-Auswahl gibt es nicht mehr.
- Braun vom Espresso bis zum Schaum, Akzent Kupfer `#C2721E`, Lampengelb als Licht,
  etwas Moosgrün. **Kein Blau, kein reines Weiß, kein reines Schwarz, kein Lila.**
- Eine Lichtinsel (weicher, warmer Verlauf oben links) ist das einzige erlaubte Leuchten.
  Sie steht für die Lampe im Raum. Sonst keine Verläufe, kein Glow, keine farbigen Schatten.
  Erlaubt sind seit Variante D (siehe 5) weiche Espresso-Schatten `#0C0602` unter großen
  Flächen und innere Schatten für eingedrückte Stellen (Fotofach, Budget-Rille).
- Kontrast für Text mindestens 4,5 (`kontrast()` in `Designs.swift`, Tests im Kern).
- Kupfer als Schrift oder Symbol auf dem hellen Grund erreicht nur 2,97. In Hell steht
  Akzent-Schrift deshalb in Rotdunkel `#9A3A24` (`Look.akzentText`, auch der Tint der App);
  Kupfer bleibt dort Fläche (Knöpfe). Im Abendlicht ist Kupfer als Schrift erlaubt (4,8).
- **Fokusfarbe Limette `#B7CC4A`** (Luka, 16.11.2026, nach Marco Pérez: „Let the loud color
  do the work“). Sie zieht das Auge auf das Wichtigste eines Bildschirms und steht nur dort:
  Hauptknopf (`FokusKnopf`, höchstens einer pro Ansicht), „merken“ (Knopf und Stempel),
  „passt besonders gut zu …“. Schrift darauf Espresso (9,9). Als Schrift auf dem Grund in
  Hell dunkles Moos `#566F2D` (`Look.fokusText`), im Abendlicht Limette selbst.
  Kupfer ist ab jetzt die Farbe für Nebensachen: Abzeichen („Idee“, „für Mama“), eigene
  Chat-Blasen, Budget-Regler, Seitenpunkte, Links und Tint. Nichts Neues grün machen, ohne
  zu fragen, ob es wirklich das Wichtigste auf dem Bildschirm ist.

## 3. Schrift

- **Entschieden (Luka, 05.11.2026): Überschriften Fraunces, Text Nunito Sans** (beide OFL).
  Fraunces als weiche Serife (Achse SOFT 100, Bold), Nunito Sans für Fließtext, Knöpfe und
  Preise. Gewählt aus sechs Vorschlägen (Ansicht „Schriftvorschläge“): wirkt erwachsen, warm
  und nicht nach App-Baukasten. **Umgesetzt (Runde 5):** feste Schnitte `FrauncesSoft-Bold`
  und `NunitoSans-Regular/SemiBold/Bold/ExtraBold`, erzeugt mit
  `ios/werkzeuge/schriften/instanzen.py`. Fraunces (`Font.titel`) nur für Seitentitel,
  Abschnittsüberschriften, die Einführung und Navigationstitel; alles andere `Font.zuhause`.
  Im Code `Font.zuhause(stil, gewicht)` und `Font.titel(stil)`.
- Immer Textstile (`.headline`, `.body` …), keine festen Größen: Dynamic Type muss gehen.
- Freundliche, kleingeschriebene Begrüßung („guten abend.“) wie bei stoic. Nur sie ist klein,
  alle Seitentitel groß („Merkliste“, „Wischen“) (Luka, 08.11.2026).
- **Keine** kleinen Großbuchstaben mit weitem Abstand über Überschriften („PROFILE“).
- Überschriften nicht automatisch in Serifenschrift (anders als im swiftui-design-skill).
- Lange deutsche Wörter („Weihnachtsgeschenk“, „Oma Gertrud“) dürfen nicht abgeschnitten
  werden, auch nicht bei Schriftstufe „Sehr groß“.

## 4. Bilder und Symbole

- **Illustrationen:** Coco Material (cocomaterial.com, CC0), eingefärbt mit der Palette.
  Erzeuger und Regeln: `docs/design/palette-zuhause.md`, ab dem Einbau
  `ios/werkzeuge/coco/`. (Anders als im swiftui-design-skill: Wir nehmen Illustrationen,
  keine Fotos und keine grauen Platzhalter.)
- Beim Einfärben gilt: ein Gegenstand bekommt eine Farbe, Lücken zeigen die Kartenfarbe,
  keine ungefärbten Reste.
- **Keine Emojis** als Symbole (✨ 🎁 ♥ 🎄 🎂). Gezeichnete Gegenstände statt Emojis.
- SF Symbols nur für reine Bedienelemente (Zahnrad, Pfeil, Papierkorb).
- Keine bekannten Gratis-Pakete wie unDraw, Humaaans oder Open Peeps. Keine
  KI-gezeichneten SVGs. **Einzige Ausnahme:** das Geschenk-Logo (Abschnitt 6a), von Luka
  am 04.11. ausdrücklich so gewollt, weil es Einzelteile für die Animation braucht.
- Produktfotos aus dem Katalog sind unordentlich (weißer Hintergrund, Querformat). Jeder
  Entwurf mit Produktkarten wird mit echten Katalogfotos gezeigt.

## 5. Formen und Aufbau

- Keine Karte in Karte, kein Farbstreifen an einer Kartenseite, nicht Rand und Schatten
  zugleich.
- **Keine Kacheln** (Luka, 04.11.: „sehen zu sehr nach KI aus“). Navigation über die Leiste
  unten (Start, Wischen, Merkliste, Einstellungen), nicht über Kacheln auf der Startseite.
  Die Profile erreicht man über die Startseite (Luka, 04.11.).
- **Listen ohne Kachelflächen** (Luka, 05.11.: „die Kacheln weglassen“): „Zuletzt gemerkt“,
  „Deine Leute“, Merkliste, Profile, Einstellungen und Gewichtung stehen offen auf dem
  Hintergrund, getrennt durch Abstand und feine Linien (`offeneZeilen()`, `Look.trenner`).
  Eine Fläche behalten nur die Hauptkarte (die Katze schläft auf ihrer Kante) und die Wischkarte.
- Kein gleichförmiges Kachelraster aus Symbol, Titel und Untertitel. Die Wichtigkeit
  bestimmt die Größe: eine große Hauptkarte, kleinere Nebenkarten.
- Eckenradius passend zur Größe (große Karte runder als ein kleiner Knopf).
- Pro Screen **ein** Erkennungsmerkmal, das mit voller Sorgfalt gemacht ist. Startseite:
  die Katze schläft auf der Kante der Hauptkarte (Coco-Test 2, von Luka als deutlich
  besser bewertet). Weitere Motive nur klein und mit Bedeutung (Kranz am Anlass, Geschenkstapel
  an der Merkliste). Die Einführung zeigt je Seite ein großes Motiv (Familie, verpackte Karte, Katze).
- Katalogfotos (weißer Grund) auf einer Creme-Tafel mit Multiplizieren zeigen, damit kein
  reines Weiß entsteht.
- Leere Zustände (keine Profile, Merkliste leer, Server wacht auf) gehören zum Entwurf.
- Tippflächen mindestens 44 × 44 pt.
- **Tiefe, Variante D** (Luka, 01.12.2026: „ich will deine Empfehlung“, Vorschau
  `.superpowers/zeigen/ansichten/2026-12-01-dicke-mehr/`): Teile wirken dick wie Spielzeug.
  - **Dick sind nur Knöpfe** (Luka, 01.12.2026: „alles, was kein Knopf ist, … nur so einen
    leichten [Rand] und eher wie so einen Schatten werfen“). Knöpfe haben eine dunkle
    Unterkante von 8 pt (`DruckStil`, `DruckFlaeche`), Griffe 4 pt. Alles andere (Karten,
    Blasen, Kacheln) bekommt nur eine dünne Kante von 2 pt und einen weichen Schatten
    (`leicht(...)`). Oben überall eine helle Fase. In Hell ersetzt eine sandbraune Kante den
    feinen Rand (nie Rand und Kante zugleich).
  - Knöpfe lassen sich ganz durchdrücken (Luka, 01.12.2026: „Definitiv B, ich mag den
    Schatten-Effekt“, Vorschau `2026-12-01-knopf-druck`): Sie sinken um die volle Kante, werden
    etwas dunkler und liegen innen oben im Schatten. Hinunter 50 ms, hoch 140 ms.
  - Begrüßung eingeprägt (harte Kante darunter), die Katze hat eine harte Schattenkante.
    Der Kranz steht ohne Medaille, Preise sind einfacher Text ohne Schildchen (Luka, 01.12.).
  - „Zuletzt gemerkt“ ist eine Reihe zum seitlichen Wischen mit allem Gemerkten, am Ende
    „Alle ansehen“. Jedes Bild gibt beim Antippen nach (`NachgebenStil`: 3 pt, etwas dunkler)
    und öffnet die Detailansicht. Kein Regalbrett (Luka, 01.12.: „lenkt ab“).
  - Ein gemerktes Produkt öffnet erst die Detailansicht (großes Foto, Preis, Shop,
    Kurzbeschreibung, „Anzeige“), erst ihr Knopf führt zum Shop (Luka, 01.12.).
  - Wischen: Foto im Fach, drei verpackte Geschenke schräg hinter der Karte,
    „Anzeige“ als schräger heller Aufkleber mit dunkler Schrift (muss gut lesbar bleiben).
  - Chat: Blasen mit dünner Kante, Budget-Brett oben gerundet mit Schatten, Rille und dicke Griffe.
  - Die Tab-Leiste bleibt die native von iOS (Liquid Glass), ebenso die Symbolknöpfe in der
    Navigationsleiste. Die dicke Leiste aus der Vorschau bräuchte eine eigene Leiste.

## 6. Bewegung

- Routine-Animationen höchstens 300 ms, keine federnden oder elastischen Bewegungen
  (anders als im swiftui-design-skill).
- Keine Dauer-Animationen und kein Pulsieren ohne Anlass.
- „Bewegung reduzieren“ in iOS respektieren: dann nur Überblenden.
- Vibration nur bei Entscheidungen (Wischen, Merken). Merken mittel, Weiter leicht.
- **Merken-Effekt** (Luka, 01.12.2026, aus 20 Motion-Effekten nur „Merken“ gewählt): Über
  den Knopf knallt die Pille „merken“ auf die Karte (150 ms, groß → normal), Funken in
  Limette, Kupfer und Lampengelb fliegen 350 ms nach außen, die Karte zuckt 120 ms und fliegt
  dann weg. Beim Wischen nach rechts nur Funken und Vibration. Bei „Bewegung reduzieren“
  weder Funken noch Zucken noch Knall. Bewusste Ausnahme von der 300-ms-Grenze, weil es eine
  Entscheidung ist und keine Routine.

## 6a. Logo und Startbildschirm (Luka, 04.11.2026)

Demo: `.superpowers/zeigen/ansichten/2026-11-13-startanimation-6/` (v6, Luka 13.11.: wie v5, dazu
ein Querband links – unten – rechts, das auf dem Deckel unter den Ohren verschwindet, also ein
Kreuzband (bewusste Abweichung vom Icon mit einem Band). Das Band läuft in einer Rundung vom Deckel
auf die Box (Deckel bewusst nicht schmaler, sonst wirkt er zu flach) und reißt beim Öffnen an einer
Zackenkante; ein kurzes Reststück bleibt an der Box. Deckelband mit derselben Rundung wie der Deckel
(sonst kupferne Lücke an der Oberkante). Ohren schlanker mit breiter Basis, Augen gleich dick mit
runden Enden. Design-Prüfer Runde 3 FREIGEBEN, 8/8/8/8/8.) Vorgänger v5:
`.superpowers/zeigen/ansichten/2026-11-13-startanimation-5/` (Luka 13.11.: an das
neue Icon angeglichen. Box und Deckel kupfer, ein Creme-Band (vorn–unten–hinten und über den
Deckel), zwei Katzenohren auf dem Deckel heben sich mit, zwei schlafende Augen auf der
Boxfront (flach, damit sie in der Draufsicht nicht herausragen), keine liegende Katze. Ablauf,
Kamera, Lichtflut und matter Spielzeug-Look wie v4.) Vorgänger v4:
`.superpowers/zeigen/ansichten/2026-11-08-startanimation-4/` (Luka 08.11.: Geschenk
und Katze als 3D-Spielzeugfigur in Blender: abgerundete Box, Kreuzband, glatte, matte Katze ohne
Texturen, schläft und bewegt sich nicht, Schwanz hängt rechts herunter; bewusst plastisch, nicht wie
das flache Icon. Vom `design-pruefer` in Runde 3 freigegeben, 8/8/7/8/7). Ablauf, Kamera und
Lichtflut 1:1 aus v2; Blender rendert nur das Geschenk (`szene.py`), Grund/Lichtinsel/Flut kommen
aus der HTML-Demo v3 (`ebenen.js`, `zusammensetzen.py`, alles mit `alles.sh`). Vorgänger:
`2026-11-08-startanimation-3/` (flach, Icon-Katze), `2026-11-05-startanimation-2/`.
In der App läuft sie als Video (`start-abend.mp4`, `start-hell.mp4`, gerendert aus der Demo,
60 fps, BT.709) bis zur vollen Lichtflut; das Zusammenziehen zur Lichtinsel ist nativ.

- **Logo = App-Icon:** creme Geschenkbox (Seiten schaum) mit rotem Band, auf dem Deckel
  schläft die Coco-Katze (kupfer). Linien 3,5 pt in der Linienfarbe, nur Palettenfarben.
  Die Variante mit Schleife ist verworfen (wirkt wie das 🎁-Emoji).
- **App-Icon seit 13.11.2026: „Geschenk mit Katzenohren“** (Luka: „ok sehr gut kannst du sie
  dann als neues App Icon einbauen“). Grund: Version 8 hatte „zu viele Farben, zu viel Detail“,
  gesucht war etwas, „wo das Auge dran hängen bleibt“. Einfarbig kupferne Geschenkbox
  `#D7843A` auf Moosgrün `#5F7A33`, zwei Katzenohren wachsen aus dem Deckel (Spitzen
  gerundet), breites Creme-Band `#EBD9B4`, grüne Fuge zwischen Deckel und Box, zwei schlafende
  Augen in Espresso `#23160C` (Strich 5,6). Kein Licht, keine Schleife, keine Schrift, keine
  liegende Katze. Design-Prüfer: Note 9 für die Zweiton-Fassung H3; Luka wollte die Box
  einfarbig (H2) mit den kräftigen Augen von H3. Quellen und Maße:
  `docs/superpowers/specs/2026-11-13-app-icon-design.md`, SVGs in `docs/design/icon/`.
  Gerendert in 4096 px und mit Lanczos auf 1024 px verkleinert (sonst entsteht unter dem Band
  ein Saum, wo sich zwei weiche Kanten überlagern). Getönt = Graustufen auf Schwarz.
  Verworfen auf dem Weg: Licht aus der Box, Anhänger (Preisschild), Stapel (Torte), Katze im
  Lampenlicht („sieht aus wie GitHub“), dunkle Box mit Ohren (Batman), Schwanz (Tasse),
  Bäckchen/Mund/Zwinkern (Kitsch). Die Startanimation zeigt seit 13.11. dasselbe Geschenk
  mit Ohren in 3D (v6, mit Kreuzband).
- **Frühere Fassung (08.11.–13.11.2026), ersetzt:** Version 8 aus `.superpowers/zeigen/ansichten/2026-11-08-logo-w-band/`
  (Quelle `vorlage-v8.html`, Note 7,3 vom Kritiker). Creme Geschenkbox mit einem
  senkrechten roten Band (kein Kreuz), auf dem Deckel schläft eine für das Icon
  vereinfachte Katze (kupfer, ohne Fellstriche), ihr Schwanz hängt außen an der Box
  herunter. Keine Schrift im Icon. Abendlicht-Grund `#452C1B`, Kontur Espresso.
  Kleinfassung (≤ 60 px): Kontur 5 statt 3,5, ohne Gesichtsstrich. Einfarbige Fassung
  (getönte iOS-Icons): Band, Deckelfuge und Spalt um die Katze als Aussparung.
  Verworfen auf dem Weg: W im Icon (wirkt wie Schild/Word), Knoten mit Bandenden
  (Siegerrosette), Zickzack-Band (Trommel). **Eingebaut (08.11.):** `AppIcon.appiconset`:
  Standard = Abendlicht (Luka, 08.11.: auch im App Store das dunkle Logo; deshalb keine
  helle Fassung), Getönt = Graustufen (iOS färbt ein). Startanimation seit 08.11. als 3D-Version (v4), Icon bleibt flach. Mögliche Feinschliffe am Icon laut
  Kritik: Kopf stärker vom Körper absetzen, Schwanz etwas einziehen.
- **Startbildschirm:** das Logo groß in der Mitte, darum ein dünner Ring in creme, der sich
  füllt, während der Server aufwacht (echtes Laden, keine Deko). Darunter „einen Moment …“,
  dann „zum Öffnen tippen“. Lichtinsel oben links wie auf der Startseite, kein Schein
  hinter dem Geschenk.
- **Tippen** ist Standard. In den Einstellungen abschaltbar, dann öffnet sich das Geschenk
  von selbst, sobald der Ring voll ist.
- **Animation (ca. 4 s, einmaliger Moment, deshalb nicht an die 300 ms gebunden):** Deckel
  mit Katzenohren hebt sich, warmes Licht kommt aus der Box, Kamera in die Draufsicht, Deckel
  blendet aus, man taucht ins Licht, das Licht zieht sich nach oben links zur Lichtinsel
  der Startseite zusammen. Zweites Tippen überspringt. „Bewegung reduzieren“: nur
  Überblenden.
- **Lukas Änderungen für v2 (04.11.):** In der Draufsicht wirkt das Geschenk dick (tiefe
  Box, 10 pt Kartonrand). Beim Hineinzoomen bleibt das Geschenk sichtbar, bis das Licht es
  auflöst, man fliegt also ins Geschenk hinein.

## 6b. Wischkarte (Luka, 04.11.2026)

Demo: `.superpowers/zeigen/ansichten/2026-11-05-wischkarte-2/`, in der App
`ZuhauseWischView.swift`.

Gefühl: Es soll aufregend sein, die nächste Karte zu sehen, und alles fließt, nichts wirkt starr.

- **Alle Karten:** Die Karte darunter trägt eine Geschenk-Optik (Papier und Band in
  Palettenfarben). Je weiter die obere Karte zur Seite gezogen wird, desto mehr verschwindet
  die Verpackung. Beim Loslassen liegt die neue Karte offen da.
- **Richtig gute Treffer** (zum Ausprobieren, später änderbar): bleiben verpackt, bis die
  obere Karte weg ist, dann packen sie sich richtig aus, mit Licht wie beim Startbildschirm.
  „Richtig gut“ heißt: passt laut Stichwörtern besonders gut zur Person (Vorschlag: beste
  10 %). Die Provision spielt keine Rolle (Grundbaustein 4).
- **Einstellungen:** Auspack-Geschwindigkeit langsam / normal / schnell / aus. „Aus“: Auch
  gute Treffer verlieren ihre Verpackung nur mit dem Wischen.
- **Flüssig:** Die Karte klebt am Finger, kippt leicht mit, fliegt beim Loslassen mit dem
  Schwung weiter. Nichts springt oder ruckelt. „Bewegung reduzieren“: Überblenden.
- **So gebaut (05.11., Lukas Änderungen):** Zwei Papierhälften mit rotem Band, Knoten
  genau auf der Bandkreuzung (alles an Bandbreite und Höhe aufgehängt, symmetrisch),
  Anhänger „für Name“ hängt darunter. Auspacken: Knoten löst sich, Anhänger fällt nach
  unten weg, die Hälften klappen nach hinten auf. Das Licht liegt zwischen Produkt und
  Papier, ist nur durch den Spalt zu sehen und ist weg, bevor das Papier verschwindet
  (kein schwebender Lichtstreifen). Die verpackte Karte schaut in Ruhe ein Stück unter
  der oberen hervor.
- **Schnelles Weiterwischen:** Ziehen oder Tippen während Flug oder Auspacken bringt
  beides sofort zu Ende und nimmt die nächste Karte. Kein Wisch geht verloren.

## 7. Text

- Konkret statt Werbesprüche. Keine Gedankenstriche als Satzzeichen, Punkt statt Strich.
- Umlaute immer korrekt.

## 8. Prüfen, bevor Luka etwas sieht

1. Jeder Entwurf läuft durch die KI-Look-Prüfliste `docs/design/ki-look-checkliste.md`.
   Ein Treffer braucht einen Grund, der aus dem Moodboard kommt.
2. Der Agent `design-pruefer` (`.claude/agents/design-pruefer.md`) bewertet das
   Bildschirmfoto in 5 Punkten. Freigabe erst, wenn jeder Punkt mindestens 7/10 hat,
   höchstens 3 Überarbeitungsrunden.
3. App-Screens prüft Luka auf dem iPhone (kein Simulator ohne Mac).

## 9. Offen (Luka entscheidet)

- Name, 3–5 Stichwörter für die Welt. Das Logo steht (6a), die Schrift ist umgesetzt (3),
  die alten Designs sind entfernt (2).
