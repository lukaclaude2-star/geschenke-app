import json

import pytest

from app import ideen as ideen_modul
from app.modelle import Ausschluss, Profil, Wunsch
from app.profil import bereinige_profil, wende_aenderung_an
from app.ranking import ist_ausgeschlossen, kandidaten
from tests.test_ranking import aus, produkt

NUR_ERWACHSENE = aus("zielgruppe:kinder")


def schluessel(roh: dict) -> list[str]:
    return [a.schluessel for a in bereinige_profil(roh).ausschluesse]


@pytest.mark.parametrize("roh", [
    {"alter": 18, "fuer_kind": False, "hat_kind": False},
    {"alter": 18},
    {"alter": 13, "fuer_kind": False},
    {"alter": None, "fuer_kind": False, "hat_kind": False},
    {},
])
def test_ohne_kind_keine_kindersachen(roh):
    assert "zielgruppe:kinder" in schluessel(roh)


@pytest.mark.parametrize("roh", [
    {"alter": 6},
    {"alter": 0},
    {"alter": 18, "hat_kind": True},
    {"alter": None, "fuer_kind": True},
])
def test_mit_kind_sind_kindersachen_erlaubt(roh):
    assert "zielgruppe:kinder" not in schluessel(roh)


def test_erwachsenes_alter_schlaegt_fuer_kind():
    # „Meine Tochter, 18“ ist kein kleines Kind, auch wenn die KI fuer_kind setzt.
    assert schluessel({"alter": 18, "fuer_kind": True}) == ["zielgruppe:kinder"]


def test_label_ist_lesbar():
    assert bereinige_profil({}).ausschluesse[0].label == "Kindersachen"


def test_kinderwunsch_tags_fallen_weg_wenn_kindersachen_aus_sind():
    p = bereinige_profil({"alter": 18, "wuensche": [{"tag": "malen"}, {"tag": "kinder"}]})
    assert [w.tag for w in p.wuensche] == ["malen"]


def test_aendern_mit_kind_hebt_ausschluss_auf():
    p = bereinige_profil({"alter": 30})
    assert wende_aenderung_an(p, {"hat_kind": True}).ausschluesse == []


def test_aendern_ohne_angabe_behaelt_ausschluss():
    p = bereinige_profil({"alter": 30})
    assert wende_aenderung_an(p, {"budget_max": 20}).ausschluesse == p.ausschluesse


def test_aendern_ohne_angabe_fuegt_altem_profil_nichts_hinzu():
    p = Profil(zusammenfassung="Nichte, 5", wuensche=[], ausschluesse=[])
    assert wende_aenderung_an(p, {"budget_max": 20}).ausschluesse == []


@pytest.mark.parametrize("abweichung", [
    {"themen": ["malen", "kinder"]},
    {"themen": ["babyspielzeug"]},
    {"lebenslagen": ["baby"]},
    {"titel": "Kinder-Regenschirm zum Bemalen"},
    {"titel": "MARABU KIDS Window Color"},
    {"titel": "Malschürze für Kinder"},
    {"kategorie": "BabyOne"},
])
def test_kindersachen_werden_ausgeschlossen(abweichung):
    assert ist_ausgeschlossen(produkt("a", **abweichung), NUR_ERWACHSENE)


@pytest.mark.parametrize("abweichung", [
    {"titel": "Acrylfarben-Set", "themen": ["malen"]},
    {"titel": "Malen nach Zahlen für Erwachsene", "themen": ["malen", "kinder"]},
    {"titel": "Backen kinderleicht", "themen": ["backen"]},
    {"titel": "Modellbausatz", "beschreibung": "Nicht geeignet für Kinder unter 3 Jahren", "themen": ["modellbau"]},
    {"titel": "Krimispiel", "beschreibung": "Ab 12 Jahren", "themen": ["kinder", "brettspiele"]},
])
def test_erwachsenensachen_bleiben(abweichung):
    assert not ist_ausgeschlossen(produkt("a", **abweichung), NUR_ERWACHSENE)


def test_freundin_18_malt_und_bastelt():
    profil = bereinige_profil({"alter": 18, "wuensche": [{"tag": "malen"}, {"tag": "basteln"}]})
    katalog = [produkt("kind", ["malen", "basteln", "kinder"]), produkt("gross", ["malen"])]
    assert [p.id for _, p in kandidaten(katalog, profil, set())] == ["gross"]


async def test_ideen_bekommen_die_person_und_filtern_kindersachen(monkeypatch):
    gesehen = {}

    async def antwort(system, nutzer, **_):
        gesehen.update(json.loads(nutzer))
        return {"ideen": [{"titel": "Fingerfarben für Kinder", "suchbegriff": "fingerfarben", "themen": ["malen"]},
                          {"titel": "Aquarell-Set", "suchbegriff": "aquarell set", "themen": ["malen"]}]}

    monkeypatch.setattr(ideen_modul, "frage_json", antwort)
    profil = Profil(zusammenfassung="Freundin, 18, malt gern", wuensche=[Wunsch(tag="malen", label="m", gewicht=1)],
                    ausschluesse=[Ausschluss(schluessel="zielgruppe:kinder", label="Kindersachen")])
    karten = await ideen_modul.ideen_karten(profil, 5, set())
    assert [k.titel for k in karten] == ["Aquarell-Set"]
    assert gesehen["person"] == "Freundin, 18, malt gern"


@pytest.mark.parametrize("tag", ["baby", "schwangerschaft"])
def test_lebenslage_mit_baby_erlaubt_kindersachen(tag):
    p = bereinige_profil({"alter": 28, "hat_kind": False, "wuensche": [{"tag": tag}]})
    assert p.ausschluesse == [] and [w.tag for w in p.wuensche] == [tag]
    vorher = bereinige_profil({"alter": 28})
    assert wende_aenderung_an(vorher, {"neue_wuensche": [{"tag": tag}]}).ausschluesse == []
