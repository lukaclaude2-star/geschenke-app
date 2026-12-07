"""Sicherheitscheck 02.12.2026, Runde 2: Rechtstexte passend zum Code, Gesehen-Grenze der App.

Swift lässt sich unter Windows nicht bauen. Die Prüfungen am Swift-Quelltext sichern nur ab, dass
die Fixes nicht verloren gehen; ob sie kompilieren und laufen, prüft erst der iOS-Build in der CI.
"""

import json
import re

from app import main
from app.profil import _HINWEIS_IM_TEXT, _ohne_diagnose
from app.vokabular import HINWEIS
from tests.test_rechtliches_iosrecht import APP, KERN, WURZEL, _abschnitte, _funktion, _roh, _swift


def _beschenkte_person() -> str:
    return _abschnitte("datenschutz")["Angaben über die beschenkte Person"]


def test_beispiele_zur_beschenkten_person_passen_zum_code():
    text = _beschenkte_person()
    assert "Arthrose: nichts Fummeliges" not in json.dumps(_roh(), ensure_ascii=False)
    # Was der Text als gespeicherte Folge zeigt, macht der Code aus „Arthrose“ und lässt es stehen.
    folge = "Hände eingeschränkt: nichts Fummeliges"
    assert f"„{folge}“" in text
    assert any(muster.search("Opa hat Arthrose") and h == folge for muster, h in _HINWEIS_IM_TEXT)
    assert _ohne_diagnose([HINWEIS + folge]) == [HINWEIS + folge]
    # Was der Text als gestrichen beschreibt, streicht der Code wirklich.
    assert "„Diabetes: kein Zucker“" in text
    assert _ohne_diagnose([HINWEIS + "Diabetes: kein Zucker"]) == [HINWEIS + "kein Zucker"]


def test_name_der_person_ohne_absolutes_versprechen():
    text = _beschenkte_person()
    assert "nie übertragen" not in text
    assert "fragt die App nicht nach dem Namen der Person" in text
    assert "schreib ihn bitte auch nicht hinein" in text


def test_besonders_geschuetzte_daten_ehrlich_beschrieben():
    text = _beschenkte_person()
    for pflicht in ("Art. 9 DSGVO", "nie nach Krankheiten", "keine Diagnosen im Profil zu speichern",
                    "Eine KI kann sich aber irren", "nur zur Verarbeitung", "noch Groq speichern"):
        assert pflicht in text, pflicht
    # Keine Ausnahme nach Art. 9 Abs. 2 behaupten, die nicht geprüft ist.
    assert "Art. 9 Abs. 2" not in json.dumps(_roh(), ensure_ascii=False)


def test_zustimmung_nennt_beide_rechtsgrundlagen_ohne_neue_version():
    ansicht = _swift(APP / "KiEinwilligungView.swift")
    assert "Art. 6 Abs. 1 lit. b" in ansicht
    assert "Für Angaben über die beschenkte Person" in ansicht and "Art. 6 Abs. 1 lit. f" in ansicht
    # Version 2 ist noch unveröffentlicht: Der neue Satz braucht keine weitere Neuzustimmung.
    assert re.search(r"kiEinwilligungVersion = 2\b", _swift(KERN / "AppDaten.swift"))


def test_kartenanfragen_schicken_gekuerzte_gesehen_listen():
    rumpf = _funktion(_swift(APP / "KartenStapelModell.swift"), "func nachladen()")
    assert "GesehenGrenze.gekuerzt(" in rumpf
    assert "p.gesehen + imStapel" not in rumpf.split("GesehenGrenze.gekuerzt(")[1]
    assert "gesehen: gesehen[i]" in rumpf and "gesehen: gesehen[0]" in rumpf


def test_gesehen_grenze_der_app_passt_unter_die_servergrenze():
    """Selbst mit den längsten Katalog-IDs (74 Zeichen, siehe main.py) belegen die gesehenen IDs
    höchstens ein Viertel des Megabytes; der Rest bleibt für bis zu 12 Profile."""
    grenze = _funktion(_swift(KERN / "Modelle.swift"), "public enum GesehenGrenze")
    maximum = int(re.search(r"static let maximum = ([\d_]+)", grenze).group(1).replace("_", ""))
    assert maximum == 3_000
    assert len(json.dumps(["x" * 74] * maximum).encode()) < main.MAX_ANFRAGE_BYTES / 4


def test_zu_grosse_anfrage_hat_eine_eigene_meldung():
    meldungen = _swift(APP / "URLSessionTransport.swift")
    assert re.search(r'case \.server\(413\): return "[^"]+"', meldungen)


def test_checkliste_altersfreigabe_ehrlich_zu_dessous():
    text = (WURZEL / "docs" / "app-store" / "checkliste.md").read_text(encoding="utf-8")
    assert "über `ramsch.json` aus dem Katalog" not in text
    assert "`GESPERRT_MUSTER`" in text
    for pflicht in ("Mature or Suggestive Themes", "Sexual Content or Nudity", "Dessous bleiben drin",
                    "Dessous gesperrt", "age-ratings-values-and-definitions"):
        assert pflicht in text, pflicht
