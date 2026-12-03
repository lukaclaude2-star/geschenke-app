# Token-Schutz mit App Attest: Bauplan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Schritte als Checkboxen.

**Goal:** Ohne gemeinsames Geheimnis in der App kommt nur eine echte Copperlid-App an die KI-Routen.

**Architecture:** `app/appattest.py` prüft Apples Bestätigungen und Signaturen (rein, ohne FastAPI).
`app/anmeldung.py` siegelt Aufgabe, Ausweis und Sitzung per HMAC und stellt die Routen. Im Swift-Kern holt ein
Aktor die Sitzung über ein `Echtheit`-Protokoll; nur das App-Ziel kennt DeviceCheck.

**Tech Stack:** FastAPI, cryptography 50.0.2, cbor2 6.3.0, Swift 6.2 (Modus 5), DeviceCheck.

**Spec:** `docs/superpowers/specs/2026-12-01-token-schutz-design.md`

## Global Constraints

- Keine Datenbank. Aufgabe 5 Minuten, Sitzung 1 Stunde, Ausweis ohne Ablauf.
- App-ID `<APPLE_TEAM_ID>.de.luka.geschenke`; nur aaguid `appattest` + 7 Nullbytes.
- Schlüssel-ID nie in Logs, Zählung oder KI (Grundbaustein 10).
- Keine Commits, kein Push, nichts in Render ohne Lukas Auftrag.

## Review Focus

- Kaputte Eingaben (kein CBOR, kein Base64, falsche Typen, leere Kette) → 401/422, nie 500.
- Siegel eines Zwecks als anderer Zweck vorgelegt → abgelehnt.
- Einstellungen fehlen → 503, kein Durchlass; leerer `APP_TOKEN` lässt nichts durch.
- Viele Anfragen zugleich beim ersten Start → genau eine Anmeldung.
- Ausweis passt nicht mehr (neues iPhone, Geheimnis gewechselt) → genau eine Neuanmeldung, keine Schleife.

## Task 1: Apple-Prüfung

**Files:** `app/appattest.py`, `app/apple_app_attest_root.pem`, `tests/apple_fake.py`, `tests/test_appattest.py`

**Produces:** `pruefe_bestaetigung(objekt, aufgabe, schluessel_id, app_id, wurzel=None, jetzt=None) -> bytes`
(öffentlicher Punkt), `pruefe_signatur(objekt, aufgabe, punkt, app_id) -> None`, `NichtEcht`.

- [x] Tests mit eigener Kette: gültig, und je ein Fall pro Prüfpunkt im Design; kaputte Eingaben
- [x] rot, umsetzen, grün

## Task 2: Anmeldung am Server

**Files:** `app/anmeldung.py`, `app/config.py`, `app/main.py`, `app/drossel.py`, `requirements.txt`, `render.yaml`, `tests/test_anmeldung.py`

**Produces:** `POST /anmeldung/aufgabe` → `{aufgabe}`; `/anmeldung/ausweis` `{aufgabe, schluessel_id, bestaetigung}`
→ `{ausweis, sitzung}`; `/anmeldung/sitzung` `{aufgabe, ausweis, signatur}` → `{sitzung}`.
`pruefe_sitzung(text) -> str | None` (Schlüssel-ID).

- [x] Tests: voller Ablauf, abgelaufen, verändert, falscher Zweck, 503 ohne Einstellungen, Gerätegrenze, alter Token
- [x] rot, umsetzen, grün

## Task 3: App

**Files:** Kern `Zugang.swift`, `GeschenkeAPI.swift`, Tests; App `AppAttestEchtheit.swift`, `Konfiguration.swift`,
`EinstellungenView.swift`, `AppZustand.swift`, `URLSessionTransport.swift`, `project.yml`

- [x] Kern-Tests: gleichzeitige Anfragen, eine Wiederholung bei 401, keine Anmeldung ohne Zustimmung, ungültiger Ausweis
- [x] umsetzen, `swift test` grün; App-Ziel übersetzt erst die CI

## Task 4: Build und Texte

**Files:** `testflight.yml`, `ios-build.yml`, `rechtliches.json`, `PrivacyInfo.xcprivacy`, `README.md`

- [x] `APP_TOKEN` aus beiden Workflows, Release-Schritt weg, Texte ergänzen, alle Tests grün
