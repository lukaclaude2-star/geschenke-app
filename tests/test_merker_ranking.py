"""SRV-3: Der Ausschluss-Merker entscheidet genau wie der alte Prüfweg (Grundbaustein 3).

Maßstab ist ist_ausgeschlossen aus 9dababd:app/ranking.py, unten wörtlich kopiert. Verglichen wird auf
app.main.KATALOG (nur die gezeigten Produkte, Stand 03360e2: 38.365). Normal läuft eine feste Stichprobe
(gemessen 8–12 s), mit MERKER_VOLLTEST=1 jeder Schlüssel auf jedem Produkt (etwa 9 Minuten).
"""

import os
import random
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import pytest

from app import ranking
from app.config import settings
from app.main import KATALOG
from app.modelle import Ausschluss, KatalogProdukt
# _trifft_zielgruppe/_trifft_ernaehrung von heute: Runde 1 hat die Ab-18-Regeln absichtlich geändert
# (IOS-02). Verglichen wird der Prüfweg, nicht diese Regeln.
from app.ranking import _KLEIDUNG_TITEL, _THEMA_WORT, _klein, _trifft_ernaehrung, _trifft_zielgruppe
from app.vokabular import (EIGENSCHAFT_MUSTER, EIGENSCHAFTEN, ERNAEHRUNG, FARB_LABELS, FARBEN, LEBENSLAGEN, THEMEN,
                           UMFASST, ZIELGRUPPEN, mit_gruppen)
from tests.test_ranking import produkt, profil

VOLLTEST = os.environ.get("MERKER_VOLLTEST") == "1"
# Themen, Farben und Eigenschaften sind 554 Schlüssel; die übrigen sind wenige, dafür teurer und seltener.
SCHRITT, SCHRITT_DICHT = (5, 1) if VOLLTEST else (100, 10)


# --- Anfang der Kopie aus 9dababd:app/ranking.py ---

@lru_cache(maxsize=4096)
def _muster(art: str, wert: str) -> re.Pattern | None:
    """Ein vorkompilierter Regex je Ausschluss; Eigenschaften mit allen Wörtern in einem Durchlauf."""
    if art == "thema":
        # Bewusst geändert (profiltest-fixes): „Modell“, „modern“ sind keine Mode.
        woerter = [_THEMA_WORT.get(wert) or re.escape(wert.replace("_", " "))]
    elif art == "farbe":
        woerter = [re.escape(w) for w in {wert, FARB_LABELS.get(wert, wert).lower()}]
    elif art == "eigenschaft":
        woerter = list(EIGENSCHAFT_MUSTER.get(wert, ()))
    else:
        return None
    return re.compile(r"\b(?:" + "|".join(woerter) + ")") if woerter else None


def _trifft(art: str, wert: str, text: str) -> bool:
    muster = _muster(art, wert)
    return muster is not None and muster.search(text) is not None


def ist_ausgeschlossen(p: KatalogProdukt, ausschluesse: list[Ausschluss]) -> bool:
    """Hart: Tags UND Text werden geprüft, damit ein Ausschluss nicht allein an der KI hängt."""
    titel, text = _klein(p.titel, p.beschreibung)
    for a in ausschluesse:
        art, _, wert = a.schluessel.partition(":")
        wert = wert.strip().lower()
        if not wert:
            continue
        # Bewusst geändert (profiltest-fixes): Oberthemen umfassen ihre Unterthemen, „mode“ auch Kleidung im Titel.
        if art == "thema" and (wert in mit_gruppen(p.themen) or wert in p.lebenslagen
                               or not UMFASST.get(wert, frozenset()).isdisjoint(p.themen) or _trifft(art, wert, text)
                               or (wert == "mode" and _KLEIDUNG_TITEL.search(titel) is not None)):
            return True
        if art == "farbe" and (wert in p.farben or _trifft(art, wert, titel)):
            return True
        if art == "eigenschaft" and (wert in p.eigenschaften or _trifft(art, wert, text)):
            return True
        if art == "wort" and wert in text:
            return True
        if art == "zielgruppe" and _trifft_zielgruppe(p, a.schluessel, titel, text):
            return True
        if art == "ernaehrung" and _trifft_ernaehrung(p, wert, titel, text):
            return True
    return False

# --- Ende der Kopie ---


VOKABULAR = ([f"thema:{t}" for t in THEMEN] + [f"thema:{t}" for t in LEBENSLAGEN] + [f"farbe:{f}" for f in FARBEN]
             + [f"eigenschaft:{e}" for e in EIGENSCHAFTEN] + [f"ernaehrung:{e}" for e in ERNAEHRUNG]
             + list(ZIELGRUPPEN))
WOERTER = ["wort:schwarz", "wort:Leder", "wort: wein ", "wort:plüsch", "wort:katze", "wort:kerze", "wort:e",
           "wort:fc bayern", "wort:harry potter", "wort:einhorn", "wort:steht in keinem produkt xyz"]
HINWEISE = ["hinweis:nichts zum Anziehen", "hinweis:hat schon alles für den Garten", "hinweis:keine Deko"]
# Das Modell lässt sie nicht durch (Ausschluss._nur_bekannte); der Merker muss trotzdem wie früher entscheiden.
UNBEKANNT = ["thema:gibtsnicht", "farbe:pink", "farbe:Schwarz", "zielgruppe:unbekannt", "foo:bar", "thema:",
             "wort:   "]
ALLE = VOKABULAR + WOERTER + HINWEISE + UNBEKANNT


def _ausschluss(schluessel: str) -> Ausschluss:
    if schluessel in UNBEKANNT:
        return Ausschluss.model_construct(schluessel=schluessel, label=schluessel)
    return Ausschluss(schluessel=schluessel, label=schluessel)


@pytest.fixture(autouse=True)
def merker_leer(monkeypatch):
    monkeypatch.setattr(ranking, "_gemerkt", None)


@pytest.fixture(scope="module")
def katalog() -> list[KatalogProdukt]:
    assert len(KATALOG) > 10_000, "echter Katalog nicht geladen (Tests aus dem Projektordner starten)"
    return KATALOG


def _tag_schluessel(p: KatalogProdukt) -> set[str]:
    return ({f"thema:{t}" for t in mit_gruppen(p.themen) | set(p.lebenslagen)}
            | {f"farbe:{f}" for f in p.farben} | {f"eigenschaft:{e}" for e in p.eigenschaften})


def _erste_mit_tag(katalog: list[KatalogProdukt], je_schluessel: int = 3) -> dict[str, list[int]]:
    """Damit auch seltene Schlüssel in der Stichprobe einen Treffer haben."""
    erste: dict[str, list[int]] = {}
    for i, p in enumerate(katalog):
        for s in _tag_schluessel(p):
            liste = erste.setdefault(s, [])
            if len(liste) < je_schluessel:
                liste.append(i)
    return erste


def _farbe_nur_im_text(katalog: list[KatalogProdukt], je_schluessel: int = 3) -> dict[str, list[int]]:
    """Farbwort im Text, aber ohne Farb-Tag: Nur so läuft der Vorfilter über beide Wörter, auch das
    Label mit Umlaut („grün“ zu „gruen“)."""
    erste: dict[str, list[int]] = {}
    woerter = {f: {f, FARB_LABELS.get(f, f).lower()} for f in FARBEN}
    for i, p in enumerate(katalog):
        _, text = _klein(p.titel, p.beschreibung)
        for f, varianten in woerter.items():
            liste = erste.setdefault(f"farbe:{f}", [])
            if len(liste) < je_schluessel and f not in p.farben and any(w in text for w in varianten):
                liste.append(i)
    return erste


def _vergleiche(katalog: list[KatalogProdukt], indizes_fuer) -> tuple[list[tuple], dict[str, int]]:
    """Je Schlüssel: alter Weg gegen Merker, erst kalt (füllt), dann warm (liest nur)."""
    abweichungen, treffer = [], {}
    for s in ALLE:
        a = _ausschluss(s)
        merker = ranking._merker(katalog, [a])
        indizes = indizes_fuer(s)
        alt = [ist_ausgeschlossen(katalog[i], [a]) for i in indizes]
        for durchgang in ("kalt", "warm"):
            for i, erwartet in zip(indizes, alt):
                if ranking._ausgeschlossen_gemerkt(i, katalog[i], merker) != erwartet:
                    abweichungen.append((s, katalog[i].id, durchgang, erwartet))
        treffer[s] = sum(alt)
    return abweichungen, treffer


def test_jeder_schluessel_entscheidet_wie_der_alte_weg(katalog):
    stichprobe, dicht = set(range(0, len(katalog), SCHRITT)), range(0, len(katalog), SCHRITT_DICHT)
    erste, nur_text = _erste_mit_tag(katalog), _farbe_nur_im_text(katalog)

    def indizes(s: str):
        if s in VOKABULAR and s.startswith(("thema:", "farbe:", "eigenschaft:")):
            return sorted(stichprobe | set(erste.get(s, ())) | set(nur_text.get(s, ())))
        return dicht

    abweichungen, treffer = _vergleiche(katalog, indizes)
    assert abweichungen == [], abweichungen[:20]
    # Sonst wäre der Vergleich leer: jede Art braucht Treffer, Hinweise schließen im Ranking nie etwas aus.
    for art in ("thema:", "farbe:", "eigenschaft:", "wort:", "ernaehrung:"):
        assert sum(n for s, n in treffer.items() if s.startswith(art)) > 0, art
    assert all(treffer[s] > 0 for s in ZIELGRUPPEN), treffer
    assert all(treffer[s] == 0 for s in HINWEISE)


@pytest.mark.skipif(not VOLLTEST, reason="alle Produkte × alle Schlüssel: MERKER_VOLLTEST=1 setzen")
def test_jeder_schluessel_auf_dem_ganzen_katalog(katalog):
    abweichungen, _ = _vergleiche(katalog, lambda s: range(len(katalog)))
    assert abweichungen == [], abweichungen[:20]


@pytest.mark.parametrize("seed", range(4))
def test_mehrere_ausschluesse_zusammen(katalog, seed):
    zufall = random.Random(seed)
    stichprobe = range(seed, len(katalog), SCHRITT)
    for _ in range(3):  # spätere Runden finden schon teils gefüllte Zellen vor
        auswahl = [_ausschluss(s) for s in zufall.sample(ALLE, 30)]
        merker = ranking._merker(katalog, auswahl)
        for i in stichprobe:
            p = katalog[i]
            erwartet = ist_ausgeschlossen(p, auswahl)
            assert ranking._ausgeschlossen_gemerkt(i, p, merker) == erwartet, (p.id, [a.schluessel for a in auswahl])
            assert ranking.ist_ausgeschlossen(p, auswahl) == erwartet, p.id


def _kandidaten_alt(katalog, prof) -> list[str]:
    """kandidaten() mit dem alten Ausschluss statt des Merkers, sonst dieselben Filter."""
    return [p.id for p in katalog
            if p.note >= settings.min_note and ranking.im_budget(p.preis, prof)
            and ranking.bewerte(p, prof) > 0 and not ist_ausgeschlossen(p, prof.ausschluesse)
            and not ranking.ist_gesperrt(p)]


@pytest.mark.parametrize("wuensche, ausschluesse", [
    ((("garten", 1.0), ("kochen", 1.0), ("lesen", 0.5)),
     ["farbe:schwarz", "eigenschaft:alkohol", "zielgruppe:kinder", "ernaehrung:vegan", "wort:plastik",
      "hinweis:nichts zum Anziehen"]),
    pytest.param((("wein", 1.0), ("grillen", 1.0), ("fussball", 1.0)),
                 ["zielgruppe:unter_18", "zielgruppe:herren", "ernaehrung:halal", "thema:bier", "farbe:rot",
                  "wort:fc bayern"],
                 marks=pytest.mark.skipif(not VOLLTEST, reason="MERKER_VOLLTEST=1")),
])
def test_kandidaten_auf_dem_ganzen_katalog_wie_vorher(katalog, wuensche, ausschluesse):
    prof = profil(wuensche, ausschluesse)
    erwartet = _kandidaten_alt(katalog, prof)
    for _ in ("kalt", "warm"):
        assert [p.id for _, p in ranking.kandidaten(katalog, prof, set(), zeitlimit=600)] == erwartet


def _ids(katalog, ausschluesse) -> list[str]:
    return [p.id for _, p in ranking.kandidaten(katalog, profil(ausschluesse=ausschluesse), set())]


def test_anderer_katalog_vergisst_das_gemerkte():
    becher, schere = produkt("becher", titel="Schwarzer Becher"), produkt("schere", titel="Gartenschere")
    katalog = [becher, schere]
    assert _ids(katalog, ["farbe:schwarz"]) == ["schere"]
    # Dieselbe Liste, an Ort und Stelle geändert: Zelle 1 hieß „nicht schwarz“ (die Schere).
    katalog[1] = produkt("tasse", titel="Schwarze Tasse")
    assert _ids(katalog, ["farbe:schwarz"]) == []
    # Neue Listen mit denselben Stellen, aber anderen Produkten darauf.
    assert _ids([schere, becher], ["farbe:schwarz"]) == ["schere"]
    assert _ids([becher, schere], ["farbe:schwarz"]) == ["schere"]


def test_verdraengte_woerter_werden_neu_geprueft(monkeypatch):
    monkeypatch.setattr(ranking, "MAX_GEMERKTE_WOERTER", 3)
    katalog = [produkt(f"p{n}", titel=f"Tasse mit Motiv {n}") for n in range(8)]
    for durchgang in range(2):
        for n in range(8):
            assert _ids(katalog, [f"wort:motiv {n}"]) == [p.id for p in katalog if p.id != f"p{n}"], (durchgang, n)
            assert len(ranking._gemerkt.woerter) <= 3
    assert len(ranking._gemerkt.fest) == 0


def test_gleichzeitige_anfragen_mit_wechselndem_katalog():
    farben = ["schwarz", "rot", "blau", "gruen"]
    kataloge = [[produkt(f"k{k}p{n}", titel=f"Becher {farben[(n + k) % 4]}") for n in range(400)] for k in range(3)]
    auftraege = [(kataloge[n % 3], [f"farbe:{farben[n % 4]}", f"wort:becher {farben[(n + 1) % 4]}"])
                 for n in range(60)]

    def pruefe(auftrag) -> bool:
        katalog, schluessel = auftrag
        auswahl = [_ausschluss(s) for s in schluessel]
        erwartet = [p.id for p in katalog if not ist_ausgeschlossen(p, auswahl)]
        return _ids(katalog, schluessel) == erwartet

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(pool.map(pruefe, auftraege))
