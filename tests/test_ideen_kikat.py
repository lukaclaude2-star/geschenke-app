"""SRV-9 (Ideen-Texte und schon_gezeigt gekürzt) und IOS-02 (Gesperrtes auch nicht als Idee)."""

import json

from app import ideen
from app.ideen import MAX_SCHON_GEZEIGT, MAX_SUCHBEGRIFF, MAX_TITEL, ideen_karten
from tests.test_ranking import profil


def idee(titel: str, suchbegriff: str) -> dict:
    return {"titel": titel, "emoji": "🎁", "preis_von": 10, "preis_bis": 20, "suchbegriff": suchbegriff,
            "themen": ["garten"]}


def ki_mit(monkeypatch, *vorschlaege) -> dict:
    gesehen = {}

    async def ki(system, nutzer, **_):
        gesehen["nutzer"] = nutzer
        return {"ideen": list(vorschlaege)}
    monkeypatch.setattr(ideen, "frage_json", ki)
    return gesehen


async def test_gesperrtes_kommt_auch_als_idee_nicht(monkeypatch):
    ki_mit(monkeypatch, idee("Satisfyer Pro 2", "satisfyer"), idee("Humidor aus Zedernholz", "humidor"),
           idee("CBD Öl Geschenkset", "cbd öl"), idee("Gartenschere", "gartenschere"))
    karten = await ideen_karten(profil(), 4, set())
    assert [k.titel for k in karten] == ["Gartenschere"]


async def test_titel_und_suchbegriff_werden_gekuerzt(monkeypatch):
    ki_mit(monkeypatch, idee("Gartenschere " + "x" * 500, "gartenschere " + "y" * 300))
    [karte] = await ideen_karten(profil(), 1, set())
    assert karte.titel.startswith("Gartenschere") and len(karte.titel) <= MAX_TITEL
    assert karte.id.startswith("idee:gartenschere") and len(karte.id) <= len("idee:") + MAX_SUCHBEGRIFF


async def test_schon_gezeigt_wird_gekappt(monkeypatch):
    gesehen = ki_mit(monkeypatch)
    await ideen_karten(profil(), 4, {f"idee:begriff {i:05d}" for i in range(10_000)} | {"produkt-1"})
    schon = json.loads(gesehen["nutzer"])["schon_gezeigt"]
    assert len(schon) == MAX_SCHON_GEZEIGT
    assert all(s.startswith("begriff ") for s in schon)


def test_prompt_verbietet_gesperrtes_fuer_alle():
    assert "für niemanden Sexspielzeug, Erotik, Tabak, Cannabis oder\nE-Zigaretten" in ideen.SYSTEM
