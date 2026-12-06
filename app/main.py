import asyncio
import hmac
import logging
import weakref
from collections.abc import Callable

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from app.anmeldung import MAX_ANMELDUNG_BYTES, pruefe_sitzung, router as anmeldung_router
from app.bilder import ORDNER as BILDER_ORDNER
from app.config import settings
from app.rechtliches import router as rechtliches_router
from app.drossel import Drossel, geraete_schluessel, schluessel_fuer
from app.gespraech import naechster_schritt
from app.karten import KiDrosselVoll, karten_fuer, sammel_karten_fuer
from app.katalog.laden import lade_katalog
from app.ki import KiUeberlastet
from app.modelle import (MAX_AUSSCHLUESSE, ChatAnfrage, ChatAntwort, KartenAnfrage, KartenAntwort, KartenSammelAnfrage,
                         KartenSammelAntwort, Profil,
                         ProfilAendernAnfrage, ProfilAusGespraechAnfrage)
from app.profil import ZuVieleAusschluesse, profil_aendern, profil_aus_gespraech

logger = logging.getLogger(__name__)


def token_gueltig(request: Request) -> bool:
    """Die App schickt den Token im Header, nicht in der URL: URLs landen in Logs.
    APP_TOKEN darf mehrere Tokens mit Komma enthalten („neu,alt“): Ein ausgelesener Token lässt
    sich so mit einem neuen Release austauschen, ohne ältere Installationen sofort auszusperren.

    Während der Umstellung auf App Attest gilt der Token weiter, daneben die Sitzung aus app/anmeldung.py.
    Ist APP_TOKEN leer, gilt nur noch die Sitzung; ihr Gerät steht danach in request.state.geraet.
    Die Vorprüfung vor dem Lesen des Rumpfs und pruefe_token entscheiden beide hiermit."""
    authorization = request.headers.get("authorization")
    tokens = [t.strip() for t in settings.app_token.split(",") if t.strip()]
    # Bytes statt str: compare_digest wirft bei Nicht-ASCII-Zeichen im Header sonst einen Fehler (500).
    gesendet = (authorization or "").encode()
    gueltig = [hmac.compare_digest(gesendet, f"Bearer {t}".encode()) for t in tokens]
    if authorization and any(gueltig):
        return True
    request.state.geraet = pruefe_sitzung((authorization or "").removeprefix("Bearer "))
    return request.state.geraet is not None


def pruefe_token(request: Request) -> None:
    if not token_gueltig(request):
        raise HTTPException(status_code=401, detail="Nicht berechtigt")


# Die Schnittstellen-Doku (/docs, /redoc, /openapi.json) bleibt aus: Sie würde jedem zeigen,
# welche Routen es gibt und was sie annehmen.
DROSSEL = Drossel(pro_minute=settings.drossel_pro_minute, pro_tag=settings.drossel_pro_tag)
KI_DROSSEL = Drossel(pro_minute=settings.ki_drossel_pro_minute, pro_tag=settings.ki_drossel_pro_tag)
# Falsche Tokens zählen eigens: Wer rät, wird gebremst, ohne die Zähler echter Nutzer zu füllen.
# Die App selbst schickt nie einen falschen Token, die Grenzen dürfen also klein sein.
FEHLVERSUCHE = Drossel(pro_minute=10, pro_tag=100)


def _drossel_schluessel(request: Request) -> list[str]:
    schluessel = [schluessel_fuer(request)]
    geraet = getattr(request.state, "geraet", None)
    if geraet:
        # Dieselbe Grenze auch je Gerät: Adressen lassen sich wechseln, der Geräteschlüssel nicht.
        schluessel.append(geraete_schluessel(geraet))
    return schluessel


def _erlaubt(drossel: Drossel, request: Request, kosten: int = 1) -> bool:
    return all(drossel.erlaubt(s, kosten) for s in _drossel_schluessel(request))


def _gedrosselt(request: Request, kosten: int) -> None:
    if not _erlaubt(DROSSEL, request, kosten):
        raise HTTPException(status_code=429, detail="zu_viele_anfragen")


def _vorab_gezaehlt(request: Request) -> bool:
    return getattr(request.state, "vorab_gezaehlt", False)


async def drosseln(request: Request) -> None:
    # async: läuft auf der Ereignisschleife statt im Thread-Pool, also nie zwei gleichzeitig am Dict.
    # Keine weiteren Parameter: FastAPI machte sie zu Query-Parametern, die der Client setzen kann.
    # Meist hat die Vorprüfung schon gezählt; hier nur, falls sie die Route nicht kennt (etwa mit Pfad-Parameter).
    if not _vorab_gezaehlt(request):
        _gedrosselt(request, 1)


async def ki_drosseln(request: Request) -> None:
    # Nur für Routen, die bei jeder Anfrage die KI fragen; async aus demselben Grund wie drosseln.
    if not _vorab_gezaehlt(request) and not _erlaubt(KI_DROSSEL, request):
        raise HTTPException(status_code=429, detail="zu_viele_anfragen")


def _ki_frei(request: Request) -> Callable[[], bool]:
    """Für /karten: Ideenkarten fragen die KI nur bei dünnem Ergebnis, der Gegencheck nur bei Hinweisen.
    Erst dann zählt die KI-Drossel. Ist sie voll, kommen die Karten ohne Ideen; ohne Gegencheck gibt es 429."""
    return lambda: _erlaubt(KI_DROSSEL, request)


app = FastAPI(title="Geschenke", docs_url=None, redoc_url=None, openapi_url=None)
# Erst der Token, dann die Drossel: Fremde ohne Token verbrauchen keine Zähler.
geschuetzt = [Depends(pruefe_token), Depends(drosseln)]
mit_ki = [*geschuetzt, Depends(ki_drosseln)]

# Größte erlaubte Anfrage. Die längste echte ist /karten mit voller Gesehen-Liste: 10.000 IDs
# (MAX_GESEHEN) zu höchstens 77 Byte (längste Katalog-ID 74 Zeichen, Anführungszeichen, Komma)
# ≈ 770 KB plus ein Profil mit voll ausgeschöpften Grenzen ≈ 61 KB, zusammen 841 KB. Bei der
# Sammelsuche teilen sich bis zu 12 Personen das Megabyte: Mit echten Profilen (≈ 3 KB) und IDs
# (Ø 24 Byte) passen rund 40.000 gesehene Karten. Nicht mehr, weil geparstes JSON bis zum
# 25-Fachen an Speicher braucht (viele leere Objekte) und Render Free nur 512 MB hat.
MAX_ANFRAGE_BYTES = 1_000_000
SICHERHEITS_HEADER = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Strict-Transport-Security": "max-age=31536000",
}
HTML_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'")
# Höchstens so viele geschützte Anfragen gleichzeitig: Eine volle Anfrage braucht geparst bis zu 25 MB, und
# 15 davon (eine Minute Drossel einer einzigen Adresse) brachten Render Free mit der Grundlast über 512 MB.
# Wartende lesen ihren Rumpf noch nicht; uvicorn hält dann höchstens 64 KB je Verbindung und bremst den Rest.
GLEICHZEITIG = 4
WARTEZEIT_SEKUNDEN = 10
# Je Ereignisschleife eine Semaphore: Sie hängt an der Schleife, in der sie zum ersten Mal wartet, und der
# TestClient startet für jede Anfrage eine neue. Auf Render gibt es nur eine.
_PLAETZE: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = weakref.WeakKeyDictionary()


def _plaetze() -> asyncio.Semaphore:
    schleife = asyncio.get_running_loop()
    if schleife not in _PLAETZE:
        _PLAETZE[schleife] = asyncio.Semaphore(GLEICHZEITIG)
    return _PLAETZE[schleife]


def _mit_schutzheadern(antwort: Response) -> Response:
    for name, wert in SICHERHEITS_HEADER.items():
        antwort.headers.setdefault(name, wert)
    if antwort.headers.get("content-type", "").startswith("text/html"):
        antwort.headers.setdefault("Content-Security-Policy", HTML_CSP)
    return antwort


@app.middleware("http")
async def schutz(request: Request, call_next):
    return _mit_schutzheadern(await _durchlassen(request, call_next))


async def _durchlassen(request: Request, call_next) -> Response:
    if request.method == "POST":
        laenge = request.headers.get("content-length")
        if laenge is None:
            # Ohne Länge ließe sich ein beliebig großer Rumpf stückweise schicken.
            return JSONResponse(status_code=411, content={"fehler": "laenge_fehlt"})
        grenze = MAX_ANMELDUNG_BYTES if request.url.path.startswith("/anmeldung/") else MAX_ANFRAGE_BYTES
        if not laenge.isdigit() or int(laenge) > grenze:
            return JSONResponse(status_code=413, content={"fehler": "zu_gross"})
    abgewiesen = _vorab_abgewiesen(request)
    if abgewiesen is not None:
        return abgewiesen
    if request.url.path not in GESCHUETZTE_PFADE:
        return await call_next(request)
    plaetze = _plaetze()
    try:
        await asyncio.wait_for(plaetze.acquire(), WARTEZEIT_SEKUNDEN)
    except TimeoutError:
        return JSONResponse(status_code=503, content={"fehler": "ausgelastet"}, headers={"Retry-After": "5"})
    try:
        return await call_next(request)
    finally:
        plaetze.release()


def _vorab_abgewiesen(request: Request) -> JSONResponse | None:
    """Noch bevor der Rumpf gelesen und geparst wird: Ein falscher Token oder eine volle Drossel kostet
    so keinen Speicher. Gezählt wird schon hier, nicht erst in der Route: Sonst kämen gleichzeitige
    Anfragen alle an der Drossel vorbei, weil jede ihren Rumpf liest, bevor die erste zählt."""
    # Bei jeder Anfrage, nicht nur beim Zählen: Manche Drossel zählt tagelang nicht, die Zähler
    # sollen trotzdem nach einem Tag weg sein (Datenschutzerklärung).
    for drossel in (DROSSEL, KI_DROSSEL, FEHLVERSUCHE):
        drossel.aufraeumen()
    pfad = request.url.path
    if pfad not in GESCHUETZTE_PFADE:
        return None
    zu_viele = JSONResponse(status_code=429, content={"detail": "zu_viele_anfragen"})
    if not token_gueltig(request):
        # Die Sperre trifft nur falsche Tokens: Hinter derselben Adresse (Schul-WLAN, Mobilfunk) sitzen
        # auch echte Nutzer. Ohne gültige Sitzung gibt es kein Gerät, also zählt nur die Adresse.
        if not FEHLVERSUCHE.erlaubt(schluessel_fuer(request)):
            return zu_viele
        return JSONResponse(status_code=401, content={"detail": "Nicht berechtigt"})
    ki = pfad in KI_PFADE
    # Erst prüfen, dann zählen: Lehnt die KI-Drossel ab, bleibt das allgemeine Kontingent unberührt.
    alle = _drossel_schluessel(request)
    if any(DROSSEL.gesperrt(s) or (ki and KI_DROSSEL.gesperrt(s)) for s in alle):
        return zu_viele
    for schluessel in alle:
        DROSSEL.erlaubt(schluessel)
        if ki:
            KI_DROSSEL.erlaubt(schluessel)
    request.state.vorab_gezaehlt = True
    return None


# Die Anmeldung braucht keinen Token (sie stellt ihn erst aus) und steht darum nicht in GESCHUETZTE_PFADE.
app.include_router(anmeldung_router)
app.include_router(rechtliches_router)
# Fotos sind nicht geheim; die App lädt sie wie fremde Produktbilder ohne Token.
app.mount("/beispielbilder", StaticFiles(directory=BILDER_ORDNER, check_dir=False), name="beispielbilder")

# Der Katalog wird einmal beim Start geladen; der tägliche Lauf committet eine neue
# Datei, Render baut daraufhin neu und lädt sie.
KATALOG = lade_katalog(settings.katalog_pfad)


@app.exception_handler(KiUeberlastet)
async def ki_ueberlastet(_: Request, __: KiUeberlastet) -> JSONResponse:
    return JSONResponse(status_code=503, content={"fehler": "ki_ueberlastet"})


@app.exception_handler(ZuVieleAusschluesse)
async def zu_viele_ausschluesse(_: Request, __: ZuVieleAusschluesse) -> JSONResponse:
    # Eigener Status: Die App zeigt dafür eine eigene Meldung, ohne den Antworttext lesen zu müssen.
    return JSONResponse(status_code=409, content={"fehler": "zu_viele_ausschluesse", "hoechstens": MAX_AUSSCHLUESSE})


@app.exception_handler(KiDrosselVoll)
async def ki_drossel_voll(_: Request, __: KiDrosselVoll) -> JSONResponse:
    return JSONResponse(status_code=429, content={"detail": "zu_viele_anfragen"})


def _ohne_eingaben(fehler) -> list[dict]:
    """Nur Ort und Art: Die Eingaben (Gesprächstext, Profil) gehören weder in Antworten noch ins Log."""
    return [{"loc": list(f.get("loc", ())), "type": f.get("type")} for f in fehler]


@app.exception_handler(RequestValidationError)
async def ungueltige_anfrage(_: Request, fehler: RequestValidationError) -> JSONResponse:
    # FastAPI schickte sonst die Eingabe mit zurück, bei einem eingefügten Roman den ganzen Text.
    return JSONResponse(status_code=422, content={"detail": _ohne_eingaben(fehler.errors())})


@app.exception_handler(ValidationError)
async def ungueltige_daten(request: Request, fehler: ValidationError) -> JSONResponse:
    # Ein Modell, das erst in der Route entsteht und nicht passt (zu viele Ausschlüsse fängt ZuVieleAusschluesse).
    # Ohne Handler gäbe es eine 500, deren Traceback die Eingaben samt Gesprächstext ins Log schreibt.
    logger.warning("Ungültige Daten in %s: %s", request.url.path, _ohne_eingaben(fehler.errors()))
    return JSONResponse(status_code=422, content={"detail": _ohne_eingaben(fehler.errors())})


@app.exception_handler(ResponseValidationError)
async def ungueltige_antwort(request: Request, fehler: ResponseValidationError) -> JSONResponse:
    logger.error("Antwort passt nicht zum Modell in %s: %s", request.url.path, _ohne_eingaben(fehler.errors()))
    return JSONResponse(status_code=500, content={"fehler": "intern"})


@app.api_route("/health", methods=["GET", "HEAD"])
def health() -> dict[str, bool]:
    return {"ok": True}


@app.post("/chat/naechste", dependencies=mit_ki)
async def chat_naechste(anfrage: ChatAnfrage) -> ChatAntwort:
    return await naechster_schritt(anfrage)


@app.post("/profil/aus-gespraech", dependencies=mit_ki)
async def route_profil_aus_gespraech(anfrage: ProfilAusGespraechAnfrage) -> Profil:
    return await profil_aus_gespraech(anfrage.nachrichten)


@app.post("/profil/aendern", dependencies=mit_ki)
async def route_profil_aendern(anfrage: ProfilAendernAnfrage) -> Profil:
    return await profil_aendern(anfrage.profil, anfrage.anweisung, anfrage.rueckfrage)


@app.post("/karten", dependencies=geschuetzt)
async def route_karten(anfrage: KartenAnfrage, request: Request) -> KartenAntwort:
    return await karten_fuer(KATALOG, anfrage, ki_erlaubt=_ki_frei(request))


@app.post("/karten/sammel", dependencies=geschuetzt)
async def route_karten_sammel(anfrage: KartenSammelAnfrage, request: Request) -> KartenSammelAntwort:
    # Jede Person kostet so viel wie ein /karten: eigene Kandidatensuche (zusammen höchstens
    # SAMMEL_ZEITLIMIT, je Person nie mehr als bei /karten) und eigene Ideenkarten. Eine zählt schon die
    # Vorprüfung.
    _gedrosselt(request, kosten=len(anfrage.personen) - 1)
    return await sammel_karten_fuer(KATALOG, anfrage, ki_erlaubt=_ki_frei(request))


def _pfade_mit(abhaengigkeit) -> frozenset[str]:
    return frozenset(route.path for route in app.routes
                     if any(d.dependency is abhaengigkeit for d in getattr(route, "dependencies", [])))


# Erst nach allen Routen: So kennt die Vorprüfung jede geschützte Route ohne Liste von Hand.
GESCHUETZTE_PFADE = _pfade_mit(pruefe_token)
KI_PFADE = _pfade_mit(ki_drosseln)
