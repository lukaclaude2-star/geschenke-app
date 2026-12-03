"""Anmeldung der App ohne gemeinsames Geheimnis und ohne Datenbank (Design 2026-12-01).

Der Server hebt nichts auf. Er gibt der App besiegelte Texte mit und erkennt sie wieder:
Aufgabe (5 Minuten), Ausweis (der geprüfte öffentliche Schlüssel des Geräts) und Sitzung (1 Stunde).
Ein kopierter Ausweis nützt nichts: Für eine Sitzung muss das Gerät jedes Mal neu signieren.

Die Schlüssel-ID darf nie in Logs, in die Zählung oder an die KI (Grundbaustein 10).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
from time import time as zeit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.appattest import NichtEcht, pruefe_bestaetigung, pruefe_signatur
from app.config import settings
from app.drossel import Drossel, schluessel_fuer

BUNDLE_ID = "de.luka.geschenke"
AUFGABE_SEKUNDEN = 5 * 60
SITZUNG_SEKUNDEN = 60 * 60
MAX_ANMELDUNG_BYTES = 64_000

# Eigener Zähler: Anmelden soll nicht das Kontingent der KI-Anfragen aufbrauchen.
DROSSEL = Drossel(pro_minute=30, pro_tag=500)


def eingerichtet() -> bool:
    return len(settings.anmelde_geheimnis) >= 32 and bool(settings.apple_team_id)


def _app_id() -> str:
    return f"{settings.apple_team_id}.{BUNDLE_ID}"


def _b64(daten: bytes) -> str:
    return base64.urlsafe_b64encode(daten).decode().rstrip("=")


def _siegel(zweck: str, inhalt: str) -> str:
    # Der Zweck geht ins Siegel ein: Ein Ausweis gilt nie als Sitzung und umgekehrt.
    return _b64(hmac.new(settings.anmelde_geheimnis.encode(), f"{zweck}.{inhalt}".encode(), hashlib.sha256).digest())


def besiegeln(zweck: str, daten: dict) -> str:
    inhalt = _b64(json.dumps(daten, separators=(",", ":")).encode())
    return f"{inhalt}.{_siegel(zweck, inhalt)}"


def entsiegeln(zweck: str, text: str) -> dict | None:
    """Inhalt, wenn Siegel und Ablauf stimmen, sonst None."""
    if not eingerichtet() or not text.isascii():
        return None
    inhalt, _, siegel = text.partition(".")
    if not hmac.compare_digest(siegel.encode(), _siegel(zweck, inhalt).encode()):
        return None
    daten = json.loads(base64.urlsafe_b64decode(inhalt + "=" * (-len(inhalt) % 4)))
    if "bis" in daten and zeit() > daten["bis"]:
        return None
    return daten


def pruefe_sitzung(text: str) -> str | None:
    """Schlüssel-ID des Geräts, wenn die Sitzung gilt."""
    daten = entsiegeln("sitzung", text)
    return daten["id"] if daten else None


def _neue_sitzung(schluessel_id: str) -> str:
    return besiegeln("sitzung", {"id": schluessel_id, "bis": int(zeit()) + SITZUNG_SEKUNDEN})


def _nicht_berechtigt() -> HTTPException:
    # Ohne Grund: Wer Fälschungen ausprobiert, soll nicht erfahren, woran es lag.
    return HTTPException(status_code=401, detail="Nicht berechtigt")


def _verlange_aufgabe(aufgabe: str) -> None:
    if entsiegeln("aufgabe", aufgabe) is None:
        raise _nicht_berechtigt()


def _aus_base64(text: str) -> bytes:
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise _nicht_berechtigt() from None


async def _bereit(request: Request) -> None:
    if not eingerichtet():
        raise HTTPException(status_code=503, detail="nicht_eingerichtet")
    if not DROSSEL.erlaubt(schluessel_fuer(request)):
        raise HTTPException(status_code=429, detail="zu_viele_anfragen")


router = APIRouter(prefix="/anmeldung", dependencies=[Depends(_bereit)])


class AusweisAnfrage(BaseModel):
    aufgabe: str = Field(max_length=500)
    schluessel_id: str = Field(max_length=100)
    bestaetigung: str = Field(max_length=50_000)


class SitzungAnfrage(BaseModel):
    aufgabe: str = Field(max_length=500)
    ausweis: str = Field(max_length=1_000)
    signatur: str = Field(max_length=5_000)


@router.post("/aufgabe")
async def route_aufgabe() -> dict[str, str]:
    return {"aufgabe": besiegeln("aufgabe", {"z": secrets.token_urlsafe(24), "bis": int(zeit()) + AUFGABE_SEKUNDEN})}


# Kein async: Die Zertifikatsprüfung rechnet, im Thread-Pool hält sie andere Anfragen nicht auf.
@router.post("/ausweis")
def route_ausweis(anfrage: AusweisAnfrage) -> dict[str, str]:
    _verlange_aufgabe(anfrage.aufgabe)
    schluessel_id = _aus_base64(anfrage.schluessel_id)
    try:
        punkt = pruefe_bestaetigung(_aus_base64(anfrage.bestaetigung), anfrage.aufgabe, schluessel_id, _app_id())
    except NichtEcht:
        raise _nicht_berechtigt() from None
    kennung = _b64(schluessel_id)
    return {"ausweis": besiegeln("ausweis", {"id": kennung, "punkt": _b64(punkt), "seit": int(zeit())}),
            "sitzung": _neue_sitzung(kennung)}


@router.post("/sitzung")
def route_sitzung(anfrage: SitzungAnfrage) -> dict[str, str]:
    _verlange_aufgabe(anfrage.aufgabe)
    ausweis = entsiegeln("ausweis", anfrage.ausweis)
    if ausweis is None:
        raise _nicht_berechtigt()
    punkt = base64.urlsafe_b64decode(ausweis["punkt"] + "=" * (-len(ausweis["punkt"]) % 4))
    try:
        pruefe_signatur(_aus_base64(anfrage.signatur), anfrage.aufgabe, punkt, _app_id())
    except NichtEcht:
        raise _nicht_berechtigt() from None
    return {"sitzung": _neue_sitzung(ausweis["id"])}
