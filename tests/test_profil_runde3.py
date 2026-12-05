"""REC-03: Diagnose oder Religion fliegt samt Satz aus der Zusammenfassung, Ausschlüsse bleiben.
Budget aus KI-JSON nur als endliche Zahl im erlaubten Bereich."""

import math

import pytest

from app.modelle import MAX_BUDGET, Ausschluss, Profil
from app.profil import MAX_ZUSAMMENFASSUNG, bereinige_profil, positive_zahl, wende_aenderung_an

ALT = Profil(zusammenfassung="Meine Mutter, 60. Sie ist Christin.", wuensche=[],
             ausschluesse=[Ausschluss(schluessel="hinweis:Diabetes: kein Zucker", label="x"),
                           Ausschluss(schluessel="hinweis:sitzt im Rollstuhl", label="x"),
                           Ausschluss(schluessel="wort:nuss", label="x")],
             budget_max=None)


def test_heikler_satz_fliegt_aus_der_zusammenfassung():
    p = bereinige_profil({
        "zusammenfassung": "Meine Mutter, 60, gärtnert gern. Sie hat Diabetes! Ist sie Muslimin? Liest viel.",
        "ausschluesse": ["wort:zucker"], "hinweise": ["sitzt im Rollstuhl", "Diabetes: kein Zucker"]})
    assert p.zusammenfassung == "Meine Mutter, 60, gärtnert gern. Liest viel."
    schluessel = [a.schluessel for a in p.ausschluesse]
    assert "wort:zucker" in schluessel and "hinweis:sitzt im Rollstuhl" in schluessel
    assert "hinweis:Diabetes: kein Zucker" in schluessel  # _ohne_diagnose kürzt erst in _aus_text


def test_erst_filtern_dann_kuerzen():
    """Gekürzt zuerst, würde aus „krank“ am Schnitt „kran“ und rutschte durch."""
    lang = "Oma " * 73 + "ist krank. Mag Tee."
    p = bereinige_profil({"zusammenfassung": lang})
    assert "kran" not in p.zusammenfassung and len(p.zusammenfassung) <= MAX_ZUSAMMENFASSUNG


def test_aenderung_filtert_neue_zusammenfassung_und_behaelt_ausschluesse():
    neu = wende_aenderung_an(ALT, {"zusammenfassung": "Meine Mutter, 61. Sie ist jetzt Buddhistin."})
    assert neu.zusammenfassung == "Meine Mutter, 61."
    assert [a.schluessel for a in neu.ausschluesse] == [a.schluessel for a in ALT.ausschluesse]


@pytest.mark.parametrize("roh", [{}, {"zusammenfassung": "Sie ist evangelisch."}])
def test_rueckfall_auf_alte_zusammenfassung_wird_auch_gefiltert(roh):
    assert wende_aenderung_an(ALT, roh).zusammenfassung == "Meine Mutter, 60."


@pytest.mark.parametrize("wert", [True, False, "50", None, [50], 0, -5, -0.0, math.inf, -math.inf, math.nan,
                                  MAX_BUDGET + 0.01, 10**400])
def test_ungueltiges_budget_wird_none(wert):
    assert positive_zahl(wert) is None


@pytest.mark.parametrize("wert, erwartet", [(50, 50.0), (0.5, 0.5), (MAX_BUDGET, float(MAX_BUDGET))])
def test_gueltiges_budget_bleibt(wert, erwartet):
    assert positive_zahl(wert) == erwartet


def test_zu_grosses_budget_der_ki_sprengt_das_profil_nicht():
    """Vorher: Profil(le=MAX_BUDGET) warf einen ValidationError, die Anfrage scheiterte."""
    assert bereinige_profil({"budget_max": 250_000, "budget_min": math.inf}).budget_max is None
    assert wende_aenderung_an(ALT, {"budget_max": 1e300}).budget_max is None
