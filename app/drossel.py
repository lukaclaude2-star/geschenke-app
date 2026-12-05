"""Drosselung je Verbindung für die Routen, die die KI fragen.

Der App-Token steckt in jeder öffentlichen App und lässt sich herausziehen. Ohne Drosselung
könnte jemand damit das Gratis-Kontingent bei Groq leer laufen lassen, und alle anderen
bekämen nur noch „KI ausgelastet“.

Datensparsam (Grundbaustein 10): Gezählt wird unter einem Hash der IP-Adresse mit einem Salz,
das bei jedem Serverstart neu entsteht. Die Adresse selbst wird nie gespeichert, die Zähler
liegen nur im Arbeitsspeicher und gelten höchstens einen Tag.
"""

from __future__ import annotations

import hashlib
import ipaddress
import secrets
import time
from collections.abc import Callable

from starlette.requests import Request

_SALZ = secrets.token_bytes(16)


def schluessel_fuer(request: Request) -> str:
    """Render steht hinter Cloudflare: Alle Anfragen kommen von derselben Proxy-Adresse.
    Die echte Adresse setzt Cloudflare in cf-connecting-ip (vom Client nicht fälschbar).
    true-client-ip setzt Cloudflare nur im Enterprise-Tarif, sonst reicht es den Wert des Clients
    durch: Wer ihn bei jeder Anfrage ändert, hätte sonst immer einen frischen Zähler."""
    adresse = (request.headers.get("cf-connecting-ip")
               or (request.client.host if request.client else "unbekannt"))
    return hashlib.sha256(_SALZ + _anschluss(adresse.strip()).encode()).hexdigest()[:24]


def _anschluss(adresse: str) -> str:
    """Jeder IPv6-Anschluss bekommt mindestens ein /64 und könnte für jede Anfrage eine andere Adresse
    daraus nehmen, also mit frischem Zähler. Darum zählt das ganze /64 wie eine Adresse."""
    try:
        ip = ipaddress.ip_address(adresse)
    except ValueError:
        return adresse
    if ip.version == 4:
        return adresse
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ipaddress.IPv6Network((ip, 64), strict=False))


def geraete_schluessel(geraet: str) -> str:
    """Eigener Vorspann, damit Geräte und Adressen nie denselben Zähler treffen."""
    return "g" + hashlib.sha256(_SALZ + b"geraet" + geraet.encode()).hexdigest()[:24]


class Drossel:
    """Feste Fenster je Schlüssel: höchstens `pro_minute` je Minute und `pro_tag` je Tag."""

    def __init__(self, pro_minute: int, pro_tag: int, max_schluessel: int = 50_000,
                 uhr: Callable[[], float] = time.time):
        self.pro_minute = pro_minute
        self.pro_tag = pro_tag
        self.max_schluessel = max_schluessel
        self._uhr = uhr
        # Schlüssel → [Minute, Anzahl in der Minute, Tag, Anzahl am Tag]
        self._eintraege: dict[str, list[int]] = {}
        self._tag: int | None = None

    def aufraeumen(self) -> None:
        """Was vom Vortag stammt, fliegt raus (Datenschutzerklärung: höchstens einen Tag)."""
        tag = int(self._uhr() // 86400)
        if tag != self._tag:
            self._eintraege = {s: e for s, e in self._eintraege.items() if e[2] == tag}
            self._tag = tag

    def erlaubt(self, schluessel: str, kosten: int = 1) -> bool:
        self.aufraeumen()
        jetzt = self._uhr()
        minute, tag = int(jetzt // 60), int(jetzt // 86400)
        eintrag = self._eintraege.get(schluessel)
        if eintrag is None:
            self._platz_schaffen()
            eintrag = self._eintraege[schluessel] = [minute, 0, tag, 0]
        if eintrag[0] != minute:
            eintrag[0], eintrag[1] = minute, 0
        if eintrag[2] != tag:
            eintrag[2], eintrag[3] = tag, 0
        if eintrag[1] + kosten > self.pro_minute or eintrag[3] + kosten > self.pro_tag:
            return False
        eintrag[1] += kosten
        eintrag[3] += kosten
        return True

    def gesperrt(self, schluessel: str) -> bool:
        """Wie erlaubt(), aber ohne zu zählen: für die Vorprüfung, bevor der Rumpf gelesen wird."""
        self.aufraeumen()
        eintrag = self._eintraege.get(schluessel)
        if eintrag is None:
            return self.pro_minute < 1 or self.pro_tag < 1
        return self._an_der_grenze(eintrag, self._uhr())

    def _an_der_grenze(self, eintrag: list[int], jetzt: float) -> bool:
        minute, tag = int(jetzt // 60), int(jetzt // 86400)
        in_minute = eintrag[1] if eintrag[0] == minute else 0
        am_tag = eintrag[3] if eintrag[2] == tag else 0
        return in_minute >= self.pro_minute or am_tag >= self.pro_tag

    def zuruecksetzen(self) -> None:
        self._eintraege.clear()

    def _platz_schaffen(self) -> None:
        if len(self._eintraege) < self.max_schluessel:
            return
        # Wer massenhaft neue Schlüssel erzeugt, soll damit nicht die Sperren anderer aufheben:
        # Erst gehen die, die noch unter ihren Grenzen liegen.
        jetzt = self._uhr()
        for schluessel in [s for s, e in self._eintraege.items() if not self._an_der_grenze(e, jetzt)]:
            del self._eintraege[schluessel]
        if len(self._eintraege) >= self.max_schluessel:
            # Nur noch Gesperrte: Die ältesten gehen, damit der Speicher begrenzt bleibt. Gleich ein Viertel,
            # sonst durchsuchte jeder weitere neue Schlüssel wieder alle.
            for schluessel in list(self._eintraege)[:max(1, self.max_schluessel // 4)]:
                del self._eintraege[schluessel]
