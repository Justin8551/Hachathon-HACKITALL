"""Criptografia: mesajul canonic, verificarea semnăturilor ECDSA P-256 și tokenul de buletin.

Semnăturile vin din Web Crypto (browser) în format RAW: r||s, 64 de bytes, codat base64url.
Biblioteca `cryptography` vrea DER, deci convertim înainte de verificare.
"""
import base64
import json
import os
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import (decode_dss_signature,
                                                             encode_dss_signature)

from app import config


# ---------- base64url ----------

def b64u_enc(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def b64u_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ---------- mesajul canonic (contractul 6) ----------

def mesaj_canonic(d: dict) -> bytes:
    """JSON cu cheile sortate, fără spații, UTF-8. Telefonul și serverul trebuie să producă exact aceiași bytes."""
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


# ---------- chei publice JWK ----------

def cheie_din_jwk(jwk: dict) -> ec.EllipticCurvePublicKey:
    if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise ValueError("cheia trebuie să fie EC P-256")
    x = int.from_bytes(b64u_dec(jwk["x"]), "big")
    y = int.from_bytes(b64u_dec(jwk["y"]), "big")
    return ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key()


def jwk_din_cheie(pub: ec.EllipticCurvePublicKey) -> dict:
    n = pub.public_numbers()
    return {"kty": "EC", "crv": "P-256",
            "x": b64u_enc(n.x.to_bytes(32, "big")),
            "y": b64u_enc(n.y.to_bytes(32, "big"))}


def amprenta_jwk(jwk: dict) -> str:
    """Forma canonică a unei chei publice, ca să o putem compara și pune în mesaj."""
    return f'{jwk["x"]}.{jwk["y"]}'


# ---------- semnături raw <-> DER ----------

def raw_in_der(sig_raw: bytes) -> bytes:
    if len(sig_raw) != 64:
        raise ValueError("semnătura raw trebuie să aibă 64 de bytes")
    return encode_dss_signature(int.from_bytes(sig_raw[:32], "big"), int.from_bytes(sig_raw[32:], "big"))


def der_in_raw(sig_der: bytes) -> bytes:
    r, s = decode_dss_signature(sig_der)
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def verifica(pubkey_jwk: dict, mesaj: bytes, sig_b64u: str) -> bool:
    """True doar dacă semnătura e validă. Orice format greșit dă False, nu excepție."""
    try:
        cheie = cheie_din_jwk(pubkey_jwk)
        cheie.verify(raw_in_der(b64u_dec(sig_b64u)), mesaj, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, KeyError, TypeError):
        return False


def semneaza(priv: ec.EllipticCurvePrivateKey, mesaj: bytes) -> str:
    """Semnează ca browserul (raw, base64url). Folosit de teste și de scripturile de atac."""
    return b64u_enc(der_in_raw(priv.sign(mesaj, ec.ECDSA(hashes.SHA256()))))


def cheie_noua() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


# ---------- cheia „stat” și tokenul de buletin (R2, SIMULAT) ----------

def _cheie_stat() -> ec.EllipticCurvePrivateKey:
    cale = config.stat_key_path()
    if not os.path.exists(cale):
        os.makedirs(os.path.dirname(cale) or ".", exist_ok=True)
        priv = cheie_noua()
        with open(cale, "wb") as f:
            f.write(priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
        return priv
    with open(cale, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def emite_token_buletin(telefon_id: str) -> str:
    """Simulează buletinul: „statul” semnează {telefon, emis}. În realitate ar fi cipul CEI citit prin NFC."""
    corp = mesaj_canonic({"telefon": telefon_id, "emis": int(time.time()), "tip": "buletin_simulat"})
    return b64u_enc(corp) + "." + semneaza(_cheie_stat(), corp)


def verifica_token_buletin(token: str, telefon_id: str) -> bool:
    try:
        corp_b64, sig = token.split(".")
        corp = b64u_dec(corp_b64)
        if json.loads(corp)["telefon"] != telefon_id:
            return False
        return verifica(jwk_din_cheie(_cheie_stat().public_key()), corp, sig)
    except (ValueError, KeyError):
        return False
