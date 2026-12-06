import itertools
import json
from pathlib import Path

from app.config import settings
from app.katalog.bildpruefung import app_bild_url, bild_kaputt, bilder_pfad, lade_stand
from app.modelle import KatalogProdukt


def zeigbar(katalog: list[KatalogProdukt]) -> list[KatalogProdukt]:
    """Nur Produkte mit ausreichender Geschenk-Note (Ramsch-Filter Stufe 2) – ohne Werbeartikel,
    die es erst ab 300 Stück mit Firmenlogo gibt."""
    return [p for p in katalog if p.note >= settings.min_note and "/werbeartikel/" not in p.link]


def _eintraege(datei: Path):
    # Zeilenweise statt json.loads auf die ganze Datei: Text und Rohliste zugleich im Speicher
    # sprengten beim Start die 512 MB von Render Free. katalog_text schreibt ein Produkt pro Zeile.
    with datei.open(encoding="utf-8") as f:
        erste, zweite = f.readline().strip(), f.readline().strip().rstrip(",")
        if erste != "[" or not (zweite == "]" or zweite.startswith("{") and zweite.endswith("}")):
            f.seek(0)
            yield from json.load(f)
            return
        for zeile in itertools.chain([zweite], f):
            zeile = zeile.strip().rstrip(",")
            if zeile and zeile != "]":
                yield json.loads(zeile)


def lade_alle(pfad: str) -> list[KatalogProdukt]:
    datei = Path(pfad)
    if not datei.exists():
        return []
    return [KatalogProdukt(**e) for e in _eintraege(datei)]


def lade_katalog(pfad: str) -> list[KatalogProdukt]:
    """Der Katalog, wie der Server ihn zeigt: ohne Produkte, deren Foto in der App nicht lädt."""
    bilder = lade_stand(bilder_pfad(pfad))
    return [p for p in zeigbar(lade_alle(pfad)) if not bild_kaputt(bilder.get(app_bild_url(p.bild_url)))]
