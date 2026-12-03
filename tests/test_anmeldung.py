"""Anmelderouten: Aufgabe, Ausweis, Sitzung (Design 2026-12-01)."""

import base64

import pytest

from app import anmeldung, appattest, main
from app.config import settings
from app.drossel import Drossel
from tests.apple_fake import FakeApple, FakeGeraet

APPLE = FakeApple()


@pytest.fixture(autouse=True)
def eingerichtet(monkeypatch):
    monkeypatch.setattr(settings, "app_token", "")
    monkeypatch.setattr(settings, "anmelde_geheimnis", "g" * 40)
    monkeypatch.setattr(settings, "apple_team_id", "TEAM123456")
    monkeypatch.setattr(appattest, "WURZEL", APPLE.wurzel)
    anmeldung.DROSSEL.zuruecksetzen()


@pytest.fixture
def geraet():
    return FakeGeraet(APPLE)


def b64(daten: bytes) -> str:
    return base64.b64encode(daten).decode()


def aufgabe(client) -> str:
    return client.post("/anmeldung/aufgabe").json()["aufgabe"]


def ausweis_holen(client, geraet, frage=None, **kw):
    frage = frage or aufgabe(client)
    return client.post("/anmeldung/ausweis", json={
        "aufgabe": frage, "schluessel_id": geraet.id_text, "bestaetigung": b64(geraet.bestaetigung(frage, **kw))})


def sitzung_holen(client, geraet, ausweis, frage=None):
    frage = frage or aufgabe(client)
    return client.post("/anmeldung/sitzung", json={
        "aufgabe": frage, "ausweis": ausweis, "signatur": b64(geraet.signatur(frage))})


def chat(client, sitzung):
    # Kaputter Inhalt: 422 heißt „durchgelassen“, ohne dass die KI gefragt wird.
    return client.post("/chat/naechste", json={"laenge": "ewig"}, headers={"Authorization": f"Bearer {sitzung}".encode()})


def test_voller_ablauf(client, geraet):
    r = ausweis_holen(client, geraet)
    assert r.status_code == 200
    assert chat(client, r.json()["sitzung"]).status_code == 422
    r = sitzung_holen(client, geraet, r.json()["ausweis"])
    assert r.status_code == 200
    assert chat(client, r.json()["sitzung"]).status_code == 422


def test_unechtes_geraet_401(client, geraet):
    assert ausweis_holen(client, geraet, aaguid=b"appattestdevelop").status_code == 401


def test_fremder_schluessel_mit_kopiertem_ausweis_401(client, geraet):
    ausweis = ausweis_holen(client, geraet).json()["ausweis"]
    assert sitzung_holen(client, FakeGeraet(APPLE), ausweis).status_code == 401


def test_aufgabe_laeuft_nach_fuenf_minuten_ab(client, geraet, monkeypatch):
    frage = aufgabe(client)
    start = anmeldung.zeit()
    monkeypatch.setattr(anmeldung, "zeit", lambda: start + 301)
    assert ausweis_holen(client, geraet, frage).status_code == 401


def test_sitzung_laeuft_nach_einer_stunde_ab_ausweis_nicht(client, geraet, monkeypatch):
    antwort = ausweis_holen(client, geraet).json()
    start = anmeldung.zeit()
    monkeypatch.setattr(anmeldung, "zeit", lambda: start + 3599 - 5)
    assert chat(client, antwort["sitzung"]).status_code == 422
    monkeypatch.setattr(anmeldung, "zeit", lambda: start + 3601)
    assert chat(client, antwort["sitzung"]).status_code == 401
    monkeypatch.setattr(anmeldung, "zeit", lambda: start + 400 * 86400)
    assert sitzung_holen(client, geraet, antwort["ausweis"]).status_code == 200


def test_siegel_gilt_nur_fuer_seinen_zweck(client, geraet):
    antwort = ausweis_holen(client, geraet).json()
    assert chat(client, antwort["ausweis"]).status_code == 401
    assert chat(client, aufgabe(client)).status_code == 401
    assert sitzung_holen(client, geraet, antwort["sitzung"]).status_code == 401
    assert sitzung_holen(client, geraet, antwort["ausweis"], frage=antwort["sitzung"]).status_code == 401


@pytest.mark.parametrize("kaputt", ["", ".", "a.b", "ä.ü", "a.b.c", "e30.e30"])
def test_kaputte_texte_401_oder_422(client, geraet, kaputt):
    assert chat(client, kaputt).status_code == 401
    assert sitzung_holen(client, geraet, kaputt).status_code in (401, 422)
    r = client.post("/anmeldung/ausweis", json={"aufgabe": aufgabe(client), "schluessel_id": kaputt,
                                                "bestaetigung": kaputt})
    assert r.status_code in (401, 422)


def test_veraendert_401(client, geraet):
    sitzung = ausweis_holen(client, geraet).json()["sitzung"]
    inhalt, siegel = sitzung.split(".")
    anders = ("A" if inhalt[0] != "A" else "B") + inhalt[1:]
    assert chat(client, f"{anders}.{siegel}").status_code == 401


def test_geheimnis_gewechselt_401(client, geraet, monkeypatch):
    antwort = ausweis_holen(client, geraet).json()
    monkeypatch.setattr(settings, "anmelde_geheimnis", "n" * 40)
    assert chat(client, antwort["sitzung"]).status_code == 401
    assert sitzung_holen(client, geraet, antwort["ausweis"]).status_code == 401


@pytest.mark.parametrize("name,wert", [("anmelde_geheimnis", ""), ("anmelde_geheimnis", "kurz"),
                                       ("apple_team_id", "")])
def test_ohne_einstellungen_503_und_kein_durchlass(client, geraet, monkeypatch, name, wert):
    sitzung = ausweis_holen(client, geraet).json()["sitzung"]
    monkeypatch.setattr(settings, name, wert)
    assert client.post("/anmeldung/aufgabe").status_code == 503
    assert chat(client, sitzung).status_code == 401


def test_leerer_app_token_laesst_nichts_durch(client):
    assert chat(client, "").status_code == 401


def test_alter_token_gilt_waehrend_der_umstellung(client, monkeypatch):
    monkeypatch.setattr(settings, "app_token", "alt")
    assert chat(client, "alt").status_code == 422


def test_geraetegrenze_gilt_ueber_wechselnde_adressen(client, geraet, monkeypatch):
    monkeypatch.setattr(main, "DROSSEL", Drossel(pro_minute=3, pro_tag=100))
    kopf = {"Authorization": f"Bearer {ausweis_holen(client, geraet).json()['sitzung']}"}
    codes = [client.post("/chat/naechste", json={"laenge": "ewig"},
                         headers={**kopf, "cf-connecting-ip": f"10.0.0.{i}"}).status_code for i in range(4)]
    assert codes == [422, 422, 422, 429]


def test_anmeldung_ist_gedrosselt(client, monkeypatch):
    monkeypatch.setattr(anmeldung, "DROSSEL", Drossel(pro_minute=2, pro_tag=100))
    assert [client.post("/anmeldung/aufgabe").status_code for _ in range(3)] == [200, 200, 429]


def test_grosser_rumpf_wird_abgelehnt(client):
    r = client.post("/anmeldung/ausweis", json={"aufgabe": "a", "schluessel_id": "a", "bestaetigung": "a" * 70_000})
    assert r.status_code == 413
