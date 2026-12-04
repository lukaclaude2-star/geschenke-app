"""Entscheidungen von Luka am 03.12.2026 („alle wie empfohlen“) zum Sicherheitscheck."""

import httpx
import pytest
import respx

from app import gegencheck as gegencheck_modul
from app import ideen as ideen_modul
from app import ki as ki_modul
from app import main
from app import profil as profil_modul
from app.config import settings
from app.drossel import Drossel
from app.gespraech import ERSTE_FRAGE, SCHLUSSFRAGE, naechster_schritt
from app.ideen import ideen_karten
from app.karten import KiDrosselVoll, karten_fuer
from app.ki import GROQ_URL, KiUeberlastet, frage_json
from app.modelle import MAX_AUSSCHLUESSE, ChatAnfrage, ChatNachricht, KartenAnfrage
from app.profil import ZuVieleAusschluesse, bereinige_profil
from tests.test_karten import produkt, profil
from tests.test_sicherheit_server import fest

MIT_HINWEIS = ["hinweis:keine Duftkerzen"]


@pytest.fixture
def gegencheck(monkeypatch):
    aufrufe = []

    async def fake(*_, **__):
        aufrufe.append(True)
        return {"raus": []}
    monkeypatch.setattr(gegencheck_modul, "frage_json", fake)
    return aufrufe


async def test_gegencheck_zaehlt_die_ki_drossel(gegencheck):
    gefragt = []

    def zaehlt():
        gefragt.append(True)
        return True
    katalog = [produkt(str(i)) for i in range(12)]
    antwort = await karten_fuer(katalog, KartenAnfrage(profil=profil(MIT_HINWEIS), anzahl=10), ki_erlaubt=zaehlt)
    assert len(antwort.karten) == 10 and gefragt == [True] and gegencheck == [True]


async def test_volle_ki_drossel_liefert_keine_ungeprueften_karten(gegencheck):
    katalog = [produkt(str(i)) for i in range(12)]
    with pytest.raises(KiDrosselVoll):
        await karten_fuer(katalog, KartenAnfrage(profil=profil(MIT_HINWEIS), anzahl=10), ki_erlaubt=lambda: False)
    assert gegencheck == []


async def test_ohne_hinweise_bleibt_es_bei_karten_ohne_ideen(gegencheck):
    antwort = await karten_fuer([produkt("a")], KartenAnfrage(profil=profil(), anzahl=10), ki_erlaubt=lambda: False)
    assert [k.id for k in antwort.karten] == ["a"] and gegencheck == []


def test_route_antwortet_429_statt_ungeprueft(client, auth, monkeypatch, gegencheck):
    async def keine_ideen(*_, **__):
        raise AssertionError("Ideenkarten trotz voller KI-Drossel")
    monkeypatch.setattr(ideen_modul, "frage_json", keine_ideen)
    monkeypatch.setattr(main, "KI_DROSSEL", Drossel(pro_minute=1, pro_tag=100, uhr=fest))
    rumpf = {"profil": {"zusammenfassung": "Oma", "wuensche": [{"tag": "garten", "label": "Garten", "gewicht": 1}],
                        "ausschluesse": [{"schluessel": MIT_HINWEIS[0], "label": "keine Duftkerzen"}]}}
    status = [client.post("/karten", json=rumpf, headers=auth).status_code for _ in range(2)]
    assert status == [200, 429] and gegencheck == [True]


# Mehr als 30 harte Ausschlüsse: klare Meldung statt einen zu ignorieren

def test_zu_viele_harte_ausschluesse_werden_nicht_gekuerzt():
    roh = {"zusammenfassung": "Oma", "ausschluesse": [f"wort:w{i}" for i in range(MAX_AUSSCHLUESSE + 1)]}
    with pytest.raises(ZuVieleAusschluesse):
        bereinige_profil(roh)
    # Mit „zielgruppe:kinder“ (Erwachsene) voll, der Hinweis weicht den harten Ausschlüssen.
    del roh["ausschluesse"][-2:]
    profil = bereinige_profil({**roh, "hinweise": ["mag es ruhig"]})
    assert len(profil.ausschluesse) == MAX_AUSSCHLUESSE
    assert not any(a.schluessel.startswith("hinweis:") for a in profil.ausschluesse)


def test_aenderung_ueber_die_grenze_meldet_409(client, auth, monkeypatch):
    voll = {"zusammenfassung": "Oma", "wuensche": [],
            "ausschluesse": [{"schluessel": f"wort:w{i}", "label": "x"} for i in range(MAX_AUSSCHLUESSE)]}

    async def ki(*_, brauchbar=None, **__):
        roh = {"neue_ausschluesse": ["wort:noch eins"]}
        assert brauchbar is None or brauchbar(roh)
        return roh
    monkeypatch.setattr(profil_modul, "frage_json", ki)
    antwort = client.post("/profil/aendern", json={"profil": voll, "anweisung": "auch nichts mit Gertrud"},
                          headers=auth)
    assert antwort.status_code == 409
    assert antwort.json() == {"fehler": "zu_viele_ausschluesse", "hoechstens": MAX_AUSSCHLUESSE}


# Globales KI-Budget: Die Reserve gehört Profilen und dem Gegencheck (SRV-2)

def _verbrauche(anteil):
    for modell in settings.ki_modelle:
        ki_modul._kontingent(modell).verbraucht = int(ki_modul.TAGES_TOKEN_JE_MODELL * anteil)


@pytest.fixture
def kontingent():
    ki_modul.zuruecksetzen()
    yield _verbrauche
    ki_modul.zuruecksetzen()


@respx.mock
async def test_verzichtbare_anfragen_lassen_die_reserve_frei(kontingent):
    route = respx.post(GROQ_URL).mock(return_value=httpx.Response(
        200, json={"choices": [{"message": {"content": '{"a": 1}'}}]}))
    kontingent(0.6)
    assert await frage_json("sys", "nutzer", verzichtbar=True) == {"a": 1}
    kontingent(0.75)
    with pytest.raises(KiUeberlastet):
        await frage_json("sys", "nutzer", verzichtbar=True)
    assert route.call_count == 1
    assert await frage_json("sys", "nutzer") == {"a": 1}


@respx.mock
async def test_in_der_reserve_geht_es_ohne_ki_weiter(kontingent):
    route = respx.post(GROQ_URL)
    kontingent(0.75)
    chat = ChatAnfrage(laenge="normal", nachrichten=[
        ChatNachricht(rolle="app", text=ERSTE_FRAGE), ChatNachricht(rolle="nutzer", text="Oma, gärtnert")])
    assert (await naechster_schritt(chat)).frage == SCHLUSSFRAGE
    assert await ideen_karten(profil(), 3, set()) == []
    assert route.call_count == 0
