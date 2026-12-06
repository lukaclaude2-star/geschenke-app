import html
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.vokabular import ist_gueltiger_ausschluss, ohne_heikle_saetze

# Grenzen gegen Missbrauch (Plan 2026-11-05). Zu lange Texte und Listen werden gekürzt statt
# abgelehnt: Ein eingefügter Roman oder ein über Monate gewachsenes Profil soll die App nicht
# kaputtmachen, nur die KI nicht mit beliebig viel Text füttern.
MAX_TEXT = 2000
MAX_GESEHEN = 10_000
MAX_NACHRICHTEN = 60
MAX_KURZ = 100
# Wünsche: Profil plus alles beim Wischen Gelernte. Jeder Wunsch geht auch in den KI-Prompt.
MAX_WUENSCHE = 100
# Ausschlüsse werden bei jedem Produkt per Regex geprüft. Gekürzt wird hier nie, sonst würde ein
# Ausschluss stillschweigend ignoriert (Grundbaustein 3); mehr als das lehnt der Server ab.
MAX_AUSSCHLUESSE = 30
# Ein Wort-Ausschluss trifft jeden Text, der das Wort enthält: Auf seinen Anfang gekürzt schließt
# er mehr aus, nie weniger. So ein langes echtes Wort gibt es nicht.
MAX_WORT = 40
# Die App klemmt Gewichte auf 0–2 und schickt Budgets von 5–500 €.
MAX_GEWICHT = 5
MAX_BUDGET = 100_000
MAX_FRAGE = 300
# Ideenkarten-Titel schreibt die KI; der längste Katalogtitel hat 255 Zeichen.
MAX_KARTENTITEL = 300


def gekuerzt(wert, laenge: int = MAX_TEXT):
    return wert[:laenge] if isinstance(wert, str) else wert


def kurz(wert):
    return gekuerzt(wert, MAX_KURZ)


def zusammenfassung_ohne_heikles(wert):
    """REC-03 an einer Stelle: Die Zusammenfassung geht an die KI (Ändern, Gegencheck, Ideen), auch wenn
    sie vom Handy kommt und von vor dem Filter stammt. Erst filtern, dann kürzen."""
    return gekuerzt(ohne_heikle_saetze(wert)) if isinstance(wert, str) else wert


def letzte_gesehen(wert):
    return wert[-MAX_GESEHEN:] if isinstance(wert, list) else wert


def _gewicht(wunsch) -> float:
    gewicht = wunsch.get("gewicht") if isinstance(wunsch, dict) else getattr(wunsch, "gewicht", None)
    return float(gewicht) if isinstance(gewicht, (int, float)) else 0.0


def staerkste_wuensche(wert):
    """Behält die MAX_WUENSCHE stärksten in ihrer Reihenfolge; wegfallen nur die schwächsten."""
    if not isinstance(wert, list) or len(wert) <= MAX_WUENSCHE:
        return wert
    staerkste = sorted(range(len(wert)), key=lambda i: _gewicht(wert[i]), reverse=True)[:MAX_WUENSCHE]
    return [wert[i] for i in sorted(staerkste)]


def ohne_doppelte(wert):
    if not isinstance(wert, list):
        return wert
    gesehen: set[str] = set()
    ergebnis = []
    for ausschluss in wert:
        schluessel = ausschluss.get("schluessel") if isinstance(ausschluss, dict) else getattr(
            ausschluss, "schluessel", None)
        if isinstance(schluessel, str):
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
        ergebnis.append(ausschluss)
    return ergebnis


def ohne_html(text: str) -> str:
    """Feeds liefern Beschreibungen oft mit HTML-Resten (<p>, &nbsp;)."""
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)  # &nbsp; wird ein geschütztes Leerzeichen, das \s unten mitnimmt
    return re.sub(r"\s+", " ", text).strip()


class QuellProdukt(BaseModel):
    """Ein Produkt, wie es aus einem Partner-Feed (oder der Testliste) kommt."""

    id: str
    titel: str
    beschreibung: str
    preis: float
    bild_url: str | None
    bild_breite: int | None = None
    link: str
    shop: str
    kategorie: str = ""
    lieferbar: bool = True
    farbe: str | None = None
    varianten_gruppe: str | None = None

    @field_validator("beschreibung", mode="before")
    @classmethod
    def _beschreibung_ohne_html(cls, wert):
        return ohne_html(wert) if isinstance(wert, str) else wert


class KatalogProdukt(QuellProdukt):
    """Ein Produkt, das den Ramsch-Filter bestanden hat und verschlagwortet ist."""

    themen: list[str]
    lebenslagen: list[str]
    farben: list[str]
    eigenschaften: list[str]
    persoenlich: bool
    note: int
    inhalts_hash: str


class Wunsch(BaseModel):
    tag: str
    label: str
    gewicht: float = Field(ge=0, le=MAX_GEWICHT, allow_inf_nan=False)

    _kuerzen = field_validator("tag", "label", mode="before")(kurz)


class Ausschluss(BaseModel):
    schluessel: str = Field(max_length=200)
    label: str

    _label_kuerzen = field_validator("label", mode="before")(kurz)

    @field_validator("schluessel", mode="before")
    @classmethod
    def _nur_bekannte(cls, wert):
        # Einen unbekannten Schlüssel prüft das Ranking nicht: Er schlösse nichts aus und kostete mit
        # beliebigem Text nur Rechenzeit.
        if isinstance(wert, str) and wert.startswith("wort:"):
            wert = wert[:len("wort:") + MAX_WORT]
        if isinstance(wert, str) and not ist_gueltiger_ausschluss(wert):
            raise ValueError("unbekannter Ausschluss")
        return wert


class Profil(BaseModel):
    zusammenfassung: str
    wuensche: list[Wunsch]
    ausschluesse: list[Ausschluss] = Field(max_length=MAX_AUSSCHLUESSE)
    budget_min: float | None = Field(default=None, ge=0, le=MAX_BUDGET, allow_inf_nan=False)
    budget_max: float | None = Field(default=None, ge=0, le=MAX_BUDGET, allow_inf_nan=False)
    # Nur im ersten Profil aus dem Gespräch: Die App stellt die Frage, bevor sie das Profil zeigt.
    rueckfrage: str | None = None

    _zusammenfassung_filtern = field_validator("zusammenfassung", mode="before")(zusammenfassung_ohne_heikles)
    _rueckfrage_kuerzen = field_validator("rueckfrage", mode="before")(gekuerzt)
    _wuensche_begrenzen = field_validator("wuensche", mode="before")(staerkste_wuensche)
    _doppelte_weg = field_validator("ausschluesse", mode="before")(ohne_doppelte)


class Karte(BaseModel):
    id: str
    art: Literal["produkt", "idee"]
    titel: str
    preis: float | None
    preis_von: float | None = None
    preis_bis: float | None = None
    bild_url: str | None
    emoji: str | None = None
    shop: str
    link: str
    tags: list[str]
    # Ideenkarte mit Foto, das nur ein Beispiel zeigt (nicht das exakte Produkt).
    beispielbild: bool = False
    # Partnerlink mit Provision: Die App zeigt „Anzeige“ (app/partnerlinks.py).
    anzeige: bool = False
    # Kurzbeschreibung aus dem Shop-Feed für die Detailansicht (Ideenkarten haben keine).
    beschreibung: str | None = None

    _titel_kuerzen = field_validator("titel", mode="before")(lambda wert: gekuerzt(wert, MAX_KARTENTITEL))


class ChatNachricht(BaseModel):
    rolle: Literal["app", "nutzer"]
    text: str

    _text_kuerzen = field_validator("text", mode="before")(gekuerzt)


class ChatAnfrage(BaseModel):
    laenge: Literal["schnell", "normal", "gruendlich"]
    nachrichten: list[ChatNachricht] = Field(max_length=MAX_NACHRICHTEN)


class ChatAntwort(BaseModel):
    fertig: bool
    frage: str | None = None
    platzhalter: str | None = None

    # Beide Texte schreibt meist die KI; ein ausuferndes Modell soll keine Romane in die App schicken.
    _frage_kuerzen = field_validator("frage", mode="before")(lambda wert: gekuerzt(wert, MAX_FRAGE))
    _platzhalter_kuerzen = field_validator("platzhalter", mode="before")(kurz)


class KartenAnfrage(BaseModel):
    profil: Profil
    gesehen: list[str] = []
    anzahl: int = Field(default=10, ge=1, le=30)

    _gesehen_kuerzen = field_validator("gesehen", mode="before")(letzte_gesehen)


class KartenAntwort(BaseModel):
    karten: list[Karte]
    wird_duenn: bool
    tag_labels: dict[str, str]


class SammelPerson(BaseModel):
    id: str = Field(max_length=100)
    profil: Profil
    gesehen: list[str] = []

    _gesehen_kuerzen = field_validator("gesehen", mode="before")(letzte_gesehen)


class KartenSammelAnfrage(BaseModel):
    personen: list[SammelPerson] = Field(min_length=2, max_length=12)
    anzahl: int = Field(default=12, ge=2, le=30)


class SammelKarte(BaseModel):
    fuer: str
    karte: Karte


class KartenSammelAntwort(BaseModel):
    karten: list[SammelKarte]
    duenn_fuer: list[str]
    tag_labels: dict[str, str]


class ProfilAusGespraechAnfrage(BaseModel):
    nachrichten: list[ChatNachricht] = Field(max_length=MAX_NACHRICHTEN)


class ProfilAendernAnfrage(BaseModel):
    profil: Profil
    anweisung: str
    # Gesetzt, wenn die Anweisung die Antwort auf Profil.rueckfrage ist.
    rueckfrage: str | None = None

    _anweisung_kuerzen = field_validator("anweisung", "rueckfrage", mode="before")(gekuerzt)
