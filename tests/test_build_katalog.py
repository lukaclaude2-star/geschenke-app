import json

import pytest

from app.katalog.laden import lade_alle
from scripts import build_katalog
from scripts.build_katalog import katalog_text
from tests.test_ranking import produkt


def test_ohne_rohdaten_bricht_der_bau_ab(tmp_path, monkeypatch):
    """Die Rohdaten liegen seit 05.12.2026 nicht mehr im Repo (GEH-03). Ohne sie entstünde ein
    leerer Katalog, und der ginge mit dem nächsten Push live."""
    monkeypatch.setattr(build_katalog, "WURZEL", tmp_path)
    with pytest.raises(SystemExit, match="katalog/quellen"):
        build_katalog.lade_quellen()


def test_katalog_text_ein_produkt_pro_zeile_und_ladbar(tmp_path):
    """Mit ~50.000 Produkten muss katalog.json klein bleiben (GitHub warnt ab 50 MB) und
    trotzdem zeilenweise Diffs haben, sonst wächst das Repo mit jedem Nachtlauf stark."""
    ps = [produkt("a", titel="Stiefel „Berta“"), produkt("b")]
    text = katalog_text(ps)
    zeilen = text.splitlines()
    assert zeilen[0] == "[" and zeilen[-1] == "]" and len(zeilen) == 4
    assert ": " not in zeilen[1] and "„Berta“" in zeilen[1]
    datei = tmp_path / "k.json"
    datei.write_text(text, encoding="utf-8")
    assert [p.model_dump() for p in lade_alle(str(datei))] == [p.model_dump() for p in ps]


def test_katalog_text_leer(tmp_path):
    assert json.loads(katalog_text([])) == []
    datei = tmp_path / "k.json"
    datei.write_text(katalog_text([]), encoding="utf-8")
    assert lade_alle(str(datei)) == []


def test_lade_alle_liest_auch_anders_formatiertes_json(tmp_path):
    """Der Server liest katalog.json zeilenweise (Speicher auf Render), andere Formate trotzdem."""
    ps = [produkt("a"), produkt("b")]
    for text in (json.dumps([p.model_dump() for p in ps]), json.dumps([p.model_dump() for p in ps], indent=1)):
        datei = tmp_path / "k.json"
        datei.write_text(text, encoding="utf-8")
        assert [p.id for p in lade_alle(str(datei))] == ["a", "b"]
