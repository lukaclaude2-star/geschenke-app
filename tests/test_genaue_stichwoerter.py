"""Was der Kunde nennt, wird das genaueste Stichwort – einmal, nicht doppelt (Grundbaustein 5).
Die Fälle stammen aus dem Profiltest vom 02.12.2026, in dem die KI zu allgemein übersetzte."""
import pytest

from app.modelle import Profil
from app.profil import bereinige_profil, wende_aenderung_an
from app.vokabular import KINDERSACHEN
from tests.test_person_verstehen import FakeRoh, aus_text, schluessel


def wuensche(p: Profil) -> dict[str, float]:
    return {w.tag: w.gewicht for w in p.wuensche}


def roh(*tags, gewicht=1.0):
    return {"wuensche": [{"tag": t, "gewicht": gewicht} for t in tags], "alter": 40}


@pytest.mark.parametrize("text, ki, erwartet", [
    ("Sie liebt Katzen", ("tiere",), {"katze"}),
    ("Sie mag Kerzen", ("deko",), {"kerzen"}),
    ("Er liest gern Krimis", ("lesen",), {"krimis"}),
    ("Er hat eine Modelleisenbahn, Spur H0", ("modellbau",), {"modelleisenbahn"}),
    ("Sie liebt Einhörner und malt gern", ("kunst",), {"einhoerner", "malen"}),
    ("Er löst jeden Tag Kreuzworträtsel", ("puzzle",), {"raetsel"}),
    ("Er schaut gern Fotos von der Familie an", ("fotografie",), {"bilderrahmen"}),
    ("Dinosaurier, Fußball, Experimente, Lego", ("fussball",), {"fussball", "dinosaurier", "wissenschaft", "lego"}),
    ("Sie zeichnet Manga, mit Copic-Markern", ("manga",), {"manga", "zeichnen"}),
    ("Er liest gern Thriller", ("lesen",), {"thriller"}),
    ("Sie liebt Katzen und Pferde", ("tiere",), {"katze", "pferde"}),
    ("Er geht jeden Tag mit seinem Hund raus, sie hat eine Katze", ("tiere",), {"hund", "katze"}),
    ("Sie strickt und singt im Kirchenchor", ("handarbeit", "musik"), {"stricken", "singen"}),
    ("Er werkelt viel in seiner Werkstatt", ("heimwerken",), {"werkzeug"}),
    ("Er hört Jazz auf Schallplatte", ("musik",), {"musik", "vinyl"}),  # Vinyl ersetzt die Musik nicht
    ("Sie liebt Zimmerpflanzen", ("garten",), {"pflanzen"}),
    ("Sie führt ein Bullet Journal", ("schreibwaren",), {"journaling"}),
    ("Er spielt gern Brettspiele mit Freunden", ("spiele",), {"brettspiele"}),
    ("Sie macht gern Rätsel", ("spiele",), {"raetsel"}),
])
async def test_genanntes_wird_das_genaue_stichwort(monkeypatch, text, ki, erwartet):
    p = await aus_text(monkeypatch, text, roh=roh(*ki))
    assert set(wuensche(p)) == erwartet


async def test_das_genaue_stichwort_erbt_das_gewicht(monkeypatch):
    p = await aus_text(monkeypatch, "Sie liebt Katzen über alles", roh=roh("tiere", gewicht=1.5))
    assert wuensche(p) == {"katze": 1.5}


@pytest.mark.parametrize("text, ki, erwartet", [
    ("Sie mag Katzen und überhaupt alle Tiere", ("tiere",), {"katze", "tiere"}),
    ("Sie liest viele Bücher, am liebsten Krimis", ("lesen",), {"krimis", "lesen"}),
])
async def test_selbst_genanntes_allgemeines_bleibt(monkeypatch, text, ki, erwartet):
    p = await aus_text(monkeypatch, text, roh=roh(*ki))
    assert set(wuensche(p)) == erwartet


@pytest.mark.parametrize("text", [
    "Sie hat keine Katzen mehr",
    "Sie ist allergisch gegen Katzen",
    "Er war früher Maler und Lackierer",
    "Er experimentiert gern in der Küche",
    "Wir feiern ihren Geburtstag",
    "Er hat eine Katzenallergie",
    "Was ich ihm schenken soll, ist mir ein Rätsel",
    "Er zeichnet sich durch viel Geduld aus",
    "Sie hat Angst vor Hunden",
])
async def test_zufaellige_woerter_werden_kein_wunsch(monkeypatch, text):
    p = await aus_text(monkeypatch, text, roh=roh("kochen"))
    assert set(wuensche(p)) == {"kochen"}


@pytest.mark.parametrize("text, tag", [
    ("Sie ist Journalistin", "journaling"),
    ("Er trägt gern Strickjacken", "stricken"),
    ("Sie trinkt Pflanzenmilch", "pflanzen"),
])
async def test_aehnliche_woerter_werden_kein_stichwort(monkeypatch, text, tag):
    p = await aus_text(monkeypatch, text, roh=roh("fussball"))
    assert tag not in wuensche(p)


async def test_geschenk_zur_geburt_wird_baby(monkeypatch):
    p = await aus_text(monkeypatch, "Ein Geschenk zur Geburt, die beiden sind sehr müde",
                       roh={"wuensche": [{"tag": "wandern"}], "alter": 32})
    assert wuensche(p)["baby"] == 1.5
    assert KINDERSACHEN not in schluessel(p)


async def test_ausgeschlossenes_wird_kein_wunsch(monkeypatch):
    p = await aus_text(monkeypatch, "Sie mag Lego, aber bitte nichts mit Katzen",
                       roh={"ausschluesse": ["wort:katze"], "alter": 40})
    assert "katze" not in wuensche(p)


async def test_beim_aendern_wird_entferntes_nicht_neu_erraten(monkeypatch):
    from app import profil as profil_modul
    p = bereinige_profil(roh("katze", "lesen"))
    monkeypatch.setattr(profil_modul, "frage_json", FakeRoh({"entfernte_wuensche": ["katze"]}))
    neu = await profil_modul.profil_aendern(p, "Bitte die Katzen raus")
    assert set(wuensche(neu)) == {"lesen"}


def test_name_den_es_als_stichwort_gibt_zaehlt_nur_einmal():
    p = bereinige_profil({"wuensche": [{"tag": "harry_potter", "gewicht": 1.5}],
                          "namen": [{"name": "Harry Potter"}], "alter": 9})
    assert wuensche(p) == {"harry_potter": 1.5}
    assert not [s for s in schluessel(p) if s.startswith("hinweis:")]


def test_name_als_stichwort_wird_zum_stichwort():
    p = bereinige_profil({"namen": [{"name": "Nintendo"}, {"name": "Mario Kart"}], "alter": 12})
    assert set(wuensche(p)) == {"nintendo", "name:mario kart"}


def test_auch_beim_aendern_kein_doppelter_name():
    p = wende_aenderung_an(bereinige_profil(roh("lego")), {"neue_namen": [{"name": "LEGO"}]})
    assert set(wuensche(p)) == {"lego"}


def test_ernaehrung_ist_filter_und_kein_interesse():
    p = bereinige_profil({"wuensche": [{"tag": "vegan", "gewicht": 1.5}, {"tag": "laufen"}],
                          "ausschluesse": ["ernaehrung:vegan"], "alter": 28})
    assert set(wuensche(p)) == {"laufen"}
    assert "ernaehrung:vegan" in schluessel(p)


async def test_veganer_im_text_verliert_den_vegan_wunsch(monkeypatch):
    p = await aus_text(monkeypatch, "Er ist Veganer und läuft Marathon", roh=roh("vegan", "laufen"))
    assert set(wuensche(p)) == {"laufen"}


def test_vegan_kochen_ohne_vegan_leben_bleibt_ein_wunsch():
    assert "vegan" in wuensche(bereinige_profil(roh("vegan", "kochen")))
