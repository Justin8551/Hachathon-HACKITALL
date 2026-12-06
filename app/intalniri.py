# Înscrierea și întâlnirile. O întâlnire contează doar dacă o semnează AMBELE telefoane,
# fiecare cu cheia lui secretă, care nu iese niciodată din telefon.

import json
import secrets
import time

from app import clock, crypto, db, nas, provocare, verificare

SESIUNE_SECUNDE = 90          # QR-ul e valabil 90 s (timp pentru scanare și confirmare)
TIMP_MIN_INSCRIERE_MS = 1500  # poarta captcha: un formular completat sub 1,5 s e suspect

COD_ACCEPTAT = "INTALNIRE_ACCEPTATA"
COD_RESPINS = "INTALNIRE_RESPINSA_SEMNATURA"


class Eroare(Exception):
    """Cerere invalidă; mesajul e cel arătat utilizatorului."""


# Ora curentă; în teste o putem da noi, ca să nu depindem de ceas.
def _acum(acum):
    return time.time() if acum is None else acum


# Cheia publică a telefonului, din baza de date.
def _jwk(telefon_id: str) -> dict:
    t = db.get_telefon(telefon_id)
    if not t:
        raise Eroare("telefon necunoscut")
    return json.loads(t["pubkey_jwk"])


# Amprenta scurtă a cheii ("x.y"); o folosim ca să știm cine a semnat.
def amprenta(telefon_id: str) -> str:
    return crypto.amprenta_jwk(_jwk(telefon_id))


# Mesajul semnat de ambele telefoane: aceleași câmpuri, în aceeași ordine, pe ambele părți.
def mesaj(session_id: str, nonce: str, pk_a: str, pk_b: str, ts: str) -> bytes:
    return crypto.mesaj_canonic({"nonce": nonce, "pk_a": pk_a, "pk_b": pk_b,
                                 "session_id": session_id, "ts": ts})


# Respingem întâlnirea, o notăm ca respinsă (apare cu roșu în graf) și oprim aici.
def _respinge(a, b, motiv: str) -> None:
    zi = clock.zi_curenta()
    db.adauga_intalnire_respinsa(a, b, zi, motiv)
    db.log_decizie(COD_RESPINS, a or "?", f"{a} -> {b}: {motiv}", zi)
    raise Eroare(motiv)


COD_BLOCAT = "INTALNIRE_BLOCATA_RESPINS"
MESAJ_RESPINS = "acest telefon a fost respins (a doua identitate a aceluiași om); nu mai poate face întâlniri"


def e_respins(telefon_id: str) -> bool:
    """Un telefon respins (provocare picată, contopit etc.) nu mai poate face întâlniri; rădăcinile nu sunt niciodată."""
    t = db.get_telefon(telefon_id)
    if not t or t["radacina"]:
        return False
    v = db.get_verificat(telefon_id)
    return bool(v and v["nivel"] == "respins")


# Un telefon respins nu mai are voie la întâlniri; dacă încearcă, îl oprim și notăm.
def verifica_nu_e_respins(telefon_id: str, celalalt: str | None = None) -> None:
    if e_respins(telefon_id):
        zi = clock.zi_curenta()
        if celalalt:
            db.adauga_intalnire_respinsa(telefon_id, celalalt, zi, "telefon respins")
        db.log_decizie(COD_BLOCAT, telefon_id, f"{telefon_id} a încercat o întâlnire" +
                       (f" cu {celalalt}" if celalalt else "") + ", dar e respins", zi)
        raise Eroare(MESAJ_RESPINS)


# ---------- înscriere ----------

def inscriere(pubkey_jwk: dict, label: str, buletin: bool,
              capcana: str = "", durata_ms: int = 10_000) -> dict:
    """Creează telefonul. Poarta captcha (subțire): câmpul-capcană trebuie gol, iar formularul nu poate fi trimis instant."""
    if capcana:
        db.log_decizie("HONEYPOT_FILLED", label or "?", "câmpul ascuns a fost completat", clock.zi_curenta())
        raise Eroare("înscriere respinsă")
    if durata_ms < TIMP_MIN_INSCRIERE_MS:
        db.log_decizie("TOO_FAST", label or "?", f"formular completat în {durata_ms} ms", clock.zi_curenta())
        raise Eroare("înscriere respinsă, încearcă din nou")
    try:
        crypto.cheie_din_jwk(pubkey_jwk)
    except (ValueError, KeyError, TypeError):
        raise Eroare("cheie publică invalidă")
    jwk = {"kty": "EC", "crv": "P-256", "x": pubkey_jwk["x"], "y": pubkey_jwk["y"]}
    label = (label or "").strip()[:24] or "anonim"
    telefon_id = "d_" + secrets.token_hex(4)
    zi = clock.zi_curenta()
    db.adauga_telefon(telefon_id, jwk, label, buletin, zi)
    raspuns = {"telefon_id": telefon_id}
    if buletin:
        raspuns["token_buletin"] = crypto.emite_token_buletin(telefon_id)   # R2, SIMULAT
    db.log_decizie("INSCRIERE", telefon_id, f"{label}, buletin={'da' if buletin else 'nu (naș)'}", zi)
    return raspuns


# ---------- întâlnirea ----------

# Telefonul A pornește întâlnirea: primește un cod scurt pentru QR și ce trebuie semnat.
def start(telefon_id: str, acum: float | None = None) -> dict:
    pk_a = amprenta(telefon_id)
    verifica_nu_e_respins(telefon_id)
    # Cod scurt (8 caractere, fără litere ușor de confundat): QR rar, ușor de scanat și de tastat de mână.
    session_id = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(8))
    nonce = secrets.token_urlsafe(12)
    db.adauga_sesiune(session_id, telefon_id, nonce, _acum(acum))
    return {"session_id": session_id, "nonce": nonce, "pk_a": pk_a, "expira_in": SESIUNE_SECUNDE}


# Sesiunea trebuie să existe și să nu fi expirat.
def _sesiune_valida(session_id: str, acum) -> dict:
    s = db.get_sesiune(session_id)
    if not s:
        raise Eroare("sesiune necunoscută")
    if _acum(acum) - s["ts"] > SESIUNE_SECUNDE:
        _respinge(s["a"], s["b"], "sesiune expirată")
    return s


# Telefonul B intră și semnează. Verificăm semnătura lui înainte de orice altceva.
def alatura(session_id: str, telefon_id_b: str, ts: str, sig_b: str, acum: float | None = None) -> dict:
    s = _sesiune_valida(session_id, acum)
    if s["stare"] != "astept":
        _respinge(s["a"], telefon_id_b, "sesiunea a fost deja folosită")
    if telefon_id_b == s["a"]:
        _respinge(s["a"], telefon_id_b, "un telefon nu se poate întâlni cu el însuși")
    verifica_nu_e_respins(telefon_id_b, s["a"])
    verifica_nu_e_respins(s["a"], telefon_id_b)
    m = mesaj(session_id, s["nonce"], amprenta(s["a"]), amprenta(telefon_id_b), ts)
    if not crypto.verifica(_jwk(telefon_id_b), m, sig_b):
        _respinge(s["a"], telefon_id_b, "semnătura lui B nu e validă")
    db.actualizeaza_sesiune(session_id, b=telefon_id_b, ts_mesaj=ts, sig_b=sig_b, stare="semnat_b")
    return {"ok": True, "stare": "semnat_b"}


def info_sesiune(session_id: str, acum: float | None = None) -> dict:
    """Ce află B după ce scanează codul scurt: nonce-ul și cheia lui A. Doar cât timp sesiunea așteaptă."""
    s = db.get_sesiune(session_id.strip().upper())
    if not s or s["stare"] != "astept" or _acum(acum) - s["ts"] > SESIUNE_SECUNDE:
        raise Eroare("cod invalid sau expirat; cere un QR nou")
    return {"session_id": s["session_id"], "nonce": s["nonce"], "pk_a": amprenta(s["a"]),
            "label_a": db.get_telefon(s["a"])["label"]}


# A întreabă dacă a semnat B; dacă da, află ce trebuie să semneze și el.
def stare_sesiune(session_id: str) -> dict:
    s = db.get_sesiune(session_id)
    if not s:
        raise Eroare("sesiune necunoscută")
    r = {"stare": s["stare"]}
    if s["b"]:
        t = db.get_telefon(s["b"])
        r.update({"pk_b": amprenta(s["b"]), "ts": s["ts_mesaj"], "label_b": t["label"]})
    return r


# A semnează și el. Abia acum, cu ambele semnături verificate, întâlnirea e acceptată.
def confirma(session_id: str, sig_a: str, acum: float | None = None) -> dict:
    s = _sesiune_valida(session_id, acum)
    if s["stare"] != "semnat_b":
        _respinge(s["a"], s["b"], "nu există o semnătură a lui B de confirmat")
    verifica_nu_e_respins(s["a"], s["b"])          # poate a picat o provocare între timp
    verifica_nu_e_respins(s["b"], s["a"])
    m = mesaj(session_id, s["nonce"], amprenta(s["a"]), amprenta(s["b"]), s["ts_mesaj"])
    if not crypto.verifica(_jwk(s["a"]), m, sig_a):
        _respinge(s["a"], s["b"], "semnătura lui A nu e validă")
    zi, ora = clock.zi_curenta(), clock.ora_curenta()
    db.adauga_intalnire(s["a"], s["b"], zi, ora, session_id, sig_a, s["sig_b"], s["nonce"])
    db.actualizeaza_sesiune(session_id, stare="acceptat")
    db.log_decizie(COD_ACCEPTAT, s["a"],
                   f"{s['a']} <-> {s['b']}, zi {zi} ora {ora}, nonce {s['nonce'][:6]}…, "
                   f"sig_a {sig_a[:8]}…, sig_b {s['sig_b'][:8]}…", zi)
    return {"ok": True, "stare": "acceptat", "zi": zi, "ora": ora}


def unilateral(a: str, b: str, sig_a: str) -> None:
    """Atacul cu semnătură unilaterală (scriptul Aylinei). Lipsește semnătura lui B, deci e respins mereu."""
    _respinge(a, b, f"lipsește semnătura lui {b}")


# ---------- profilul afișat pe telefon ----------

# Tot ce vede omul pe telefon: statusul, întâlnirile, provocarea, cererile de naș și Portofelul.
def profil(telefon_id: str) -> dict:
    t = db.get_telefon(telefon_id)
    if not t:
        raise Eroare("telefon necunoscut")
    v = db.get_verificat(telefon_id)
    if t["radacina"]:
        status = "deplin"
    elif v:
        status = v["nivel"]
    else:
        status = "gri"
    return {"telefon_id": telefon_id, "label": t["label"], "status": status, "respins": status == "respins", "radacina": bool(t["radacina"]),
            "buletin": bool(t["buletin"]), "nr_intalniri": db.numar_intalniri(telefon_id),
            "ultim_cod": db.ultimul_cod(telefon_id), "zi": clock.zi_curenta(),
            "provocare": provocare.pentru_telefon(telefon_id),
            "cereri_nas": nas.cereri_pentru(telefon_id),
            "aprobari": verificare.aprobari(telefon_id)}
