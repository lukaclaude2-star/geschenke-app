"""Sicherheitscheck Runde 4: Profil ändern, heikle Sätze (REC-03), Budget aus KI-JSON."""

import json
import math

import pytest

from app import gegencheck
from app import ideen as ideen_modul
from app import profil as profil_modul
from app.ideen import ideen_karten
from app.modelle import MAX_BUDGET, MAX_TEXT, Ausschluss, Profil, Wunsch
from app.profil import profil_aendern, wende_aenderung_an
from app.vokabular import ohne_heikle_saetze
from tests.test_ranking import produkt

WUENSCHE = [Wunsch(tag="garten", label="g", gewicht=1.2)]
AUSSCHLUESSE = [Ausschluss(schluessel="farbe:schwarz", label="x")]

# So schickt eine ältere App-Version ein Profil, das vor REC-03 entstanden ist.
VOM_HANDY = {"zusammenfassung": "Opa, 70. Er hat Parkinson. Liest gern.",
             "wuensche": [{"tag": "lesen", "label": "Lesen", "gewicht": 1.0}],
             "ausschluesse": [{"schluessel": "hinweis:Parkinson: nichts Fummeliges", "label": "x"},
                              {"schluessel": "wort:nuss", "label": "x"}]}


def fange_ki_ab(monkeypatch, modul, antwort: dict) -> list[str]:
    gesendet: list[str] = []

    async def ki(_system, nutzer, *_, **__):
        gesendet.append(nutzer)
        return antwort
    monkeypatch.setattr(modul, "frage_json", ki)
    return gesendet


def test_zusammenfassung_vom_handy_ohne_heiklen_satz():
    p = Profil.model_validate(VOM_HANDY)
    assert p.zusammenfassung == "Opa, 70. Liest gern."
    # Hinweise und Ausschlüsse sind harte Angaben: Die fasst der Filter nie an.
    assert [a.schluessel for a in p.ausschluesse] == ["hinweis:Parkinson: nichts Fummeliges", "wort:nuss"]


def test_modell_filtert_vor_dem_kuerzen():
    """Gekürzt zuerst, würde aus „krank“ am Schnitt „kran“ und rutschte durch."""
    lang = "Oma " * 498 + "ist krank. Mag Tee."
    assert lang.index("krank") + len("kran") == MAX_TEXT
    zusammenfassung = Profil(zusammenfassung=lang, wuensche=[], ausschluesse=[]).zusammenfassung
    assert zusammenfassung == "Mag Tee."


async def test_gegencheck_bekommt_keinen_heiklen_satz(monkeypatch):
    gesendet = fange_ki_ab(monkeypatch, gegencheck, {"raus": []})
    await gegencheck.ohne_unpassende([produkt("a")], Profil.model_validate(VOM_HANDY))
    assert json.loads(gesendet[0])["person"] == "Opa, 70. Liest gern."


async def test_ideen_bekommen_keinen_heiklen_satz(monkeypatch):
    gesendet = fange_ki_ab(monkeypatch, ideen_modul, {"ideen": []})
    await ideen_karten(Profil.model_validate(VOM_HANDY), 5, set())
    assert json.loads(gesendet[0])["person"] == "Opa, 70. Liest gern."


async def test_aendern_schickt_keinen_heiklen_satz(monkeypatch):
    gesendet = fange_ki_ab(monkeypatch, profil_modul, {"neue_wuensche": [{"tag": "garten", "gewicht": 1.0}]})
    await profil_aendern(Profil.model_validate(VOM_HANDY), "gärtnert jetzt auch")
    assert json.loads(gesendet[0])["profil"]["zusammenfassung"] == "Opa, 70. Liest gern."


async def test_aendern_mit_heiklem_satz_verlangt_trotzdem_eine_aenderung(monkeypatch):
    """Sonst gälte {} als Änderung (der alte Satz fällt ja weg), die Ersatzmodelle kämen nicht dran
    und „nichts in Rot“ ginge verloren (Grundbaustein 3)."""
    # Ohne Validator gebaut: prüft brauchbar selbst, auch wenn das Modell den Satz schon filtert.
    alt = Profil.model_construct(zusammenfassung="Oma, gärtnert. Sie hat Diabetes.", wuensche=WUENSCHE,
                                 ausschluesse=AUSSCHLUESSE, budget_min=None, budget_max=50.0)
    gefragt = {}

    async def ki(*_, brauchbar=None, **__):
        gefragt["leer"] = brauchbar({})
        gefragt["unveraendert"] = brauchbar({"zusammenfassung": alt.zusammenfassung})
        gefragt["rot"] = brauchbar({"neue_ausschluesse": ["farbe:rot"]})
        return {"neue_ausschluesse": ["farbe:rot"]}
    monkeypatch.setattr(profil_modul, "frage_json", ki)
    neu = await profil_aendern(alt, "nichts in Rot mehr")
    assert gefragt == {"leer": False, "unveraendert": False, "rot": True}
    assert [a.schluessel for a in neu.ausschluesse] == ["farbe:schwarz", "farbe:rot"]
    assert neu.zusammenfassung == "Oma, gärtnert."


@pytest.mark.parametrize("satz", [
    "Sie pflegt ihre kranke Mutter.", "Er ist seit Jahren kranker Rentner.", "Das Kind ist krankes Kind.",
    "Sie kümmert sich um ihren kranken Vater.", "Er ist herzkrank.", "Eine Krankheit hat sie geschwächt.",
    "Sie hatte einen Schlaganfall.", "Nach zwei Schlaganfällen.", "Er hat Asthma.", "Sie ist Asthmatikerin.",
    "Sie ist querschnittsgelähmt.", "Er ist seit dem Unfall gelähmt.", "Seit der Querschnittslähmung.",
    "Sie hat HIV.", "Er ist HIV-positiv.",
])
def test_heikle_saetze_auch_gebeugt_und_haeufige_diagnosen(satz):
    assert ohne_heikle_saetze(f"Meine Tante, 50. {satz} Liest gern.") == "Meine Tante, 50. Liest gern."


@pytest.mark.parametrize("satz", [
    "Sie ist Krankenschwester.", "Er arbeitet als Krankenpfleger.", "Sie ist Krankenhausapothekerin.",
    "Er arbeitet im Krankenhaus.", "Sie mag Ms. Marvel.", "Er hat einen neuen Kleiderschrank.",
])
def test_berufe_und_harmloses_bleiben(satz):
    text = f"Meine Tante, 50. {satz}"
    assert ohne_heikle_saetze(text) == text


MIT_BUDGET = Profil(zusammenfassung="Oma", wuensche=WUENSCHE, ausschluesse=AUSSCHLUESSE, budget_min=20.0,
                    budget_max=50.0)


@pytest.mark.parametrize("wert", [math.nan, math.inf, -math.inf, "80", MAX_BUDGET + 1, 1e300, True, False, 0, -5,
                                  [80], {"wert": 80}])
def test_ungueltiges_ki_budget_behaelt_das_limit(wert):
    """Das Budget ist ein harter Filter: Ein kaputter Wert der KI darf ihn nicht still aufheben."""
    neu = wende_aenderung_an(MIT_BUDGET, json.loads(json.dumps({"budget_max": wert, "budget_min": wert})))
    assert (neu.budget_min, neu.budget_max) == (20.0, 50.0)


def test_nur_ausdrueckliches_null_heisst_egal():
    neu = wende_aenderung_an(MIT_BUDGET, {"budget_max": None})
    assert (neu.budget_min, neu.budget_max) == (20.0, None)
    assert wende_aenderung_an(MIT_BUDGET, {"budget_min": None}).budget_min is None
    assert wende_aenderung_an(MIT_BUDGET, {"budget_max": 80}).budget_max == 80.0
    assert wende_aenderung_an(MIT_BUDGET, {}).budget_max == 50.0
