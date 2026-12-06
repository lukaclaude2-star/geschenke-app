"""Produkte, die zwar im Katalog stehen, aber kein Geschenk für diese Person sind:
Werbeartikel ab 300 Stück, vergangene Termine, Tierbedarf bei Menschen-Wünschen."""
from datetime import date

import pytest

from app.katalog.laden import zeigbar
from app.ranking import bewerte, kandidaten
from tests.test_ranking import produkt, profil

HEUTE = date(2026, 12, 5)


def test_werbeartikel_ab_300_stueck_wird_nicht_gezeigt():
    tasse = produkt("logo", link="https://www.mahlwerck.de/werbeartikel/kaffeetasse-mit-firmenlogo")
    assert [p.id for p in zeigbar([tasse, produkt("gut")])] == ["gut"]


@pytest.mark.parametrize("titel", [
    "Steak & int. Whisky Tasting im MännerMetzger | 25.11.2026",
    "Rum und Zigarren Tasting 5.06.2025",
    'Online Kreativ-Kurs "Adventsgesteck Salbei", 19.11.2026, 18:00 - 19:00 Uhr | 7070010046',
])
def test_vergangene_termine_fallen_raus(titel):
    assert kandidaten([produkt("e", titel=titel)], profil(), set(), heute=HEUTE) == []


@pytest.mark.parametrize("titel", [
    "Schottlands Schätze Whisky & Steak Tasting | 09.12.2026",
    "Steak Tasting im MännerMetzger | 05.12.2026",
    "Schlachtfest mit Wolfgang Müller bei Lucki Maurer | 17.03.-19.03.2027",
    "Holzkorb Lienbacher aus Edelstahl 21.00.209.2",
    "Modalo Etui 54.01.42",
    "Original-Zeitung vom 05.12.2005",
])
def test_kommende_termine_und_andere_zahlen_bleiben(titel):
    assert len(kandidaten([produkt("e", titel=titel)], profil(), set(), heute=HEUTE)) == 1


def hundepflege():
    return produkt("h", titel="Relax-Biocare Hautpflege Dermigard 1l", shop="Fressnapf",
                   themen=("hund", "hautpflege", "tierschutz"))


def test_hautpflege_fuer_hunde_passt_nicht_zum_hautpflege_wunsch():
    assert bewerte(hundepflege(), profil((("hautpflege", 1.0),))) == 0


def test_grastopf_aus_dem_tiershop_passt_nicht_zum_pflanzen_wunsch():
    gras = produkt("g", titel="Catit Senses 2.0 Grastopf", shop="Bitiba", themen=("katze", "pflanzen"))
    assert bewerte(gras, profil((("pflanzen", 1.0),))) == 0


def test_hundeleine_aus_dem_outdoorshop_passt_nicht_zum_wandern():
    leine = produkt("l", titel="Hunter - Leine Freestyle - Hundeleine", shop="Bergfreunde",
                    themen=("hund", "wandern"))
    assert bewerte(leine, profil((("wandern", 1.0),))) == 0


def test_tierbedarf_passt_weiter_zum_tierwunsch():
    assert bewerte(hundepflege(), profil((("hund", 1.0),))) == 1.0


@pytest.mark.parametrize("titel, themen", [
    ("NICI Kuscheltier Mops 25 cm", ("kuscheltiere", "hund")),
    ("Kinderpuzzle ab 7 Jahren - Verspielte Welpen - 150 XXL Teile", ("kuscheltiere", "hund")),
    ("Schmincke Aquarellfarbe Horadam 1/2 Napf, Permanentrot", ("kuscheltiere",)),
    ("Das Vogelhaus Birke als Futterstelle für Vögel", ("kuscheltiere", "voegel")),
])
def test_tiermotiv_fuer_menschen_bleibt_ein_treffer(titel, themen):
    p = produkt("m", titel=titel, shop="NICI", themen=themen)
    assert bewerte(p, profil((("kuscheltiere", 1.0),))) == 1.0
