"""Was der Kunde ausschließt, wird nie gezeigt (Grundbaustein 3) – auch wenn die KI den Ausschluss
vergisst, falsch schreibt oder nur das Oberstichwort sperrt."""
import pytest

from app.profil import bereinige_profil, wende_aenderung_an
from app.ranking import ist_ausgeschlossen
from tests.test_person_verstehen import FakeRoh, aus_text, schluessel
from tests.test_ranking import aus, produkt


@pytest.mark.parametrize("titel, themen", [
    ("Harry Potter Sweatkleid", ("kleider", "harry_potter")),
    ("Kinder-Schlafanzug Hogwarts", ("pyjamas", "harry_potter")),
    ("Wollsocken", ("socken",)),
    ("Winterjacke", ("winterjacken",)),
    ("Baby Samt-Strampler mit breitem Volantkragen", ("kinder",)),
    ("Overall mit Klappfuß Bäume", ("kinder",)),
])
def test_keine_kleidung_sperrt_alles_zum_anziehen(titel, themen):
    assert ist_ausgeschlossen(produkt("k", themen, titel=titel), aus("thema:mode"))


@pytest.mark.parametrize("titel, themen", [
    ("Silberkette mit Anhänger", ("ketten",)),
    ("Lederhandtasche", ("handtaschen",)),
    ("Armbanduhr", ("uhren",)),
    ("Tamiya Modell Panzer IV 1:35", ("modellbau",)),
    ("Moderne Stehlampe", ("lampen",)),
    ("Body Lotion Lavendel", ("hautpflege",)),
])
def test_keine_kleidung_sperrt_weder_schmuck_noch_modellbau(titel, themen):
    assert not ist_ausgeschlossen(produkt("k", themen, titel=titel), aus("thema:mode"))


def test_englisches_overall_in_der_beschreibung_ist_keine_kleidung():
    tasche = produkt("t", ("angeln",), titel="Abu Garcia Shoulder Bag", beschreibung="Overall size: 30 x 20 cm")
    assert not ist_ausgeschlossen(tasche, aus("thema:mode"))


@pytest.mark.parametrize("ausschluss, titel, themen", [
    ("thema:lesen", "Der Totenleser", ("krimis",)),
    ("thema:beauty", "Gesichtscreme", ("hautpflege",)),
    ("thema:deko", "Stumpenkerze", ("kerzen",)),
])
def test_oberbegriff_sperrt_auch_die_genaueren_stichwoerter(ausschluss, titel, themen):
    assert ist_ausgeschlossen(produkt("o", themen, titel=titel), aus(ausschluss))


def test_dekorative_details_sind_keine_deko():
    hoodie = produkt("h", ("hoodies",), titel="Hoodie", beschreibung="mit dekorativen Garniturdetails")
    assert not ist_ausgeschlossen(hoodie, aus("thema:deko"))


def test_pink_im_titel_ist_rosa():
    assert ist_ausgeschlossen(produkt("p", ("hoodies",), titel="Hoodie pink"), aus("farbe:rosa"))


@pytest.mark.parametrize("titel, beschreibung, ausschluss", [
    ("Digitale Schnitzeljagd", "", "eigenschaft:elektronik"),
    ("Spielset Haushalt", "Funktioniert mit 3 Batterien.", "eigenschaft:elektronik"),
    ("Kokos-Übertopf", "Mit Folieneinsatz.", "eigenschaft:plastik"),
    ("MTB Pedale", "Glasfaserverstärkter Kunststoff.", "eigenschaft:plastik"),
    ("Bastlermeißel 6 mm", "", "zielgruppe:unter_16"),
])
def test_rutscht_trotz_sperre_nicht_durch(titel, beschreibung, ausschluss):
    assert ist_ausgeschlossen(produkt("r", titel=titel, beschreibung=beschreibung), aus(ausschluss))


@pytest.mark.parametrize("titel, beschreibung, ausschluss", [
    ("Holzkreisel", "Ganz ohne Batterien.", "eigenschaft:elektronik"),
    ("Bambus-Zahnbürste", "Plastikfrei verpackt.", "eigenschaft:plastik"),
    ("Brotdose aus Edelstahl", "Ohne Plastik.", "eigenschaft:plastik"),
    ("Rund um den Müll", "Tipps zum Plastiksparen.", "eigenschaft:plastik"),
])
def test_ohne_strom_und_ohne_plastik_bleibt(titel, beschreibung, ausschluss):
    assert not ist_ausgeschlossen(produkt("r", titel=titel, beschreibung=beschreibung), aus(ausschluss))


@pytest.mark.parametrize("text, erwartet", [
    ("Er liest nicht, also bitte keine Bücher", {"thema:lesen"}),
    ("Keine Gutscheine und keine Erlebnisse", {"thema:erlebnis"}),
    ("Sie will keine Deko mehr", {"thema:deko"}),
    ("Sie mag Harry Potter, aber keine Kleidung", {"thema:mode"}),
    ("Bitte nichts zum Anziehen", {"thema:mode"}),
    ("Ein Baby, aber keine Babykleidung", {"thema:mode"}),
    ("Keine Trikots", {"wort:trikot"}),
    ("Kein Parfüm, keine Kosmetik – sie hat eine Allergie", {"thema:parfum", "eigenschaft:duft", "thema:beauty"}),
    ("Nichts mit Bildschirm, kein Elektronikspielzeug", {"eigenschaft:elektronik"}),
    ("Bitte keine Tassen, davon hat sie genug", {"wort:tasse"}),
    ("Sie hasst Pink", {"farbe:rosa"}),
    ("Keine Kuscheltiere", {"thema:kuscheltiere"}),
    ("Nichts Süßes, er hat Diabetes", {"eigenschaft:suessigkeiten"}),
    ("Sie trägt keinen Schmuck", {"thema:schmuck"}),
    # Das erste „keine“ verneint nicht das zweite (Profiltest P19).
    ("Keine Bücher und keine Kuscheltiere", {"thema:lesen", "thema:kuscheltiere"}),
    ("Bitte keinen Schmuck und keine Tassen", {"thema:schmuck", "wort:tasse"}),
])
async def test_klare_absage_wird_sperre(monkeypatch, text, erwartet):
    p = await aus_text(monkeypatch, text)
    assert set(schluessel(p)) - {"zielgruppe:kinder"} == erwartet


@pytest.mark.parametrize("text", [
    "Er liest gern Bücher",
    "Sie hat keine Ahnung von Mode, mag aber Kleider",
    "Sie mag kein Grün, aber Pink",
    "Kein Problem, sie liebt Kuscheltiere",
    "Er hat keinen Diabetes",
])
async def test_zufaellige_woerter_sperren_nichts(monkeypatch, text):
    p = await aus_text(monkeypatch, text)
    assert schluessel(p) == ["zielgruppe:kinder"]


async def test_keine_trikots_sperren_nicht_alle_fanartikel(monkeypatch):
    p = await aus_text(monkeypatch, "BVB-Fan, aber nichts zum Anziehen, keine Trikots",
                       roh={"ausschluesse": ["thema:fanartikel"]})
    assert "thema:fanartikel" not in schluessel(p)
    assert {"thema:mode", "wort:trikot"} <= set(schluessel(p))


async def test_genannte_fanartikel_bleiben_gesperrt(monkeypatch):
    p = await aus_text(monkeypatch, "Keine Trikots und keine Fanartikel",
                       roh={"ausschluesse": ["thema:fanartikel"]})
    assert "thema:fanartikel" in schluessel(p)


async def test_frueher_gesperrte_fanartikel_bleiben_beim_aendern(monkeypatch):
    from app import profil as profil_modul
    p = bereinige_profil({"ausschluesse": ["thema:fanartikel"], "alter": 40})
    monkeypatch.setattr(profil_modul, "frage_json", FakeRoh())
    neu = await profil_modul.profil_aendern(p, "Und bitte auch keine Trikots")
    assert {"thema:fanartikel", "wort:trikot"} <= set(schluessel(neu))


@pytest.mark.parametrize("roh, erwartet", [
    ("thema:kosmetik", "thema:beauty"),
    ("thema:buecher", "thema:lesen"),
    ("thema:gutscheine", "thema:erlebnis"),
    ("thema:tassen", "wort:tasse"),
    ("thema:kleidung", "thema:mode"),
    ("thema:suessigkeiten", "eigenschaft:suessigkeiten"),
    ("thema:elektronik", "eigenschaft:elektronik"),
    ("farbe:pink", "farbe:rosa"),
])
def test_ungueltiger_schluessel_der_ki_wird_umgebogen(roh, erwartet):
    assert erwartet in schluessel(bereinige_profil({"ausschluesse": [roh], "alter": 40}))


@pytest.mark.parametrize("hinweis, bleibt", [
    ("mag Buntstifte und Wachsmaler", False),
    ("geht oft ins Stadion", False),
    ("Fan von Heino", False),
    ("liest gern Krimis", False),
    ("bastelt mit papier pappe holz", False),
    ("zwei kleine Kinder 3 und 5", False),
    ("freut sich über Besuch von den Urenkeln", False),
    ("nichts für Kinder", True),
    ("hat schon eine PS5", True),
    ("hört schlecht", True),
    ("geht nicht mehr gern raus", True),
    ("wenig Platz: nichts Großes", True),
    ("Rollstuhl", True),
    ("kleine Wohnung", True),
])
def test_nur_einschraenkungen_werden_hinweis(hinweis, bleibt):
    p = bereinige_profil({"hinweise": [hinweis]})
    assert (f"hinweis:{hinweis}" in schluessel(p)) is bleibt


def test_vorliebe_wird_auch_beim_aendern_kein_hinweis():
    p = wende_aenderung_an(bereinige_profil({}), {"neue_hinweise": ["mag Buntstifte", "ist blind"]})
    assert [s for s in schluessel(p) if s.startswith("hinweis:")] == ["hinweis:ist blind"]


@pytest.mark.parametrize("muster, anfang", [
    (r"(?<!ohne )akku", "akku"),
    (r"digital(?!druck)", "digital"),
    (r"lik[öo]r", "lik"),
    (r"wi-?fi", "wi"),
    (r"usb\b", "usb"),
])
def test_vorfilter_nimmt_nur_den_festen_wortanfang(muster, anfang):
    from app.ranking import fester_anfang
    assert fester_anfang(muster) == anfang


def test_elektronik_und_plastik_haben_einen_vorfilter():
    # Ohne Vorfilter läuft die Regex über jede Beschreibung im Katalog (Profiltest: P08 0,3 s → 0,8 s).
    from app.ranking import _staemme
    assert _staemme("eigenschaft", "elektronik") and _staemme("eigenschaft", "plastik")


def test_vorfilter_elektronik_laesst_gewoehnliche_saetze_aus():
    # „wi“ aus „wi-?fi“ steht in fast jedem Satz – dann läuft die Regex doch über alles.
    from app.ranking import _staemme
    assert not any(s in "wir wissen nicht, wie es wird" for s in _staemme("eigenschaft", "elektronik"))
