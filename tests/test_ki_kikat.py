"""SRV-2: Kontingent je Modell – nicht hämmern, erschöpfte Modelle überspringen, sonst sofort KiUeberlastet."""

import json

import httpx
import pytest
import respx

from app import ki
from app.config import settings
from app.ki import GROQ_URL, KiUeberlastet, frage_json

ERSTES, ZWEITES = settings.ki_modelle[0], settings.ki_modelle[1]


@pytest.fixture(autouse=True)
def kontingent_frisch():
    ki.zuruecksetzen()
    yield
    ki.zuruecksetzen()


@pytest.fixture
def uhr(monkeypatch):
    stand = {"jetzt": 1000.0}
    monkeypatch.setattr(ki, "_jetzt", lambda: stand["jetzt"])
    return stand


def antwort(inhalt: str = '{"ok": 1}', usage: dict | None = None, **kopf) -> httpx.Response:
    rumpf = {"choices": [{"message": {"content": inhalt}}]}
    if usage is not None:
        rumpf["usage"] = usage
    return httpx.Response(200, json=rumpf, headers=kopf)


def modelle(route) -> list[str]:
    return [json.loads(c.request.content)["model"] for c in route.calls]


@respx.mock
async def test_429_sperrt_das_modell_auch_fuer_die_naechste_anfrage(uhr):
    route = respx.post(GROQ_URL).mock(side_effect=[httpx.Response(429), antwort(), antwort()])
    await frage_json("sys", "n")
    await frage_json("sys", "n")
    assert modelle(route) == [ERSTES, ZWEITES, ZWEITES]


@respx.mock
async def test_429_sperre_endet_nach_retry_after(uhr):
    route = respx.post(GROQ_URL).mock(
        side_effect=[httpx.Response(429, headers={"retry-after": "7"}), antwort(), antwort(), antwort()])
    await frage_json("sys", "n")
    uhr["jetzt"] += 5
    await frage_json("sys", "n")
    uhr["jetzt"] += 3
    await frage_json("sys", "n")
    assert modelle(route) == [ERSTES, ZWEITES, ZWEITES, ERSTES]


@respx.mock
async def test_429_ohne_wartezeit_sperrt_eine_minute(uhr):
    route = respx.post(GROQ_URL).mock(side_effect=[httpx.Response(429), antwort(), antwort(), antwort()])
    await frage_json("sys", "n")
    uhr["jetzt"] += ki.SPERRE_NACH_429 - 1
    await frage_json("sys", "n")
    uhr["jetzt"] += 2
    await frage_json("sys", "n")
    assert modelle(route) == [ERSTES, ZWEITES, ZWEITES, ERSTES]


@respx.mock
async def test_alle_modelle_gesperrt_wirft_ohne_netzaufruf(uhr):
    route = respx.post(GROQ_URL).mock(return_value=httpx.Response(429, headers={"retry-after": "600"}))
    with pytest.raises(KiUeberlastet):
        await frage_json("sys", "n")
    aufrufe = route.call_count
    assert aufrufe == len(settings.ki_modelle)  # je Modell genau ein Versuch, kein Hämmern
    with pytest.raises(KiUeberlastet):
        await frage_json("sys", "n")
    assert route.call_count == aufrufe


@respx.mock
async def test_tagesbudget_aus_usage_ueberspringt_das_modell(uhr):
    voll = {"total_tokens": ki.TAGES_TOKEN_JE_MODELL - 100}
    route = respx.post(GROQ_URL).mock(side_effect=[antwort(usage=voll), antwort(), antwort()])
    await frage_json("sys", "n", max_tokens=600)
    await frage_json("sys", "n", max_tokens=600)
    assert modelle(route) == [ERSTES, ZWEITES]


@respx.mock
async def test_gecachte_token_zaehlen_nicht(uhr):
    fast_voll = {"total_tokens": ki.TAGES_TOKEN_JE_MODELL, "prompt_tokens_details": {"cached_tokens": 50_000}}
    route = respx.post(GROQ_URL).mock(side_effect=[antwort(usage=fast_voll), antwort()])
    await frage_json("sys", "n", max_tokens=600)
    await frage_json("sys", "n", max_tokens=600)
    assert modelle(route) == [ERSTES, ERSTES]


@respx.mock
async def test_neuer_tag_neues_budget(uhr, monkeypatch):
    from datetime import date
    heute = {"tag": date(2026, 12, 2)}
    monkeypatch.setattr(ki, "_heute", lambda: heute["tag"])
    voll = {"total_tokens": ki.TAGES_TOKEN_JE_MODELL}
    route = respx.post(GROQ_URL).mock(side_effect=[antwort(usage=voll), antwort()])
    await frage_json("sys", "n")
    heute["tag"] = date(2026, 12, 3)
    await frage_json("sys", "n")
    assert modelle(route) == [ERSTES, ERSTES]


@respx.mock
async def test_keine_anfragen_mehr_heute_sperrt_bis_zum_reset(uhr):
    leer = {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "1m30s"}
    route = respx.post(GROQ_URL).mock(side_effect=[antwort(**leer), antwort(), antwort()])
    await frage_json("sys", "n")
    await frage_json("sys", "n")
    uhr["jetzt"] += 91
    await frage_json("sys", "n")
    assert modelle(route) == [ERSTES, ZWEITES, ERSTES]


@respx.mock
async def test_minutenkontingent_zu_klein_fuer_langen_prompt(uhr):
    knapp = {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "500",
             "x-ratelimit-reset-tokens": "56s"}
    route = respx.post(GROQ_URL).mock(side_effect=[antwort(**knapp), antwort(), antwort(), antwort()])
    await frage_json("sys", "n")
    await frage_json("sys", "x" * 6000)  # ~2.000 Token passen nicht in 500 freie
    await frage_json("sys", "n")  # ein kurzer schon
    uhr["jetzt"] += 30  # zur Hälfte nachgefüllt: ~4.250 frei
    await frage_json("sys", "x" * 6000)
    assert modelle(route) == [ERSTES, ZWEITES, ERSTES, ERSTES]


@pytest.mark.parametrize("text, sekunden", [
    ("7", 7.0), ("7.66s", 7.66), ("2m59.56s", 179.56), ("500ms", 0.5), ("1h2m", 3720.0),
    (None, None), ("", None), ("bald", None),
])
def test_dauer_aus_header(text, sekunden):
    assert ki._dauer(text) == pytest.approx(sekunden) if sekunden is not None else ki._dauer(text) is None


@respx.mock
async def test_riesige_wartezeit_wird_gedeckelt(uhr):
    route = respx.post(GROQ_URL).mock(
        side_effect=[httpx.Response(429, headers={"retry-after": "99999999"}), antwort(), antwort()])
    await frage_json("sys", "n")
    uhr["jetzt"] += ki.MAX_SPERRE + 1
    await frage_json("sys", "n")
    assert modelle(route) == [ERSTES, ZWEITES, ERSTES]
