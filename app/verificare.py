# „Dovedește că ești om” pentru un site, în loc de CAPTCHA (demo: site-ul fictiv Arena 2080, pe /site).
# Site-ul cere un cod, omul acceptă pe telefon, iar site-ul află doar statusul și un cod anonim.
# Nu află numele, telefonul sau cine l-a garantat. Un om = un bilet, oricâte conturi ar avea.

import hashlib
import hmac
import json
import secrets
import threading
import time

from app import atestare_legatura, clock, crypto, db, graf

CERERE_SECUNDE = 180
STATUS_MINIM = "partial"      # regula site-ului demo (cu MOD_DEMO, „deplin” vine abia după ~140 s de probă)
_lacat = threading.Lock()
_cereri: dict = {}      # cod -> {site, scop, t, stare, status, pseudonim, telefon}
_bilete: dict = {}      # (site, pseudonim) -> {t, telefon, site} (demo: un bilet pe om)


# Eroare cu mesaj pe înțeles, pe care îl arătăm omului.
class Eroare(Exception):
    pass


# Secretul pentru codurile anonime. Îl creăm o singură dată și îl păstrăm.
def _secret() -> bytes:
    s = db.get_meta("secret_verificare")
    if not s:
        s = secrets.token_hex(32)
        db.set_meta("secret_verificare", s)
    return bytes.fromhex(s)


# Codul anonim: același om pe același site primește mereu același cod, pe alt site altul.
def pseudonim(telefon_id: str, site: str) -> str:
    return hmac.new(_secret(), f"{telefon_id}|{site}".encode(), hashlib.sha256).hexdigest()[:12]


# Mesajul exact pe care îl semnează telefonul când răspunde unui site.
def mesaj(cod: str, raspuns: str, site: str) -> bytes:
    return crypto.mesaj_canonic({"cod": cod, "raspuns": raspuns, "site": site})


def cerere(site: str, scop: str, acum: float | None = None, site_id: str = "") -> dict:
    """site = numele afișat pe telefon; site_id = domeniul site-ului, pentru atestarea semnată (Tibi)."""
    acum = time.time() if acum is None else acum
    site, scop = (site or "").strip()[:40], (scop or "").strip()[:80]
    site_id = (site_id or "").strip().lower()[:80]
    if not site:
        raise Eroare("site-ul trebuie să-și spună numele")
    cod = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(6))
    with _lacat:
        for k in [k for k, v in _cereri.items() if acum - v["t"] > CERERE_SECUNDE * 3]:
            del _cereri[k]
        _cereri[cod] = {"site": site, "site_id": site_id, "scop": scop, "t": acum, "stare": "astept", "status": None,
                        "pseudonim": None, "telefon": None, "atestare": None}
    return {"cod": cod, "expira_in": CERERE_SECUNDE}


# Cererea trebuie să existe și să nu fi expirat (3 minute).
def _cerere_valida(cod: str, acum: float) -> dict:
    c = _cereri.get((cod or "").strip().upper())
    if not c:
        raise Eroare("cod de verificare necunoscut")
    if acum - c["t"] > CERERE_SECUNDE:
        raise Eroare("cererea a expirat; cere una nouă de pe site")
    return c


def vezi(cod: str, acum: float | None = None) -> dict:
    """Ce vede omul pe telefon înainte să accepte."""
    acum = time.time() if acum is None else acum
    with _lacat:
        c = _cerere_valida(cod, acum)
        return {"cod": cod.strip().upper(), "site": c["site"], "scop": c["scop"], "stare": c["stare"],
                "afla": ["statusul tău (respins / neidentificat / verificat / verificat complet)", "un cod anonim doar pentru acest site"],
                "nu_afla": ["numele tău", "telefonul tău", "cine te-a garantat", "unde ai fost"]}


# Omul acceptă sau refuză pe telefon, cu semnătura lui. Dacă acceptă, site-ul primește statusul de acum.
def raspunde(cod: str, telefon_id: str, raspuns: str, sig: str, acum: float | None = None) -> dict:
    acum = time.time() if acum is None else acum
    cod = (cod or "").strip().upper()
    if raspuns not in ("da", "nu"):
        raise Eroare("răspunsul e da sau nu")
    t = db.get_telefon(telefon_id)
    if not t:
        raise Eroare("telefon necunoscut")
    with _lacat:
        c = _cerere_valida(cod, acum)
        if c["stare"] != "astept":
            raise Eroare("cererea a primit deja un răspuns")
        if not crypto.verifica(json.loads(t["pubkey_jwk"]), mesaj(cod, raspuns, c["site"]), sig):
            raise Eroare("semnătura nu e validă")
        if raspuns == "nu":
            c.update(stare="refuzat")
        else:
            status = graf.status_telefon(t, db.toti_verificatii())     # statusul de ACUM, nu unul vechi
            ident = db.identitate(telefon_id)                          # omul, nu telefonul (grupuri contopite)
            c.update(stare="acceptat", status=status, pseudonim=pseudonim(ident, c["site"]), telefon=telefon_id)
        site, stare, status, site_id = c["site"], c["stare"], c["status"], c["site_id"]
    if stare == "acceptat" and site_id:
        # registrul semnează o atestare pe care site-ul o verifică singur (cheia publică din /.well-known);
        # pseudonimul devine „sub” din atestare: un singur pseudonim pentru același om pe același site
        at = atestare_legatura.emite_pentru_site(status, db.identitate(telefon_id), site_id, cod, int(acum))
        if at:
            _, _, sub = atestare_legatura.verifica_pentru_site(at, site_id, cod, "gri", int(acum))
            with _lacat:
                c["atestare"] = at
                if sub:
                    c["pseudonim"] = sub
    db.log_decizie("VERIFICARE_SITE_" + ("ACCEPTATA" if stare == "acceptat" else "REFUZATA"), telefon_id,
                   f"{site}: " + (f"status {status}" if stare == "acceptat" else "omul a refuzat"), clock.zi_curenta())
    return {"ok": True, "stare": stare}


def rezultat(cod: str, acum: float | None = None) -> dict:
    """Ce primește site-ul. Fără nume, fără id de telefon."""
    acum = time.time() if acum is None else acum
    with _lacat:
        c = _cereri.get((cod or "").strip().upper())
        if not c:
            raise Eroare("cod de verificare necunoscut")
        if c["stare"] == "astept" and acum - c["t"] > CERERE_SECUNDE:
            return {"stare": "expirat"}
        r = {"stare": c["stare"], "status": c["status"], "pseudonim": c["pseudonim"]}
        if c.get("atestare"):
            r["atestare"] = c["atestare"]
        return r


def cumpara_bilet(cod: str, acum: float | None = None) -> dict:
    """Ca _cumpara, dar păstrează rezultatul la cerere: omul îl vede pe telefon (site-ul arată doar QR-ul)."""
    rez = _cumpara(cod, acum)
    with _lacat:
        c = _cereri.get((cod or "").strip().upper())
        if c and "rezultat" not in c and rez.get("motiv") != "codul a fost deja folosit; cere o verificare nouă":
            c["rezultat"] = {**rez, "atestare": bool(c.get("atestare")), "status": c.get("status"),
                             "pseudonim": rez.get("pseudonim") or c.get("pseudonim")}
    return rez


def rezultat_pentru_telefon(cod: str) -> dict:
    """Ce vede omul pe telefon după ce a acceptat: biletul sau motivul refuzului, plus ce a aflat site-ul."""
    with _lacat:
        c = _cereri.get((cod or "").strip().upper())
        if not c:
            raise Eroare("cod de verificare necunoscut")
        if c["stare"] == "refuzat":
            return {"gata": True, "refuzat": True, "site": c["site"]}
        if "rezultat" not in c:
            return {"gata": False, "site": c["site"]}
        return {"gata": True, "site": c["site"], **c["rezultat"]}


def _cumpara(cod: str, acum: float | None = None) -> dict:
    """Regula site-ului demo (partea de server a site-ului): bilet doar pentru oameni verificați, unul singur pe om.
    Cu atestare: verifică semnătura registrului și statusul minim, numără biletele pe „sub” din atestare.
    Codul cererii e de unică folosință (aceeași atestare nu poate fi prezentată de două ori)."""
    acum = time.time() if acum is None else acum
    r = rezultat(cod, acum)
    cod = cod.strip().upper()
    with _lacat:
        c = _cereri.get(cod)
        if not c or r["stare"] != "acceptat":
            return {"ok": False, "motiv": "verificarea nu a fost acceptată"}
        if c.get("folosit"):
            return {"ok": False, "motiv": "codul a fost deja folosit; cere o verificare nouă"}
        c["folosit"] = True
        site, site_id, at, telefon = c["site"], c["site_id"], c.get("atestare"), c["telefon"]
    pseud = r["pseudonim"]
    if at:
        valid, motiv, sub = atestare_legatura.verifica_pentru_site(at, site_id, cod, STATUS_MINIM, int(acum))
        if not valid:
            return {"ok": False, "motiv": _motiv(r["status"], motiv)}
        pseud = sub or pseud
    elif r["status"] in ("gri", "respins") or (STATUS_MINIM == "deplin" and r["status"] != "deplin"):
        return {"ok": False, "motiv": _motiv(r["status"], "")}
    with _lacat:
        cheie = (site_id or site, pseud)
        if cheie in _bilete:
            return {"ok": False, "motiv": "ai deja un bilet: un om = un bilet", "pseudonim": pseud}
        _bilete[cheie] = {"t": acum, "telefon": telefon, "site": site}
        c["bilet"] = True
    db.log_decizie("BILET_VANDUT", telefon, f"{site}: un bilet pentru un om verificat ({r['status']})", clock.zi_curenta())
    return {"ok": True, "pseudonim": pseud, "status": r["status"]}


# De ce nu putem vinde biletul, spus pe înțeles.
def _motiv(status: str, motiv_atestare: str) -> str:
    if status == "respins":
        return "identitate respinsă de rețea"
    if status == "gri":
        return "încă neidentificat: întâlnește 2 oameni verificați și revino"
    if status == "partial" and STATUS_MINIM == "deplin":
        return "doar verificat: biletul cere verificare completă"
    return f"atestarea nu e validă ({motiv_atestare})"


def aprobari(telefon_id: str, n: int = 5) -> list:
    """„Portofelul” de pe telefon: site-urile care au verificat că e om și biletele primite (ale aceluiași om)."""
    ident = db.identitate(telefon_id)
    with _lacat:
        rez = []
        for c in _cereri.values():
            if c["stare"] == "acceptat" and c["telefon"] and db.identitate(c["telefon"]) == ident:
                rez.append({"site": c["site"], "status": c["status"], "bilet": bool(c.get("bilet")),
                            "ora": time.strftime("%H:%M", time.localtime(c["t"]))})
        bilete = {b["site"] for b in _bilete.values() if b["telefon"] and db.identitate(b["telefon"]) == ident}
    # un rând pe site: biletul (dacă există) are prioritate față de o simplă verificare
    pe_site = {}
    for a in sorted(rez, key=lambda a: (a["bilet"], a["ora"])):
        pe_site[a["site"]] = a
    for site in bilete:
        pe_site.setdefault(site, {"site": site, "status": None, "bilet": True, "ora": ""})["bilet"] = True
    return sorted(pe_site.values(), key=lambda a: a["ora"], reverse=True)[:n]


# Golim cererile și biletele site-ului demo, fără să atingem restul aplicației.
def reseteaza() -> None:
    with _lacat:
        _cereri.clear()
        _bilete.clear()
