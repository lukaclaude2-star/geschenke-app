"""Prüft Apples App-Attest-Daten: Kommt die Anfrage aus der echten App auf einem echten Gerät?

Ablauf nach Apple, „Validating apps that connect to your server“. Reine Prüfung ohne Netz und Speicher.
Was nicht passt oder sich nicht lesen lässt, ist `NichtEcht`, nie ein anderer Fehler.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import io
from pathlib import Path

import cbor2
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

# https://www.apple.com/certificateauthority/Apple_App_Attestation_Root_CA.pem
WURZEL = x509.load_pem_x509_certificate(
    (Path(__file__).parent / "apple_app_attest_root.pem").read_bytes())

PRODUKTION = b"appattest" + bytes(7)
NONCE_OID = x509.ObjectIdentifier("1.2.840.113635.100.8.2")
# DER davor: SEQUENCE { [1] { OCTET STRING (32 Bytes) } }
NONCE_VORSPANN = b"\x30\x24\xa1\x22\x04\x20"
KATEGORIE = "apple_validation_category_01"
ERLAUBTE_KATEGORIEN = (2, 4)  # TestFlight, App Store


class NichtEcht(Exception):
    pass


def _verlange(bedingung: bool, grund: str) -> None:
    if not bedingung:
        raise NichtEcht(grund)


def _hash(daten: bytes) -> bytes:
    return hashlib.sha256(daten).digest()


def _gleich(a: bytes, b: bytes) -> bool:
    return hmac.compare_digest(a, b)


def _nonce(auth_data: bytes, aufgabe: str) -> bytes:
    return _hash(auth_data + _hash(aufgabe.encode()))


def pruefe_bestaetigung(objekt: bytes, aufgabe: str, schluessel_id: bytes, app_id: str,
                        wurzel: x509.Certificate | None = None, jetzt: dt.datetime | None = None) -> bytes:
    """Prüft die Bestätigung von `attestKey` und liefert den öffentlichen Schlüssel (X9.62, unkomprimiert)."""
    try:
        return _bestaetigung(objekt, aufgabe, schluessel_id, app_id, wurzel or WURZEL,
                             jetzt or dt.datetime.now(dt.timezone.utc))
    except NichtEcht:
        raise
    except Exception as fehler:  # kaputte Eingaben scheitern in cbor2/cryptography auf viele Arten
        raise NichtEcht("unlesbar") from fehler


def pruefe_signatur(objekt: bytes, aufgabe: str, punkt: bytes, app_id: str) -> None:
    """Prüft die Signatur von `generateAssertion` mit dem bestätigten Schlüssel."""
    try:
        _signatur(objekt, aufgabe, punkt, app_id)
    except NichtEcht:
        raise
    except Exception as fehler:
        raise NichtEcht("unlesbar") from fehler


def _bestaetigung(objekt: bytes, aufgabe: str, schluessel_id: bytes, app_id: str,
                  wurzel: x509.Certificate, jetzt: dt.datetime) -> bytes:
    inhalt = cbor2.loads(objekt)
    _verlange(inhalt["fmt"] == "apple-appattest", "format")
    auth_data = inhalt["authData"]
    kette = inhalt["attStmt"]["x5c"]
    _verlange(isinstance(auth_data, bytes) and isinstance(kette, (list, tuple)) and len(kette) == 2, "aufbau")

    blatt = x509.load_der_x509_certificate(kette[0])
    zwischen = x509.load_der_x509_certificate(kette[1])
    _pruefe_kette(blatt, zwischen, wurzel, jetzt)

    erweiterung = blatt.extensions.get_extension_for_oid(NONCE_OID).value.value
    _verlange(_gleich(erweiterung, NONCE_VORSPANN + _nonce(auth_data, aufgabe)), "nonce")

    schluessel = blatt.public_key()
    _verlange(isinstance(schluessel, ec.EllipticCurvePublicKey)
              and isinstance(schluessel.curve, ec.SECP256R1), "schluesselart")
    punkt = schluessel.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    _verlange(_gleich(_hash(punkt), schluessel_id), "schluessel")

    _verlange(_gleich(auth_data[:32], _hash(app_id.encode())), "app")
    _verlange(int.from_bytes(auth_data[33:37], "big") == 0, "zaehler")
    _verlange(_gleich(auth_data[37:53], PRODUKTION), "umgebung")
    laenge = int.from_bytes(auth_data[53:55], "big")
    _verlange(laenge == 32 and _gleich(auth_data[55:87], schluessel_id), "credential")
    _pruefe_kategorie(auth_data[87:], mit_schluessel=True)
    return punkt


def _pruefe_kette(blatt: x509.Certificate, zwischen: x509.Certificate,
                  wurzel: x509.Certificate, jetzt: dt.datetime) -> None:
    zwischen.verify_directly_issued_by(wurzel)
    blatt.verify_directly_issued_by(zwischen)
    for zertifikat in (blatt, zwischen, wurzel):
        _verlange(zertifikat.not_valid_before_utc <= jetzt <= zertifikat.not_valid_after_utc, "gueltigkeit")
    for aussteller in (zwischen, wurzel):
        _verlange(aussteller.extensions.get_extension_for_class(x509.BasicConstraints).value.ca, "keine ca")


def _signatur(objekt: bytes, aufgabe: str, punkt: bytes, app_id: str) -> None:
    inhalt = cbor2.loads(objekt)
    signatur, auth_data = inhalt["signature"], inhalt["authenticatorData"]
    _verlange(isinstance(signatur, bytes) and isinstance(auth_data, bytes) and len(auth_data) >= 37, "aufbau")
    _verlange(_gleich(auth_data[:32], _hash(app_id.encode())), "app")
    _verlange(int.from_bytes(auth_data[33:37], "big") > 0, "zaehler")
    schluessel = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), punkt)
    schluessel.verify(signatur, _nonce(auth_data, aufgabe), ec.ECDSA(hashes.SHA256()))
    _pruefe_kategorie(auth_data[37:], mit_schluessel=False)


def _pruefe_kategorie(rest: bytes, *, mit_schluessel: bool) -> None:
    """Ab iOS 27 hängt Apple Erweiterungen an (erst der COSE-Schlüssel, dann die Erweiterungen).
    Ältere Geräte schicken keine. Die Daten sind da schon von Apple bzw. dem Gerät bestätigt: Ein
    unbekannter Anhang sperrt deshalb niemanden aus, eine falsche Kategorie schon."""
    strom = io.BytesIO(rest)
    try:
        if mit_schluessel:
            cbor2.CBORDecoder(strom).decode()
        erweiterungen = cbor2.CBORDecoder(strom).decode() if strom.tell() < len(rest) else {}
    except Exception:
        return
    if isinstance(erweiterungen, dict) and KATEGORIE in erweiterungen:
        wert = erweiterungen[KATEGORIE]
        werte = ((int.from_bytes(wert, "big"), int.from_bytes(wert, "little"))
                 if isinstance(wert, bytes) else (wert,))
        _verlange(any(w in ERLAUBTE_KATEGORIEN for w in werte), "kategorie")
