"""Welche Karten in welcher Reihenfolge kommen.

Ausschlüsse und Budget sind harte Filter (Grundbaustein 3). Produkte ohne jeden Bezug
zur Person werden nie gezeigt (Grundbaustein 5). Provision spielt keine Rolle (Grundbaustein 4).
"""

import re
from functools import lru_cache

from app.config import settings
from app.modelle import Ausschluss, KatalogProdukt, Profil
from app.vokabular import (ALKOHOL_TAGS, EIGENSCHAFT_MUSTER, FARB_LABELS, KINDER_TAGS, KINDERSACHEN, KLINGEN_TAGS, NAME, NICHT_DAMEN,
                           NICHT_HERREN, THEMA_BEREICH, THEMA_GRUPPE, UNTER_16, UNTER_18, mit_gruppen)

GUT_AB = 1.0
PERSOENLICH_BONUS = 0.2
ABWECHSLUNGS_ABZUG = 0.3
BEREICH_ANTEIL = 0.4
# Gleiche Gruppe (Stiefel-Wunsch, Sneaker-Produkt): näher als nur der gleiche Bereich.
GRUPPE_ANTEIL = 0.7


@lru_cache(maxsize=None)
def _klein(titel: str, beschreibung: str) -> tuple[str, str]:
    """Titel und Titel+Beschreibung klein – einmal je Produkt statt bei jeder Anfrage."""
    titel = titel.lower()
    return titel, f"{titel} {beschreibung.lower()}"


@lru_cache(maxsize=4096)
def _muster(art: str, wert: str) -> re.Pattern | None:
    """Ein vorkompilierter Regex je Ausschluss; Eigenschaften mit allen Wörtern in einem Durchlauf."""
    if art == "thema":
        woerter = [re.escape(wert.replace("_", " "))]
    elif art == "farbe":
        woerter = [re.escape(w) for w in {wert, FARB_LABELS.get(wert, wert).lower()}]
    elif art == "eigenschaft":
        woerter = list(EIGENSCHAFT_MUSTER.get(wert, ()))
    else:
        return None
    return re.compile(r"\b(?:" + "|".join(woerter) + ")") if woerter else None


def _trifft(art: str, wert: str, text: str) -> bool:
    muster = _muster(art, wert)
    return muster is not None and muster.search(text) is not None


# Nur Titel und Kategorie: In Beschreibungen steht „Kinder“ meist in Warnhinweisen oder bei
# Familienspielen und Modellbau, die auch Erwachsene mögen.
_KINDER_TITEL = re.compile(r"\b(?:kinder(?!leicht|punsch)|kids?\b|kid's|baby|kleinkind)")
_FUER_ERWACHSENE = re.compile(r"\berwachsene")
_AB_12 = re.compile(r"\bab (?:1[2-9]|[2-9]\d) jahre")


def ist_kindersache(p: KatalogProdukt) -> bool:
    titel, text = _klein(p.titel, p.beschreibung)
    if _FUER_ERWACHSENE.search(titel):
        return False
    if _KINDER_TITEL.search(f"{titel} {p.kategorie.lower()}"):
        return True
    return not KINDER_TAGS.isdisjoint(p.themen + p.lebenslagen) and not _AB_12.search(text)


# „Durchmesser“, „Luftdruckmesser“ und Ähnliches sind keine Klingen.
_KLINGE = re.compile(r"(?<!durch)(?<!druck)(?<!pulver)(?<!entfernungs)(?<!feuchtigkeits)(?<!leistungs)messer"
                     r"|\b(?:axt|äxte|beil\b|machete|dolch|armbrust|softair|airsoft)")
_AB_18 = re.compile(r"trinkspiel|speed[ -]?dating|blind[ -]?dat|casino|erotik|sexy|dessous|kamasutra|zigarre|\bab 18\b")
_HERREN = re.compile(r"\b(?:herren|männer|men's|mens\b)")
_DAMEN = re.compile(r"\b(?:damen|frauen|women|ladies)")


def _ist_alkohol(p: KatalogProdukt, text: str) -> bool:
    return ("alkohol" in p.eigenschaften or _trifft("eigenschaft", "alkohol", text)
            or not ALKOHOL_TAGS.isdisjoint(p.themen))


def _trifft_zielgruppe(p: KatalogProdukt, schluessel: str, titel: str, text: str) -> bool:
    if schluessel == KINDERSACHEN:
        return ist_kindersache(p)
    if schluessel == UNTER_18:
        return _ist_alkohol(p, text) or _AB_18.search(titel) is not None
    if schluessel == UNTER_16:
        return not KLINGEN_TAGS.isdisjoint(p.themen) or _KLINGE.search(titel) is not None
    herren, damen = _HERREN.search(titel), _DAMEN.search(titel)
    if schluessel == NICHT_HERREN:
        return herren is not None and damen is None
    return schluessel == NICHT_DAMEN and damen is not None and herren is None


_FLEISCH = re.compile(r"fleisch(?!fress)|wurst|würst|steak|schinken|salami|speck|\bbacon|\bbeef|\bpork|hähnchen|"
                      r"geflügel|\bwild(?:schwein|bret)|\brind|\bburger|\bbbq|barbecue|grillkurs|grillseminar|"
                      r"\bfisch(?!er)|\blachs(?!messer)|thunfisch|garnele|kaviar|sushi|meeresfrüchte|leberpastete")
_TIERISCH = re.compile(r"käse|\bhonig|fondue|raclette|\bmilch|butter(?!fly)|\bsahne|joghurt|\beier\b")
_GLUTEN = re.compile(r"\bbrot|brotback|backkurs|backmischung|\bback-|\bmehl|\bpizza|\bpasta|nudel|\bkeks|kuchen|"
                     r"gebäck|plätzchen|\btorte|sauerteig|\bbier|\bbrau|\bwaffel")
_SCHWEIN = re.compile(r"schwein|schinken|speck\b|\bbacon|\bpork|salami|\bwurst|\bchorizo|mortadella")
# „Vegane Wurst“ ist erlaubt, „Steak und vegane Beilagen“ nicht: nur das Wort danach gilt als vegan.
_ERSATZ = re.compile(r"\b(?:vegan|vegetarisch|pflanzlich)\w*[\s-]+[\w-]+")
_FLEISCH_TAGS = {"wurst_schinken", "sushi"}


def _trifft_ernaehrung(p: KatalogProdukt, wert: str, titel: str, text: str) -> bool:
    if wert == "glutenfrei":
        return "glutenfrei" not in titel and (_GLUTEN.search(titel) is not None or "brot_backen" in p.themen)
    if wert == "halal":
        return (_SCHWEIN.search(titel) is not None or "wurst_schinken" in p.themen
                or _ist_alkohol(p, text))
    ohne_ersatz = _ERSATZ.sub(" ", titel)
    if _FLEISCH.search(ohne_ersatz):
        return True
    if ohne_ersatz == titel and not _FLEISCH_TAGS.isdisjoint(p.themen):
        return True
    return wert == "vegan" and ("tierprodukt" in p.eigenschaften or "leder" in p.eigenschaften
                                or _TIERISCH.search(ohne_ersatz) is not None)


@lru_cache(maxsize=1024)
def _name_muster(name: str) -> re.Pattern:
    return re.compile(rf"\b{re.escape(name)}\b")


def traegt_namen(p: KatalogProdukt, tag: str) -> bool:
    titel, _ = _klein(p.titel, p.beschreibung)
    return _name_muster(tag.removeprefix(NAME)).search(titel) is not None


def trifft_wunsch(p: KatalogProdukt, tag: str, tags: set[str]) -> bool:
    return traegt_namen(p, tag) if tag.startswith(NAME) else tag in tags


def ist_ausgeschlossen(p: KatalogProdukt, ausschluesse: list[Ausschluss]) -> bool:
    """Hart: Tags UND Text werden geprüft, damit ein Ausschluss nicht allein an der KI hängt."""
    titel, text = _klein(p.titel, p.beschreibung)
    for a in ausschluesse:
        art, _, wert = a.schluessel.partition(":")
        wert = wert.strip().lower()
        if not wert:
            continue
        if art == "thema" and (wert in mit_gruppen(p.themen) or wert in p.lebenslagen
                               or _trifft(art, wert, text)):
            return True
        if art == "farbe" and (wert in p.farben or _trifft(art, wert, titel)):
            return True
        if art == "eigenschaft" and (wert in p.eigenschaften or _trifft(art, wert, text)):
            return True
        if art == "wort" and wert in text:
            return True
        if art == "zielgruppe" and _trifft_zielgruppe(p, a.schluessel, titel, text):
            return True
        if art == "ernaehrung" and _trifft_ernaehrung(p, wert, titel, text):
            return True
    return False


def bewerte(p: KatalogProdukt, profil: Profil) -> float:
    """Direkte Treffer zählen voll (ein Stiefel ist auch ein direkter Treffer für „schuhe“). Ohne
    direkten Treffer zählt erst die Gruppe (Stiefel-Wunsch → Sneaker), dann der Oberbereich – und
    dann nur der stärkste Wunsch mal BEREICH_ANTEIL, damit sich verwandte Wünsche (grillen,
    kochen, backen) nicht zu einem Wert über echten Treffern aufsummieren."""
    tags = mit_gruppen(p.themen) | set(p.lebenslagen)
    punkte = sum(w.gewicht for w in profil.wuensche if trifft_wunsch(p, w.tag, tags))
    if punkte == 0:
        punkte = max((w.gewicht * GRUPPE_ANTEIL for w in profil.wuensche
                      if THEMA_GRUPPE.get(w.tag) in tags), default=0.0)
    if punkte == 0:
        bereiche = {THEMA_BEREICH[t] for t in p.themen if t in THEMA_BEREICH}
        punkte = max((w.gewicht * BEREICH_ANTEIL for w in profil.wuensche
                      if THEMA_BEREICH.get(w.tag) in bereiche), default=0.0)
    if punkte > 0 and p.persoenlich:
        punkte += PERSOENLICH_BONUS
    return round(punkte, 6)


def _erstes_thema(p: KatalogProdukt) -> str | None:
    return p.themen[0] if p.themen else None


def _gierig(pool: list[tuple[float, KatalogProdukt]], gewaehlt: list[KatalogProdukt], anzahl: int) -> None:
    rest = list(pool)
    while rest and len(gewaehlt) < anzahl:
        def effektiv(eintrag: tuple[float, KatalogProdukt]) -> float:
            punkte, p = eintrag
            gleich = sum(1 for g in gewaehlt if _erstes_thema(g) == _erstes_thema(p))
            return punkte - ABWECHSLUNGS_ABZUG * gleich
        bester = max(rest, key=effektiv)  # max nimmt bei Gleichstand den ersten → stabil
        rest.remove(bester)
        gewaehlt.append(bester[1])


def im_budget(preis: float, profil: Profil) -> bool:
    if profil.budget_min is not None and preis < profil.budget_min:
        return False
    return profil.budget_max is None or preis <= profil.budget_max


def kandidaten(katalog: list[KatalogProdukt], profil: Profil,
               gesehen: set[str]) -> list[tuple[float, KatalogProdukt]]:
    """Alle Produkte, die diese Person sehen darf und die zu ihr passen – Katalogreihenfolge."""
    ergebnis: list[tuple[float, KatalogProdukt]] = []
    for p in katalog:
        if p.note < settings.min_note:  # Grundbaustein 4, auch wenn der Katalog es schon filtert
            continue
        if p.id in gesehen or ist_ausgeschlossen(p, profil.ausschluesse):
            continue
        if not im_budget(p.preis, profil):
            continue
        punkte = bewerte(p, profil)
        if punkte > 0:
            ergebnis.append((punkte, p))
    return ergebnis


def waehle_aus(pool: list[tuple[float, KatalogProdukt]], anzahl: int) -> tuple[list[KatalogProdukt], bool]:
    """Erst gute, dann schwache Treffer, jeweils mit Abwechslung; True = es wird dünn."""
    gut = [e for e in pool if e[0] >= GUT_AB]
    schwach = [e for e in pool if e[0] < GUT_AB]
    gewaehlt: list[KatalogProdukt] = []
    _gierig(gut, gewaehlt, anzahl)
    _gierig(schwach, gewaehlt, anzahl)
    return gewaehlt, len(gut) < anzahl


def waehle_karten(katalog: list[KatalogProdukt], profil: Profil, gesehen: set[str],
                  anzahl: int) -> tuple[list[KatalogProdukt], bool]:
    return waehle_aus(kandidaten(katalog, profil, gesehen), anzahl)
