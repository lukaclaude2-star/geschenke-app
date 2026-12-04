"""Profil aus dem Gespräch ableiten und per Chat ändern.

Die KI liefert Rohdaten; bereinige_profil lässt nur Vokabular durch (Grundbaustein 3/5).
Beim Ändern liefert die KI nur die Änderung – was sie nicht erwähnt, bleibt, wie es war.
So kann ein Ersatzmodell mit dürftiger Antwort keine Ausschlüsse verschwinden lassen.
"""

import json
import re

from app.gespraech import verlauf_text
from app.ki import frage_json
from app.modelle import (MAX_AUSSCHLUESSE, MAX_BUDGET, MAX_KURZ, MAX_WORT, Ausschluss, ChatNachricht, Profil,
                         Wunsch)
from app.vokabular import (ALKOHOL_TAGS, EIGENSCHAFTEN, ERNAEHRUNG, FARBEN, HEIKEL, HINWEIS, KINDER_TAGS,
                           KINDERSACHEN, KINDERSACHEN_UNTER, KLINGEN_TAGS, LEBENSLAGEN, MAX_HINWEIS, NAME, NICHT_DAMEN,
                           NICHT_HERREN, THEMEN, UNTER_16, UNTER_18, ist_gueltiger_ausschluss, label_fuer,
                           ohne_heikle_saetze, tag_label, vokabular_text)

REGELN = f"""Erlaubte Wunsch-Tags – Themen, eine Zeile je Bereich, genau so geschrieben:
{vokabular_text()}
  lebenslagen: {", ".join(LEBENSLAGEN)}
Nimm immer das genaueste Stichwort (grillt gern → grillen, nicht kochen; zockt → gaming) und
für jedes genannte Hobby ein eigenes Tag – keins weglassen oder zusammenfassen (malt und
bastelt → malen UND basteln, nicht kunst oder handarbeit).
Ausschluss-Schlüssel haben die Form "<art>:<wert>":
- "thema:<Wunsch-Tag>"
- "farbe:<{"|".join(FARBEN)}>"
- "eigenschaft:<{"|".join(EIGENSCHAFTEN)}>"
- "ernaehrung:<{"|".join(ERNAEHRUNG)}>" – lebt die Person vegan, vegetarisch, glutenfrei (auch Zöliakie)
  oder isst halal, immer dieser Ausschluss; zusätzlich gern der passende Wunsch
- "wort:<kürzester treffender Wortstamm, klein>" – nur wenn nichts anderes passt
  (Beispiel: „nichts mit Katzen-Motiv“ wird zu wort mit dem Wert katze).
Gewicht: 1.5 = liebt es / ganz wichtig, 1.0 = mag es, 0.5 = nebenbei.
Was die Person nicht mag oder nicht darf oder was der Kunde nicht will, wird ein Ausschluss – so eng
wie gesagt und nie ein Ausschluss, den niemand genannt hat. „Hat schon alle X“ ist ein Ausschluss für X.
Hat sie nur ein einzelnes Teil schon („hat eine PS5 und einen Controller“), ist das ein Hinweis
(„hat schon PS5 und Controller“), kein Ausschluss, und das Hobby bleibt ein Wunsch. „Hat schon alles in
der Küche“ → Hinweis „hat schon alles in der Küche“. Eine Allergie gegen Tiere gehört in
tierallergien ("tier" in Einzahl, klein; mag_tier: ob sie das Tier trotzdem mag), nicht in ausschluesse.
Eine Lebensmittelallergie (Nüsse) ist ein wort-Ausschluss.
hinweise: alles, was bei der Auswahl zählt, aber in kein Stichwort passt, je höchstens 8 Wörter:
Einschränkungen nur mit ihrer Folge („Hände eingeschränkt: nichts Fummeliges“, „nichts, was man sehen
muss“, „nichts zum Laufen oder Stehen“), Platz, Wohnort,
Anfänger, frühere Hobbys („hat früher gebastelt“ → kein voller Wunsch), eine heikle Situation („Mann
gestorben: nichts Romantisches, nichts Fröhlich-Lautes“), eine distanzierte Beziehung („Chef: nichts
Intimes oder Romantisches“), Fan von („Fan vom BVB: kein anderer Verein“), Geschenk für zwei, kein
Schnickschnack, nur Nützliches. Leere Liste, wenn es nichts davon gibt.
Krankheiten, Diagnosen, Behinderungen, Religion und Glaube kommen nie selbst ins Profil, auch nicht in
zusammenfassung oder hinweise – nur, was daraus fürs Geschenk folgt: „hat Diabetes“ → Hinweis „kein
Zucker“; „isst als Muslimin halal“ → ernaehrung:halal; „sitzt im Rollstuhl“ → Hinweis „nichts zum Laufen oder Stehen“.
namen: Eigennamen, die die Person mag und die es nicht als Wunsch-Tag gibt – Verein, Musik-Act, Autor,
Serie, Marke, Spiel –, so wie sie auf Produkten stehen (BVB → "BVB" und "Borussia Dortmund").
Nie der Name der beschenkten Person. Zusätzlich das passende Wunsch-Tag vergeben.
Alter und Situation der beschenkten Person ernst nehmen:
- alter: ihr Alter in Jahren, auch erschlossen (Abiturientin → 18, „in der 2. Klasse“ → 7); null, wenn unklar.
- fuer_kind: true, wenn das Geschenk für ein Kind unter 13 ist. „Meine Tochter, 18“ ist kein Kind.
- geschlecht: "w" oder "m" nur, wenn es eindeutig da steht (Mutter, Bruder, Freundin, Opa), sonst null.
- hat_kind: true, wenn die Person selbst ein kleines Kind hat oder erwartet, auch zusammen mit
  dem Kunden („mit der ich ein Kind habe“, „ist schwanger“). Schwanger → zusätzlich Wunsch "schwangerschaft",
  gerade Mutter oder Vater geworden → Wunsch "baby". Enkel, Nichten oder ein Beruf mit Kindern zählen nicht.
- Interessen immer für dieses Alter deuten: Malt und bastelt eine Erwachsene, nie "kinder" vergeben.
- Nenne in der zusammenfassung (ein kurzer Satz) Alter und Beziehung, wenn sie bekannt sind.
Nur aufnehmen, was im Text wirklich steht – nichts dazuerfinden. Prüfe zum Schluss jeden Teilsatz der
Beschreibung: Steckt er in wuensche, ausschluesse, hinweise oder namen? Fehlt einer, ergänze ihn.
Beispiele:
„Freundin, 18, hört gern Taylor Swift“ → wuensche musik, pop, konzerte; namen "Taylor Swift".
„Mutter, hat schon alles in der Küche und wenig Platz“ → wuensche kochen;
 hinweise "hat schon alle Küchengeräte", "wenig Platz: nichts Großes".
„Opa, Arthrose, hat früher gern gebastelt“ → wuensche basteln 0.5;
 hinweise "Hände eingeschränkt: nichts Fummeliges", "bastelt nicht mehr selbst"; keine Ausschlüsse.
„Katzenallergie, liebt aber Katzen“ → wuensche katze; tierallergien {{"tier": "katze", "mag_tier": true}}; keine Ausschlüsse.
„Tante, ihr Mann ist gerade gestorben, sie liest gern“ → wuensche lesen; hinweise "Mann gestorben: nichts
 Romantisches, keine Herzen, nichts für zwei"."""

SYSTEM_AUS_GESPRAECH = f"""Du wertest ein Gespräch in einer Geschenke-App aus.
Antworte nur mit JSON in dieser Form:
{{"zusammenfassung": "<ein Satz über die Person>",
  "wuensche": [{{"tag": "<Wunsch-Tag>", "gewicht": <0.5 bis 1.5>}}],
  "ausschluesse": ["<art>:<wert>"],
  "alter": <Zahl oder null>, "fuer_kind": true/false, "hat_kind": true/false,
  "geschlecht": "w"/"m"/null, "tierallergien": [{{"tier": "<Tier>", "mag_tier": true/false}}], "hinweise": ["<kurz>"], "namen": [{{"name": "<Name>", "gewicht": <0.5 bis 1.5>}}],
  "budget_min": <Untergrenze in Euro oder null>,
  "budget_max": <Obergrenze in Euro oder null>}}

{REGELN}
budget_min/budget_max sind null, wenn das Budget egal ist oder nicht genannt wurde."""

SYSTEM_AENDERN = f"""Du änderst ein gespeichertes Personen-Profil einer Geschenke-App. Du bekommst
das Profil und eine Anweisung. Gib NUR die Änderungen zurück, als JSON in dieser Form –
lass jeden Schlüssel weg, der sich nicht ändert:
{{"zusammenfassung": "<neuer Satz über die Person>",
  "neue_wuensche": [{{"tag": "<Wunsch-Tag>", "gewicht": <0.5 bis 1.5>}}],
  "entfernte_wuensche": ["<Wunsch-Tag>"],
  "neue_ausschluesse": ["<art>:<wert>"],
  "entfernte_ausschluesse": ["<art>:<wert>"],
  "alter": <Zahl oder null>, "fuer_kind": true/false, "hat_kind": true/false,
  "geschlecht": "w"/"m", "neue_hinweise": ["<kurz>"], "neue_namen": [{{"name": "<Name>", "gewicht": <0.5 bis 1.5>}}],
  "budget_min": <neue Untergrenze in Euro oder null für keine>,
  "budget_max": <neue Obergrenze in Euro oder null für egal>}}
alter, fuer_kind und hat_kind nur, wenn die Anweisung daran etwas ändert – dann alle drei.
Gilt ein Hinweis nicht mehr, steht sein Schlüssel ("hinweis:…") in entfernte_ausschluesse.
Ein neues Gewicht für einen bestehenden Wunsch steht in neue_wuensche.

{REGELN}"""

MIN_GEWICHT, MAX_GEWICHT = 0.0, 2.0
MIT_BABY = frozenset({"baby", "schwangerschaft"})
# KI-Freitexte kürzen. Ein kürzerer Wortstamm schließt mehr aus, nie weniger.
MAX_ZUSAMMENFASSUNG = 300


def _gewicht(wert) -> float:
    if isinstance(wert, bool):
        return 1.0
    try:
        g = float(wert)
    except (TypeError, ValueError):
        return 1.0
    return max(MIN_GEWICHT, min(MAX_GEWICHT, g))


def _liste(wert) -> list:
    return wert if isinstance(wert, list) else []


def _wuensche(roh) -> dict[str, float]:
    wuensche: dict[str, float] = {}
    for w in _liste(roh):
        if not isinstance(w, dict):
            continue
        tag = w.get("tag")
        if not isinstance(tag, str) or (tag not in THEMEN and tag not in LEBENSLAGEN):
            continue
        gewicht = _gewicht(w.get("gewicht", 1.0))
        wuensche[tag] = max(gewicht, wuensche.get(tag, gewicht))
    return wuensche


def _namen(roh) -> dict[str, float]:
    namen: dict[str, float] = {}
    for n in _liste(roh):
        name = n.get("name") if isinstance(n, dict) else None
        if isinstance(name, str) and len(name.strip()) >= 2:
            namen[(NAME + " ".join(name.lower().split()))[:MAX_KURZ].strip()] = _gewicht(n.get("gewicht", 1.0))
    return namen


def _ergaenze_hinweise(roh, ausschluesse: list[str]) -> None:
    """Hinweise weichen den harten Ausschlüssen: Ist die Liste voll, fallen Hinweise weg, nie ein Ausschluss."""
    bekannt = {s.lower() for s in ausschluesse}
    for text in _liste(roh):
        if not isinstance(text, str) or not text.strip():
            continue
        schluessel = HINWEIS + " ".join(text.split())[:MAX_HINWEIS].strip()
        if schluessel.lower() not in bekannt:
            bekannt.add(schluessel.lower())
            ausschluesse.append(schluessel)
    for s in [s for s in reversed(ausschluesse) if s.startswith(HINWEIS)]:
        if len(ausschluesse) <= MAX_AUSSCHLUESSE:
            break
        ausschluesse.remove(s)


def _ausschluss_schluessel(roh) -> list[str]:
    ergebnis: list[str] = []
    for a in _liste(roh):
        schluessel = a.get("schluessel") if isinstance(a, dict) else a
        if not isinstance(schluessel, str):
            continue
        art, _, wert = schluessel.strip().partition(":")
        schluessel = f"{art}:{wert.strip().lower()[:MAX_WORT].strip()}" if art == "wort" else f"{art}:{wert.strip()}"
        if ist_gueltiger_ausschluss(schluessel) and schluessel not in ergebnis:
            ergebnis.append(schluessel)
    return ergebnis


def positive_zahl(wert) -> float | None:
    """Zahl > 0 bis MAX_BUDGET aus KI-JSON, sonst None (auch bei true/false, Text, inf und nan)."""
    # So herum, weil jeder Vergleich mit nan falsch ist: nan fliegt mit raus, riesige Ganzzahlen
    # fliegen raus, bevor float() an ihnen scheitert.
    if isinstance(wert, bool) or not isinstance(wert, (int, float)) or not 0 < wert <= MAX_BUDGET:
        return None
    return float(wert)


def _geaendertes_budget(roh: dict, feld: str, bisher: float | None) -> float | None:
    """Das Budget ist ein harter Filter: Nur ein ausdrückliches null heißt „egal“. Einen kaputten Wert
    (nan, Text, zu groß) verwirft die Änderung, statt das Limit still aufzuheben."""
    if feld not in roh:
        return bisher
    if roh[feld] is None:
        return None
    neu = positive_zahl(roh[feld])
    return bisher if neu is None else neu


class ZuVieleAusschluesse(Exception):
    """Mehr harte Ausschlüsse, als ein Profil fasst. Kürzen hieße einen zu ignorieren (Grundbaustein 3),
    darum eine klare Meldung statt eines Fehlers (Luka 03.12.2026)."""


def _profil(zusammenfassung: str, wuensche: dict[str, float], ausschluesse: list[str],
            budget: float | None, budget_min: float | None = None) -> Profil:
    if len(ausschluesse) > MAX_AUSSCHLUESSE:
        raise ZuVieleAusschluesse()
    if budget is not None and budget_min is not None and budget_min > budget:
        budget, budget_min = budget_min, budget  # KI hat die Grenzen vertauscht
    return Profil(
        zusammenfassung=zusammenfassung,
        wuensche=[Wunsch(tag=t, label=tag_label(t), gewicht=g) for t, g in wuensche.items()],
        ausschluesse=[Ausschluss(schluessel=s, label=label_fuer(s)) for s in ausschluesse],
        budget_min=budget_min,
        budget_max=budget,
    )


def _kindersachen_passen(roh: dict, wuensche: dict[str, float]) -> bool:
    """Das Alter entscheidet vor fuer_kind: Eine 18-jährige Tochter ist für die Modelle leicht ein „Kind“."""
    if roh.get("hat_kind") is True or not MIT_BABY.isdisjoint(wuensche):
        return True
    alter = roh.get("alter")
    if isinstance(alter, (int, float)) and not isinstance(alter, bool):
        return alter < KINDERSACHEN_UNTER
    return roh.get("fuer_kind") is True


def _setze_kindersachen(passen: bool, wuensche: dict[str, float], ausschluesse: list[str]) -> None:
    if passen:
        if KINDERSACHEN in ausschluesse:
            ausschluesse.remove(KINDERSACHEN)
        return
    if KINDERSACHEN not in ausschluesse:
        ausschluesse.append(KINDERSACHEN)
    for tag in KINDER_TAGS & wuensche.keys():
        del wuensche[tag]


def _setze_tierallergien(roh, wuensche: dict[str, float], ausschluesse: list[str]) -> None:
    """Wer gegen Katzen allergisch ist und sie liebt, will Katzen-Motive: Den Ausschluss, den die KI
    gern aus der Allergie macht, hat niemand genannt."""
    for a in _liste(roh):
        tier = a.get("tier") if isinstance(a, dict) else None
        if not isinstance(tier, str) or not (tier := tier.strip().lower()):
            continue
        _ergaenze_hinweise([f"{tier.title()}: nur Motive, keine Tierhaltung oder Begegnung"],
                           ausschluesse)
        if a.get("mag_tier") is True:
            for art in ("wort", "thema"):
                _setze(f"{art}:{tier}", False, ausschluesse)
            if tier in THEMEN:
                wuensche.setdefault(tier, 1.0)


# Sicherheitsnetz: Auch bei klarer Ansage vergisst die KI gelegentlich den Ausschluss („Veganerin“ wurde
# nur ein Wunsch) oder den Hinweis. Gesucht wird nur in dem, was der Kunde selbst geschrieben hat.
_VERNEINT = re.compile(r"\b(?:kein\w*|nicht|nie)\b[^.,;!?\n]{0,20}$", re.I)
_ERNAEHRUNG_IM_TEXT = [
    (re.compile(r"\bveganer|(?:ist|lebt|isst|sich) vegan\b", re.I), "vegan"),
    (re.compile(r"\bvegetarier|(?:ist|lebt|isst|sich) vegetarisch\b", re.I), "vegetarisch"),
    (re.compile(r"zöliakie|glutenallerg|glutenunvertr|(?:ist|lebt|isst|sich) glutenfrei\b", re.I), "glutenfrei"),
    (re.compile(r"(?:lebt|isst|sich) halal\b", re.I), "halal"),
]
_HINWEIS_IM_TEXT = [
    (re.compile(r"\banfänger|(?:gerade|frisch|neu|erst)\b[^.,;\n]{0,40}\bangefangen|kann noch nichts", re.I), "Anfänger: keine Profi-Ausrüstung"),
    (re.compile(r"rollstuhl", re.I), "nichts zum Laufen oder Stehen, kein Fahrrad"),
    (re.compile(r"\bist (?!nicht )(?:\w+ )?blind\b|\bblinde[rn]?\b", re.I), "nichts, was man sehen muss"),
    (re.compile(r"gestorben|verstorben|\bwitwe|in trauer", re.I), "Trauer: nichts Romantisches, keine Herzen, nichts für zwei"),
    (re.compile(r"(?:mein|meine|unser|unsere) (?:chef|vorgesetzt|boss)|ist mein(?:e)? chef", re.I),
     "Chef oder Chefin: nichts Intimes oder Romantisches"),
    (re.compile(r"kein\w* schnickschnack|nur nützlich|nichts unnützes", re.I), "nur Nützliches, kein Schnickschnack"),
    (re.compile(r"(?:wenig|kaum|keinen) platz", re.I), "wenig Platz: nichts Großes"),
    (re.compile(r"arthrose|arthritis|rheuma|parkinson", re.I), "Hände eingeschränkt: nichts Fummeliges"),
]


# Nur Großgeschriebenes: „in Hamburg“, „in Bad Homburg“, aber nicht „in einer kleinen Wohnung“.
_WOHNORT = re.compile(r"\b(?:wohnt|lebt) in ((?:[A-ZÄÖÜ][a-zäöüß]+)(?: (?:am|an der)? ?[A-ZÄÖÜ][a-zäöüß]+)?)")


def _ohne_diagnose(ausschluesse: list[str]) -> list[str]:
    """REC-03: Diagnose oder Religion vor dem Doppelpunkt eines Hinweises fällt weg, die Folge bleibt
    („Diabetes: kein Zucker“ → „kein Zucker“). Erst nach dem Abgleich mit dem Text: Der braucht das
    Thema, um KI-Hinweise zu ersetzen."""
    ergebnis: list[str] = []
    for s in ausschluesse:
        vor, doppelpunkt, folge = s.removeprefix(HINWEIS).partition(":")
        if s.startswith(HINWEIS) and doppelpunkt and folge.strip() and HEIKEL.search(vor):
            s = HINWEIS + folge.strip()
        if s.lower() not in {e.lower() for e in ergebnis}:
            ergebnis.append(s)
    return ergebnis


def _sagt(muster: re.Pattern, text: str) -> bool:
    return any(not _VERNEINT.search(text[:m.start()]) for m in muster.finditer(text))


def _aus_text(profil: Profil, text: str) -> Profil:
    ausschluesse = [a.schluessel for a in profil.ausschluesse]
    for muster, wert in _ERNAEHRUNG_IM_TEXT:
        if _sagt(muster, text):
            _setze(f"ernaehrung:{wert}", True, ausschluesse)
    gepruefte = [(muster, h) for muster, h in _HINWEIS_IM_TEXT if _sagt(muster, text)]
    for m in _WOHNORT.finditer(text):
        gepruefte.append((None, f"Wohnt in {m[1]}: Kurse und Erlebnisse nur in der Nähe"))
    for muster, h in gepruefte:  # der geprüfte Wortlaut ersetzt den der KI zum selben Thema
        thema = h.split(":")[0].lower()
        ausschluesse[:] = [s for s in ausschluesse if not (s.startswith(HINWEIS) and (
            thema in s.lower() or muster is not None and muster.search(s.removeprefix(HINWEIS))))]
    _ergaenze_hinweise([h for _, h in gepruefte], ausschluesse)
    return _profil(profil.zusammenfassung, {w.tag: w.gewicht for w in profil.wuensche}, _ohne_diagnose(ausschluesse),
                   profil.budget_max, profil.budget_min)


def _fan_hinweis(tag: str) -> str:
    name = tag.removeprefix(NAME)
    return HINWEIS + f"Fan von {name.upper() if len(name) <= 3 else name.title()}"[:MAX_HINWEIS]


def _setze_person(roh: dict, wuensche: dict[str, float], ausschluesse: list[str]) -> None:
    """Altersgrenzen und Geschlecht, nur wenn die Antwort dazu etwas sagt."""
    alter = roh.get("alter")
    if isinstance(alter, bool) or not isinstance(alter, (int, float)):
        alter = KINDERSACHEN_UNTER - 1 if roh.get("fuer_kind") is True else None
    if alter is not None:
        for grenze, schluessel in ((16, UNTER_16), (18, UNTER_18)):
            _setze(schluessel, alter < grenze, ausschluesse)
    for schluessel, tags in ((UNTER_16, KLINGEN_TAGS), (UNTER_18, ALKOHOL_TAGS)):
        if schluessel in ausschluesse:
            for tag in tags & wuensche.keys():
                del wuensche[tag]
    geschlecht = roh.get("geschlecht")
    if geschlecht in ("w", "m"):
        _setze(NICHT_HERREN, geschlecht == "w", ausschluesse)
        _setze(NICHT_DAMEN, geschlecht == "m", ausschluesse)


def _setze(schluessel: str, gilt: bool, ausschluesse: list[str]) -> None:
    if gilt and schluessel not in ausschluesse:
        ausschluesse.append(schluessel)
    elif not gilt and schluessel in ausschluesse:
        ausschluesse.remove(schluessel)


def bereinige_profil(roh: dict) -> Profil:
    zusammenfassung = roh.get("zusammenfassung")
    wuensche = _wuensche(roh.get("wuensche"))
    ausschluesse = _ausschluss_schluessel(roh.get("ausschluesse"))
    _setze_kindersachen(_kindersachen_passen(roh, wuensche), wuensche, ausschluesse)
    wuensche |= (namen := _namen(roh.get("namen")))
    _setze_person(roh, wuensche, ausschluesse)
    _setze_tierallergien(roh.get("tierallergien"), wuensche, ausschluesse)
    _ergaenze_hinweise(roh.get("hinweise"), ausschluesse)
    _ergaenze_hinweise([_fan_hinweis(n).removeprefix(HINWEIS) for n in namen], ausschluesse)
    return _profil(
        ohne_heikle_saetze(zusammenfassung)[:MAX_ZUSAMMENFASSUNG] if isinstance(zusammenfassung, str) else "",
        wuensche,
        ausschluesse,
        positive_zahl(roh.get("budget_max")),
        positive_zahl(roh.get("budget_min")),
    )


def wende_aenderung_an(profil: Profil, roh: dict) -> Profil:
    wuensche = {w.tag: w.gewicht for w in profil.wuensche}
    verwaist: set[str] = set()
    for tag in _liste(roh.get("entfernte_wuensche")):
        if isinstance(tag, str):
            wuensche.pop(tag, None)
            if tag.startswith(NAME):
                verwaist.add(_fan_hinweis(tag))
    wuensche.update(_wuensche(roh.get("neue_wuensche")))
    wuensche |= (namen := _namen(roh.get("neue_namen")))

    entfernt = set(_ausschluss_schluessel(roh.get("entfernte_ausschluesse"))) | verwaist
    ausschluesse = [a.schluessel for a in profil.ausschluesse if a.schluessel not in entfernt]
    for s in _ausschluss_schluessel(roh.get("neue_ausschluesse")):
        if s not in ausschluesse:
            ausschluesse.append(s)

    # Aus einem fehlenden Feld folgt nichts: Nur „19 geworden“ darf ein vorhandenes Kind nicht vergessen.
    passen = _kindersachen_passen(roh, wuensche)
    if passen or roh.get("hat_kind") is False:
        _setze_kindersachen(passen, wuensche, ausschluesse)
    _setze_person(roh, wuensche, ausschluesse)
    _ergaenze_hinweise(roh.get("neue_hinweise"), ausschluesse)
    _ergaenze_hinweise([_fan_hinweis(n).removeprefix(HINWEIS) for n in namen], ausschluesse)

    budget = _geaendertes_budget(roh, "budget_max", profil.budget_max)
    budget_min = _geaendertes_budget(roh, "budget_min", profil.budget_min)
    zusammenfassung = roh.get("zusammenfassung")
    zusammenfassung = ohne_heikle_saetze(zusammenfassung) if isinstance(zusammenfassung, str) else ""
    if not zusammenfassung:  # auch die alte filtern: Sie kann von vor REC-03 stammen
        zusammenfassung = ohne_heikle_saetze(profil.zusammenfassung)
    return _profil(zusammenfassung[:MAX_ZUSAMMENFASSUNG], wuensche, ausschluesse, budget, budget_min)


async def profil_aus_gespraech(nachrichten: list[ChatNachricht]) -> Profil:
    roh = await frage_json(SYSTEM_AUS_GESPRAECH, verlauf_text(nachrichten), max_tokens=1200)
    return _aus_text(bereinige_profil(roh), "\n".join(n.text for n in nachrichten if n.rolle != "app"))


def _inhalt(profil: Profil) -> tuple:
    """Ohne Labels: Die leitet der Server neu ab, sie zählen nicht als Änderung."""
    return (profil.zusammenfassung, [(w.tag, w.gewicht) for w in profil.wuensche],
            [a.schluessel for a in profil.ausschluesse], profil.budget_min, profil.budget_max)


def _fuer_ki(profil: Profil) -> dict:
    """Ohne Labels und ohne Leerzeichen im JSON: Die KI arbeitet mit den Schlüsseln, das spart Token."""
    return {"zusammenfassung": profil.zusammenfassung,
            "wuensche": [{"tag": w.tag, "gewicht": w.gewicht} for w in profil.wuensche],
            "ausschluesse": [a.schluessel for a in profil.ausschluesse],
            "budget_min": profil.budget_min, "budget_max": profil.budget_max}


async def profil_aendern(profil: Profil, anweisung: str) -> Profil:
    nutzer = json.dumps({"profil": _fuer_ki(profil), "anweisung": anweisung}, ensure_ascii=False,
                        separators=(",", ":"))
    # Gegen das Profil nach leerer Antwort: Fällt dabei nur ein heikler Satz weg, ist das keine Änderung.
    basis = _inhalt(wende_aenderung_an(profil, {}))
    roh = await frage_json(SYSTEM_AENDERN, nutzer, max_tokens=1200,
                           brauchbar=lambda roh: _inhalt(wende_aenderung_an(profil, roh)) != basis)
    return _aus_text(wende_aenderung_an(profil, roh), anweisung)
