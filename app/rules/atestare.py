"""Atestarea semnată: răspunsul „acest cont e al unui om?” pe care un site îl poate verifica singur.

Funcții pure (fără server, fără bază de date): serverul le apelează după ce motorul a dat statusul.

Formatul mesajului (JSON, chei sortate, compact, UTF-8, ca la întâlniri):
    {"emis_la": 1780000000, "expira_la": 1780000300, "kid": "ab12...", "nonce": "...",
     "site": "forum.exemplu.ro", "status": "deplin", "sub": "u_...", "v": 1}
Semnătura: ECDSA P-256 cu SHA-256, formatul brut r||s (64 de octeți), base64url fără padding.
Cheile publice se dau ca JWK (kty EC, crv P-256, x, y, kid), la fel ca cheile telefoanelor.

Ce primește site-ul: doar câmpurile de mai sus. Pseudonimul `sub` e calculat per site (HMAC cu un secret al serverului),
deci același om apare cu alt `sub` pe fiecare site și nu poate fi urmărit între site-uri.
Momentele sunt în secunde de la epoca Unix.
"""
import base64
import hashlib
import hmac
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature

VERSIUNE = 1
VALABIL_IMPLICIT = 300          # secunde
TOLERANTA_CEAS = 60             # secunde: o atestare emisă „în viitor” cu cel mult atât e încă acceptată
NONCE_MAX = 128
STATUSURI = ("respins", "gri", "partial", "deplin")     # în ordinea încrederii, de la cel mai slab la cel mai tare
_CAMPURI = {"emis_la", "expira_la", "kid", "nonce", "site", "status", "sub", "v"}


# ------------------------------------------------------------------ utilitare

def b64u(octeti: bytes) -> str:
    return base64.urlsafe_b64encode(octeti).rstrip(b"=").decode("ascii")


def din_b64u(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def canonic(mesaj: dict) -> bytes:
    return json.dumps(mesaj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def normalizeaza_site(site: str) -> str:
    return str(site).strip().lower()


def status_ok(status: str, minim: str) -> bool:
    """True dacă `status` e cel puțin `minim` (deplin > partial > gri > respins)."""
    return status in STATUSURI and minim in STATUSURI and STATUSURI.index(status) >= STATUSURI.index(minim)


# ------------------------------------------------------------------ chei

def genereaza_cheie():
    return ec.generate_private_key(ec.SECP256R1())


def cheie_din_pem(pem) -> "ec.EllipticCurvePrivateKey":
    if isinstance(pem, str):
        pem = pem.encode("ascii")
    cheie = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(cheie, ec.EllipticCurvePrivateKey) or not isinstance(cheie.curve, ec.SECP256R1):
        raise ValueError("cheia trebuie să fie ECDSA P-256")
    return cheie


def cheie_in_pem(cheie) -> bytes:
    return cheie.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                               serialization.NoEncryption())


def _xy(publica) -> bytes:
    nr = publica.public_numbers()
    return nr.x.to_bytes(32, "big") + nr.y.to_bytes(32, "big")


def kid_din_cheie(cheie) -> str:
    publica = cheie.public_key() if hasattr(cheie, "public_key") else cheie
    return hashlib.sha256(_xy(publica)).hexdigest()[:16]


def jwk_public(cheie) -> dict:
    """JWK-ul cheii publice (primește și cheia privată)."""
    publica = cheie.public_key() if hasattr(cheie, "public_key") else cheie
    xy = _xy(publica)
    return {"kty": "EC", "crv": "P-256", "x": b64u(xy[:32]), "y": b64u(xy[32:]),
            "kid": kid_din_cheie(publica), "use": "sig", "alg": "ES256"}


def _publica_din_jwk(jwk: dict):
    if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise ValueError("JWK nepotrivit")
    x = int.from_bytes(din_b64u(jwk["x"]), "big")
    y = int.from_bytes(din_b64u(jwk["y"]), "big")
    return ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key()


# ------------------------------------------------------------------ pseudonim per site

def pseudonim(secret: bytes, identitate: str, site: str) -> str:
    """Același om, același site -> același `sub`; alt site -> alt `sub`. Fără secret nu se poate recalcula."""
    if not secret:
        raise ValueError("secretul pseudonimelor lipsește")
    mesaj = f"{normalizeaza_site(site)}\n{identitate}".encode("utf-8")
    return "u_" + hmac.new(secret, mesaj, hashlib.sha256).hexdigest()[:32]


# ------------------------------------------------------------------ emitere

def emite(cheie, status: str, identitate: str, site: str, nonce: str, secret: bytes, acum: int,
          valabil: int = VALABIL_IMPLICIT) -> dict:
    """Întoarce {"mesaj": {...}, "semnatura": "..."}; `acum` în secunde (îl dă apelantul, funcția nu citește ceasul)."""
    site = normalizeaza_site(site)
    if status not in STATUSURI:
        raise ValueError(f"status necunoscut: {status}")
    if not site:
        raise ValueError("site lipsă")
    if not isinstance(nonce, str) or not nonce or len(nonce) > NONCE_MAX:
        raise ValueError("nonce invalid")
    if valabil <= 0:
        raise ValueError("valabilitate invalidă")
    mesaj = {"v": VERSIUNE, "kid": kid_din_cheie(cheie), "site": site, "nonce": nonce, "status": status,
             "sub": pseudonim(secret, identitate, site), "emis_la": int(acum), "expira_la": int(acum) + int(valabil)}
    r, s = decode_dss_signature(cheie.sign(canonic(mesaj), ec.ECDSA(hashes.SHA256())))
    return {"mesaj": mesaj, "semnatura": b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}


# ------------------------------------------------------------------ verificare (ce face site-ul)

def verifica(atestare, chei: dict, site: str, nonce: str, acum: int, status_minim: str = "deplin"):
    """Verifică o atestare primită de un site. `chei`: {kid: JWK} (din /.well-known/esti-uman.json).

    Întoarce (ok, motiv, mesaj). `motiv` = "OK" sau unul din: FORMAT, VERSIUNE, KID_NECUNOSCUT, SEMNATURA, SITE, NONCE,
    EXPIRAT, DIN_VIITOR, STATUS_INSUFICIENT. Verificarea semnăturii vine înaintea oricărei decizii din conținut.
    """
    try:
        mesaj = atestare["mesaj"]
        semnatura = din_b64u(atestare["semnatura"])
        if not isinstance(mesaj, dict) or set(mesaj) != _CAMPURI or len(semnatura) != 64:
            return False, "FORMAT", None
        if mesaj["v"] != VERSIUNE:
            return False, "VERSIUNE", None
        jwk = chei.get(mesaj["kid"])
        if jwk is None:
            return False, "KID_NECUNOSCUT", None
        publica = _publica_din_jwk(jwk)
        r, s = int.from_bytes(semnatura[:32], "big"), int.from_bytes(semnatura[32:], "big")
        publica.verify(encode_dss_signature(r, s), canonic(mesaj), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False, "SEMNATURA", None
    except (KeyError, TypeError, ValueError, AttributeError):
        return False, "FORMAT", None
    if mesaj["site"] != normalizeaza_site(site):
        return False, "SITE", mesaj
    if mesaj["nonce"] != nonce:
        return False, "NONCE", mesaj
    if acum >= mesaj["expira_la"]:
        return False, "EXPIRAT", mesaj
    if mesaj["emis_la"] > acum + TOLERANTA_CEAS:
        return False, "DIN_VIITOR", mesaj
    if not status_ok(mesaj["status"], status_minim):
        return False, "STATUS_INSUFICIENT", mesaj
    return True, "OK", mesaj
