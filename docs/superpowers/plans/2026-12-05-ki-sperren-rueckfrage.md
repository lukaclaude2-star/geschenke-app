# KI-Sperren mit Rückfrage + feste Textregeln – Umsetzungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Genannte Interessen werden sicher zum genauen Stichwort. Sperrt die KI eines davon, fragt die App im Chat nach, statt still zu sperren.

**Architecture:** Die Liste `_WUNSCH_IM_TEXT` in `app/profil.py` bekommt neue Einträge und erkennt zugleich die Widersprüche. `/profil/aus-gespraech` hängt bei einem Widerspruch das Feld `rueckfrage` an das Profil. Die Sperre bleibt dabei bestehen. Die App zeigt die Frage im Chat und schickt die Antwort mit der Frage an `/profil/aendern`.

**Tech Stack:** FastAPI/Pydantic, pytest (asyncio), Swift 6 (GeschenkeCore, XCTest), SwiftUI.

**Spec:** `docs/superpowers/specs/2026-12-05-ki-sperren-rueckfrage-design.md`

## Global Constraints
- Grundbaustein 3: Eine Sperre fällt nur durch die Antwort des Kunden, nie automatisch.
- Rückfrage nur beim ersten Profil aus dem Gespräch, nicht beim Ändern.
- Fragetext: „Kurz nachgefragt: Darf ich auch Geschenke zum Thema <Liste> vorschlagen?“
  - Liste: „A“, „A und B“, „A, B und C“.
  - Labels ohne Emoji.
  - Nimmt das Beispiel des Entwurfs auf; „zum Thema“, damit es auch bei „Katze“ oder „Stricken“ grammatisch passt.
- Alte App-Versionen dürfen nicht brechen: Neue Felder sind optional, Standard `None`/`nil`.
- Nichts committen, nichts pushen (Luka, 05.12.2026). Die Commit-Schritte entfallen.
- Tests: `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`.
- Swift-Kern: `docker run --rm -v "C:/Claude/Apps/geschenke-profiltest/ios/GeschenkeCore:/src" -w /src swift:6.2 swift test` (wie CI `ios-core-tests.yml`).

## Review Focus
1. Liebe und Ablehnung im selben Text („liebt Katzen, ist aber allergisch“, „Kerzen ja, aber keine Kerzen mit Duft“): keine Rückfrage, die Sperre bleibt. Test in Task 2.
2. Wörter, die nur so aussehen („Journalistin“, „Strickjacke“, „Pflanzenmilch“): kein neues Stichwort. Test in Task 1.
3. Die App schickt ein Profil mit `"rueckfrage": null` oder mit Text an `/karten` oder `/profil/aendern` zurück: wird angenommen. Die KI sieht das Feld nicht im Profil. Test in Task 3.
4. Die Antwort ist ein Ja ohne Änderung: höchstens ein KI-Aufruf, keine Modellkette. Test in Task 3.
5. Die Antwort scheitert am Netz: Die App behält das vorläufige Profil. „Nochmal“ schickt dieselbe Antwort erneut. Wird in Task 4 von Hand geprüft (`letzteAktion`), nur per TestFlight testbar.

---

### Task 1: Neue feste Textregeln

**Files:**
- Modify: `app/profil.py` (`_WUNSCH_IM_TEXT`, `_ALLGEMEIN_IM_TEXT`, `_ergaenze_wuensche`)
- Test: `tests/test_genaue_stichwoerter.py`

**Interfaces:**
- Produces: Einträge in `_WUNSCH_IM_TEXT` haben die Form `(muster: re.Pattern, tag: str, allgemeine: tuple[str, ...])`. Bisher war das dritte Feld `str | None`; `None` wird zu `()`.
- Produces: `_ist_vorliebe(text: str, m: re.Match) -> bool`. Das ist der Rumpf von `_mag` für eine einzelne Erwähnung. `_mag` bleibt `any(...)` darüber.

- [ ] **Step 1: Tests ergänzen.** Neue Fälle in `test_genanntes_wird_das_genaue_stichwort`:
  - `("Sie strickt und singt im Kirchenchor", ("handarbeit", "musik"), {"stricken", "singen"})`
  - `("Er werkelt viel in seiner Werkstatt", ("heimwerken",), {"werkzeug"})`
  - `("Er hört Jazz auf Schallplatte", ("musik",), {"musik", "vinyl"})`, weil Vinyl die Musik nicht ersetzt
  - `("Sie liebt Zimmerpflanzen", ("garten",), {"pflanzen"})`
  - `("Sie führt ein Bullet Journal", ("schreibwaren",), {"journaling"})`
  - `("Er spielt gern Brettspiele mit Freunden", ("spiele",), {"brettspiele"})`
  - `("Sie macht gern Rätsel", ("spiele",), {"raetsel"})`

  Neuer Test `test_aehnliche_woerter_werden_kein_stichwort`, parametrisiert mit `("Sie ist Journalistin", {"journaling"})`, `("Er trägt gern Strickjacken", {"stricken"})` und `("Sie trinkt Pflanzenmilch", {"pflanzen"})`. Erwartung: Das Stichwort fehlt in `wuensche(p)` (`roh=roh("fussball")`).

- [ ] **Step 2: Laufen lassen.** `pytest tests/test_genaue_stichwoerter.py -q`. Die neuen Fälle schlagen fehl, die Gegenbeispiele sind schon grün.

- [ ] **Step 3: Umsetzen.** Neue Einträge (Muster → tag, allgemeine):
  - `\bstrick(?:t|en|zeug|nadel\w*|wolle)\b` → `stricken`, `("handarbeit",)`
  - `\bsing(?:t|en)\b|chor\b` → `singen`, `("musik",)`
  - `\bwerkstatt|\bwerkel|\bwerkzeug` → `werkzeug`, `("heimwerken",)`
  - `schallplatte|\bvinyl|plattenspieler` → `vinyl`, `()`
  - `\b(?:zimmer)?pflanzen?\b|sukkulent|kakte(?:en|us)` → `pflanzen`, `("garten",)`
  - `\bjournaling\b|bullet ?journal|tagebuch` → `journaling`, `("schreibwaren",)`
  - `brettspiel|gesellschaftsspiel` → `brettspiele`, `("spiele",)`
  - Rätsel: `("puzzle", "spiele")`

  Neu in `_ALLGEMEIN_IM_TEXT`:
  - `handarbeit`: `handarbeit`
  - `musik`: `\bmusik`
  - `heimwerken`: `heimwerk`
  - `garten`: `\bgarten`
  - `schreibwaren`: `schreibwaren`
  - `spiele`: `\bspiel(?:e|en)?\b`

  `_ergaenze_wuensche` läuft über alle `allgemeine` eines Treffers.

  „Zimmerpflanzen“ fängt `\bpflanzen?\b` nicht ab, deshalb das optionale `(?:zimmer)?`.

- [ ] **Step 4: Grün.** `pytest tests/test_genaue_stichwoerter.py -q`, danach die ganze Suite (Stand vorher: 714 passed).

### Task 2: Rückfrage beim ersten Profil (Server)

**Files:**
- Modify: `app/modelle.py` (`Profil`)
- Modify: `app/profil.py` (neue Funktionen, `profil_aus_gespraech`)
- Test: `tests/test_rueckfrage.py` (neu)

**Interfaces:**
- Consumes: `_WUNSCH_IM_TEXT` und `_ist_vorliebe` aus Task 1.
- Produces: `Profil.rueckfrage: str | None = None`, mit `field_validator(..., mode="before")(gekuerzt)` wie bei `zusammenfassung`.
- Produces: `widersprueche(text: str, ausschluesse: list[str]) -> list[str]`. Liefert Tags in Listenreihenfolge. Ein Tag gehört dazu, wenn alle drei Bedingungen gelten:
  - `thema:<tag>` oder `wort:<tag>` ist gesperrt,
  - das Muster trifft mindestens einmal,
  - jede Erwähnung ist eine Vorliebe (`_ist_vorliebe`).
- Produces: `rueckfrage_text(tags: list[str]) -> str | None`. Ohne Tags gibt sie `None` zurück, sonst den Fragetext aus den Global Constraints. Das Label kommt aus `tag_label(tag)` ohne das Emoji davor.

- [ ] **Step 1: Tests schreiben** (`aus_text`/`FakeRoh` aus `tests/test_person_verstehen.py`):
  - `test_p15_kerzen_gesperrt_obwohl_gemocht`
    - Text: „Eine Freundin, 35. Sie liebt Katzen, schaut gern Serien und mag Kerzen. Bitte keine Tassen, sie hat schon hundert.“
    - Antwort der KI: `{"ausschluesse": ["thema:kerzen", "wort:tasse"], "alter": 35}`
    - Erwartet: `p.rueckfrage == "Kurz nachgefragt: Darf ich auch Geschenke zum Thema Kerzen vorschlagen?"` und `"thema:kerzen" in schluessel(p)`
  - `test_mehrere_widersprueche_eine_frage`: Katze und Kerzen gesperrt, beide gemocht. Erwartet: „… zum Thema Katze und Kerzen vorschlagen?“
  - `test_keine_rueckfrage_ohne_widerspruch`, parametrisiert:
    - nur `wort:tasse` gesperrt,
    - Kerzen gesperrt, aber nicht erwähnt,
    - „Sie liebt Katzen, ist aber allergisch“ mit `thema:katze`,
    - „Kerzen ja, aber keine Kerzen mit Duft“ mit `thema:kerzen`.

    Erwartet jeweils `p.rueckfrage is None`.
  - `test_rueckfrage_text_drei_teile`: `rueckfrage_text(["katze", "kerzen", "stricken"])` endet auf „Katze, Kerzen und Stricken vorschlagen?“.

- [ ] **Step 2: Rot.** `pytest tests/test_rueckfrage.py -q` schlägt mit ImportError oder AttributeError fehl.

- [ ] **Step 3: Umsetzen.** `profil_aus_gespraech` setzt nach `_aus_text` `profil.rueckfrage = rueckfrage_text(widersprueche(text, [a.schluessel for a in profil.ausschluesse]))`. `text` ist derselbe Nutzertext, der an `_aus_text` geht. `_profil()` setzt das Feld nie.

- [ ] **Step 4: Grün.** Die Datei läuft grün, danach die ganze Suite.

### Task 3: Antwort auf die Rückfrage (Server)

**Files:**
- Modify: `app/modelle.py` (`ProfilAendernAnfrage`)
- Modify: `app/main.py:127-129`
- Modify: `app/profil.py` (`SYSTEM_AENDERN`, `profil_aendern`)
- Test: `tests/test_rueckfrage.py`

**Interfaces:**
- Consumes: `rueckfrage_text` und `_WUNSCH_IM_TEXT`.
- Produces: `ProfilAendernAnfrage.rueckfrage: str | None = None`, gekürzt mit `gekuerzt`.
- Produces: `profil_aendern(profil: Profil, anweisung: str, rueckfrage: str | None = None) -> Profil`. Die Route reicht `anfrage.rueckfrage` durch.

- [ ] **Step 1: Tests schreiben.** Ein Fake ersetzt `frage_json`. Er zählt die Aufrufe, merkt sich `nutzer` und `brauchbar` und liefert das vorgegebene Roh-JSON.
  - `test_ja_gibt_frei_und_macht_es_zum_wunsch`
    - Profil mit `thema:kerzen`, KI liefert `{"entfernte_ausschluesse": ["thema:kerzen"]}`, Rückfrage zu Kerzen.
    - Erwartet: `thema:kerzen` ist nicht mehr gesperrt, `kerzen` ist Wunsch mit Gewicht 1.0.
  - `test_nein_laesst_die_sperre`
    - KI liefert `{}`.
    - Erwartet: Sperre bleibt, genau 1 Aufruf, `brauchbar is None`.
  - `test_ki_sieht_frage_aber_nicht_das_feld_im_profil`
    - Erwartet: `json.loads(nutzer)["rueckfrage"]` ist die Frage, `"rueckfrage" not in json.loads(nutzer)["profil"]`.
  - `test_profil_mit_rueckfrage_feld_wird_angenommen`
    - `ProfilAendernAnfrage.model_validate({...})` mit `profil.rueckfrage` als Text und als `None`.
  - `test_aendern_ohne_rueckfrage_wie_bisher`
    - `brauchbar` ist gesetzt (nicht `None`).

- [ ] **Step 2: Rot.**

- [ ] **Step 3: Umsetzen.**
  - Die KI bekommt `{"profil": profil.model_dump(exclude={"rueckfrage"}), "anweisung": …}` und, wenn gesetzt, `"rueckfrage": …`.
  - `brauchbar` wird nur ohne Rückfrage gesetzt.
  - Nach `_aus_text`: Ein Tag aus `_WUNSCH_IM_TEXT`, dessen Label (ohne Emoji) in der Rückfrage steht, kommt als Wunsch 1.0 dazu, wenn es nicht mehr gesperrt ist und noch fehlt. Das Profil wird über `_profil(...)` neu gebaut.
  - Neue Zeile in `SYSTEM_AENDERN`: „Steht "rueckfrage" dabei, ist die Anweisung die Antwort des Kunden auf diese Frage der App: Sagt er ja, entferne die passenden Ausschlüsse; sonst ändere nichts daran.“

- [ ] **Step 4: Grün.** Die Datei läuft grün, danach die ganze Suite.

### Task 4: Rückfrage in der App

**Files:**
- Modify: `ios/GeschenkeCore/Sources/GeschenkeCore/Modelle.swift`
  - `Profil`: `public var rueckfrage: String?`, Init-Parameter `rueckfrage: String? = nil` am Ende.
  - `ProfilAendernAnfrage`: `let rueckfrage: String?`.
- Modify: `ios/GeschenkeCore/Sources/GeschenkeCore/GeschenkeAPI.swift`: `profilAendern(_:anweisung:rueckfrage: String? = nil)`.
- Modify: `ios/Geschenke/ChatModell.swift`
- Test: `ios/GeschenkeCore/Tests/GeschenkeCoreTests/GeschenkeAPITests.swift`

- [ ] **Step 1: Swift-Tests schreiben.**
  - `testProfilMitRueckfrage`
    - Decodiert `{"zusammenfassung":"","wuensche":[],"ausschluesse":[],"budget_max":null,"rueckfrage":"Kurz nachgefragt: …"}`. Erwartet: `rueckfrage` ist gesetzt.
    - Decodiert ein Profil ohne den Schlüssel. Erwartet: `nil`.
  - `testRueckfrageGehtMitDerAntwortRaus`: `body(...)["rueckfrage"]` ist die Frage.
  - `testOhneRueckfrageKeinFeld`: Der Schlüssel fehlt im Body.

- [ ] **Step 2: Rot** mit dem Docker-Befehl aus den Global Constraints. Kompilierfehler zählt als Rot.

- [ ] **Step 3: Kern umsetzen.**

- [ ] **Step 4: Grün** mit demselben Docker-Befehl.

- [ ] **Step 5: `ChatModell` umbauen.**
  - Neu: `private var vorlaeufig: Profil?`.
  - `profilBauen`: Hat das neue Profil eine nicht-leere `rueckfrage`, passiert Folgendes, und `profil` bleibt `nil`:
    - Die Frage wird als `app`-Nachricht angehängt.
    - `platzhalter = ""`.
    - `vorlaeufig = neu`.
  - `senden`: Ist `vorlaeufig` gesetzt, geht es nach dem Anhängen der Nutzernachricht zu `rueckfrageBeantworten(text)` statt zur Budget- oder KI-Frage.
  - `rueckfrageBeantworten`:
    - setzt `letzteAktion` und läuft in `mitWarten`,
    - ruft `api.profilAendern(vorlaeufig ohne rueckfrage, anweisung: text, rueckfrage: frage)` auf,
    - überschreibt das Budget aus dem Regler wie in `profilBauen`,
    - setzt danach `vorlaeufig = nil` und `profil = neu`.
  - `kannSenden` bleibt unverändert, weil `profil == nil` und die letzte Nachricht von `app` ist.

- [ ] **Step 6: Von Hand prüfen.** Den Diff gegen Review Focus 5 lesen: Bei einem Fehler bleibt `vorlaeufig` stehen, und `nochmal()` ruft `rueckfrageBeantworten` mit demselben Text auf. `ChatModell` wird erst im TestFlight-Build kompiliert, das kommt in den Bericht.

### Task 5: Abnahme
- [ ] Die ganze Suite ist grün, die Zahl kommt in den Bericht.
- [ ] Der lokale Server läuft auf 8792, dazu `nachspiel.py … P15`. Im gespeicherten Profil stehen die Rückfrage oder keine (je nach Antwort der KI). Zusätzlich P07, P08, P09, P10: Die neuen Stichwörter sind da.
- [ ] Vault aktualisieren:
  - `Projekte/geschenke-app/profiltest-fixes.md`: Lukas Entscheidung vom 05.12.2026 im Wortlaut und die Umsetzung.
  - die Übergabe in `Projekte/geschenke-app.md`
  - die Index-Zeile.
