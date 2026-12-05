# Token-Schutz mit App Attest: Design

Stand 01.12.2026. Von Luka abgenommen und auf Branch `token-schutz` gebaut, noch nicht ausgeliefert.

## Warum

In jeder Copperlid-App steckt derselbe `APP_TOKEN` (Info.plist). Wer ihn herausliest, kann von überall
die KI-Routen aufrufen und das gemeinsame Gratis-Kontingent bei Groq leeren (je Modell 1.000 Anfragen
und 200.000 Tokens am Tag). Heute bremst nur die Drossel je IP, und IPs lassen sich wechseln.

## Ziele

- In der App steckt kein gemeinsames Geheimnis mehr.
- Nur eine echte, von unserem Team signierte Copperlid-App auf einem echten Gerät bekommt Zugang.
- Keine Datenbank, weiter Render Free. Neustarts und Schlaf melden niemanden ab.
- Der Nutzer merkt nichts: keine Anmeldung, kein Konto.

## Nicht-Ziele

- Schutz gegen jemanden, der ein eigenes, manipuliertes iPhone benutzt. Das kann App Attest nicht ganz
  verhindern; die Grenze je Gerät hält den Schaden klein.
- Betrugsbewertung über Apple-Belege (Receipts): bräuchte Speicher.
- Konten, Geräteverwaltung, Sperrlisten.

## Was schiefgehen darf und was nicht

- **Nicht:** Ein Ausfall bei Apple sperrt bestehende Nutzer aus. → Erneuern läuft nur über unseren Server.
- **Nicht:** Der alte Token bleibt nach der Umstellung gültig. Dann wäre alles umsonst.
- **Darf:** Neuinstallationen warten, solange Apples Dienst gestört ist (verständliche Meldung).

## Wege

| Weg | Für | Gegen |
|---|---|---|
| **A. App Attest ohne Speicher (gewählt, Luka 01.12.)** | kein Geheimnis in der App, kein Betrieb | Zähler und „schon benutzt“ werden nicht dauerhaft geprüft |
| B. App Attest mit Datenbank | strengste Prüfung, einzelne Geräte sperrbar | Datenbank pflegen, mehr Daten über Nutzer |
| C. Nur Token je Release wechseln | sofort fertig | bleibt auslesbar |

## Ablauf

**Einmal je Installation (Ausweis holen):**

1. App holt eine Aufgabe: `POST /anmeldung/aufgabe` → zufälliger Wert mit Ablauf (5 Minuten) und HMAC des Servers.
2. App erzeugt mit `DCAppAttestService` einen Schlüssel (liegt in der Secure Enclave, nicht auslesbar) und
   lässt ihn von Apple bestätigen (`attestKey`).
3. `POST /anmeldung/ausweis` mit Schlüssel-ID, Bestätigung und Aufgabe. Der Server prüft alles und gibt einen
   **Ausweis** zurück: öffentlicher Schlüssel + Schlüssel-ID + Ausstelldatum, vom Server per HMAC besiegelt.

**Regelmäßig (Sitzung holen):**

4. App holt eine neue Aufgabe, signiert sie mit dem Schlüssel (`generateAssertion`) und schickt Ausweis +
   Signatur an `POST /anmeldung/sitzung`.
5. Der Server prüft sein Siegel und die Signatur mit dem Schlüssel aus dem Ausweis und gibt eine **Sitzung**
   zurück (1 Stunde, HMAC, enthält die Schlüssel-ID).
6. KI-Anfragen tragen die Sitzung als `Authorization: Bearer …`. Bei 401 holt die App einmal eine neue und
   wiederholt die Anfrage.

Der Ausweis ist der Grund, warum es ohne Datenbank geht: Den öffentlichen Schlüssel hebt die App auf, nicht
der Server. Ein kopierter Ausweis ist ohne den Schlüssel in der Secure Enclave wertlos. Apple wird nur beim
ersten Mal gefragt; laut Apple wird `attestKey` typischerweise „once per user per device“ aufgerufen.

## Server

**Neu `app/anmeldung.py`:** Aufgabe, Ausweis, Sitzung, die drei Routen.
**Neu `app/appattest.py`:** reine Prüfung, ohne FastAPI, damit einzeln testbar.

Prüfung der Bestätigung (Apple, „Validating apps that connect to your server“):

1. Zertifikatskette aus `x5c` bis zu Apples App-Attest-Root (als Datei im Repo, nicht zur Laufzeit geladen),
   inklusive Gültigkeitszeitraum und CA-Eigenschaft des Zwischenzertifikats.
2. `nonce = SHA256(authData || SHA256(aufgabe))` steht in der Erweiterung `1.2.840.113635.100.8.2`.
3. SHA256 des öffentlichen Schlüssels (unkomprimiert, X9.62) = Schlüssel-ID.
4. `rpIdHash` = SHA256 von `<Team-ID>.de.luka.geschenke`.
5. Zähler = 0.
6. `aaguid` = `appattest` + sieben Nullbytes. Entwicklungswerte werden abgelehnt.
7. `credentialId` = Schlüssel-ID.
8. Ab iOS 27 hängt Apple Erweiterungen an. Fehlt `apple_validation_category_01`, ist das in Ordnung
   (Mindestversion ist iOS 26); ist sie da, muss sie 2 (TestFlight) oder 4 (App Store) sein. Die Buildnummer wird nicht geprüft.

Den Schlüssel immer aus dem Zertifikat nehmen. Keine feste Länge von `authData` annehmen (wegen Punkt 8).

Prüfung der Signatur (Sitzung): Aufgabe gültig, `rpIdHash` passt, ECDSA-Signatur über
`SHA256(authData || SHA256(aufgabe))` passt, Zähler > 0. Dass der Zähler steigt, prüfen wir nicht (Preis von Weg A).

**Wiederholen einer abgefangenen Anmeldung** geht höchstens 5 Minuten lang und liefert nur eine Sitzung für
dasselbe Gerät, also mit derselben Gerätegrenze.

**Siegel:** Aufgabe, Ausweis und Sitzung tragen je einen eigenen Zweck im HMAC, damit nichts davon als etwas
anderes durchgeht. Vergleich mit `hmac.compare_digest`.

**Drossel:** Zusätzlich zur IP gilt dieselbe Grenze je Schlüssel-ID (15/min, 200/Tag), im selben
Arbeitsspeicher-Zähler und mit demselben Salz gehasht. `/anmeldung/*` ist je IP gedrosselt (eigener Zähler),
mit kleiner Höchstgröße für den Rumpf.

**Neue Einstellungen (nur Render, nie im Repo):** `ANMELDE_GEHEIMNIS` (mind. 32 zufällige Bytes; muss gleich bleiben,
ein Wechsel lässt alle Geräte neu anfragen) und `APPLE_TEAM_ID`. Fehlt eines, antworten die Anmelderouten mit 503
und nichts wird durchgelassen.

**Neue Pakete (feste Versionen):** `cryptography`, `cbor2`.

## App

- `GeschenkeCore`: Statt eines festen Tokens bekommt `GeschenkeAPI` einen asynchronen Anbieter
  (`Zugang`-Protokoll: `sitzung()` und `verwerfen()`). Das Holen, Erneuern und die eine Wiederholung bei 401
  liegen im Kern und sind ohne Gerät testbar.
- App-Ziel: dünne Hülle um `DCAppAttestService` (Aktor, damit gleichzeitige Anfragen nur eine Anmeldung auslösen).
- Anmeldung erst bei der ersten echten Anfrage, also **nach** der KI-Zustimmung (`darfSenden`).
- Schlüssel-ID und Ausweis liegen in UserDefaults. Nach Neuinstallation oder Gerätewechsel passt der Schlüssel
  nicht mehr: Dann verwirft die App beides und meldet sich einmal neu an. „Alle Daten löschen“ löscht sie mit.
- `serverUnavailable`: mit demselben Schlüssel später nochmal. Jeder andere Fehler: Schlüssel verwerfen, einmal neu.
- `isSupported == false`: Meldung statt Absturz. Einen Umweg ohne App Attest gibt es nicht.
- Entwurf der Meldung bei Apple-Störung: „Die Anmeldung bei Apple klappt gerade nicht. Versuch es in ein paar Minuten nochmal.“
- Entfällt: `AppToken` in `project.yml`, `Konfiguration.token`, das Token-Feld in den Einstellungen.
- Neu: Entitlement `com.apple.developer.devicecheck.appattest-environment = production`. TestFlight und Store
  benutzen laut Apple ohnehin immer production.

## Build

- `testflight.yml`: `APP_TOKEN` raus. Automatisches Signieren muss die Fähigkeit „App Attest“ an der App-ID
  mitziehen; ob das klappt, zeigt erst der erste Build. Sonst schaltet Luka sie im Developer-Portal ein.
- `ios-build.yml`: bleibt als Übersetzungsprobe, aber ohne `APP_TOKEN` und ohne Release nach
  `geschenke-releases`. **Damit endet der SideStore-Weg** (Luka hat zugestimmt). Das Repo und die
  Download-Route auf dem Server bleiben vorerst; Löschen ist eine eigene Frage.

## Datenschutz

- Der Server speichert dauerhaft nichts Neues. Im Arbeitsspeicher liegt je Gerät ein gehashter Zähler, höchstens einen Tag.
- `rechtliches.json`: Absatz zum Zählen um die Geräte-Kennung ergänzen, Abschnitt „Apple“ um die Echtheitsprüfung.
- `PrivacyInfo.xcprivacy`: Kommentar zu UserDefaults anpassen. Ob die Schlüssel-ID bei Apple als „Geräte-ID“
  anzugeben ist, vor dem Einreichen mit dem Skill `sicherheit-recht-check` klären.

## Abgleich mit den Grundbausteinen

- **9 (Geheimnisse auf dem Server):** wird gestärkt, die App enthält keines mehr.
- **10 (Datensparsam):** Wortlaut eingehalten (kein Login, an die KI geht keine Gerätekennung), aber **berührt**:
  Unser Server sieht künftig eine Schlüssel-ID je Installation, und Apple erfährt von der Echtheitsprüfung.
  Die Schlüssel-ID darf nie in Logs, in die Zählung oder an die KI gelangen. Luka muss dem ausdrücklich zustimmen.
- **11 (Kostenlos):** eingehalten.

## Umstellung

1. Server ausliefern: nimmt **Sitzung oder** alten `APP_TOKEN` an. Nichts bricht.
2. TestFlight-Build mit App Attest, Luka prüft am iPhone.
3. `APP_TOKEN` in Render leeren, GitHub-Secret löschen. Ab hier ist der alte Token tot, TestFlight 1.0 (6) und
   SideStore-Versionen funktionieren nicht mehr.
4. Den alten Zweig in `pruefe_token` entfernen.

**Rückweg** bis Schritt 4: `APP_TOKEN` in Render wieder eintragen.

Empfohlene Reihenfolge: **vor** dem großen Test, damit der Test die echte Anmeldung mitprüft. `anonyme-zaehlung`
ändert ebenfalls `main.py`, `PrivacyInfo` und `rechtliches.json`; beim späteren Merge sind dort kleine Konflikte zu erwarten.

## Tests

- pytest mit selbst erzeugter Zertifikatskette: gültiger Fall und je ein Fall für jede Prüfung oben (falsche
  Kette, abgelaufenes Zertifikat, falsche Nonce, falsche Team-ID, Zähler ≠ 0, `appattestdevelop`, falsche
  Schlüssel-ID, falsche Kategorie, fehlende Kategorie).
- Aufgabe abgelaufen oder verändert, Ausweis verändert, Sitzung abgelaufen, Siegel mit falschem Zweck, leere Einstellungen.
- Swift-Kern: eine Anmeldung bei gleichzeitigen Anfragen, genau eine Wiederholung bei 401, keine Anmeldung ohne Zustimmung.
- Am iPhone (nur Luka, TestFlight): Erststart, zweiter Start, nach Stunden, Flugmodus, löschen und neu installieren.
  **Die Echtheitsprüfung selbst lässt sich ohne echtes Gerät nicht testen.**

## Offen beim Bauen

- Root-Zertifikat von apple.com/certificateauthority/private holen und den Fingerabdruck unabhängig gegenprüfen.
- Team-ID steht als Secret `APPLE_TEAM_ID` in GitHub, muss zusätzlich nach Render (trägt Luka ein).
- Namen, Dateiaufteilung und genaue Byte-Formate entscheidet der Umsetzer.

## Meine Festlegungen (bitte beim Lesen prüfen)

- Sitzung 1 Stunde, Aufgabe 5 Minuten, Ausweis ohne Ablauf.
- Gerätegrenze gleich der IP-Grenze.
- Keine Ausnahme für Geräte ohne App Attest.

## Quellen

- https://developer.apple.com/documentation/devicecheck/validating-apps-that-connect-to-your-server
- https://developer.apple.com/documentation/devicecheck/establishing-your-app-s-integrity
- https://developer.apple.com/documentation/devicecheck/preparing-to-use-the-app-attest-service
- https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.devicecheck.appattest-environment
- https://developer.apple.com/videos/play/wwdc2026/201/
- https://developer.apple.com/forums/thread/825302
