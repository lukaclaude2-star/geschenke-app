"""Server-Befunde aus dem Sicherheitscheck vom 02.12.2026: Vorprüfung, KI-Drossel, Modellgrenzen."""

import asyncio
import logging
import math

import pytest
from pydantic import ValidationError

from app import main
from app.config import settings
from app.drossel import Drossel
from app.gespraech import ALLGEMEINER_PLATZHALTER, ERSTER_PLATZHALTER, SCHLUSS_PLATZHALTER
from app.modelle import (MAX_FRAGE, MAX_KARTENTITEL, MAX_KURZ, Ausschluss, ChatAntwort, Karte, KartenAntwort,
                         KartenSammelAntwort, Profil, Wunsch)
from app.rechtliches import DOKUMENTE
from app.vokabular import EIGENSCHAFTEN, ERNAEHRUNG, FARBEN, LEBENSLAGEN, THEMEN, ZIELGRUPPEN

LEER_CHAT = {"laenge": "normal", "nachrichten": []}
PROFIL = {"zusammenfassung": "Oma", "wuensche": [], "ausschluesse": []}
KAPUTT = b'{"geheim": Gertrud'
JSON = {"Content-Type": "application/json"}
SAMMEL = {"personen": [{"id": "a", "profil": PROFIL}, {"id": "b", "profil": PROFIL}]}


def fest():
    # Feste Uhr: Kein Test läuft zufällig über eine Minutengrenze.
    return 1_000_000.0


async def leere_karten(*_, **__):
    return KartenAntwort(karten=[], wird_duenn=False, tag_labels={})


async def leere_sammelkarten(*_, **__):
    return KartenSammelAntwort(karten=[], duenn_fuer=[], tag_labels={})


def asgi_anfrage(token: str, rumpf: bytes, pfad: str = "/karten") -> dict:
    kopf = [(b"content-type", b"application/json"), (b"content-length", str(len(rumpf)).encode()),
            (b"authorization", f"Bearer {token}".encode())]
    return {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
            "path": pfad, "raw_path": pfad.encode(), "root_path": "", "query_string": b"", "headers": kopf,
            "client": ("10.0.0.1", 1234), "server": ("test", 80)}


async def status_von(scope: dict, receive) -> int:
    gesendet = []

    async def send(nachricht):
        gesendet.append(nachricht)
    await main.app(scope, receive, send)
    return next(n["status"] for n in gesendet if n["type"] == "http.response.start")


# Vorprüfung, bevor der Rumpf gelesen wird (SRV-1). Kaputtes JSON ergäbe nach dem Lesen sofort 422.

def test_ohne_token_401_ohne_den_rumpf_zu_lesen(client):
    assert client.post("/karten", content=KAPUTT, headers=JSON).status_code == 401


def test_mit_token_wird_der_rumpf_gelesen(client, auth):
    assert client.post("/karten", content=KAPUTT, headers={**auth, **JSON}).status_code == 422


def test_falscher_token_mit_kaputtem_rumpf_401(client):
    antwort = client.post("/karten", content=KAPUTT, headers={"Authorization": "Bearer falsch", **JSON})
    assert antwort.status_code == 401 and antwort.json() == {"detail": "Nicht berechtigt"}


async def test_falscher_token_liest_den_rumpf_nie():
    async def receive():
        raise AssertionError("Rumpf gelesen")
    assert await status_von(asgi_anfrage("falsch", KAPUTT), receive) == 401
    assert await status_von(asgi_anfrage("", KAPUTT), receive) == 401


async def test_richtiger_token_liest_den_rumpf(monkeypatch):
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    rumpf = b'{"profil": {"zusammenfassung": "Oma", "wuensche": [], "ausschluesse": []}}'

    async def receive():
        return {"type": "http.request", "body": rumpf, "more_body": False}
    assert await status_von(asgi_anfrage("test", rumpf), receive) == 200


async def test_gleichzeitiger_ansturm_429_vor_dem_lesen(monkeypatch):
    # Zählte erst die Route, lägen alle zehn Rümpfe gleichzeitig im Speicher, bevor die erste Anfrage zählt.
    monkeypatch.setattr(main, "DROSSEL", Drossel(pro_minute=3, pro_tag=100, uhr=fest))
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    rumpf = b'{"profil": {"zusammenfassung": "Oma", "wuensche": [], "ausschluesse": []}}'
    freigabe = asyncio.Event()
    gelesen = []

    def neuer_client():
        erster = True

        async def receive():
            nonlocal erster
            if erster:
                erster = False
                gelesen.append(1)
                await freigabe.wait()  # der Rumpf kommt langsam, wie bei einem großen Upload
                return {"type": "http.request", "body": rumpf, "more_body": False}
            await asyncio.Event().wait()  # danach bleibt die Verbindung offen
        return receive
    aufgaben = [asyncio.create_task(status_von(asgi_anfrage("test", rumpf), neuer_client())) for _ in range(10)]
    await asyncio.sleep(0.05)
    freigabe.set()
    status = await asyncio.wait_for(asyncio.gather(*aufgaben), timeout=5)
    assert sorted(status) == [200] * 3 + [429] * 7
    assert len(gelesen) == 3


def test_grenze_je_minute_gilt_genau(client, auth, monkeypatch):
    # Die Vorprüfung zählt, die Abhängigkeit nicht noch einmal.
    monkeypatch.setattr(main, "DROSSEL", Drossel(pro_minute=settings.drossel_pro_minute, pro_tag=100, uhr=fest))
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    status = [client.post("/karten", json={"profil": PROFIL}, headers=auth).status_code for _ in range(16)]
    assert settings.drossel_pro_minute == 15 and status == [200] * 15 + [429]


def test_ki_grenze_je_minute_gilt_genau(client, auth, monkeypatch):
    monkeypatch.setattr(main, "KI_DROSSEL", Drossel(pro_minute=settings.ki_drossel_pro_minute, pro_tag=100, uhr=fest))
    status = [client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code for _ in range(11)]
    assert settings.ki_drossel_pro_minute == 10 and status == [200] * 10 + [429]


def test_falsche_tokens_werden_gebremst(client, auth, monkeypatch):
    monkeypatch.setattr(main, "FEHLVERSUCHE", Drossel(pro_minute=2, pro_tag=100, uhr=fest))
    falsch = {"Authorization": "Bearer falsch", **JSON}
    status = [client.post("/karten", content=KAPUTT, headers=falsch).status_code for _ in range(3)]
    assert status == [401, 401, 429]
    # Gesperrt heißt gesperrt, sonst ließe sich weiterraten.
    assert client.post("/karten", json={"profil": PROFIL}, headers=auth).status_code == 429
    # Raten füllt nicht die Zähler, die echte Anfragen bremsen.
    assert not main.DROSSEL._eintraege and not main.KI_DROSSEL._eintraege


def test_gesperrte_adresse_429_ohne_den_rumpf_zu_lesen(client, auth, monkeypatch):
    monkeypatch.setattr(main, "DROSSEL", Drossel(pro_minute=1, pro_tag=100))
    assert client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code == 200
    antwort = client.post("/karten", content=KAPUTT, headers={**auth, **JSON})
    assert antwort.status_code == 429 and antwort.json() == {"detail": "zu_viele_anfragen"}


def test_vorpruefung_kennt_alle_geschuetzten_routen():
    assert main.GESCHUETZTE_PFADE == {"/chat/naechste", "/profil/aus-gespraech", "/profil/aendern",
                                      "/karten", "/karten/sammel"}
    assert main.KI_PFADE == {"/chat/naechste", "/profil/aus-gespraech", "/profil/aendern"}


def test_offene_routen_ohne_vorpruefung(client):
    assert client.get("/health").status_code == 200
    assert client.get("/impressum").status_code == 200


def test_grenze_fuer_die_anfrage(client, auth):
    zu_gross = {**auth, **JSON, "Content-Length": str(main.MAX_ANFRAGE_BYTES + 1)}
    assert client.post("/chat/naechste", content=b"{}", headers=zu_gross).status_code == 413
    assert main.MAX_ANFRAGE_BYTES == 1_000_000


# KI-Drossel nur für Chat und Profil (SRV-2)

def test_ki_drossel_sperrt_chat_und_profil(client, auth, monkeypatch):
    monkeypatch.setattr(main, "KI_DROSSEL", Drossel(pro_minute=1, pro_tag=100))
    assert client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code == 200
    assert client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code == 429
    assert client.post("/profil/aus-gespraech", json={"nachrichten": []}, headers=auth).status_code == 429
    aendern = {"profil": PROFIL, "anweisung": "mehr Garten"}
    assert client.post("/profil/aendern", json=aendern, headers=auth).status_code == 429


def test_drosseln_greifen_auch_ohne_vorpruefung(client, auth, monkeypatch):
    # Kennt die Vorprüfung eine Route nicht (etwa eine spätere mit Pfad-Parameter), zählen die Abhängigkeiten.
    monkeypatch.setattr(main, "GESCHUETZTE_PFADE", frozenset())
    monkeypatch.setattr(main, "KI_DROSSEL", Drossel(pro_minute=1, pro_tag=100, uhr=fest))
    status = [client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code for _ in range(2)]
    assert status == [200, 429]
    monkeypatch.setattr(main, "DROSSEL", Drossel(pro_minute=1, pro_tag=100, uhr=fest))
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    status = [client.post("/karten", json={"profil": PROFIL}, headers=auth).status_code for _ in range(2)]
    assert status == [200, 429]
    assert client.post("/karten", json={"profil": PROFIL}).status_code == 401


def test_karten_laufen_weiter_wenn_die_ki_drossel_voll_ist(client, auth, monkeypatch):
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    monkeypatch.setattr(main, "KI_DROSSEL", Drossel(pro_minute=1, pro_tag=1))
    assert client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code == 200
    assert client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code == 429
    assert client.post("/karten", json={"profil": PROFIL}, headers=auth).status_code == 200


@pytest.mark.parametrize("pfad, rumpf, ersatz, antwort", [
    ("/karten", {"profil": PROFIL}, "karten_fuer", KartenAntwort(karten=[], wird_duenn=True, tag_labels={})),
    ("/karten/sammel", SAMMEL, "sammel_karten_fuer", KartenSammelAntwort(karten=[], duenn_fuer=[], tag_labels={})),
])
def test_ideenkarten_zaehlen_die_ki_drossel(client, auth, monkeypatch, pfad, rumpf, ersatz, antwort):
    gefragt = []

    async def merkt(_katalog, _anfrage, ki_erlaubt):
        gefragt.append(ki_erlaubt())
        return antwort
    monkeypatch.setattr(main, ersatz, merkt)
    monkeypatch.setattr(main, "KI_DROSSEL", Drossel(pro_minute=1, pro_tag=100, uhr=fest))
    assert [client.post(pfad, json=rumpf, headers=auth).status_code for _ in range(2)] == [200, 200]
    assert gefragt == [True, False]
    assert client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code == 429


def test_sammelsuche_kostet_genau_eine_einheit_je_person(client, auth, monkeypatch):
    # Je Person eigene Kandidatensuche und eigene Ideenkarten, also so viel wie ein /karten (Aufgabe 5).
    monkeypatch.setattr(main, "DROSSEL", Drossel(pro_minute=5, pro_tag=100, uhr=fest))
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    monkeypatch.setattr(main, "sammel_karten_fuer", leere_sammelkarten)
    vier = {"personen": [{"id": str(i), "profil": PROFIL} for i in range(4)]}
    assert client.post("/karten/sammel", json=vier, headers=auth).status_code == 200
    status = [client.post("/karten", json={"profil": PROFIL}, headers=auth).status_code for _ in range(2)]
    assert status == [200, 429]


def test_ki_drossel_strenger_als_die_allgemeine():
    from app.config import Settings
    felder = Settings.model_fields
    assert felder["ki_drossel_pro_minute"].default < felder["drossel_pro_minute"].default
    assert felder["ki_drossel_pro_tag"].default < felder["drossel_pro_tag"].default
    # Ein gründliches Gespräch mit ein paar Änderungen braucht etwa 12 KI-Anfragen.
    assert felder["ki_drossel_pro_tag"].default >= 3 * 12


# HEAD für Wachhalte-Dienste und Link-Prüfer (SRV-11)

@pytest.mark.parametrize("pfad", ["/health", *(f"/{d}" for d in DOKUMENTE)])
def test_head_erlaubt(client, pfad):
    assert client.head(pfad).status_code == 200


# NaN, Unendlich und Grenzen (SRV-8)

@pytest.mark.parametrize("wert", [math.nan, math.inf, -math.inf, -0.5, 5.5])
def test_gewicht_ausserhalb_abgelehnt(wert):
    with pytest.raises(ValidationError):
        Wunsch(tag="garten", label="Garten", gewicht=wert)


def test_gewichte_der_app_erlaubt():
    assert [Wunsch(tag="t", label="l", gewicht=g).gewicht for g in (0, 1, 2)] == [0, 1, 2]


@pytest.mark.parametrize("feld", ["budget_min", "budget_max"])
@pytest.mark.parametrize("wert", [math.nan, math.inf, -1, 1e9])
def test_budget_ausserhalb_abgelehnt(feld, wert):
    with pytest.raises(ValidationError):
        Profil(**PROFIL, **{feld: wert})


def test_budget_der_app_erlaubt():
    p = Profil(**PROFIL, budget_min=5, budget_max=500)
    assert (p.budget_min, p.budget_max) == (5, 500)
    assert Profil(**PROFIL).budget_max is None


def test_unendlich_im_json_gibt_422(client, auth):
    # Pythons JSON-Parser nimmt Infinity und NaN an, obwohl JSON sie nicht kennt.
    rumpf = b'{"profil": {"zusammenfassung": "x", "wuensche": [], "ausschluesse": [], "budget_max": Infinity}}'
    assert client.post("/karten", content=rumpf, headers={**auth, **JSON}).status_code == 422
    rumpf = (b'{"profil": {"zusammenfassung": "x", "wuensche": [{"tag": "garten", "label": "G", '
             b'"gewicht": NaN}], "ausschluesse": []}}')
    assert client.post("/karten", content=rumpf, headers={**auth, **JSON}).status_code == 422


# Ausschlüsse nur aus dem Vokabular (SRV-3)

@pytest.mark.parametrize("schluessel", ["thema:gibtsnicht", "thema:" + "x" * 150, "farbe:glitzer",
                                        "eigenschaft:", "quatsch", "hinweis:", "wort:   ", "name:Gertrud"])
def test_unbekannter_ausschluss_abgelehnt(schluessel):
    with pytest.raises(ValidationError):
        Ausschluss(schluessel=schluessel, label="x")


def test_ausschluesse_aus_dem_vokabular_bleiben():
    gueltig = [f"thema:{next(iter(THEMEN))}", f"thema:{next(iter(LEBENSLAGEN))}", f"farbe:{FARBEN[0]}",
               f"eigenschaft:{next(iter(EIGENSCHAFTEN))}", f"ernaehrung:{next(iter(ERNAEHRUNG))}",
               next(iter(ZIELGRUPPEN)), "wort:bier", "hinweis:keine Duftkerzen"]
    assert [Ausschluss(schluessel=s, label="x").schluessel for s in gueltig] == gueltig


def test_langes_wort_schliesst_mehr_aus():
    lang = "wort:" + "schokoladen" * 10
    kurz = Ausschluss(schluessel=lang, label="x").schluessel
    assert len(kurz) == len("wort:") + 40 and lang.startswith(kurz)


# Keine 500 mit Nutzertext, keine gespiegelten Eingaben (SRV-5)

def test_422_spiegelt_keine_eingaben(client, auth):
    rumpf = {"profil": {**PROFIL, "ausschluesse": [{"schluessel": "thema:Gertrud", "label": "Gertrud"}]}}
    antwort = client.post("/karten", json=rumpf, headers=auth)
    assert antwort.status_code == 422
    assert "Gertrud" not in antwort.text
    assert antwort.json()["detail"] == [
        {"loc": ["body", "profil", "ausschluesse", 0, "schluessel"], "type": "value_error"}]


def test_kaputtes_json_spiegelt_nichts(client, auth):
    antwort = client.post("/karten", content=KAPUTT, headers={**auth, **JSON})
    assert antwort.status_code == 422 and "Gertrud" not in antwort.text


def test_validierungsfehler_in_der_route_ohne_text_im_log(client, auth, monkeypatch, caplog):
    async def zu_viele(_profil, anweisung):
        viele = [{"schluessel": f"wort:w{i}", "label": anweisung} for i in range(31)]
        return Profil(zusammenfassung=anweisung, wuensche=[], ausschluesse=viele)
    monkeypatch.setattr(main, "profil_aendern", zu_viele)
    with caplog.at_level(logging.INFO):
        antwort = client.post("/profil/aendern", json={"profil": PROFIL, "anweisung": "Gertrud mag keine Rosen"},
                              headers=auth)
    assert antwort.status_code == 422
    assert "Gertrud" not in antwort.text and "Gertrud" not in caplog.text
    assert "/profil/aendern" in caplog.text


def test_kaputte_antwort_ohne_text_im_log(client, auth, monkeypatch, caplog):
    async def kaputt(_):
        return {"fertig": "vielleicht", "frage": "Gertrud"}
    monkeypatch.setattr(main, "naechster_schritt", kaputt)
    with caplog.at_level(logging.INFO):
        antwort = client.post("/chat/naechste", json=LEER_CHAT, headers=auth)
    assert antwort.status_code == 500 and antwort.json() == {"fehler": "intern"}
    assert "Gertrud" not in caplog.text and "/chat/naechste" in caplog.text


# KI-Texte in der Antwort begrenzt (SRV-9)

def test_ki_texte_in_der_chatantwort_gekuerzt():
    a = ChatAntwort(fertig=False, frage="f" * 5000, platzhalter="p" * 5000)
    assert (len(a.frage), len(a.platzhalter)) == (MAX_FRAGE, MAX_KURZ)
    assert ChatAntwort(fertig=True).frage is None


def test_feste_texte_werden_nicht_gekuerzt():
    for platzhalter in (ERSTER_PLATZHALTER, SCHLUSS_PLATZHALTER, ALLGEMEINER_PLATZHALTER):
        assert ChatAntwort(fertig=False, frage="?", platzhalter=platzhalter).platzhalter == platzhalter


def test_kartentitel_gekuerzt_katalogtitel_nicht(client):
    karte = dict(id="idee:x", art="idee", preis=None, bild_url=None, shop="Amazon", link="https://a", tags=[])
    assert len(Karte(titel="t" * 5000, **karte).titel) == MAX_KARTENTITEL
    assert max(len(p.titel) for p in main.KATALOG) <= MAX_KARTENTITEL
