"""Groq mit einer Kette von Ersatzmodellen, Antworten immer als JSON-Objekt.

Im Gratis-Tarif hat jedes Modell ein eigenes Kontingent. Ist eins ausgelastet (429),
abgeschaltet (404), gestört (5xx) oder liefert es leeres/kaputtes JSON, kommt das nächste.
Ein ausgelastetes oder fast erschöpftes Modell wird übersprungen, ohne Groq zu fragen; sind es alle,
kommt sofort KiUeberlastet (die App zeigt dann „später nochmal“).
An Groq geht nur Text – keine Gerätekennung (Grundbaustein 10).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
NAECHSTES_MODELL_STATUS = {404, 429, 500, 502, 503, 504}
VERSUCHE_PRO_MODELL = 2
TIMEOUT_SEKUNDEN = 30.0
# Obergrenze über die ganze Kette – sonst wartet die App bei Störungen mehrere Minuten.
GESAMT_ZEITLIMIT = 45.0
# Gratis-Kontingent je Modell: 200.000 Token am Tag. Den Tagesverbrauch nennen Groqs Header nicht
# (nur Anfragen am Tag und Token pro Minute), darum zählt der Server mit – im Speicher, je Prozess.
TAGES_TOKEN_JE_MODELL = 200_000
ZEICHEN_JE_TOKEN = 3  # grob für deutschen Text, eher zu viele Token geschätzt
SPERRE_NACH_429 = 60.0  # wenn Groq keine Wartezeit nennt
MAX_SPERRE = 86_400.0
# Globales KI-Budget (SRV-2, Luka 03.12.2026: kein bezahlter Tarif): Das letzte Drittel des Tageskontingents
# aller Modelle bleibt für Profile und den Gegencheck. Chat-Nachfragen und Ideenkarten haben einen Weg
# ohne KI (Schlussfrage, nur Produkte) und weichen schon vorher.
RESERVE_ANTEIL = 0.3


class KiUeberlastet(RuntimeError):
    """Kein Modell der Kette hat brauchbar geantwortet."""


@dataclass
class _Kontingent:
    tag: date
    verbraucht: int = 0
    gesperrt_bis: float = 0.0
    # Minutenkontingent laut Header; es füllt sich bis token_voll_ab gleichmäßig wieder auf.
    token_frei: int | None = None
    token_limit: int | None = None
    token_stand: float = 0.0
    token_voll_ab: float = 0.0


_KONTINGENTE: dict[str, _Kontingent] = {}
_DAUER_TEIL = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)")
_SEKUNDEN_JE = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}


def zuruecksetzen() -> None:
    _KONTINGENTE.clear()


def _jetzt() -> float:
    return time.monotonic()


def _heute() -> date:
    return datetime.now(UTC).date()


def _dauer(text: str | None) -> float | None:
    """retry-after kommt in Sekunden, die x-ratelimit-reset-Header als „7.66s“ oder „2m59.56s“."""
    if not text:
        return None
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    teile = _DAUER_TEIL.findall(text)
    return sum(float(zahl) * _SEKUNDEN_JE[einheit] for zahl, einheit in teile) if teile else None


def _wartezeit(text: str | None) -> float:
    dauer = _dauer(text)
    return min(SPERRE_NACH_429 if dauer is None else dauer, MAX_SPERRE)


def _ganzzahl(text: str | None) -> int | None:
    try:
        return int(text) if text is not None else None
    except ValueError:
        return None


def _kontingent(modell: str) -> _Kontingent:
    k = _KONTINGENTE.get(modell)
    if k is None or k.tag != _heute():
        k = _KONTINGENTE[modell] = _Kontingent(tag=_heute(), gesperrt_bis=k.gesperrt_bis if k else 0.0)
    return k


def _hat_platz(modell: str, bedarf: int, max_tokens: int) -> bool:
    k = _kontingent(modell)
    jetzt = _jetzt()
    if jetzt < k.gesperrt_bis or k.verbraucht + bedarf + max_tokens > TAGES_TOKEN_JE_MODELL:
        return False
    if k.token_frei is None or k.token_limit is None or jetzt >= k.token_voll_ab:
        return True
    anteil = (jetzt - k.token_stand) / (k.token_voll_ab - k.token_stand)
    return k.token_frei + (k.token_limit - k.token_frei) * anteil >= bedarf


def tagesrest(modelle: list[str]) -> float:
    """Anteil des Tageskontingents der Kette, der heute noch frei ist (0 bis 1)."""
    frei = sum(max(0, TAGES_TOKEN_JE_MODELL - _kontingent(m).verbraucht) for m in modelle)
    return frei / (TAGES_TOKEN_JE_MODELL * len(modelle)) if modelle else 0.0


def _verbrauch(antwort: httpx.Response, geschaetzt: int) -> int:
    """Gecachte Token zählen bei Groq nicht mit. Ohne usage gilt die Schätzung."""
    try:
        usage = antwort.json()["usage"]
        gesamt = int(usage["total_tokens"])
    except (ValueError, KeyError, TypeError):
        return geschaetzt
    details = usage.get("prompt_tokens_details")
    gecacht = details.get("cached_tokens") if isinstance(details, dict) else None
    return max(0, gesamt - (gecacht if isinstance(gecacht, int) else 0))


def _merke(modell: str, antwort: httpx.Response, bedarf: int) -> None:
    k = _kontingent(modell)
    kopf = antwort.headers
    jetzt = _jetzt()
    if antwort.status_code == 429:  # nicht hämmern: bis Groq wieder will, fragen wir dieses Modell nicht
        k.gesperrt_bis = jetzt + _wartezeit(kopf.get("retry-after"))
        return
    if kopf.get("x-ratelimit-remaining-requests") == "0":
        k.gesperrt_bis = jetzt + _wartezeit(kopf.get("x-ratelimit-reset-requests"))
    frei = _ganzzahl(kopf.get("x-ratelimit-remaining-tokens"))
    if frei is not None:
        k.token_frei, k.token_limit = frei, _ganzzahl(kopf.get("x-ratelimit-limit-tokens"))
        k.token_stand, k.token_voll_ab = jetzt, jetzt + _wartezeit(kopf.get("x-ratelimit-reset-tokens"))
    if antwort.status_code == 200:
        k.verbraucht += _verbrauch(antwort, bedarf)


def _payload(modell: str, system: str, nutzer: str, max_tokens: int) -> dict:
    payload = {
        "model": modell,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": nutzer},
        ],
        "temperature": 0.5,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    if modell.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"
    else:
        payload["reasoning_format"] = "hidden"
    return payload


def _fehlercode(antwort: httpx.Response) -> str:
    """Nur der Fehlercode, nie der Rumpf: In failed_generation steht, was die KI über die Person schrieb."""
    try:
        code = antwort.json()["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return "ohne Code"
    return code if isinstance(code, str) else "ohne Code"


def _json_aus(antwort: httpx.Response) -> dict | None:
    try:
        inhalt = antwort.json()["choices"][0]["message"]["content"] or ""
        wert = json.loads(inhalt)
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    return wert if isinstance(wert, dict) else None


async def frage_json(system: str, nutzer: str, *, client: httpx.AsyncClient | None = None,
                     max_tokens: int = 1500, modelle: list[str] | None = None,
                     zeitlimit: float | None = None,
                     brauchbar: Callable[[dict], bool] | None = None, verzichtbar: bool = False) -> dict:
    """modelle: eigene Kette statt settings.ki_modelle (der Katalog-Bau fragt je Arbeiter ein Modell).
    brauchbar: Ist eine Antwort zwar gültiges JSON, aber unbrauchbar (gpt-oss-20b liefert bei
    Profil-Änderungen manchmal `{}`), fragt die Kette das nächste Modell. Bleibt es dabei, kommt die
    erste solche Antwort zurück: Dann gibt es vermutlich wirklich nichts zu tun.
    verzichtbar: Der Aufrufer kommt ohne KI aus. Dann fragt die Kette nicht mehr, sobald nur noch die
    Reserve (RESERVE_ANTEIL) übrig ist, und es kommt gleich KiUeberlastet."""
    modelle = modelle or settings.ki_modelle
    if verzichtbar and tagesrest(modelle) < RESERVE_ANTEIL:
        logger.info("Groq: nur noch die Reserve frei, verzichtbare Anfrage ohne KI")
        raise KiUeberlastet("Reserve")
    grenze = zeitlimit or GESAMT_ZEITLIMIT
    unbrauchbar: list[dict] = []
    try:
        async with asyncio.timeout(grenze):
            return await _kette(system, nutzer, client, max_tokens, modelle, brauchbar, unbrauchbar)
    except TimeoutError:
        logger.warning("Groq: Gesamt-Zeitlimit von %s s überschritten", grenze)
        if unbrauchbar:
            return unbrauchbar[0]
        raise KiUeberlastet("Zeitlimit") from None


async def _kette(system: str, nutzer: str, client: httpx.AsyncClient | None, max_tokens: int,
                 modelle: list[str], brauchbar: Callable[[dict], bool] | None = None,
                 unbrauchbar: list[dict] | None = None) -> dict:
    """unbrauchbar: sammelt Antworten, die `brauchbar` ablehnt (liegt beim Aufrufer, damit sie
    auch ein Zeitlimit überstehen)."""
    eigener_client = client is None
    unbrauchbar = [] if unbrauchbar is None else unbrauchbar
    client = client or httpx.AsyncClient(timeout=TIMEOUT_SEKUNDEN)
    bedarf = (len(system) + len(nutzer)) // ZEICHEN_JE_TOKEN
    try:
        for modell in modelle:
            for _ in range(VERSUCHE_PRO_MODELL):
                if not _hat_platz(modell, bedarf, max_tokens):
                    logger.warning("Groq %s: Kontingent erschöpft oder gesperrt, nächstes Modell", modell)
                    break
                try:
                    antwort = await client.post(
                        GROQ_URL,
                        json=_payload(modell, system, nutzer, max_tokens),
                        headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                    )
                except httpx.HTTPError as fehler:
                    logger.warning("Groq %s nicht erreichbar: %s", modell, fehler)
                    break
                _merke(modell, antwort, bedarf)
                if antwort.status_code in NAECHSTES_MODELL_STATUS:
                    logger.warning("Groq %s: Status %s", modell, antwort.status_code)
                    break
                if antwort.status_code != 200:
                    logger.warning("Groq %s: unerwarteter Status %s (%s)", modell, antwort.status_code,
                                   _fehlercode(antwort))
                    break
                wert = _json_aus(antwort)
                if wert is not None and brauchbar is not None and not brauchbar(wert):
                    logger.warning("Groq %s: Antwort unbrauchbar, nächstes Modell", modell)
                    unbrauchbar.append(wert)
                    break
                if wert is not None:
                    return wert
                # Nur die Länge: Der Inhalt beschreibt die beschenkte Person (Grundbaustein 10).
                logger.warning("Groq %s: leeres oder kaputtes JSON (%s Zeichen)", modell, len(antwort.text))
        if unbrauchbar:
            return unbrauchbar[0]
        raise KiUeberlastet("Kein Modell hat geantwortet")
    finally:
        if eigener_client:
            await client.aclose()
