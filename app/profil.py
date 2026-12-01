"""Profil aus dem Gespräch ableiten und per Chat ändern.

Die KI liefert Rohdaten; bereinige_profil lässt nur Vokabular durch (Grundbaustein 3/5).
Beim Ändern liefert die KI nur die Änderung – was sie nicht erwähnt, bleibt, wie es war.
So kann ein Ersatzmodell mit dürftiger Antwort keine Ausschlüsse verschwinden lassen.
"""

import json

from app.gespraech import verlauf_text
from app.ki import frage_json
from app.modelle import Ausschluss, ChatNachricht, Profil, Wunsch
from app.vokabular import (EIGENSCHAFTEN, FARBEN, KINDER_TAGS, KINDERSACHEN, KINDERSACHEN_UNTER, LEBENSLAGEN,
                           THEMEN, ist_gueltiger_ausschluss, label_fuer, tag_label, vokabular_text)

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
- "wort:<kürzester treffender Wortstamm, klein>" – nur wenn nichts anderes passt
  (Beispiel: „nichts mit Katzen-Motiv“ wird zu wort mit dem Wert katze).
Gewicht: 1.5 = liebt es / ganz wichtig, 1.0 = mag es, 0.5 = nebenbei.
Alles, was die Person nicht mag, nicht darf oder schon hat, wird ein Ausschluss.
Alter und Situation der beschenkten Person ernst nehmen:
- alter: ihr Alter in Jahren, auch erschlossen (Abiturientin → 18, „in der 2. Klasse“ → 7); null, wenn unklar.
- fuer_kind: true, wenn das Geschenk für ein Kind unter 13 ist. „Meine Tochter, 18“ ist kein Kind.
- hat_kind: true, wenn die Person selbst ein kleines Kind hat oder erwartet, auch zusammen mit
  dem Kunden („mit der ich ein Kind habe“, „ist schwanger“). Schwanger → zusätzlich Wunsch "schwangerschaft",
  gerade Mutter oder Vater geworden → Wunsch "baby". Enkel, Nichten oder ein Beruf mit Kindern zählen nicht.
- Interessen immer für dieses Alter deuten: Malt und bastelt eine Erwachsene, nie "kinder" vergeben.
- Nenne in der zusammenfassung Alter und Beziehung, wenn sie bekannt sind.
Nur aufnehmen, was im Text wirklich steht – nichts dazuerfinden."""

SYSTEM_AUS_GESPRAECH = f"""Du wertest ein Gespräch in einer Geschenke-App aus.
Antworte nur mit JSON in dieser Form:
{{"zusammenfassung": "<ein Satz über die Person>",
  "wuensche": [{{"tag": "<Wunsch-Tag>", "gewicht": <0.5 bis 1.5>}}],
  "ausschluesse": ["<art>:<wert>"],
  "alter": <Zahl oder null>, "fuer_kind": true/false, "hat_kind": true/false,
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
  "budget_min": <neue Untergrenze in Euro oder null für keine>,
  "budget_max": <neue Obergrenze in Euro oder null für egal>}}
alter, fuer_kind und hat_kind nur, wenn die Anweisung daran etwas ändert – dann alle drei.
Ein neues Gewicht für einen bestehenden Wunsch steht in neue_wuensche.

{REGELN}"""

MIN_GEWICHT, MAX_GEWICHT = 0.0, 2.0
MIT_BABY = frozenset({"baby", "schwangerschaft"})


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


def _ausschluss_schluessel(roh) -> list[str]:
    ergebnis: list[str] = []
    for a in _liste(roh):
        schluessel = a.get("schluessel") if isinstance(a, dict) else a
        if not isinstance(schluessel, str):
            continue
        art, _, wert = schluessel.strip().partition(":")
        schluessel = f"{art}:{wert.strip().lower()}" if art == "wort" else f"{art}:{wert.strip()}"
        if ist_gueltiger_ausschluss(schluessel) and schluessel not in ergebnis:
            ergebnis.append(schluessel)
    return ergebnis


def positive_zahl(wert) -> float | None:
    """Zahl > 0 aus KI-JSON, sonst None (auch bei true/false und Text)."""
    if isinstance(wert, bool) or not isinstance(wert, (int, float)) or wert <= 0:
        return None
    return float(wert)


def _profil(zusammenfassung: str, wuensche: dict[str, float], ausschluesse: list[str],
            budget: float | None, budget_min: float | None = None) -> Profil:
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


def bereinige_profil(roh: dict) -> Profil:
    zusammenfassung = roh.get("zusammenfassung")
    wuensche = _wuensche(roh.get("wuensche"))
    ausschluesse = _ausschluss_schluessel(roh.get("ausschluesse"))
    _setze_kindersachen(_kindersachen_passen(roh, wuensche), wuensche, ausschluesse)
    return _profil(
        zusammenfassung.strip() if isinstance(zusammenfassung, str) else "",
        wuensche,
        ausschluesse,
        positive_zahl(roh.get("budget_max")),
        positive_zahl(roh.get("budget_min")),
    )


def wende_aenderung_an(profil: Profil, roh: dict) -> Profil:
    wuensche = {w.tag: w.gewicht for w in profil.wuensche}
    for tag in _liste(roh.get("entfernte_wuensche")):
        if isinstance(tag, str):
            wuensche.pop(tag, None)
    wuensche.update(_wuensche(roh.get("neue_wuensche")))

    entfernt = set(_ausschluss_schluessel(roh.get("entfernte_ausschluesse")))
    ausschluesse = [a.schluessel for a in profil.ausschluesse if a.schluessel not in entfernt]
    for s in _ausschluss_schluessel(roh.get("neue_ausschluesse")):
        if s not in ausschluesse:
            ausschluesse.append(s)

    # Aus einem fehlenden Feld folgt nichts: Nur „19 geworden“ darf ein vorhandenes Kind nicht vergessen.
    passen = _kindersachen_passen(roh, wuensche)
    if passen or roh.get("hat_kind") is False:
        _setze_kindersachen(passen, wuensche, ausschluesse)

    budget = positive_zahl(roh["budget_max"]) if "budget_max" in roh else profil.budget_max
    budget_min = positive_zahl(roh["budget_min"]) if "budget_min" in roh else profil.budget_min
    zusammenfassung = roh.get("zusammenfassung")
    if not isinstance(zusammenfassung, str) or not zusammenfassung.strip():
        zusammenfassung = profil.zusammenfassung
    return _profil(zusammenfassung.strip(), wuensche, ausschluesse, budget, budget_min)


async def profil_aus_gespraech(nachrichten: list[ChatNachricht]) -> Profil:
    roh = await frage_json(SYSTEM_AUS_GESPRAECH, verlauf_text(nachrichten), max_tokens=1200)
    return bereinige_profil(roh)


def _inhalt(profil: Profil) -> tuple:
    """Ohne Labels: Die leitet der Server neu ab, sie zählen nicht als Änderung."""
    return (profil.zusammenfassung, [(w.tag, w.gewicht) for w in profil.wuensche],
            [a.schluessel for a in profil.ausschluesse], profil.budget_min, profil.budget_max)


async def profil_aendern(profil: Profil, anweisung: str) -> Profil:
    nutzer = json.dumps({"profil": profil.model_dump(), "anweisung": anweisung}, ensure_ascii=False)
    roh = await frage_json(SYSTEM_AENDERN, nutzer, max_tokens=1200,
                           brauchbar=lambda roh: _inhalt(wende_aenderung_an(profil, roh)) != _inhalt(profil))
    return wende_aenderung_an(profil, roh)
