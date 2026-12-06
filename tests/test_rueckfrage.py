"""Sperrt die KI etwas, das der Kunde im Gespräch mag, fragt die App nach, statt still zu sperren.
Die Sperre bleibt, bis der Kunde antwortet (Grundbaustein 3). Anlass: Profiltest P15 vom 05.12.2026."""
import json

import pytest

from app import profil as profil_modul
from app.modelle import ProfilAendernAnfrage
from app.profil import bereinige_profil, rueckfrage_text
from tests.test_person_verstehen import aus_text, schluessel

P15 = "Eine Freundin, 35. Sie liebt Katzen, schaut gern Serien und mag Kerzen. Bitte keine Tassen, sie hat schon hundert."


async def test_p15_kerzen_gesperrt_obwohl_gemocht(monkeypatch):
    p = await aus_text(monkeypatch, P15, roh={"ausschluesse": ["thema:kerzen", "wort:tasse"], "alter": 35})
    assert p.rueckfrage == "Kurz nachgefragt: Darf ich auch Geschenke zum Thema Kerzen vorschlagen?"
    assert "thema:kerzen" in schluessel(p)


async def test_mehrere_widersprueche_eine_frage(monkeypatch):
    p = await aus_text(monkeypatch, P15, roh={"ausschluesse": ["wort:katze", "thema:kerzen"], "alter": 35})
    assert p.rueckfrage == "Kurz nachgefragt: Darf ich auch Geschenke zum Thema Katze und Kerzen vorschlagen?"
    assert {"wort:katze", "thema:kerzen"} <= set(schluessel(p))


@pytest.mark.parametrize("text, ausschluesse", [
    (P15, ["wort:tasse"]),
    ("Sie schaut gern Serien", ["thema:kerzen"]),
    ("Sie liebt Katzen, ist aber allergisch", ["thema:katze"]),
    ("Kerzen ja, aber keine Kerzen mit Duft", ["thema:kerzen"]),
])
async def test_keine_rueckfrage_ohne_widerspruch(monkeypatch, text, ausschluesse):
    p = await aus_text(monkeypatch, text, roh={"ausschluesse": ausschluesse, "alter": 35})
    assert p.rueckfrage is None


def test_rueckfrage_text_drei_teile():
    assert rueckfrage_text(["katze", "kerzen", "stricken"]).endswith("Katze, Kerzen und Stricken vorschlagen?")


def test_ohne_widerspruch_kein_text():
    assert rueckfrage_text([]) is None


class MerkRoh:
    """Wie FakeRoh, merkt sich aber, was an die KI ging und ob die Modellkette weitersuchen würde."""
    def __init__(self, roh):
        self.roh, self.aufrufe = roh, []

    async def __call__(self, system, nutzer, **kwargs):
        self.aufrufe.append((json.loads(nutzer), kwargs.get("brauchbar")))
        return self.roh


FRAGE = "Kurz nachgefragt: Darf ich auch Geschenke zum Thema Kerzen vorschlagen?"


def vorlaeufig():
    return bereinige_profil({"wuensche": [{"tag": "katze"}], "ausschluesse": ["thema:kerzen"], "alter": 35})


async def antworte(monkeypatch, roh, anweisung="Ja, gern", rueckfrage=FRAGE, profil=None):
    ki = MerkRoh(roh)
    monkeypatch.setattr(profil_modul, "frage_json", ki)
    return await profil_modul.profil_aendern(profil or vorlaeufig(), anweisung, rueckfrage), ki


async def test_ja_gibt_frei_und_macht_es_zum_wunsch(monkeypatch):
    neu, _ = await antworte(monkeypatch, {"entfernte_ausschluesse": ["thema:kerzen"]})
    assert "thema:kerzen" not in schluessel(neu)
    assert {w.tag: w.gewicht for w in neu.wuensche}["kerzen"] == 1.0
    assert neu.rueckfrage is None


async def test_nein_laesst_die_sperre(monkeypatch):
    neu, ki = await antworte(monkeypatch, {}, anweisung="Nein, lieber nicht")
    assert "thema:kerzen" in schluessel(neu)
    assert "kerzen" not in {w.tag for w in neu.wuensche}
    assert len(ki.aufrufe) == 1
    assert ki.aufrufe[0][1] is None  # „nichts geändert“ ist hier gültig, keine Modellkette


async def test_ki_sieht_frage_aber_nicht_das_feld_im_profil(monkeypatch):
    _, ki = await antworte(monkeypatch, {}, profil=vorlaeufig().model_copy(update={"rueckfrage": FRAGE}))
    gesendet = ki.aufrufe[0][0]
    assert gesendet["rueckfrage"] == FRAGE
    assert "rueckfrage" not in gesendet["profil"]


async def test_aendern_ohne_rueckfrage_wie_bisher(monkeypatch):
    _, ki = await antworte(monkeypatch, {}, anweisung="hat jetzt einen Hund", rueckfrage=None)
    gesendet, brauchbar = ki.aufrufe[0]
    assert "rueckfrage" not in gesendet
    assert brauchbar is not None


@pytest.mark.parametrize("frage", [FRAGE, None])
def test_profil_mit_rueckfrage_feld_wird_angenommen(frage):
    profil = vorlaeufig().model_dump() | {"rueckfrage": frage}
    anfrage = ProfilAendernAnfrage.model_validate({"profil": profil, "anweisung": "ja", "rueckfrage": frage})
    assert anfrage.rueckfrage == frage
    assert anfrage.profil.rueckfrage == frage


def test_alte_app_ohne_rueckfrage():
    anfrage = ProfilAendernAnfrage.model_validate({"profil": vorlaeufig().model_dump(exclude={"rueckfrage"}),
                                                   "anweisung": "hat jetzt einen Hund"})
    assert anfrage.rueckfrage is None
