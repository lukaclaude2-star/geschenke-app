"""Sicherheitscheck Runde 4: gleichzeitige Anfragen (Speicher), Fehlversuche, Drosseln, Header früher Antworten."""

import asyncio

import pytest

from app import main
from app.drossel import Drossel
from app.modelle import KartenAntwort

PROFIL = {"zusammenfassung": "Oma", "wuensche": [], "ausschluesse": []}
RUMPF = b'{"profil": {"zusammenfassung": "Oma", "wuensche": [], "ausschluesse": []}}'
LEER_CHAT = {"laenge": "normal", "nachrichten": []}
JSON = {"Content-Type": "application/json"}


class Uhr:
    def __init__(self, jetzt: float = 86400 * 100):
        self.jetzt = jetzt

    def __call__(self) -> float:
        return self.jetzt


async def leere_karten(*_, **__):
    return KartenAntwort(karten=[], wird_duenn=False, tag_labels={})


def asgi_anfrage(token: str = "test", pfad: str = "/karten", ip: str = "10.0.0.1", methode: str = "POST") -> dict:
    kopf = [(b"content-type", b"application/json"), (b"content-length", str(len(RUMPF)).encode()),
            (b"authorization", f"Bearer {token}".encode())]
    return {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": methode, "scheme": "http",
            "path": pfad, "raw_path": pfad.encode(), "root_path": "", "query_string": b"", "headers": kopf,
            "client": (ip, 1234), "server": ("test", 80)}


class Antwort:
    def __init__(self, gesendet: list[dict]):
        start = next(n for n in gesendet if n["type"] == "http.response.start")
        self.status = start["status"]
        self.kopf = {k.decode().lower(): v.decode() for k, v in start["headers"]}
        self.rumpf = b"".join(n.get("body", b"") for n in gesendet if n["type"] == "http.response.body")


async def senden(scope: dict, gelesen: list | None = None) -> Antwort:
    """Eine Anfrage direkt an die App; `gelesen` merkt sich, ob sie ihren Rumpf gelesen hat."""
    erster = True

    async def receive():
        nonlocal erster
        if erster:
            erster = False
            if gelesen is not None:
                gelesen.append(scope)
            return {"type": "http.request", "body": RUMPF, "more_body": False}
        await asyncio.Event().wait()
    gesendet = []

    async def send(nachricht):
        gesendet.append(nachricht)
    await main.app(scope, receive, send)
    return Antwort(gesendet)


def haltende_karten(freigabe: asyncio.Event, laufend: list | None = None):
    async def karten(*_, **__):
        if laufend is not None:
            laufend.append(1)
        await freigabe.wait()
        return KartenAntwort(karten=[], wird_duenn=False, tag_labels={})
    return karten


# Gleichzeitige Anfragen: Jede mit gültigem Token kann bis zu 25 MB geparstes JSON halten (Befund Runde 4, hoch).

async def test_hoechstens_vier_gleichzeitig_sonst_503_ohne_den_rumpf_zu_lesen(monkeypatch):
    monkeypatch.setattr(main, "WARTEZEIT_SEKUNDEN", 0.2)
    freigabe = asyncio.Event()
    monkeypatch.setattr(main, "karten_fuer", haltende_karten(freigabe))
    gelesen = []
    aufgaben = [asyncio.create_task(senden(asgi_anfrage(ip=f"10.0.0.{i}"), gelesen)) for i in range(5)]
    await asyncio.sleep(0.5)
    assert main.GLEICHZEITIG == 4
    assert len(gelesen) == 4
    freigabe.set()
    antworten = await asyncio.wait_for(asyncio.gather(*aufgaben), timeout=5)
    assert sorted(a.status for a in antworten) == [200] * 4 + [503]
    abgewiesen = next(a for a in antworten if a.status == 503)
    assert abgewiesen.rumpf == b'{"fehler":"ausgelastet"}'
    assert abgewiesen.kopf["retry-after"] == "5"
    assert len(gelesen) == 4


def test_wartezeit_zehn_sekunden():
    assert main.WARTEZEIT_SEKUNDEN == 10


async def test_wartende_liest_erst_wenn_platz_frei_ist(monkeypatch):
    monkeypatch.setattr(main, "GLEICHZEITIG", 1)
    freigabe = asyncio.Event()
    monkeypatch.setattr(main, "karten_fuer", haltende_karten(freigabe))
    gelesen = []
    erste = asyncio.create_task(senden(asgi_anfrage(ip="10.0.0.1"), gelesen))
    zweite = asyncio.create_task(senden(asgi_anfrage(ip="10.0.0.2"), gelesen))
    await asyncio.sleep(0.1)
    assert [s["client"][0] for s in gelesen] == ["10.0.0.1"]
    freigabe.set()
    antworten = await asyncio.wait_for(asyncio.gather(erste, zweite), timeout=5)
    assert [a.status for a in antworten] == [200, 200]
    assert len(gelesen) == 2


async def test_platz_wird_bei_fehlern_frei(monkeypatch):
    monkeypatch.setattr(main, "WARTEZEIT_SEKUNDEN", 0.2)

    async def kaputt(*_, **__):
        raise RuntimeError("kaputt")
    monkeypatch.setattr(main, "karten_fuer", kaputt)
    for i in range(main.GLEICHZEITIG + 1):
        with pytest.raises(RuntimeError):
            await senden(asgi_anfrage(ip=f"10.0.1.{i}"))
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    antworten = await asyncio.gather(*[senden(asgi_anfrage(ip=f"10.0.2.{i}")) for i in range(main.GLEICHZEITIG)])
    assert [a.status for a in antworten] == [200] * main.GLEICHZEITIG


async def test_platz_wird_bei_abbruch_frei(monkeypatch):
    monkeypatch.setattr(main, "WARTEZEIT_SEKUNDEN", 0.3)
    monkeypatch.setattr(main, "karten_fuer", haltende_karten(asyncio.Event()))
    # Vier halten alle Plätze, eine fünfte wartet; dann bricht die Verbindung bei allen ab.
    haengend = [asyncio.create_task(senden(asgi_anfrage(ip=f"10.0.3.{i}"))) for i in range(main.GLEICHZEITIG + 1)]
    await asyncio.sleep(0.1)
    for aufgabe in haengend:
        aufgabe.cancel()
    await asyncio.gather(*haengend, return_exceptions=True)
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    antworten = await asyncio.gather(*[senden(asgi_anfrage(ip=f"10.0.4.{i}")) for i in range(main.GLEICHZEITIG)])
    assert [a.status for a in antworten] == [200] * main.GLEICHZEITIG


async def test_voller_server_offene_routen_und_falsche_tokens_warten_nicht(monkeypatch):
    monkeypatch.setattr(main, "WARTEZEIT_SEKUNDEN", 5)
    freigabe = asyncio.Event()
    monkeypatch.setattr(main, "karten_fuer", haltende_karten(freigabe))
    voll = [asyncio.create_task(senden(asgi_anfrage(ip=f"10.0.5.{i}"))) for i in range(main.GLEICHZEITIG)]
    await asyncio.sleep(0.1)
    gesund = await asyncio.wait_for(senden(asgi_anfrage(pfad="/health", methode="GET")), timeout=1)
    falsch = await asyncio.wait_for(senden(asgi_anfrage(token="falsch")), timeout=1)
    assert (gesund.status, falsch.status) == (200, 401)
    freigabe.set()
    await asyncio.gather(*voll)


def test_grenze_haelt_ueber_mehrere_ereignisschleifen(monkeypatch):
    # Der TestClient startet für jede Anfrage eine eigene Schleife; Render hat nur eine.
    monkeypatch.setattr(main, "GLEICHZEITIG", 1)

    async def wartend_durch():
        freigabe = asyncio.Event()
        monkeypatch.setattr(main, "karten_fuer", haltende_karten(freigabe))
        erste = asyncio.create_task(senden(asgi_anfrage(ip="10.0.6.1")))
        zweite = asyncio.create_task(senden(asgi_anfrage(ip="10.0.6.2")))
        await asyncio.sleep(0.05)
        freigabe.set()
        return [a.status for a in await asyncio.gather(erste, zweite)]
    assert asyncio.run(wartend_durch()) == [200, 200]
    assert asyncio.run(wartend_durch()) == [200, 200]


# Fehlversuche sperren keine echten Nutzer derselben Adresse (Schul-WLAN, Mobilfunk)

def test_gueltiger_token_kommt_trotz_fehlversuch_sperre_durch(client, auth, monkeypatch):
    uhr = Uhr()
    monkeypatch.setattr(main, "FEHLVERSUCHE", Drossel(pro_minute=10, pro_tag=100, uhr=uhr))
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    falsch = {"Authorization": "Bearer falsch", **JSON}
    status = []
    for _ in range(10):
        status += [client.post("/karten", content=RUMPF, headers=falsch).status_code for _ in range(10)]
        uhr.jetzt += 60
    assert status == [401] * 100
    assert client.post("/karten", json={"profil": PROFIL}, headers=auth).status_code == 200
    assert client.post("/karten", content=RUMPF, headers=falsch).status_code == 429


def test_fehlversuch_grenzen_bleiben():
    assert (main.FEHLVERSUCHE.pro_minute, main.FEHLVERSUCHE.pro_tag) == (10, 100)


# Zähler höchstens einen Tag (Datenschutzerklärung, rechtliches.json)

def test_vorpruefung_raeumt_alle_drei_drosseln_auf(client, auth, monkeypatch):
    uhr = Uhr()
    for name in ("DROSSEL", "KI_DROSSEL", "FEHLVERSUCHE"):
        monkeypatch.setattr(main, name, Drossel(pro_minute=10, pro_tag=100, uhr=uhr))
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    assert client.post("/karten", content=RUMPF, headers={"Authorization": "Bearer falsch", **JSON}).status_code == 401
    assert client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code == 200
    uhr.jetzt += 86400
    assert client.post("/karten", json={"profil": PROFIL}, headers=auth).status_code == 200
    assert not main.FEHLVERSUCHE._eintraege and not main.KI_DROSSEL._eintraege
    assert all(e[2] == int(uhr.jetzt // 86400) for e in main.DROSSEL._eintraege.values())


# Erst prüfen, dann zählen

def test_ki_abgelehnte_anfrage_verbraucht_kein_allgemeines_kontingent(client, auth, monkeypatch):
    uhr = Uhr()
    monkeypatch.setattr(main, "DROSSEL", Drossel(pro_minute=11, pro_tag=100, uhr=uhr))
    monkeypatch.setattr(main, "KI_DROSSEL", Drossel(pro_minute=10, pro_tag=100, uhr=uhr))
    monkeypatch.setattr(main, "karten_fuer", leere_karten)
    status = [client.post("/chat/naechste", json=LEER_CHAT, headers=auth).status_code for _ in range(11)]
    assert status == [200] * 10 + [429]
    assert client.post("/karten", json={"profil": PROFIL}, headers=auth).status_code == 200


# Sicherheits-Header auch auf frühen Antworten der Middleware

def hat_sicherheitsheader(kopf) -> bool:
    kopf = {k.lower(): v for k, v in kopf.items()}
    return all(kopf.get(name.lower()) == wert for name, wert in main.SICHERHEITS_HEADER.items())


def test_fruehe_antworten_mit_sicherheitsheadern(client, auth, monkeypatch):
    def stueckweise():
        yield b"{}"
    ohne_laenge = client.post("/chat/naechste", content=stueckweise(), headers={**auth, **JSON})
    zu_gross = client.post("/chat/naechste", content=b"{}",
                           headers={**auth, **JSON, "Content-Length": str(main.MAX_ANFRAGE_BYTES + 1)})
    ohne_token = client.post("/karten", json={"profil": PROFIL})
    monkeypatch.setattr(main, "DROSSEL", Drossel(pro_minute=0, pro_tag=0))
    zu_viele = client.post("/karten", json={"profil": PROFIL}, headers=auth)
    status = [a.status_code for a in (ohne_laenge, zu_gross, ohne_token, zu_viele)]
    assert status == [411, 413, 401, 429]
    assert all(hat_sicherheitsheader(a.headers) for a in (ohne_laenge, zu_gross, ohne_token, zu_viele))


async def test_503_mit_sicherheitsheadern(monkeypatch):
    monkeypatch.setattr(main, "WARTEZEIT_SEKUNDEN", 0.1)
    freigabe = asyncio.Event()
    monkeypatch.setattr(main, "karten_fuer", haltende_karten(freigabe))
    voll = [asyncio.create_task(senden(asgi_anfrage(ip=f"10.0.7.{i}"))) for i in range(main.GLEICHZEITIG)]
    await asyncio.sleep(0.05)
    ausgelastet = await senden(asgi_anfrage(ip="10.0.7.99"))
    freigabe.set()
    await asyncio.gather(*voll)
    assert ausgelastet.status == 503 and hat_sicherheitsheader(ausgelastet.kopf)
