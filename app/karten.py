import asyncio
import math
import re
from collections.abc import Callable
from itertools import islice

from starlette.concurrency import run_in_threadpool

from app.gegencheck import hinweise_von, ohne_unpassende
from app.ideen import ideen_karten
from app.katalog.bildpruefung import app_bild_url
from app.modelle import (Karte, KartenAnfrage, KartenAntwort, KartenSammelAnfrage, KartenSammelAntwort,
                         KatalogProdukt, Profil, SammelKarte)
from app.partnerlinks import ist_partnerlink, mit_partnerlink
from app.ranking import KANDIDATEN_ZEITLIMIT, kandidaten, trifft_wunsch, waehle_aus
from app.vokabular import tag_label


# Shops hängen SEO-Floskeln an ihre Titel („… online kaufen“); nur am Ende abschneiden.
_SHOP_FLOSKEL = re.compile(r"[\s\-–|:,]*\b(?:(?:jetzt|online|günstig)\s+)+(?:kaufen|bestellen)\s*$",
                           re.IGNORECASE)


def ohne_shop_floskel(titel: str, shop: str = "") -> str:
    sauber = _SHOP_FLOSKEL.sub("", titel).strip()
    if shop:
        sauber = re.sub(rf"\s+bei\s+{re.escape(shop)}\s*$", "", sauber, flags=re.IGNORECASE).strip()
    return sauber or titel


KURZ_BESCHREIBUNG_MAX = 280


def kurz_beschreibung(text: str, maximal: int = KURZ_BESCHREIBUNG_MAX) -> str | None:
    """Anfang der Shop-Beschreibung: bis zum letzten Satzende, sonst Wortgrenze mit „…“."""
    sauber = " ".join(text.split())
    if not sauber:
        return None
    if len(sauber) <= maximal:
        return sauber
    stueck = sauber[:maximal]
    satzende = max(stueck.rfind(". "), stueck.rfind("! "), stueck.rfind("? "))
    if satzende >= maximal // 2:
        return stueck[:satzende + 1]
    return stueck.rsplit(" ", 1)[0].rstrip(",;:–-") + " …"


def produkt_zu_karte(p: KatalogProdukt) -> Karte:
    link = mit_partnerlink(p.link)
    return Karte(
        id=p.id, art="produkt", titel=ohne_shop_floskel(p.titel, p.shop), preis=p.preis,
        bild_url=app_bild_url(p.bild_url),
        shop=p.shop, link=link, tags=p.themen + p.lebenslagen, anzeige=ist_partnerlink(link),
        beschreibung=kurz_beschreibung(p.beschreibung),
    )


UNTERVERSORGT_AB_GEWICHT = 0.5
UNTERVERSORGT_UNTER = 3
IDEEN_JE_LUECKE = 2
# So viele Karten je gebrauchter Karte sieht der Gegencheck, höchstens GEGENCHECK_MAX auf einmal.
GEGENCHECK_VORRAT = 3
GEGENCHECK_MAX = 45
# Notbremse für die Kandidatensuche aller Personen zusammen (je Person höchstens KANDIDATEN_ZEITLIMIT).
SAMMEL_ZEITLIMIT = 40.0


class KiDrosselVoll(Exception):
    """Der Gegencheck kann nicht laufen, weil die KI-Drossel voll ist. Dann 429 statt Karten, die
    niemand gegen die Hinweise geprüft hat (Luka 03.12.2026)."""


def unterversorgt(pool: list[tuple[float, KatalogProdukt]], profil: Profil) -> list[str]:
    """Wünsche, zu denen es (fast) keine direkt passenden Produkte gibt – z. B. Gaming."""
    luecken: list[str] = []
    for w in profil.wuensche:
        if w.gewicht < UNTERVERSORGT_AB_GEWICHT or w.tag in luecken:
            continue
        passende = (p for _, p in pool if trifft_wunsch(p, w.tag, {*p.themen, *p.lebenslagen}))
        if sum(1 for _ in islice(passende, UNTERVERSORGT_UNTER)) < UNTERVERSORGT_UNTER:
            luecken.append(w.tag)
    return luecken


def _mische(produkte: list[Karte], ideen: list[Karte]) -> list[Karte]:
    """Nach je zwei Produkten eine Idee – so taucht der fehlende Wunsch früh auf."""
    ergebnis: list[Karte] = []
    ideen = list(ideen)
    for i, karte in enumerate(produkte):
        ergebnis.append(karte)
        if i % 2 == 1 and ideen:
            ergebnis.append(ideen.pop(0))
    return ergebnis + ideen


async def stapel_fuer(pool: list[tuple[float, KatalogProdukt]], profil: Profil, anzahl: int,
                      gesehen: set[str], ki_erlaubt: Callable[[], bool] = lambda: True) -> tuple[list[Karte], bool]:
    """Produkte plus Ideenkarten: Ideen füllen auf, wenn es dünn wird, und bekommen reservierte
    Plätze für Wünsche ohne passende Produkte. Fällt die KI aus oder verbietet ki_erlaubt (die
    KI-Drossel) die Ideen, füllen weitere Produkte auf. Den Gegencheck zählt die KI-Drossel auch,
    ist sie voll, gibt es KiDrosselVoll."""
    if hinweise_von(profil):
        vorrat, _ = waehle_aus(pool, min(GEGENCHECK_VORRAT * anzahl, GEGENCHECK_MAX), profil)
        if vorrat and not ki_erlaubt():
            raise KiDrosselVoll()
        passend = await ohne_unpassende(vorrat, profil)
        punkte = {p.id: wert for wert, p in pool}
        pool = [(punkte[p.id], p) for p in passend]
    alle, wird_duenn = waehle_aus(pool, anzahl, profil)
    luecken = unterversorgt(pool, profil)
    reserve = min(anzahl // 2, IDEEN_JE_LUECKE * len(luecken))
    produkte = alle[:anzahl - reserve]
    fehlend = anzahl - len(produkte)
    ideen: list[Karte] = []
    if (wird_duenn or luecken) and fehlend > 0 and ki_erlaubt():
        ideen = [k for k in await ideen_karten(profil, fehlend, gesehen, luecken) if k.link]
    nachschub = alle[len(produkte):len(produkte) + max(0, fehlend - len(ideen))]
    karten = _mische([produkt_zu_karte(p) for p in produkte + nachschub], ideen)
    return [k for k in karten if k.link], wird_duenn  # Grundbaustein 2: ohne Link keine Karte


async def karten_fuer(katalog: list[KatalogProdukt], anfrage: KartenAnfrage,
                      ki_erlaubt: Callable[[], bool] = lambda: True) -> KartenAntwort:
    gesehen = set(anfrage.gesehen)
    # Rechenarbeit im Threadpool, damit der Server währenddessen andere Anfragen annimmt.
    pool = await run_in_threadpool(kandidaten, katalog, anfrage.profil, gesehen)
    karten, wird_duenn = await stapel_fuer(pool, anfrage.profil, anfrage.anzahl, gesehen, ki_erlaubt)
    labels = {t: tag_label(t) for k in karten for t in k.tags}
    return KartenAntwort(karten=karten, wird_duenn=wird_duenn, tag_labels=labels)


async def sammel_karten_fuer(katalog: list[KatalogProdukt], anfrage: KartenSammelAnfrage,
                             ki_erlaubt: Callable[[], bool] = lambda: True) -> KartenSammelAntwort:
    """Ein Stapel für mehrere Personen. Ausschlüsse, Budget und Gesehenes gelten pro Person
    (gleicher Code wie /karten); jedes Produkt geht an die Person, zu der es am besten passt."""
    personen = anfrage.personen
    zeitlimit = min(KANDIDATEN_ZEITLIMIT, SAMMEL_ZEITLIMIT / len(personen))
    pools = await run_in_threadpool(
        lambda: [kandidaten(katalog, p.profil, set(p.gesehen), zeitlimit) for p in personen])

    beste: dict[str, tuple[float, int]] = {}
    for i, pool in enumerate(pools):
        for punkte, produkt in pool:
            if produkt.id not in beste or punkte > beste[produkt.id][0]:
                beste[produkt.id] = (punkte, i)

    anteil = math.ceil(anfrage.anzahl / len(personen))
    auftraege = []
    for i, (person, pool) in enumerate(zip(personen, pools)):
        eigene = [(punkte, p) for punkte, p in pool if beste[p.id][1] == i]
        # Lücken zählen an den zugeteilten Produkten: was an jemand anderen ging, sieht diese Person nicht.
        auftraege.append(stapel_fuer(eigene, person.profil, anteil, set(person.gesehen), ki_erlaubt))
    # Gleichzeitig statt nacheinander: jede KI-Abfrage kann bis zu 45 s dauern, die App wartet 90 s.
    ergebnisse = await asyncio.gather(*auftraege)
    stapel = [karten for karten, _ in ergebnisse]
    duenn_fuer = [person.id for person, (_, duenn) in zip(personen, ergebnisse) if duenn]

    ergebnis: list[SammelKarte] = []
    vergeben: set[str] = set()
    for runde in range(anteil):
        for person, karten in zip(personen, stapel):
            if runde < len(karten) and len(ergebnis) < anfrage.anzahl and karten[runde].id not in vergeben:
                vergeben.add(karten[runde].id)
                ergebnis.append(SammelKarte(fuer=person.id, karte=karten[runde]))
    labels = {t: tag_label(t) for k in ergebnis for t in k.karte.tags}
    return KartenSammelAntwort(karten=ergebnis, duenn_fuer=duenn_fuer, tag_labels=labels)
