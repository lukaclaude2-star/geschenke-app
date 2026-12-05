"""Baut Apple-Bestätigungen mit eigener Zertifikatskette nach (echte gibt es nur vom iPhone)."""

import base64
import datetime as dt
import hashlib

import cbor2
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

APP_ID = "TEAM123456.de.luka.geschenke"
JETZT = dt.datetime.now(dt.UTC)
TAG = dt.timedelta(days=1)
PRODUKTION = b"appattest" + bytes(7)
NONCE_OID = x509.ObjectIdentifier("1.2.840.113635.100.8.2")


def _cert(name, key, aussteller, aussteller_key, ca, erweiterung=None, von=JETZT - TAG, bis=JETZT + TAG):
    b = (x509.CertificateBuilder()
         .subject_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)]))
         .issuer_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, aussteller)]))
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(von).not_valid_after(bis)
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    if erweiterung is not None:
        b = b.add_extension(x509.UnrecognizedExtension(NONCE_OID, erweiterung), critical=False)
    return b.sign(aussteller_key, hashes.SHA256())


class FakeApple:
    def __init__(self):
        self.wurzel_key = ec.generate_private_key(ec.SECP384R1())
        self.wurzel = _cert("Wurzel", self.wurzel_key, "Wurzel", self.wurzel_key, True)
        self.ca_key = ec.generate_private_key(ec.SECP384R1())
        self.ca = _cert("CA", self.ca_key, "Wurzel", self.wurzel_key, True)


class FakeGeraet:
    def __init__(self, apple: FakeApple, app_id: str = APP_ID):
        self.apple, self.app_id = apple, app_id
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.punkt = self.key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        self.schluessel_id = hashlib.sha256(self.punkt).digest()
        self.zaehler = 0

    @property
    def id_text(self) -> str:
        return base64.b64encode(self.schluessel_id).decode()

    def auth_data(self, zaehler=0, aaguid=PRODUKTION, credential=None, erweiterungen=None) -> bytes:
        credential = self.schluessel_id if credential is None else credential
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: self.punkt[1:33], -3: self.punkt[33:]})
        rest = b"" if erweiterungen is None else cbor2.dumps(erweiterungen)
        return (hashlib.sha256(self.app_id.encode()).digest() + b"\x40" + zaehler.to_bytes(4, "big")
                + aaguid + len(credential).to_bytes(2, "big") + credential + cose + rest)

    def bestaetigung(self, aufgabe: str, *, nonce=None, ca=None, von=JETZT - TAG, bis=JETZT + TAG,
                     fmt="apple-appattest", x5c=None, **auth) -> bytes:
        daten = self.auth_data(**auth)
        if nonce is None:
            nonce = hashlib.sha256(daten + hashlib.sha256(aufgabe.encode()).digest()).digest()
        ca = ca or (self.apple.ca, self.apple.ca_key)
        blatt = _cert("Blatt", self.key, "CA", ca[1], False, b"\x30\x24\xa1\x22\x04\x20" + nonce, von, bis)
        der = serialization.Encoding.DER
        kette = [blatt.public_bytes(der), ca[0].public_bytes(der)] if x5c is None else x5c
        return cbor2.dumps({"fmt": fmt, "attStmt": {"x5c": kette, "receipt": b"beleg"}, "authData": daten})

    def signatur(self, aufgabe: str, *, zaehler=None, erweiterungen=None, key=None) -> bytes:
        if zaehler is None:
            self.zaehler += 1
            zaehler = self.zaehler
        daten = hashlib.sha256(self.app_id.encode()).digest() + b"\x40" + zaehler.to_bytes(4, "big")
        if erweiterungen is not None:
            daten += cbor2.dumps(erweiterungen)
        nonce = hashlib.sha256(daten + hashlib.sha256(aufgabe.encode()).digest()).digest()
        sig = (key or self.key).sign(nonce, ec.ECDSA(hashes.SHA256()))
        return cbor2.dumps({"signature": sig, "authenticatorData": daten})
