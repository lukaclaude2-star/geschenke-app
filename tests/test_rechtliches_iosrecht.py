"""Sicherheitscheck 02.12.2026: Rechtstexte und App-Texte (REC-02/03/04/06/07, IOS-08/11).

Swift lässt sich unter Windows nicht bauen. Die Prüfungen am Swift-Quelltext sichern nur ab, dass
die Fixes nicht verloren gehen; ob sie kompilieren und laufen, prüft erst der iOS-Build in der CI.
"""

import json
import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
APP = WURZEL / "ios" / "Geschenke"
KERN = WURZEL / "ios" / "GeschenkeCore" / "Sources" / "GeschenkeCore"


def _roh() -> dict:
    return json.loads((WURZEL / "rechtliches" / "rechtliches.json").read_text(encoding="utf-8"))


def _abschnitte(dokument_id: str) -> dict[str, str]:
    dokument = next(d for d in _roh()["dokumente"] if d["id"] == dokument_id)
    return {a["ueberschrift"]: " ".join(a["absaetze"]) for a in dokument["abschnitte"]}


def _swift(datei: Path) -> str:
    return datei.read_text(encoding="utf-8")


def _funktion(quelltext: str, kopf: str) -> str:
    """Rumpf einer Swift-Funktion bis zur passenden schließenden Klammer."""
    start = quelltext.index(kopf)
    tiefe, i = 0, quelltext.index("{", start)
    for j in range(i, len(quelltext)):
        tiefe += {"{": 1, "}": -1}.get(quelltext[j], 0)
        if tiefe == 0:
            return quelltext[i:j + 1]
    raise AssertionError(f"Ende von {kopf} nicht gefunden")


def test_preise_ehrlich_und_ohne_lieferbar_versprechen():
    preise = _abschnitte("nutzung")["Preise"]
    texte = json.dumps(_roh(), ensure_ascii=False)
    assert "regelmäßig aktualisiert" not in texte
    assert "können veraltet sein" in preise
    assert "enthalten die MwSt." in preise and "Versandkosten" in preise
    assert "lieferbar ist, prüft die App nicht" in preise


def test_abschnitt_beschenkte_person():
    abschnitte = _abschnitte("datenschutz")
    text = abschnitte["Angaben über die beschenkte Person"]
    for pflicht in ("Groq", "Art. 6 Abs. 1 lit. f", "Art. 9", "Art. 14 Abs. 5 lit. b"):
        assert pflicht in text, pflicht
    assert "Ausschlüsse" in abschnitte["Was nur auf deinem iPhone liegt"]


def test_produktfotos_nennen_drittland():
    text = _abschnitte("datenschutz")["Produktfotos und Shops"]
    assert "USA" in text and "IP-Adresse" in text
    assert "Content-Delivery-Netze" in text


def test_cloudflare_logs_und_email_kontakt():
    abschnitte = _abschnitte("datenschutz")
    hosting = abschnitte["Hosting bei Render"]
    assert "Cloudflare" in hosting
    assert "7 Tage" in hosting and "https://render.com/docs/logging" in hosting
    assert "Kontakt per E-Mail" in abschnitte
    assert "Art. 6 Abs. 1 lit. f" in abschnitte["Kontakt per E-Mail"]
    speicherdauer = abschnitte["Speicherdauer"]
    for dienst in ("Render", "Cloudflare", "E-Mail", "Zero Data Retention"):
        assert dienst in speicherdauer, dienst


def test_zustimmung_ist_keine_einwilligung_lit_a():
    satz = "keine Einwilligung nach Art. 6 Abs. 1 lit. a"
    assert satz in _abschnitte("datenschutz")["Zustimmung in der App"]
    ansicht = _swift(APP / "KiEinwilligungView.swift")
    assert satz in ansicht
    assert "Art. 6 Abs. 1 lit. b" in ansicht


def test_app_und_erklaerung_nennen_dieselbe_groq_frist():
    # Seit Zero Data Retention (07.12.2026) speichert Groq nichts, beide Texte müssen das sagen.
    assert "noch Groq speichern" in _swift(APP / "KiEinwilligungView.swift")
    groq = _abschnitte("datenschutz")["KI-Dienst Groq"]
    assert "Zero Data Retention" in groq and "30 Tage" not in groq


def test_neuer_zustimmungstext_fragt_erneut():
    treffer = re.search(r"kiEinwilligungVersion = (\d+)", _swift(KERN / "AppDaten.swift"))
    assert treffer and int(treffer.group(1)) >= 2


def test_keine_echte_email_im_repo():
    roh = json.dumps(_roh(), ensure_ascii=False)
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", roh)


def test_alle_daten_loeschen_entfernt_alten_token():
    rumpf = _funktion(_swift(APP / "AppZustand.swift"), "func loescheAlles()")
    assert 'UserDefaults.standard.removeObject(forKey: "token")' in rumpf


def test_nur_https_links_werden_geoeffnet():
    rumpf = _funktion(_swift(KERN / "Modelle.swift"), "public var sichererLink")
    assert '== "https"' in rumpf
    assert '"http"' not in rumpf


def test_detailansicht_zeigt_vollen_preishinweis():
    assert "inkl. MwSt., zzgl. Versand" in _funktion(_swift(KERN / "Modelle.swift"),
                                                     "public var preisHinweis")
    assert "karte.preisHinweis" in _swift(APP / "ProduktDetailView.swift")
