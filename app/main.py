import hmac

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.anmeldung import MAX_ANMELDUNG_BYTES, pruefe_sitzung, router as anmeldung_router
from app.bilder import ORDNER as BILDER_ORDNER
from app.config import settings
from app.download import router as download_router
from app.rechtliches import router as rechtliches_router
from app.drossel import Drossel, geraete_schluessel, schluessel_fuer
from app.gespraech import naechster_schritt
from app.karten import karten_fuer, sammel_karten_fuer
from app.katalog.laden import lade_katalog
from app.ki import KiUeberlastet
from app.modelle import (ChatAnfrage, ChatAntwort, KartenAnfrage, KartenAntwort, KartenSammelAnfrage,
                         KartenSammelAntwort, Profil,
                         ProfilAendernAnfrage, ProfilAusGespraechAnfrage)
from app.profil import profil_aendern, profil_aus_gespraech


def pruefe_token(request: Request, authorization: str | None = Header(default=None)) -> None:
    """Die App schickt den Token im Header, nicht in der URL: URLs landen in Logs.
    APP_TOKEN darf mehrere Tokens mit Komma enthalten („neu,alt“): Ein ausgelesener Token lässt
    sich so mit einem neuen Release austauschen, ohne ältere Installationen sofort auszusperren.

    Während der Umstellung auf App Attest gilt der Token weiter, daneben die Sitzung aus app/anmeldung.py.
    Ist APP_TOKEN leer, gilt nur noch die Sitzung."""
    tokens = [t.strip() for t in settings.app_token.split(",") if t.strip()]
    # Bytes statt str: compare_digest wirft bei Nicht-ASCII-Zeichen im Header sonst einen Fehler (500).
    gesendet = (authorization or "").encode()
    gueltig = [hmac.compare_digest(gesendet, f"Bearer {t}".encode()) for t in tokens]
    if authorization and any(gueltig):
        return
    request.state.geraet = pruefe_sitzung((authorization or "").removeprefix("Bearer "))
    if request.state.geraet is None:
        raise HTTPException(status_code=401, detail="Nicht berechtigt")


# Die Schnittstellen-Doku (/docs, /redoc, /openapi.json) bleibt aus: Sie würde jedem zeigen,
# welche Routen es gibt und was sie annehmen.
DROSSEL = Drossel(pro_minute=settings.drossel_pro_minute, pro_tag=settings.drossel_pro_tag)


def _gedrosselt(request: Request, kosten: int) -> None:
    schluessel = [schluessel_fuer(request)]
    geraet = getattr(request.state, "geraet", None)
    if geraet:
        # Dieselbe Grenze auch je Gerät: Adressen lassen sich wechseln, der Geräteschlüssel nicht.
        schluessel.append(geraete_schluessel(geraet))
    if not all(DROSSEL.erlaubt(s, kosten) for s in schluessel):
        raise HTTPException(status_code=429, detail="zu_viele_anfragen")


async def drosseln(request: Request) -> None:
    # async: läuft auf der Ereignisschleife statt im Thread-Pool, also nie zwei gleichzeitig am Dict.
    # Keine weiteren Parameter: FastAPI machte sie zu Query-Parametern, die der Client setzen kann.
    _gedrosselt(request, 1)


app = FastAPI(title="Geschenke", docs_url=None, redoc_url=None, openapi_url=None)
# Erst der Token, dann die Drossel: Fremde ohne Token verbrauchen keine Zähler.
geschuetzt = [Depends(pruefe_token), Depends(drosseln)]

# Größte erlaubte Anfrage. Die längste echte ist die Sammelsuche mit 12 Profilen und deren
# Gesehen-Listen, sie bleibt weit darunter.
MAX_ANFRAGE_BYTES = 4_000_000
SICHERHEITS_HEADER = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Strict-Transport-Security": "max-age=31536000",
}
HTML_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'")


@app.middleware("http")
async def schutz(request: Request, call_next):
    if request.method == "POST":
        laenge = request.headers.get("content-length")
        if laenge is None:
            # Ohne Länge ließe sich ein beliebig großer Rumpf stückweise schicken.
            return JSONResponse(status_code=411, content={"fehler": "laenge_fehlt"})
        grenze = MAX_ANMELDUNG_BYTES if request.url.path.startswith("/anmeldung/") else MAX_ANFRAGE_BYTES
        if not laenge.isdigit() or int(laenge) > grenze:
            return JSONResponse(status_code=413, content={"fehler": "zu_gross"})
    antwort = await call_next(request)
    for name, wert in SICHERHEITS_HEADER.items():
        antwort.headers.setdefault(name, wert)
    if antwort.headers.get("content-type", "").startswith("text/html"):
        antwort.headers.setdefault("Content-Security-Policy", HTML_CSP)
    return antwort

app.include_router(anmeldung_router)
app.include_router(download_router)
app.include_router(rechtliches_router)
# Fotos sind nicht geheim; die App lädt sie wie fremde Produktbilder ohne Token.
app.mount("/beispielbilder", StaticFiles(directory=BILDER_ORDNER, check_dir=False), name="beispielbilder")

# Der Katalog wird einmal beim Start geladen; der tägliche Lauf committet eine neue
# Datei, Render baut daraufhin neu und lädt sie.
KATALOG = lade_katalog(settings.katalog_pfad)


@app.exception_handler(KiUeberlastet)
async def ki_ueberlastet(_: Request, __: KiUeberlastet) -> JSONResponse:
    return JSONResponse(status_code=503, content={"fehler": "ki_ueberlastet"})


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.post("/chat/naechste", dependencies=geschuetzt)
async def chat_naechste(anfrage: ChatAnfrage) -> ChatAntwort:
    return await naechster_schritt(anfrage)


@app.post("/profil/aus-gespraech", dependencies=geschuetzt)
async def route_profil_aus_gespraech(anfrage: ProfilAusGespraechAnfrage) -> Profil:
    return await profil_aus_gespraech(anfrage.nachrichten)


@app.post("/profil/aendern", dependencies=geschuetzt)
async def route_profil_aendern(anfrage: ProfilAendernAnfrage) -> Profil:
    return await profil_aendern(anfrage.profil, anfrage.anweisung)


@app.post("/karten", dependencies=geschuetzt)
async def route_karten(anfrage: KartenAnfrage) -> KartenAntwort:
    return await karten_fuer(KATALOG, anfrage)


@app.post("/karten/sammel", dependencies=geschuetzt)
async def route_karten_sammel(anfrage: KartenSammelAnfrage, request: Request) -> KartenSammelAntwort:
    # Jede Person kann eine eigene KI-Anfrage auslösen; eine zählt schon die Abhängigkeit.
    _gedrosselt(request, kosten=len(anfrage.personen) - 1)
    return await sammel_karten_fuer(KATALOG, anfrage)
