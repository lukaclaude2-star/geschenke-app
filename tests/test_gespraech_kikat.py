"""SRV-9 (KI-Texte und Verlauf gekürzt) und REC-03 (keine Fragen nach Diagnosen oder Religion)."""

from app import gespraech
from app.gespraech import (ERSTE_FRAGE, LAENGSTES_GESPRAECH, MAX_FRAGE, MAX_PLATZHALTER, MAX_VERLAUF_NACHRICHTEN,
                           naechster_schritt, verlauf_text)
from app.modelle import MAX_NACHRICHTEN, ChatAnfrage, ChatNachricht


def nachrichten(anzahl_paare: int, frage="Frage {i}?", antwort="Antwort {i}") -> list[ChatNachricht]:
    ergebnis = []
    for i in range(anzahl_paare):
        ergebnis.append(ChatNachricht(rolle="app", text=frage.format(i=i)))
        ergebnis.append(ChatNachricht(rolle="nutzer", text=antwort.format(i=i)))
    return ergebnis


async def test_laengstes_echtes_gespraech_bleibt_ganz(monkeypatch):
    # Wie die App (ChatModell.swift): Nach der ersten Antwort schickt sie die Wahl am Budget-Regler als eigene
    # Nachricht mit, die Budget-Frage nicht. Die KI will bei „gründlich“ immer weiterfragen.
    async def nie_genug(*_, **__):
        return {"genug": False, "frage": "Was noch?", "platzhalter": "z. B. Garten"}
    monkeypatch.setattr(gespraech, "frage_json", nie_genug)
    verlauf: list[ChatNachricht] = []
    antwort = await naechster_schritt(ChatAnfrage(laenge="gruendlich", nachrichten=verlauf))
    while not antwort.fertig:
        verlauf.append(ChatNachricht(rolle="app", text=antwort.frage))
        verlauf.append(ChatNachricht(rolle="nutzer", text=f"Antwort {len(verlauf)}: nichts in Schwarz"))
        if len(verlauf) == 2:
            verlauf.append(ChatNachricht(rolle="nutzer", text="Budget: 20–50 €"))
        antwort = await naechster_schritt(ChatAnfrage(laenge="gruendlich", nachrichten=verlauf))
    assert len(verlauf) == LAENGSTES_GESPRAECH == 17
    zeilen = [f"{'App' if n.rolle == 'app' else 'Kunde'}: {n.text}" for n in verlauf]
    assert verlauf_text(verlauf).splitlines() == zeilen


def test_puffer_ueber_dem_laengsten_gespraech():
    # Eine Nachricht mehr von der App darf keine Kundenantwort verdrängen; mehr als die Anfrage erlaubt, ist sinnlos.
    assert LAENGSTES_GESPRAECH < MAX_VERLAUF_NACHRICHTEN <= MAX_NACHRICHTEN
    verlauf = [ChatNachricht(rolle="app" if i % 2 else "nutzer", text=f"Zeile {i}")
               for i in range(LAENGSTES_GESPRAECH + 1)]
    assert len(verlauf_text(verlauf).splitlines()) == LAENGSTES_GESPRAECH + 1


def test_zu_langer_verlauf_behaelt_anfang_und_ende():
    text = verlauf_text(nachrichten(30))
    zeilen = text.splitlines()
    assert len(zeilen) == MAX_VERLAUF_NACHRICHTEN
    assert zeilen[:2] == ["App: Frage 0?", "Kunde: Antwort 0"]
    assert zeilen[-1] == "Kunde: Antwort 29"
    assert "Antwort 10" not in text


def test_app_fragen_gekuerzt_kundentext_bleibt_ganz():
    kunde = "mag kein Schwarz " * 100  # 1.700 Zeichen
    verlauf = [ChatNachricht(rolle="app", text="F" * 1000), ChatNachricht(rolle="nutzer", text=kunde)]
    app_zeile, kunde_zeile = verlauf_text(verlauf).splitlines()
    assert app_zeile == "App: " + "F" * MAX_FRAGE
    assert kunde_zeile == "Kunde: " + kunde.strip()


async def test_ki_frage_und_platzhalter_werden_gekuerzt(monkeypatch):
    async def ki(system, nutzer, **_):
        return {"genug": False, "frage": "Was " + "x" * 1000 + "?", "platzhalter": "z. B. " + "y" * 500}
    monkeypatch.setattr(gespraech, "frage_json", ki)
    antwort = await naechster_schritt(ChatAnfrage(laenge="normal", nachrichten=[
        ChatNachricht(rolle="app", text=ERSTE_FRAGE), ChatNachricht(rolle="nutzer", text="meine Oma")]))
    assert antwort.frage.startswith("Was ") and len(antwort.frage) <= MAX_FRAGE
    assert antwort.platzhalter.startswith("z. B. ") and len(antwort.platzhalter) <= MAX_PLATZHALTER


def test_prompt_fragt_nicht_nach_diagnosen_oder_religion():
    assert "Nach Krankheiten, Diagnosen, Behinderungen, Religion oder Glauben fragst du nie" in gespraech.SYSTEM
    assert "was daraus fürs Geschenk folgt" in gespraech.SYSTEM
