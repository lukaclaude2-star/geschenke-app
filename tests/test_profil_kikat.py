"""REC-03: Diagnosen und Religion nie selbst ins Profil, nur was fürs Geschenk folgt.
SRV-9: KI-Freitexte gekürzt, Profil-Änderung schickt ein kompaktes Profil."""

import json

import pytest

from app import profil as profil_modul
from app.modelle import Ausschluss, ChatNachricht, Profil, Wunsch
from app.profil import MAX_WORT, MAX_ZUSAMMENFASSUNG, bereinige_profil, profil_aendern, wende_aenderung_an

HEIKEL = ("diabet", "muslim", "rollstuhl", "blind", "arthrose", "allergie", "krebs", "jüd", "christ")


def hinweise(p: Profil) -> list[str]:
    return [a.schluessel for a in p.ausschluesse if a.schluessel.startswith("hinweis:")]


async def aus_gespraech(monkeypatch, text: str, roh: dict | None = None) -> Profil:
    async def ki(*_, **__):
        return roh or {}
    monkeypatch.setattr(profil_modul, "frage_json", ki)
    return await profil_modul.profil_aus_gespraech([ChatNachricht(rolle="app", text="Für wen?"),
                                                    ChatNachricht(rolle="nutzer", text=text)])


def test_prompt_nimmt_nur_die_folge_auf():
    for system in (profil_modul.SYSTEM_AUS_GESPRAECH, profil_modul.SYSTEM_AENDERN):
        assert "Krankheiten, Diagnosen, Behinderungen, Religion und Glaube kommen nie selbst ins Profil" in system
        assert "„hat Diabetes“ → Hinweis „kein\nZucker“" in system


async def test_diagnose_der_ki_wird_zur_folge(monkeypatch):
    p = await aus_gespraech(monkeypatch, "Opa, 70, liest gern", roh={
        "zusammenfassung": "Opa, 70",
        "hinweise": ["Diabetes: kein Zucker", "Muslim: kein Schweinefleisch", "Krebs: nichts Anstrengendes",
                     "Jüdischer Glaube: nichts mit Weihnachten"]})
    assert hinweise(p) == ["hinweis:kein Zucker", "hinweis:kein Schweinefleisch", "hinweis:nichts Anstrengendes",
                           "hinweis:nichts mit Weihnachten"]


async def test_harmlose_hinweise_bleiben_wie_sie_sind(monkeypatch):
    roh = ["wenig Platz: nichts Großes", "Fan vom BVB: kein anderer Verein",
           "Mann gestorben: nichts Romantisches", "Anfängerin beim Malen"]
    p = await aus_gespraech(monkeypatch, "Tante", roh={"hinweise": roh})
    assert hinweise(p) == [f"hinweis:{h}" for h in roh]


async def test_gleiche_folge_steht_nur_einmal_drin(monkeypatch):
    p = await aus_gespraech(monkeypatch, "Opa", roh={"hinweise": ["Diabetes: kein Zucker", "kein Zucker"]})
    assert hinweise(p) == ["hinweis:kein Zucker"]


async def test_hinweis_nur_mit_diagnose_ohne_folge_bleibt(monkeypatch):
    # Ohne Folge gibt es nichts zu behalten; löschen hieße, eine Einschränkung zu vergessen.
    p = await aus_gespraech(monkeypatch, "Opa", roh={"hinweise": ["Diabetes:"]})
    assert hinweise(p) == ["hinweis:Diabetes:"]


@pytest.mark.parametrize("text, erwartet", [
    ("sitzt im Rollstuhl", "hinweis:nichts zum Laufen oder Stehen, kein Fahrrad"),
    ("sie ist blind", "hinweis:nichts, was man sehen muss"),
    ("hat Arthrose", "hinweis:Hände eingeschränkt: nichts Fummeliges"),
])
async def test_hinweise_aus_dem_text_nennen_keine_diagnose(monkeypatch, text, erwartet):
    p = await aus_gespraech(monkeypatch, text)
    assert erwartet in hinweise(p)
    assert not any(wort in h.lower() for h in hinweise(p) for wort in HEIKEL)


async def test_ki_hinweis_mit_diagnose_weicht_dem_geprueften(monkeypatch):
    p = await aus_gespraech(monkeypatch, "sitzt im Rollstuhl", roh={"hinweise": ["Rollstuhl: nichts Fummeliges"]})
    assert hinweise(p) == ["hinweis:nichts zum Laufen oder Stehen, kein Fahrrad"]


def test_tierallergie_ohne_das_wort_allergie():
    p = bereinige_profil({"tierallergien": [{"tier": "katze", "mag_tier": True}]})
    assert hinweise(p) == ["hinweis:Katze: nur Motive, keine Tierhaltung oder Begegnung"]


async def test_alter_hinweis_mit_diagnose_verschwindet_beim_aendern(monkeypatch):
    async def ki(*_, **__):
        return {"neue_wuensche": [{"tag": "hund", "gewicht": 1}]}
    monkeypatch.setattr(profil_modul, "frage_json", ki)
    alt = Profil(zusammenfassung="Opa", wuensche=[Wunsch(tag="garten", label="Garten", gewicht=1.0)],
                 ausschluesse=[Ausschluss(schluessel="hinweis:Diabetes: kein Zucker", label="x")], budget_max=None)
    neu = await profil_aendern(alt, "er hat jetzt einen Hund")
    assert hinweise(neu) == ["hinweis:kein Zucker"]


def test_zusammenfassung_wird_gekuerzt():
    p = bereinige_profil({"zusammenfassung": "Oma " * 2000})
    assert 0 < len(p.zusammenfassung) <= MAX_ZUSAMMENFASSUNG
    alt = Profil(zusammenfassung="Oma", wuensche=[], ausschluesse=[], budget_max=None)
    p = wende_aenderung_an(alt, {"zusammenfassung": "Opa " * 2000})
    assert 0 < len(p.zusammenfassung) <= MAX_ZUSAMMENFASSUNG


def test_langer_wort_ausschluss_wird_auf_seinen_anfang_gekuerzt():
    p = bereinige_profil({"ausschluesse": ["wort:" + "haselnuss" * 20]})
    assert [a.schluessel for a in p.ausschluesse if a.schluessel.startswith("wort:")] == [
        "wort:" + ("haselnuss" * 20)[:MAX_WORT]]


async def test_aendern_schickt_kompaktes_profil_ohne_labels(monkeypatch):
    gesehen = {}

    async def ki(system, nutzer, **_):
        gesehen["nutzer"] = nutzer
        return {"neue_wuensche": [{"tag": "hund", "gewicht": 1}]}
    monkeypatch.setattr(profil_modul, "frage_json", ki)
    alt = Profil(zusammenfassung="Oma, 70", wuensche=[Wunsch(tag="garten", label="Gärtnern", gewicht=1.0)],
                 ausschluesse=[Ausschluss(schluessel="farbe:schwarz", label="Schwarz")],
                 budget_min=10, budget_max=50)
    await profil_aendern(alt, "sie hat jetzt einen Hund")
    daten = json.loads(gesehen["nutzer"])
    assert daten == {"profil": {"zusammenfassung": "Oma, 70", "wuensche": [{"tag": "garten", "gewicht": 1.0}],
                                "ausschluesse": ["farbe:schwarz"], "budget_min": 10, "budget_max": 50},
                     "anweisung": "sie hat jetzt einen Hund"}
    alt_format = json.dumps({"profil": alt.model_dump(), "anweisung": "sie hat jetzt einen Hund"},
                            ensure_ascii=False)
    assert "label" not in gesehen["nutzer"] and len(gesehen["nutzer"]) < len(alt_format)
