"""Welche Karten in welcher Reihenfolge kommen.

Ausschlüsse und Budget sind harte Filter (Grundbaustein 3). Produkte ohne jeden Bezug
zur Person werden nie gezeigt (Grundbaustein 5). Provision spielt keine Rolle (Grundbaustein 4).
"""

import logging
import math
import re
import threading
import time
from collections import Counter, OrderedDict
from datetime import date
from functools import lru_cache

from app.config import settings
from app.modelle import Ausschluss, KatalogProdukt, Profil
from app.vokabular import (ALKOHOL_TAGS, EIGENSCHAFT_MUSTER, FARB_LABELS, GESPERRT_MUSTER, HINWEIS, KINDER_TAGS,
                           KINDERSACHEN, KLINGEN_TAGS, NAME, NICHT_DAMEN, NICHT_HERREN, THEMA_BEREICH, THEMA_GRUPPE,
                           UMFASST, UNTER_16, UNTER_18, ist_gueltiger_ausschluss, mit_gruppen)

logger = logging.getLogger(__name__)

GUT_AB = 1.0
ABWECHSLUNGS_ABZUG = 0.3
# Höchstens 3 von 10 Karten aus einem Shop (Profiltest 02.12.2026: Vivara 21 von 30, Tamiya 11 von 30).
SHOP_JE_ZEHN = 3
BEREICH_ANTEIL = 0.4
# Gleiche Gruppe (Stiefel-Wunsch, Sneaker-Produkt): näher als nur der gleiche Bereich.
GRUPPE_ANTEIL = 0.7
# Notbremse für /karten (überlasteter Server, absichtlich teure Ausschlüsse): danach zählen nur die
# bis dahin vollständig geprüften Produkte. Normal dauert die Suche auf Render wenige Sekunden.
KANDIDATEN_ZEITLIMIT = 8.0
_ZEIT_PRUEFEN_ALLE = 500
# Je 38 KB beim heutigen Katalog. Vokabular-Ausschlüsse sind von selbst begrenzt (574), freie Wörter nicht.
MAX_GEMERKTE_WOERTER = 256


# Begrenzt, weil auch die Prüflinge der Ideenkarten hier landen; größer als der Katalog.
@lru_cache(maxsize=65_536)
def _klein(titel: str, beschreibung: str) -> tuple[str, str]:
    """Titel und Titel+Beschreibung klein – einmal je Produkt statt bei jeder Anfrage."""
    titel = titel.lower()
    return titel, f"{titel} {beschreibung.lower()}"


# „Modell“, „modern“, „dekorativ“ und „Dekor“ sind weder Mode noch Deko.
_THEMA_WORT = {"mode": r"mode\b", "deko": r"deko(?:\b|ration)"}
# Strampler und Overalls tragen oft nur das Stichwort „kinder“. Nur im Titel: englische Beschreibungen
# sagen „overall length“.
_KLEIDUNG_TITEL = re.compile(r"strampler|\boverall")
_FARB_WOERTER = {"rosa": ("pink",)}


@lru_cache(maxsize=4096)
def _muster(art: str, wert: str) -> re.Pattern | None:
    """Ein vorkompilierter Regex je Ausschluss; Eigenschaften mit allen Wörtern in einem Durchlauf."""
    if art == "thema":
        woerter = [_THEMA_WORT.get(wert) or re.escape(wert.replace("_", " "))]
    elif art == "farbe":
        woerter = [re.escape(w) for w in {wert, FARB_LABELS.get(wert, wert).lower(), *_FARB_WOERTER.get(wert, ())}]
    elif art == "eigenschaft":
        woerter = list(EIGENSCHAFT_MUSTER.get(wert, ()))
    else:
        return None
    return re.compile(r"\b(?:" + "|".join(woerter) + ")") if woerter else None


def fester_anfang(muster: str) -> str:
    """Die Buchstaben, mit denen jeder Treffer beginnt („(?<!ohne )akku“ → „akku“, „wi-?fi“ → „wi“).

    Über den Regex-Parser statt von Hand, damit „a|b“ oder Gruppen nie einen falschen Anfang liefern.
    Kann er es nicht sagen, gibt es keinen Anfang – dann nur langsamer, nie ein Treffer weniger."""
    try:
        from re import _parser
        teile = list(_parser.parse(muster))
    except Exception:
        return ""
    anfang = ""
    for art, wert in teile:
        if art == _parser.ASSERT_NOT and not anfang:
            continue
        if art != _parser.LITERAL:
            break
        anfang += chr(wert)
    return anfang


@lru_cache(maxsize=4096)
def _staemme(art: str, wert: str) -> tuple[str, ...]:
    """Billiger Vorfilter: Steht keiner dieser Anfänge im Text, kann die Regex nicht treffen."""
    if art != "eigenschaft":
        return ()
    anfaenge = tuple(fester_anfang(m) for m in EIGENSCHAFT_MUSTER.get(wert, ()))
    return anfaenge if anfaenge and all(anfaenge) else ()


def _trifft(art: str, wert: str, text: str) -> bool:
    # Ohne das Wort im Text kann der Regex nicht treffen; der Vorfilter läuft in C. Lange erfundene
    # Ausschlüsse kosteten sonst über 10 s je Anfrage.
    if art == "thema" and wert.replace("_", " ") not in text:
        return False
    if (art == "farbe" and wert not in text and FARB_LABELS.get(wert, wert).lower() not in text
            and not any(w in text for w in _FARB_WOERTER.get(wert, ()))):
        return False
    muster = _muster(art, wert)
    if muster is None:
        return False
    staemme = _staemme(art, wert)
    if staemme and not any(s in text for s in staemme):
        return False
    return muster.search(text) is not None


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
                     r"|meißel|skalpell|\b(?:axt|äxte|beil\b|machete|dolch|armbrust|softair|airsoft)")
# Titel + Kategorie (Hunkemöller: „Sexy Slips“, „Private Kollektion“; unter „Dessous“ stehen dort auch
# Sportleggings, darum nicht das Wort selbst); nur Altersfreigaben auch aus der Beschreibung.
_AB_18 = re.compile(r"trinkspiel|speed[ -]?dating|blind[ -]?dat|casino|erotik|erotisch|sexy|reizwäsche|strapse"
                    r"|(?:private|noir) kollektion|\bxxx\b|kamasutra|zigarre|\bab 18\b|\b(?:fsk|usk|pegi)[ -]?18\b")
# In der Beschreibung: „ab 18 Monaten“ (Spielzeug) und „ab 18,99 €“ (Preis) sind keine Altersgrenze.
_AB_18_TEXT = re.compile(r"\bab 18\b(?![.,]\d| ?(?:€|eur|monat|woche))|\b(?:fsk|usk|pegi):?[ -]?18|\b18 ?\+|boys love|\byaoi|hentai|"
                         r"erotik|erotisch|\bporno|sexuell(?!en missbrauch)|\bsexy|dessous")
# Billiger Vorfilter: Die Regex über jede Beschreibung kostete 2 s je Anfrage für Kinder.
_AB_18_WOERTER = ("18", "sex", "erot", "porno", "yaoi", "hentai", "boys love", "dessous")


_GESPERRT = re.compile(GESPERRT_MUSTER)


@lru_cache(maxsize=None)
def _ab_18_im_text(text: str) -> bool:
    return any(w in text for w in _AB_18_WOERTER) and _AB_18_TEXT.search(text) is not None


_HERREN = re.compile(r"\b(?:herren|männer|men's|mens\b)")
_DAMEN = re.compile(r"\b(?:damen|frauen|women|ladies)")


def _ist_alkohol(p: KatalogProdukt, text: str) -> bool:
    return ("alkohol" in p.eigenschaften or _trifft("eigenschaft", "alkohol", text)
            or not ALKOHOL_TAGS.isdisjoint(p.themen))


def _trifft_zielgruppe(p: KatalogProdukt, schluessel: str, titel: str, text: str) -> bool:
    if schluessel == KINDERSACHEN:
        return ist_kindersache(p)
    if schluessel == UNTER_18:
        return (_ist_alkohol(p, text) or _AB_18.search(f"{titel} {p.kategorie.lower()}") is not None
                or _ab_18_im_text(text))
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
    name = tag.removeprefix(NAME)
    return name in titel and _name_muster(name).search(titel) is not None


def trifft_wunsch(p: KatalogProdukt, tag: str, tags: set[str]) -> bool:
    return traegt_namen(p, tag) if tag.startswith(NAME) else tag in tags


def _trifft_ausschluss(p: KatalogProdukt, a: Ausschluss, titel: str, text: str) -> bool:
    art, _, wert = a.schluessel.partition(":")
    wert = wert.strip().lower()
    if not wert:
        return False
    if art == "thema":
        return (wert in mit_gruppen(p.themen) or wert in p.lebenslagen
                or not UMFASST.get(wert, frozenset()).isdisjoint(p.themen) or _trifft(art, wert, text)
                or (wert == "mode" and _KLEIDUNG_TITEL.search(titel) is not None))
    if art == "farbe":
        return wert in p.farben or _trifft(art, wert, titel)
    if art == "eigenschaft":
        return wert in p.eigenschaften or _trifft(art, wert, text)
    if art == "wort":
        return wert in text
    if art == "zielgruppe":
        return _trifft_zielgruppe(p, a.schluessel, titel, text)
    if art == "ernaehrung":
        return _trifft_ernaehrung(p, wert, titel, text)
    return False


def ist_ausgeschlossen(p: KatalogProdukt, ausschluesse: list[Ausschluss]) -> bool:
    """Hart: Tags UND Text werden geprüft, damit ein Ausschluss nicht allein an der KI hängt."""
    titel, text = _klein(p.titel, p.beschreibung)
    return any(_trifft_ausschluss(p, a, titel, text) for a in ausschluesse)


@lru_cache(maxsize=65_536)
def _gesperrt(titel: str, kategorie: str) -> bool:
    return _GESPERRT.search(f"{titel} {kategorie}".lower()) is not None


def ist_gesperrt(p: KatalogProdukt) -> bool:
    """Für niemanden, auch ohne Ausschluss im Profil."""
    return _gesperrt(p.titel, p.kategorie)


TIER_SHOPS = {"bitiba", "fressnapf", "zooplus"}
# Kein „Napf“ (Aquarellfarbe ½ Napf), keine „Welpen“ (Puzzle-Motiv), keine „für Vögel“ (Vogelhaus
# für Garten-Fans).
_TIERBEDARF = re.compile(r"\bfür (?:hunde|katzen|haustiere|vierbeiner|welpen|kitten|kleintiere|nager|pferde)\b|"
                         r"\b(?:hunde|katzen)(?:futter|leine|bett|spielzeug|napf|shampoo|pflege|decke|halsband|geschirr|"
                         r"mantel|snack|klo|streu|gras|baum|minze|toilette|kissen|korb|box|klappe)|kratz(?:baum|brett|tonne)|"
                         r"leckerli|nassfutter|trockenfutter")


def ist_tierbedarf(p: KatalogProdukt) -> bool:
    """Für das Tier selbst (Futter, Leine, Fellpflege) – passt nur zu Tier-Wünschen, nicht zu
    „Hautpflege“ oder „Pflanzen“ der beschenkten Person."""
    return p.shop.lower() in TIER_SHOPS or _TIERBEDARF.search(_klein(p.titel, p.beschreibung)[0]) is not None


def _treffer(p: KatalogProdukt, profil: Profil) -> tuple[float, str | None]:
    """Punkte und der Wunsch, der sie bringt. Direkte Treffer zählen voll (ein Stiefel ist auch ein
    direkter Treffer für „schuhe“). Ohne direkten Treffer zählt erst die Gruppe (Stiefel-Wunsch →
    Sneaker), dann der Oberbereich – und dann nur der stärkste Wunsch mal BEREICH_ANTEIL, damit sich
    verwandte Wünsche (grillen, kochen, backen) nicht zu einem Wert über echten Treffern aufsummieren."""
    themen = [t for t in p.themen if THEMA_BEREICH.get(t) == "tiere"] if ist_tierbedarf(p) else p.themen
    tags = mit_gruppen(themen) | set(p.lebenslagen)
    wuensche = [w for w in profil.wuensche if w.gewicht > 0]
    if direkt := [w for w in wuensche if trifft_wunsch(p, w.tag, tags)]:
        return sum(w.gewicht for w in direkt), max(direkt, key=lambda w: w.gewicht).tag
    if gruppe := [w for w in wuensche if THEMA_GRUPPE.get(w.tag) in tags]:
        bester = max(gruppe, key=lambda w: w.gewicht)
        return bester.gewicht * GRUPPE_ANTEIL, bester.tag
    bereiche = {THEMA_BEREICH[t] for t in themen if t in THEMA_BEREICH}
    if bereich := [w for w in wuensche if THEMA_BEREICH.get(w.tag) in bereiche]:
        bester = max(bereich, key=lambda w: w.gewicht)
        return bester.gewicht * BEREICH_ANTEIL, bester.tag
    return 0.0, None


def bewerte(p: KatalogProdukt, profil: Profil) -> float:
    """„Persönlich“ zählt hier nicht: Als Bonus schob es „Bester Papa“-Tassen vor echten Tee
    (Profiltest 02.12.2026). Es entscheidet nur Gleichstände, siehe _gierig."""
    return round(_treffer(p, profil)[0], 6)


def _erstes_thema(p: KatalogProdukt) -> str | None:
    return p.themen[0] if p.themen else None


class _Auswahl:
    """Gewählte Karten mit Plätzen je Wunsch (nach Gewicht) und je Shop. Ohne Plätze sammelten Produkte,
    die mehrere Wünsche zugleich treffen, so viele Punkte, dass ein Interesse alle anderen verdrängte."""

    def __init__(self, pool: list[tuple[float, KatalogProdukt]], profil: Profil, anzahl: int):
        self.anzahl = anzahl
        self.karten: list[KatalogProdukt] = []
        self.wunsch = {p.id: _treffer(p, profil)[1] for _, p in pool}
        gesamt = sum(w.gewicht for w in profil.wuensche if w.gewicht > 0)
        self.plaetze = {w.tag: math.ceil(round(anzahl * w.gewicht / gesamt, 6))
                        for w in profil.wuensche if w.gewicht > 0}
        self.je_shop = math.ceil(anzahl * SHOP_JE_ZEHN / 10)
        self.themen, self.wuensche, self.shops = Counter(), Counter(), Counter()

    def hat_platz(self, p: KatalogProdukt, je_wunsch: bool) -> bool:
        wunsch = self.wunsch[p.id]
        return (self.shops[p.shop] < self.je_shop
                and (not je_wunsch or self.wuensche[wunsch] < self.plaetze.get(wunsch, self.anzahl)))

    def nimm(self, p: KatalogProdukt) -> None:
        self.karten.append(p)
        self.themen[_erstes_thema(p)] += 1
        self.wuensche[self.wunsch[p.id]] += 1
        self.shops[p.shop] += 1


def _gierig(pool: list[tuple[float, KatalogProdukt]], auswahl: _Auswahl, grenzen: str) -> None:
    """grenzen: „wunsch+shop“, „shop“ oder „keine“."""
    gewaehlt = {p.id for p in auswahl.karten}
    rest = [e for e in pool if e[1].id not in gewaehlt]
    while rest and len(auswahl.karten) < auswahl.anzahl:
        offen = rest if grenzen == "keine" else [e for e in rest if auswahl.hat_platz(e[1], grenzen == "wunsch+shop")]
        if not offen:
            return
        def effektiv(eintrag: tuple[float, KatalogProdukt]) -> tuple[float, bool]:
            punkte, p = eintrag
            return punkte - ABWECHSLUNGS_ABZUG * auswahl.themen[_erstes_thema(p)], p.persoenlich
        bester = max(offen, key=effektiv)  # max nimmt bei Gleichstand den ersten → stabil
        rest.remove(bester)
        auswahl.nimm(bester[1])


_OFFEN, _NEIN, _JA = 0, 1, 2


class _Gemerkt:
    """Je Ausschluss das Ergebnis von ist_ausgeschlossen für jedes Katalogprodukt (SRV-3).

    Gefüllt wird erst, wenn kandidaten() ein Produkt wirklich prüft – mit genau der alten Prüfung.
    Darum nie mehr Arbeit als vorher und dasselbe Ergebnis; ab der zweiten Anfrage ist es ein Nachschlagen."""

    def __init__(self, katalog: list[KatalogProdukt]):
        self.katalog = list(katalog)
        self.fest: dict[str, bytearray] = {}
        self.woerter: OrderedDict[str, bytearray] = OrderedDict()

    def zellen(self, schluessel: str) -> bytearray:
        if not schluessel.startswith("wort:") and ist_gueltiger_ausschluss(schluessel):
            if schluessel not in self.fest:
                self.fest[schluessel] = bytearray(len(self.katalog))
            return self.fest[schluessel]
        if schluessel in self.woerter:
            self.woerter.move_to_end(schluessel)
        else:
            self.woerter[schluessel] = bytearray(len(self.katalog))
            if len(self.woerter) > MAX_GEMERKTE_WOERTER:
                self.woerter.popitem(last=False)
        return self.woerter[schluessel]


_gemerkt: _Gemerkt | None = None
_gemerkt_sperre = threading.Lock()


def _merker(katalog: list[KatalogProdukt], ausschluesse: list[Ausschluss]) -> list[tuple[Ausschluss, bytearray]]:
    global _gemerkt
    with _gemerkt_sperre:
        # Ein anderer oder veränderter Katalog verschiebt die Positionen: dann alles vergessen.
        # Der Vergleich läuft in C und prüft zuerst die Identität der Einträge.
        if _gemerkt is None or _gemerkt.katalog != katalog:
            _gemerkt = _Gemerkt(katalog)
        # Hinweise schließen im Ranking nichts aus, sie gehen an den Gegencheck (app/gegencheck.py).
        return [(a, _gemerkt.zellen(a.schluessel)) for a in ausschluesse if not a.schluessel.startswith(HINWEIS)]


def _ausgeschlossen_gemerkt(i: int, p: KatalogProdukt, merker: list[tuple[Ausschluss, bytearray]]) -> bool:
    klein = None
    for a, zellen in merker:
        stand = zellen[i]
        if stand == _OFFEN:
            klein = klein or _klein(p.titel, p.beschreibung)
            # Zwei Anfragen können dieselbe Zelle gleichzeitig füllen – mit demselben Wert.
            stand = zellen[i] = _JA if _trifft_ausschluss(p, a, *klein) else _NEIN
        if stand == _JA:
            return True
    return False


def im_budget(preis: float, profil: Profil) -> bool:
    if profil.budget_min is not None and preis < profil.budget_min:
        return False
    return profil.budget_max is None or preis <= profil.budget_max


_DATUM = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(20\d\d)\b")


def ist_vorbei(p: KatalogProdukt, heute: date) -> bool:
    """Kurs oder Tasting mit Termin im Titel, der schon war. Hier und nicht beim Laden, weil der
    Server tagelang läuft. Ältere Jahre sind kein Termin, sondern z. B. eine Geburtstagszeitung."""
    termine = []
    for tag, monat, jahr in _DATUM.findall(p.titel):
        if int(jahr) >= heute.year - 1:
            try:
                termine.append(date(int(jahr), int(monat), int(tag)))
            except ValueError:  # kein echtes Datum, eher eine Artikelnummer
                pass
    return bool(termine) and max(termine) < heute


def kandidaten(katalog: list[KatalogProdukt], profil: Profil, gesehen: set[str],
               zeitlimit: float = KANDIDATEN_ZEITLIMIT, heute: date | None = None) -> list[tuple[float, KatalogProdukt]]:
    """Alle Produkte, die diese Person sehen darf und die zu ihr passen – Katalogreihenfolge."""
    ende = time.monotonic() + zeitlimit
    merker = _merker(katalog, profil.ausschluesse)
    heute = heute or date.today()
    ergebnis: list[tuple[float, KatalogProdukt]] = []
    for i, p in enumerate(katalog):
        if i % _ZEIT_PRUEFEN_ALLE == 0 and i and time.monotonic() > ende:
            logger.warning("Kandidatensuche nach %d von %d Produkten abgebrochen (Zeitlimit %.1f s)",
                           i, len(katalog), zeitlimit)
            break
        if p.note < settings.min_note:  # Grundbaustein 4, auch wenn der Katalog es schon filtert
            continue
        if ist_vorbei(p, heute):
            continue
        # Billige Prüfungen zuerst; aufgenommen wird nur, was alle besteht.
        if p.id in gesehen or not im_budget(p.preis, profil):
            continue
        punkte = bewerte(p, profil)
        if punkte > 0 and not _ausgeschlossen_gemerkt(i, p, merker) and not ist_gesperrt(p):
            ergebnis.append((punkte, p))
    return ergebnis


def waehle_aus(pool: list[tuple[float, KatalogProdukt]], anzahl: int,
               profil: Profil) -> tuple[list[KatalogProdukt], bool]:
    """Erst gute, dann schwache Treffer, jeweils mit Abwechslung und Plätzen je Wunsch und Shop.
    Reichen die Plätze nicht, fällt erst die Grenze je Wunsch, dann die je Shop – gute Treffer
    füllen vor schwachen auf. True = es wird dünn."""
    gut = [e for e in pool if e[0] >= GUT_AB]
    schwach = [e for e in pool if e[0] < GUT_AB]
    auswahl = _Auswahl(pool, profil, anzahl)
    for teil in (gut, schwach):
        for grenzen in ("wunsch+shop", "shop", "keine"):
            _gierig(teil, auswahl, grenzen)
    return auswahl.karten, len(gut) < anzahl


def waehle_karten(katalog: list[KatalogProdukt], profil: Profil, gesehen: set[str],
                  anzahl: int) -> tuple[list[KatalogProdukt], bool]:
    return waehle_aus(kandidaten(katalog, profil, gesehen), anzahl, profil)
