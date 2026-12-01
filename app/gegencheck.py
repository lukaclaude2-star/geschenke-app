"""Letzter Blick der KI auf die besten Karten, wenn zur Person etwas bekannt ist, das sich nicht
in Stichwörter fassen lässt („wenig Platz“, „Arthrose“, „ist mein Chef“).

Nur dann, sonst würde jeder Stapel Kontingent kosten. Die KI darf nur streichen: nichts dazutun,
nichts umsortieren. Fällt sie aus, kommen die Karten ungeprüft – die harten Ausschlüsse hat das
Ranking da längst angewendet."""

import json

from app.ki import KiUeberlastet, frage_json
from app.modelle import KatalogProdukt, Profil
from app.vokabular import HINWEIS

# Die App wartet 90 s, und danach können noch bis zu 45 s Ideenkarten kommen.
ZEITLIMIT = 15.0

SYSTEM = """Du prüfst in einer Geschenke-App, welche Produkte als Geschenk für eine Person NICHT taugen.
Antworte nur mit JSON: {"raus": [<Nummern>]}
Streiche ein Produkt, wenn es einem Hinweis widerspricht oder zur beschriebenen Person offensichtlich
nicht passt (zu schwer oder zu fummelig bei körperlicher Einschränkung, falscher Verein oder Künstler,
zu intim für die Beziehung, taktlos in der Situation, Profi-Ausrüstung für Anfänger, braucht Platz, den
es nicht gibt, hat sie schon, Veranstaltung weit weg vom genannten Wohnort).
„Hat schon alle Geräte“ streicht Geräte und Zubehör, nicht Kurse, Bücher oder Zutaten.
„Fan von X“ streicht andere Vereine, Acts und Serien derselben Art; was keinen Namen trägt, bleibt.
Grab- und Trauersachen streichst du, wenn niemand gestorben ist. Nummer nur nennen, wenn du sicher bist. Was passen könnte, bleibt. Dass ein Produkt mit keinem Hinweis zu tun hat, ist kein Grund zu streichen."""


def hinweise_von(profil: Profil) -> list[str]:
    return [a.schluessel.removeprefix(HINWEIS) for a in profil.ausschluesse if a.schluessel.startswith(HINWEIS)]


async def ohne_unpassende(produkte: list[KatalogProdukt], profil: Profil) -> list[KatalogProdukt]:
    hinweise = hinweise_von(profil)
    if not hinweise or not produkte:
        return produkte
    anfrage = {"person": profil.zusammenfassung, "hinweise": hinweise,
               "produkte": [f"{i}: {p.titel[:90]} ({', '.join(p.themen[:4])})" for i, p in enumerate(produkte)]}
    try:
        antwort = await frage_json(SYSTEM, json.dumps(anfrage, ensure_ascii=False), max_tokens=1500,
                                   zeitlimit=ZEITLIMIT, brauchbar=lambda a: isinstance(a.get("raus"), list))
    except KiUeberlastet:
        return produkte
    raus = antwort.get("raus")
    if not isinstance(raus, list):
        return produkte
    nummern = {n for n in raus if isinstance(n, int) and not isinstance(n, bool)}
    return [p for i, p in enumerate(produkte) if i not in nummern]
