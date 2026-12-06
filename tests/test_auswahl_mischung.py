"""Jedes genannte Interesse bekommt Plätze, kein Shop füllt den Stapel (Grundbaustein 5).
Die Fälle stammen aus dem Profiltest vom 02.12.2026."""
from app.ranking import waehle_karten
from tests.test_ranking import produkt, profil


def test_ueberlappende_wuensche_verdraengen_kein_interesse():
    # P06: Kunst + Basteln zugleich sammelten 2,5 Punkte → 29 von 30 Karten Kunst/Basteln, 1 Pferd.
    katalog = ([produkt(f"kb{i}", (f"motiv{i}", "kunst", "basteln"), shop=f"S{i}") for i in range(20)]
               + [produkt(f"pf{i}", ("pferde",), shop=f"P{i}") for i in range(10)])
    karten, _ = waehle_karten(katalog, profil((("kunst", 1.0), ("basteln", 1.5), ("pferde", 1.0))), set(), 10)
    assert len(karten) == 10
    assert sum(k.id.startswith("pf") for k in karten) >= 3


def test_hoechstens_drei_karten_je_shop():
    katalog = ([produkt(f"v{i}", (f"garten{i}",), shop="Vivara") for i in range(10)]
               + [produkt(f"s{i}", (f"garten{i}",), shop=f"S{i}") for i in range(10)])
    katalog = [p.model_copy(update={"themen": ["garten", *p.themen]}) for p in katalog]
    karten, _ = waehle_karten(katalog, profil(), set(), 10)
    assert sum(k.shop == "Vivara" for k in karten) == 3


def test_auffuellen_haelt_die_shop_grenze():
    # P20: Heino und Roy Black fehlen im Katalog, die Musik-Plätze reichten nicht – EMP füllte auf.
    katalog = ([produkt(f"e{i}", ("musik",), shop="EMP") for i in range(10)]
               + [produkt(f"s{i}", ("musik",), shop=f"S{i}") for i in range(10)])
    wuensche = (("musik", 1.0), ("name:heino", 1.0), ("name:roy black", 1.0))
    karten, _ = waehle_karten(katalog, profil(wuensche), set(), 10)
    assert len(karten) == 10 and sum(k.shop == "EMP" for k in karten) == 3


def test_shop_grenze_laesst_den_stapel_nicht_leer():
    katalog = [produkt(f"v{i}", ("garten",), shop="Vivara") for i in range(10)]
    karten, duenn = waehle_karten(katalog, profil(), set(), 10)
    assert len(karten) == 10 and duenn is False


def test_persoenlich_schlaegt_kein_staerkeres_interesse():
    # P10: „Bester Papa“-Tassen (persönlich) vor echtem Tee.
    katalog = [produkt("tasse", ("garten",), persoenlich=True), produkt("tee", ("tee",))]
    karten, _ = waehle_karten(katalog, profil((("tee", 1.5), ("garten", 1.4))), set(), 10)
    assert [k.id for k in karten] == ["tee", "tasse"]


def test_persoenlich_gewinnt_bei_gleichstand():
    katalog = [produkt("normal"), produkt("gravur", persoenlich=True)]
    karten, _ = waehle_karten(katalog, profil(), set(), 10)
    assert [k.id for k in karten] == ["gravur", "normal"]
