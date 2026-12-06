"""Legătura dintre backend și atestarea lui Tibi (app/atestare_serviciu.py, app/routers/atestare.py, app/rules/atestare.py).

Tibi cere două funcții (contractul lui):
  status_pentru_telefon(pk) -> (status, identitate) sau None   pk = amprenta cheii telefonului: "x.y" (JWK, base64url)
  verifica_semnatura_telefon(pk, mesaj_bytes, semnatura_b64u) -> bool   aceeași cheie P-256 ca la întâlniri
Se montează doar dacă ATESTARE=1 în .env. Dacă fișierele lui Tibi lipsesc, nu se întâmplă nimic (restul merge la fel).
"""
import json
import os

from app import crypto, db, graf

serviciu = None          # ServiciuAtestare, după monteaza(); îl folosește și app/verificare.py (site-ul demo)


def _telefon_dupa_pk(pk: str):
    for t in db.toate_telefoanele():
        if crypto.amprenta_jwk(json.loads(t["pubkey_jwk"])) == pk:
            return t
    return None


def status_pentru_telefon(pk: str):
    """(status, identitate). Identitatea e cea din motor (reprezentantul grupului), nu id-ul telefonului:
    toate telefoanele aceluiași om primesc același „sub” în atestare, deci un om = un bilet."""
    t = _telefon_dupa_pk(pk)
    if not t:
        return None
    return graf.status_telefon(t, db.toti_verificatii()), db.identitate(t["id"])


def verifica_semnatura_telefon(pk: str, mesaj: bytes, semnatura_b64u: str) -> bool:
    t = _telefon_dupa_pk(pk)
    return bool(t) and crypto.verifica(json.loads(t["pubkey_jwk"]), mesaj, semnatura_b64u)


def activ() -> bool:
    return os.environ.get("ATESTARE", "0") == "1"


def monteaza(app) -> bool:
    """Din app/main.py. Întoarce True dacă rutele lui Tibi (/atestare, /.well-known/esti-uman.json, /verifica) sunt active."""
    global serviciu
    if not activ():
        return False
    try:
        from app.atestare_serviciu import din_mediu
        from app.routers.atestare import construieste_router
    except ImportError as e:
        print("[atestare] fișierele lui Tibi lipsesc (git merge origin/tibi/reguli?):", e)
        return False
    serviciu = din_mediu(status_pentru_telefon, verifica_semnatura_telefon)
    app.include_router(construieste_router(serviciu))
    print("[atestare] activă: /atestare, /.well-known/esti-uman.json, /verifica")
    return True


def emite_pentru_site(status: str, identitate: str, site_id: str, nonce: str, acum: int):
    """Atestarea semnată de registru, după ce omul a acceptat pe telefon. None dacă atestarea nu e activă."""
    if serviciu is None:
        return None
    try:
        from app.rules import atestare as A
        return A.emite(serviciu.cheie, status, identitate, site_id, nonce, serviciu.secret, acum)
    except Exception as e:                         # site-ul merge și fără atestare
        print("[atestare] nu am putut emite:", e)
        return None


def verifica_pentru_site(atestare: str, site_id: str, nonce: str, status_minim: str, acum: int):
    """Ce face un site care verifică singur: semnătura registrului, site-ul, nonce-ul, expirarea, statusul minim.
    Întoarce (valid, motiv, sub). sub = pseudonimul omului pentru acest site (din atestare)."""
    if serviciu is None:
        return False, "ATESTARE_INACTIVA", None
    try:
        from app.rules import atestare as A
        j = A.jwk_public(serviciu.cheie)
        ok, motiv, mesaj = A.verifica(atestare, {j["kid"]: j}, site_id, nonce, int(acum), status_minim)
        return bool(ok), motiv, (mesaj or {}).get("sub")
    except Exception as e:
        return False, f"EROARE: {e}", None
