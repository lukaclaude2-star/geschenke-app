"""Prüfung von Apples App-Attest-Daten (Design 2026-12-01, Prüfpunkte 1 bis 8)."""

import hashlib

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.appattest import WURZEL, NichtEcht, pruefe_bestaetigung, pruefe_signatur
from tests.apple_fake import APP_ID, JETZT, TAG, FakeApple, FakeGeraet, _cert

APPLE = FakeApple()


@pytest.fixture
def geraet():
    return FakeGeraet(APPLE)


def pruefe(geraet, objekt, aufgabe="a", schluessel_id=None, app_id=APP_ID, wurzel=None):
    return pruefe_bestaetigung(objekt, aufgabe, schluessel_id or geraet.schluessel_id, app_id,
                               wurzel=wurzel or APPLE.wurzel)


def test_echte_wurzel_ist_apples():
    assert WURZEL.fingerprint(hashes.SHA256()).hex() == (
        "1cb9823ba28ba6ad2d33a006941de2ae4f513ef1d4e831b9f7e0fa7b6242c932")


def test_gueltig_liefert_oeffentlichen_schluessel(geraet):
    assert pruefe(geraet, geraet.bestaetigung("a")) == geraet.punkt


@pytest.mark.parametrize("kategorie", [2, 4])
def test_erlaubte_kategorie_und_fehlende(geraet, kategorie):
    pruefe(geraet, geraet.bestaetigung("a", erweiterungen={"apple_validation_category_01": kategorie}))
    pruefe(geraet, geraet.bestaetigung("a", erweiterungen={"apple_bundle_version_01": "7"}))


@pytest.mark.parametrize("abweichung", [
    {"nonce": b"x" * 32},
    {"zaehler": 1},
    {"aaguid": b"appattestdevelop"},
    {"aaguid": b"appattestsandbox"},
    {"credential": b"y" * 32},
    {"fmt": "packed"},
    {"von": JETZT - 3 * TAG, "bis": JETZT - 2 * TAG},
    {"von": JETZT + TAG, "bis": JETZT + 2 * TAG},
    {"x5c": []},
    {"x5c": [b"kein zertifikat", b"x"]},
    {"x5c": "text"},
    {"erweiterungen": {"apple_validation_category_01": 3}},
    {"erweiterungen": {"apple_validation_category_01": 5}},
    {"erweiterungen": {"apple_validation_category_01": "vier"}},
])
def test_abweichung_wird_abgelehnt(geraet, abweichung):
    with pytest.raises(NichtEcht):
        pruefe(geraet, geraet.bestaetigung("a", **abweichung))


def test_falsche_aufgabe(geraet):
    with pytest.raises(NichtEcht):
        pruefe(geraet, geraet.bestaetigung("a"), aufgabe="b")


def test_falsche_team_id(geraet):
    with pytest.raises(NichtEcht):
        pruefe(geraet, geraet.bestaetigung("a"), app_id="ANDERES.de.luka.geschenke")


def test_falsche_schluessel_id(geraet):
    with pytest.raises(NichtEcht):
        pruefe(geraet, geraet.bestaetigung("a"), schluessel_id=b"z" * 32)


def test_fremde_wurzel(geraet):
    with pytest.raises(NichtEcht):
        pruefe(geraet, geraet.bestaetigung("a"), wurzel=FakeApple().wurzel)


def test_apples_wurzel_lehnt_nachbau_ab(geraet):
    with pytest.raises(NichtEcht):
        pruefe_bestaetigung(geraet.bestaetigung("a"), "a", geraet.schluessel_id, APP_ID)


def test_zwischenzertifikat_ohne_ca_recht(geraet):
    key = ec.generate_private_key(ec.SECP384R1())
    keine_ca = _cert("CA", key, "Wurzel", APPLE.wurzel_key, False)
    with pytest.raises(NichtEcht):
        pruefe(geraet, geraet.bestaetigung("a", ca=(keine_ca, key)))


def test_zwischenzertifikat_abgelaufen(geraet):
    alt = _cert("CA", APPLE.ca_key, "Wurzel", APPLE.wurzel_key, True, None, JETZT - 3 * TAG, JETZT - TAG)
    with pytest.raises(NichtEcht):
        pruefe(geraet, geraet.bestaetigung("a", ca=(alt, APPLE.ca_key)))


MUELL = [b"", b"\xff", b"kein cbor", cbor2.dumps([]), cbor2.dumps({}), cbor2.dumps({"fmt": "apple-appattest"}),
         cbor2.dumps({"fmt": "apple-appattest", "attStmt": 1, "authData": b"x"}),
         cbor2.dumps({"signature": 1, "authenticatorData": "x"}),
         cbor2.dumps({"signature": b"", "authenticatorData": b"kurz"}), b"\x81" * 5000]


@pytest.mark.parametrize("muell", MUELL)
def test_muell_ist_nicht_echt(geraet, muell):
    with pytest.raises(NichtEcht):
        pruefe(geraet, muell)
    with pytest.raises(NichtEcht):
        pruefe_signatur(muell, "a", geraet.punkt, APP_ID)


def test_signatur_gueltig(geraet):
    pruefe_signatur(geraet.signatur("a"), "a", geraet.punkt, APP_ID)
    pruefe_signatur(geraet.signatur("a", erweiterungen={"apple_validation_category_01": 4}), "a", geraet.punkt, APP_ID)


def test_signatur_abgelehnt(geraet):
    faelle = [
        (geraet.signatur("b"), APP_ID),
        (geraet.signatur("a"), "ANDERES.de.luka.geschenke"),
        (geraet.signatur("a", zaehler=0), APP_ID),
        (geraet.signatur("a", key=ec.generate_private_key(ec.SECP256R1())), APP_ID),
        (geraet.signatur("a", erweiterungen={"apple_validation_category_01": 3}), APP_ID),
    ]
    for objekt, app_id in faelle:
        with pytest.raises(NichtEcht):
            pruefe_signatur(objekt, "a", geraet.punkt, app_id)


def test_schluessel_id_ist_hash_des_schluessels(geraet):
    assert hashlib.sha256(geraet.punkt).digest() == geraet.schluessel_id


def test_blatt_von_fremdem_schluessel_signiert(geraet):
    # Gleicher Ausstellername und echtes Zwischenzertifikat, aber mit fremdem Schlüssel unterschrieben.
    fremd = cbor2.loads(geraet.bestaetigung("a", ca=(APPLE.ca, ec.generate_private_key(ec.SECP384R1()))))
    with pytest.raises(NichtEcht):
        pruefe(geraet, cbor2.dumps(fremd))


def test_schluessel_id_passt_nicht_zum_zertifikat(geraet):
    # Schlüssel-ID und credentialId passen zueinander, nur nicht zum bestätigten Schlüssel.
    with pytest.raises(NichtEcht):
        pruefe(geraet, geraet.bestaetigung("a", credential=b"z" * 32), schluessel_id=b"z" * 32)


def test_falsche_schluesselart(geraet):
    geraet.key = ec.generate_private_key(ec.SECP384R1())
    punkt = geraet.key.public_key().public_bytes(serialization.Encoding.X962,
                                                serialization.PublicFormat.UncompressedPoint)
    geraet.schluessel_id = hashlib.sha256(punkt).digest()
    with pytest.raises(NichtEcht):
        pruefe(geraet, geraet.bestaetigung("a"))


def test_kette_mit_drei_zertifikaten(geraet):
    objekt = cbor2.loads(geraet.bestaetigung("a"))
    objekt["attStmt"]["x5c"].append(APPLE.wurzel.public_bytes(serialization.Encoding.DER))
    with pytest.raises(NichtEcht):
        pruefe(geraet, cbor2.dumps(objekt))
