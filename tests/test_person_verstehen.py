import json

import pytest

from app import gegencheck, ideen as ideen_modul
from app.karten import karten_fuer
from app.ki import KiUeberlastet
from app.modelle import KartenAnfrage
from app.profil import bereinige_profil, wende_aenderung_an
from app.ranking import bewerte, ist_ausgeschlossen
from app.vokabular import tag_label
from tests.test_ranking import aus, produkt, profil


def schluessel(p) -> list[str]:
    return [a.schluessel for a in p.ausschluesse]


@pytest.mark.parametrize("roh, erwartet", [
    ({"alter": 9}, {"zielgruppe:unter_16", "zielgruppe:unter_18"}),
    ({"alter": 17}, {"zielgruppe:unter_18"}),
    ({"alter": 18}, set()),
    ({"fuer_kind": True}, {"zielgruppe:unter_16", "zielgruppe:unter_18"}),
    ({}, set()),
])
def test_altersgrenzen(roh, erwartet):
    assert {s for s in schluessel(bereinige_profil(roh)) if "unter" in s} == erwartet


def test_geburtstag_hebt_altersgrenze_auf():
    vorher = bereinige_profil({"alter": 17})
    nachher = wende_aenderung_an(vorher, {"alter": 18, "fuer_kind": False, "hat_kind": False})
    assert "zielgruppe:unter_18" not in schluessel(nachher)


def test_aenderung_ohne_alter_behaelt_grenze():
    vorher = bereinige_profil({"alter": 14})
    nachher = wende_aenderung_an(vorher, {"neue_wuensche": [{"tag": "lesen", "gewicht": 1}], "hat_kind": False})
    assert "zielgruppe:unter_16" in schluessel(nachher)


@pytest.mark.parametrize("titel, themen, verboten", [
    ("Ausbeinmesser", ["angeln"], True),
    ("Zwilling Set", ["kochmesser"], True),
    ("Jagdnicker", ["jagd"], True),
    ("Axtwerfen Leipzig", ["erlebnis"], True),
    ("Uhr mit 40 MM Durchmesser", ["uhren"], False),
    ("Luftdruckmesser", ["fahrrad"], False),
    ("Schwertfarn", ["pflanzen"], False),
    ("Angelrute", ["angeln"], False),
])
def test_keine_klingen_unter_16(titel, themen, verboten):
    assert ist_ausgeschlossen(produkt("a", themen, titel=titel), aus("zielgruppe:unter_16")) is verboten


def test_kein_alkohol_unter_18():
    grenze = aus("zielgruppe:unter_18")
    assert ist_ausgeschlossen(produkt("a", titel="Whisky-Tasting"), grenze)
    assert ist_ausgeschlossen(produkt("a", ["wein"], titel="Riesling"), grenze)
    assert not ist_ausgeschlossen(produkt("a", ["teenager"], titel="Rucksack"), grenze)


@pytest.mark.parametrize("ernaehrung, felder, verboten", [
    ("vegan", dict(titel="Wurst selber machen"), True),
    ("vegan", dict(titel="Sushi-Kurs"), True),
    ("vegan", dict(titel="Pullover", eigenschaften=["tierprodukt"]), True),
    ("vegan", dict(titel="Vegane Wurst selber machen"), False),
    ("vegan", dict(titel="Steak-Kurs und vegane Beilagen"), True),
    ("vegan", dict(titel="Kräutergarten"), False),
    ("vegetarisch", dict(titel="Steak-Messer-Set"), True),
    ("vegetarisch", dict(titel="Käse-Set", eigenschaften=["tierprodukt"]), False),
    ("vegetarisch", dict(titel="Vegetarischer Grillkurs"), False),
    ("vegetarisch", dict(titel="Fleischfressende Pflanze"), False),
    ("glutenfrei", dict(titel="Brotbackkurs"), True),
    ("glutenfrei", dict(titel="Glutenfreie Backmischung"), False),
    ("halal", dict(titel="Schinken-Paket"), True),
    ("halal", dict(titel="Gin-Set"), True),
])
def test_ernaehrung(ernaehrung, felder, verboten):
    assert ist_ausgeschlossen(produkt("a", **felder), aus(f"ernaehrung:{ernaehrung}")) is verboten


def test_ernaehrung_kommt_aus_dem_gespraech():
    p = bereinige_profil({"ausschluesse": ["ernaehrung:vegan", "ernaehrung:quatsch"]})
    assert "ernaehrung:vegan" in schluessel(p) and "ernaehrung:quatsch" not in schluessel(p)


@pytest.mark.parametrize("geschlecht, titel, verboten", [
    ("w", "Herren Jacke", True),
    ("w", "Damen Jacke", False),
    ("m", "Damen Jacke", True),
    ("m", "Jacke für Damen und Herren", False),
    (None, "Damen Jacke", False),
])
def test_kleidung_fuer_das_andere_geschlecht(geschlecht, titel, verboten):
    p = bereinige_profil({"alter": 30, "geschlecht": geschlecht})
    assert ist_ausgeschlossen(produkt("a", ["mode"], titel=titel), p.ausschluesse) is verboten


def test_hinweise_stehen_sichtbar_im_profil():
    p = bereinige_profil({"hinweise": ["wenig Platz", " wenig platz ", 3, "x" * 500]})
    hinweise = [a for a in p.ausschluesse if a.schluessel.startswith("hinweis:")]
    assert len(hinweise) == 2 and "wenig Platz" in hinweise[0].label


def test_hinweise_sprengen_die_grenze_nicht():
    p = bereinige_profil({"ausschluesse": [f"wort:w{i}" for i in range(28)],
                          "hinweise": [f"h{i}" for i in range(9)]})
    assert len(p.ausschluesse) == 30 and "wort:w27" in schluessel(p)


def test_hinweis_per_chat_dazu_und_weg():
    p = wende_aenderung_an(bereinige_profil({"hinweise": ["wenig Platz"]}), {"neue_hinweise": ["ist blind"]})
    assert {"hinweis:wenig Platz", "hinweis:ist blind"} <= set(schluessel(p))
    p = wende_aenderung_an(p, {"entfernte_ausschluesse": ["hinweis:wenig Platz"]})
    assert "hinweis:wenig Platz" not in schluessel(p)


def test_hinweis_filtert_nicht_per_stichwort():
    assert not ist_ausgeschlossen(produkt("a", titel="Platz"), aus("hinweis:wenig Platz"))


def test_name_wird_wunsch_und_bleibt_beim_aendern():
    p = bereinige_profil({"namen": [{"name": "Borussia Dortmund", "gewicht": 1.5}]})
    assert [(w.tag, w.label) for w in p.wuensche] == [("name:borussia dortmund", "Borussia Dortmund")]
    p = wende_aenderung_an(p, {"neue_namen": [{"name": "Taylor Swift"}]})
    assert [w.tag for w in p.wuensche] == ["name:borussia dortmund", "name:taylor swift"]
    assert wende_aenderung_an(p, {"entfernte_wuensche": ["name:taylor swift"]}).wuensche[0].tag.endswith("dortmund")
    assert tag_label("name:taylor swift") == "Taylor Swift"


def test_name_zaehlt_im_titel_als_ganzes_wort():
    person = profil([("name:bvb", 1.5)])
    assert bewerte(produkt("a", ["deko"], titel="Tasse BVB rot"), person) == 1.5
    assert bewerte(produkt("a", ["deko"], titel="Tasse BVBX"), person) == 0
    assert bewerte(produkt("a", ["deko"], beschreibung="passt auch zu BVB"), person) == 0


class FakeKi:
    def __init__(self, antwort):
        self.antwort, self.anfragen = antwort, []

    async def __call__(self, _system, nutzer, **_):
        self.anfragen.append(json.loads(nutzer))
        if isinstance(self.antwort, Exception):
            raise self.antwort
        return self.antwort


@pytest.fixture
def ideen_ki(monkeypatch):
    ki = FakeKi({"ideen": []})
    monkeypatch.setattr(ideen_modul, "frage_json", ki)
    return ki


def pruefer(monkeypatch, antwort) -> FakeKi:
    ki = FakeKi(antwort)
    monkeypatch.setattr(gegencheck, "frage_json", ki)
    return ki


KATALOG = [produkt(f"p{i}") for i in range(12)]


async def titel(hinweise=("hinweis:wenig Platz",), katalog=KATALOG, wuensche=(("garten", 1.0),), anzahl=4):
    anfrage = KartenAnfrage(profil=profil(wuensche, hinweise), gesehen=[], anzahl=anzahl)
    return [k.id for k in (await karten_fuer(katalog, anfrage)).karten]


async def test_gegencheck_sortiert_unpassendes_aus(monkeypatch, ideen_ki):
    ki = pruefer(monkeypatch, {"raus": [0, 2, 99, "x", True]})
    assert await titel() == ["p1", "p3", "p4", "p5"]
    assert ki.anfragen[0]["hinweise"] == ["wenig Platz"]


async def test_ohne_hinweis_kein_ki_aufruf(monkeypatch, ideen_ki):
    ki = pruefer(monkeypatch, {"raus": [0]})
    assert await titel(hinweise=()) == ["p0", "p1", "p2", "p3"] and ki.anfragen == []


@pytest.mark.parametrize("antwort", [KiUeberlastet("voll"), {}, {"raus": "alle"}])
async def test_gegencheck_ausfall_zeigt_trotzdem_karten(monkeypatch, ideen_ki, antwort):
    pruefer(monkeypatch, antwort)
    assert len(await titel()) == 4


async def test_gegencheck_wirft_alles_raus_dann_ideen(monkeypatch, ideen_ki):
    pruefer(monkeypatch, {"raus": list(range(12))})
    assert await titel() == [] and ideen_ki.anfragen


async def test_unbekannter_name_fuehrt_zu_ideen(ideen_ki):
    await titel(hinweise=(), wuensche=(("garten", 1.0), ("name:taylor swift", 1.5)))
    assert ideen_ki.anfragen[0]["schwerpunkt"] == ["Taylor Swift"]


async def test_ohne_wuensche_gibt_es_ideen(ideen_ki):
    await titel(hinweise=(), wuensche=())
    assert ideen_ki.anfragen


def test_name_bringt_den_hinweis_gegen_andere_vereine_mit():
    p = bereinige_profil({"namen": [{"name": "BVB"}]})
    assert any(s.startswith("hinweis:Fan von BVB") for s in schluessel(p))
    p = wende_aenderung_an(p, {"entfernte_wuensche": ["name:bvb"]})
    assert not any("BVB" in s for s in schluessel(p))


def test_kein_klingen_wunsch_unter_16():
    p = bereinige_profil({"alter": 9, "wuensche": [{"tag": "kochmesser"}, {"tag": "angeln"}]})
    assert [w.tag for w in p.wuensche] == ["angeln"]


def test_kein_alkohol_wunsch_unter_18():
    p = bereinige_profil({"alter": 14, "wuensche": [{"tag": "cocktails"}, {"tag": "mode"}]})
    assert [w.tag for w in p.wuensche] == ["mode"]


def test_tierallergie_verbietet_geliebtes_motiv_nicht():
    p = bereinige_profil({"ausschluesse": ["wort:katze", "thema:katze", "farbe:rot"],
                          "tierallergien": [{"tier": "katze", "mag_tier": True}]})
    assert [w.tag for w in p.wuensche] == ["katze"]
    assert "wort:katze" not in schluessel(p) and "thema:katze" not in schluessel(p) and "farbe:rot" in schluessel(p)
    assert any(s.startswith("hinweis:Katze: nur Motive") for s in schluessel(p))


def test_tierallergie_ohne_liebe_laesst_ausschluss_stehen():
    p = bereinige_profil({"ausschluesse": ["wort:katze"], "tierallergien": [{"tier": "katze", "mag_tier": False}]})
    assert "wort:katze" in schluessel(p) and p.wuensche == []


@pytest.mark.parametrize("text, erwartet", [
    ("Meine Schwester ist Veganerin", "ernaehrung:vegan"),
    ("Er ernährt sich vegan", "ernaehrung:vegan"),
    ("Sie ist Vegetarierin", "ernaehrung:vegetarisch"),
    ("Sie hat Zöliakie", "ernaehrung:glutenfrei"),
    ("Er isst halal", "ernaehrung:halal"),
    ("Er ist kein Veganer", None),
    ("Sie ist nicht vegan", None),
    ("Sie kocht gern vegane Gerichte", None),
])
async def test_ernaehrung_haengt_nicht_an_der_ki(monkeypatch, text, erwartet):
    p = await aus_text(monkeypatch, text)
    assert [s for s in schluessel(p) if s.startswith("ernaehrung:")] == ([erwartet] if erwartet else [])


@pytest.mark.parametrize("text, wort", [
    ("hat gerade mit Gitarre angefangen", "Anfänger"),
    ("sitzt im Rollstuhl", "Laufen"),
    ("ihr Mann ist gerade gestorben", "Trauer"),
    ("ist mein Chef", "Intimes"),
    ("mag keinen Schnickschnack", "Nützliches"),
    ("hat wenig Platz", "Platz"),
    ("hat Arthrose", "Fummeliges"),
])
async def test_hinweis_haengt_nicht_an_der_ki(monkeypatch, text, wort):
    p = await aus_text(monkeypatch, text)
    assert any(s.startswith("hinweis:") and wort in s for s in schluessel(p))


async def test_ki_frage_zaehlt_nicht_als_aussage(monkeypatch):
    p = await aus_text(monkeypatch, "nein", frage="Ist sie Veganerin oder sitzt sie im Rollstuhl?")
    assert schluessel(p) == ["zielgruppe:kinder"]


async def aus_text(monkeypatch, text, frage="Für wen?", roh=None):
    from app import profil as profil_modul
    from app.modelle import ChatNachricht
    monkeypatch.setattr(profil_modul, "frage_json", FakeRoh(roh))
    return await profil_modul.profil_aus_gespraech([ChatNachricht(rolle="app", text=frage),
                                                    ChatNachricht(rolle="nutzer", text=text)])


class FakeRoh:
    def __init__(self, roh=None):
        self.roh = roh or {}

    async def __call__(self, *_, **__):
        return self.roh


@pytest.mark.parametrize("titel_", ["Ringewerfen Trinkspiel", "Speed Dating in Leipzig", "Casino-Abend"])
def test_nichts_fuer_erwachsene_unter_18(titel_):
    assert ist_ausgeschlossen(produkt("a", titel=titel_), aus("zielgruppe:unter_18"))


@pytest.mark.parametrize("beschreibung", [
    "The Pawn's Revenge – 3rd Season 2 dramatischer Boys Love Thriller ab 18 – die dritte Season",
    "It Starts From the Inside Yaoi-Einzelband über einen Boss",
    "Eine humorvolle Office-Romance mit viel Erotik und einer Priese Humor!",
    "Erotisches Fotoshooting in Hamburg ab 69,90€",
    "Altersempfehlung: 18+ Jahre. Achtung, nicht geeignet für Kinder",
    "Der Film ist freigegeben ab FSK 18",
    "Ergänze dein sexy Dessous-Set mit diesen Stay-ups!",
])
def test_nichts_fuer_erwachsene_unter_18_laut_beschreibung(beschreibung):
    assert ist_ausgeschlossen(produkt("a", beschreibung=beschreibung), aus("zielgruppe:unter_18"))


@pytest.mark.parametrize("beschreibung", [
    "Das Soundbuch lädt Kinder ab 18 Monaten zum Mitmachen ein",
    "Gewebte Brücken und Teppiche mit Bordüre - ab 18.99 EUR | Gratis-Versand",
    "Adventsleuchter in Handarbeit aus dem Erzgebirge - ab 189.99 EUR",
    "Der Gutschein ist ab 18 € erhältlich",
    "Komplettes Futter für Legehennen ab 18 Wochen",
    "Vorteile: Tackle Porn Versatile Stripper, leichte Spinnrute",
    "Ein Teil des Erlöses geht an eine Stiftung gegen sexuellen Missbrauch",
])
def test_ab_18_monate_und_preise_bleiben_unter_18(beschreibung):
    assert not ist_ausgeschlossen(produkt("a", beschreibung=beschreibung), aus("zielgruppe:unter_18"))


@pytest.mark.parametrize("text", [
    "Sie ist nicht mehr Veganerin",
    "Er ist kein Vegetarier",
    "Er sitzt nicht im Rollstuhl",
    "Sie ist nicht blind",
    "Er mag die Band Blind Guardian",
    "Er hat vor 10 Jahren mit Gitarre angefangen",
    "Er hat keine Arthrose",
])
async def test_verneintes_und_zufaelliges_loest_nichts_aus(monkeypatch, text):
    p = await aus_text(monkeypatch, text)
    assert schluessel(p) == ["zielgruppe:kinder"]


async def test_ernaehrung_gilt_auch_bei_aenderung_per_chat(monkeypatch):
    from app import profil as profil_modul
    p = bereinige_profil({"wuensche": [{"tag": "kochen"}]})
    monkeypatch.setattr(profil_modul, "frage_json", FakeRoh())
    neu = await profil_modul.profil_aendern(p, "Sie ist jetzt Veganerin")
    assert "ernaehrung:vegan" in schluessel(neu)


async def test_klarer_hinweis_ersetzt_den_der_ki(monkeypatch):
    p = await aus_text(monkeypatch, "sitzt im Rollstuhl", roh={"hinweise": ["Rollstuhl: nichts Fummeliges"]})
    assert [s for s in schluessel(p) if s.startswith("hinweis:")] == [
        "hinweis:nichts zum Laufen oder Stehen, kein Fahrrad"]


@pytest.mark.parametrize("text, ort", [
    ("Meine Kollegin wohnt in Hamburg und kocht gern", "Hamburg"),
    ("Sie lebt in Bad Homburg", "Bad Homburg"),
    ("Er wohnt in einer kleinen Wohnung", None),
])
async def test_wohnort_wird_hinweis(monkeypatch, text, ort):
    p = await aus_text(monkeypatch, text)
    orte = [s for s in schluessel(p) if s.startswith("hinweis:Wohnt in")]
    assert orte == ([f"hinweis:Wohnt in {ort}: Kurse und Erlebnisse nur in der Nähe"] if ort else [])


async def test_gegencheck_sieht_die_themen_weil_der_titel_oft_nichts_verraet(monkeypatch):
    from app import gegencheck
    gesehen = []

    async def merke(system, nutzer, **_):
        gesehen.append(nutzer)
        return {"raus": []}

    monkeypatch.setattr(gegencheck, "frage_json", merke)
    await gegencheck.ohne_unpassende([produkt("a", titel="Liv Devote Advanced 0", themen=["fahrrad"])],
                                     aus_profil("hinweis:Rollstuhl"))
    assert "Liv Devote Advanced 0 (fahrrad)" in gesehen[0]


def aus_profil(schluessel_):
    return bereinige_profil({"hinweise": [schluessel_.removeprefix("hinweis:")]})
