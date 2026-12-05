"""IOS-01/02/07 (Sperre für alle, Ab-18-Filter), SRV-3/4/7 (Zeitgrenze, begrenzte Caches, nicht im Event-Loop)."""

import random
import threading

import pytest

from app import karten, ranking
from app.modelle import KartenAnfrage, KartenSammelAnfrage, SammelPerson
from app.ranking import (ABWECHSLUNGS_ABZUG, _erstes_thema, _gierig, ist_ausgeschlossen, ist_gesperrt,
                         kandidaten)
from app.vokabular import UNTER_18
from tests.test_ranking import aus, produkt, profil


@pytest.mark.parametrize("titel, kategorie", [
    ("Satisfyer Pro 2", ""), ("Vibrator mit Fernbedienung", ""), ("Zigarrentabak Vanille", ""),
    ("Erotik-Apartment für zwei", "Erlebnis"), ("Cannabis Leaf T-Shirt", ""), ("Rum und Zigarren Tasting", ""),
    ("Samen-Set", "Tabaksamen"), ("Humidor aus Zedernholz", ""),
])
def test_gesperrt(titel, kategorie):
    assert ist_gesperrt(produkt("p", titel=titel, kategorie=kategorie))


@pytest.mark.parametrize("titel", [
    "Zigarettenanzünder-Adapter USB", "Ledergürtel tabakbraun", "Hanfhut aus Naturfaser", "Espresso vibratorio",
    "Cigar Box Gitarre Bausatz", "Sex Pistols Poster", "Kondensator-Set", "Kräutertee Bio",
])
def test_nicht_gesperrt(titel):
    assert not ist_gesperrt(produkt("p", titel=titel))


def test_gesperrtes_fehlt_auch_ohne_ausschluss_im_profil():
    katalog = [produkt("a", titel="Gartenschere"), produkt("b", titel="Humidor für den Garten")]
    assert [p.id for _, p in kandidaten(katalog, profil(), set())] == ["a"]


@pytest.mark.parametrize("abweichung", [
    {"titel": "Strapse aus Spitze"},
    {"titel": "Slip Spitze", "kategorie": "Damen > Sexy Slips"},
    {"titel": "Body Spitze", "kategorie": "Private Kollektion"},
    {"titel": "Horrorfilm Box", "beschreibung": "Freigegeben ab FSK 18."},
    {"titel": "Midnight Band 1", "beschreibung": "Ein Manga ab 18 für Erwachsene."},
])
def test_ab_18_trifft(abweichung):
    assert ist_ausgeschlossen(produkt("p", **abweichung), aus(UNTER_18))


@pytest.mark.parametrize("abweichung", [
    {"titel": "HKMX Sport Leggings High Waist", "kategorie": "Dessous / Lingerie IR"},
    {"titel": "Falke Stay-Ups Seidenglanz", "kategorie": "Strümpfe"},
    {"titel": "LEGO Technic Rennwagen", "beschreibung": "Ein Bauset für Erwachsene ab 18 Jahren."},
    {"titel": "Sex Pistols Poster"},
])
def test_ab_18_trifft_harmloses_nicht(abweichung):
    assert not ist_ausgeschlossen(produkt("p", **abweichung), aus(UNTER_18))


def _gierig_alt(pool, gewaehlt, anzahl):
    """Die frühere, langsame Fassung als Maßstab."""
    rest = list(pool)
    while rest and len(gewaehlt) < anzahl:
        def effektiv(eintrag):
            punkte, p = eintrag
            gleich = sum(1 for g in gewaehlt if _erstes_thema(g) == _erstes_thema(p))
            return punkte - ABWECHSLUNGS_ABZUG * gleich
        bester = max(rest, key=effektiv)
        rest.remove(bester)
        gewaehlt.append(bester[1])


@pytest.mark.parametrize("seed", range(25))
def test_schnelle_auswahl_waehlt_wie_die_alte(seed):
    zufall = random.Random(seed)
    themen = [(), ("garten",), ("kochen",), ("lesen",), ("musik", "garten")]
    pool = [(zufall.choice([0.4, 0.7, 1.0, 1.2, 1.3, 2.0]), produkt(f"p{i}", themen=zufall.choice(themen)))
            for i in range(zufall.randint(0, 60))]
    vorher = [produkt("schon", themen=("garten",))] if seed % 2 else []
    anzahl = zufall.randint(1, 40)
    neu, alt = list(vorher), list(vorher)
    _gierig(pool, neu, anzahl)
    _gierig_alt(pool, alt, anzahl)
    assert [p.id for p in neu] == [p.id for p in alt]


def test_zeitgrenze_liefert_das_bis_dahin_gepruefte():
    katalog = [produkt(f"p{i}") for i in range(1200)]
    assert len(kandidaten(katalog, profil(), set(), zeitlimit=-1)) == 500
    assert len(kandidaten(katalog, profil(), set())) == 1200


@pytest.mark.parametrize("titel, ausgeschlossen", [
    ("Biergarten-Set", False), ("Gartenschere", True), ("Garten-Kalender", True),
])
def test_vorfilter_aendert_nichts_am_thema_ausschluss(titel, ausgeschlossen):
    assert ist_ausgeschlossen(produkt("p", titel=titel, themen=("kochen",)), aus("thema:garten")) is ausgeschlossen


def test_vorfilter_mit_unterstrich_im_thema():
    assert ist_ausgeschlossen(produkt("p", titel="Craft Beer Probierset", themen=("kochen",)),
                              aus("thema:craft_beer"))


def test_caches_sind_begrenzt():
    for funktion in (ranking._klein, ranking._muster, ranking._name_muster, ranking._gesperrt):
        assert funktion.cache_info().maxsize is not None


@pytest.fixture
def threads(monkeypatch):
    gesehen = {}
    echte = karten.kandidaten

    def kandidaten_mit_thread(*args, **kwargs):
        gesehen.setdefault("rechnen", set()).add(threading.get_ident())
        return echte(*args, **kwargs)

    async def keine_ideen(*_, **__):
        return []
    monkeypatch.setattr(karten, "kandidaten", kandidaten_mit_thread)
    monkeypatch.setattr(karten, "ideen_karten", keine_ideen)
    return gesehen


async def test_karten_rechnen_nicht_im_event_loop(threads):
    katalog = [produkt(f"p{i}") for i in range(5)]
    antwort = await karten.karten_fuer(katalog, KartenAnfrage(profil=profil(), anzahl=3))
    assert len(antwort.karten) == 3
    assert threading.get_ident() not in threads["rechnen"]


async def test_sammelkarten_rechnen_nicht_im_event_loop(threads):
    katalog = [produkt(f"p{i}") for i in range(6)]
    personen = [SammelPerson(id=str(i), profil=profil()) for i in range(2)]
    antwort = await karten.sammel_karten_fuer(katalog, KartenSammelAnfrage(personen=personen, anzahl=4))
    assert antwort.karten
    assert threads["rechnen"] and threading.get_ident() not in threads["rechnen"]
