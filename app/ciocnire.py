"""„Ciocnirea”: două telefoane care se ating în aceeași secundă devin o întâlnire.

Fiecare telefon detectează șocul cu accelerometrul și trimite o atingere. Serverul împerechează
două atingeri de la telefoane diferite care au sosit la cel mult FEREASTRA secunde una de alta.
Dacă în fereastră sunt mai mult de două atingeri, e ambiguu și toate sunt respinse (se reîncearcă).
După împerechere, ambele telefoane semnează ACELAȘI mesaj (contractul 6), iar întâlnirea trece prin
exact aceleași verificări ca la QR (intalniri.alatura + intalniri.confirma).

Atingerea dovedește doar că telefoanele au fost împreună în aceeași secundă, nu distanța exactă.
La lansare, distanța se măsoară cu UWB (vezi documentul).
Starea împerecherilor e în memorie (suficient pentru demo; se pierde la repornirea serverului).
"""
import secrets
import threading
import time

from app import db, intalniri

FEREASTRA = 1.5      # secunde între cele două atingeri
EXPIRA = 8.0         # o atingere neîmperecheată dispare după atâtea secunde

_lock = threading.Lock()
_atingeri: dict = {}     # atingere_id -> {telefon, t, pereche}
_semnaturi: dict = {}    # session_id -> {a, b, ts, sig_a, sig_b}


def _acum(acum):
    return time.time() if acum is None else acum


def _curata(acum: float) -> None:
    for k in [k for k, v in _atingeri.items() if acum - v["t"] > EXPIRA]:
        del _atingeri[k]


def _label(telefon_id: str) -> str:
    return db.get_telefon(telefon_id)["label"]


def _imperecheaza(prima: dict, a_doua: dict) -> None:
    a, b = prima["telefon"], a_doua["telefon"]            # A = cine a atins primul
    s = intalniri.start(a)
    ts = str(int(a_doua["t"] * 1000))
    info = {"session_id": s["session_id"], "nonce": s["nonce"], "pk_a": s["pk_a"],
            "pk_b": intalniri.amprenta(b), "ts": ts}
    prima["pereche"] = {**info, "rol": "a", "altul": _label(b)}
    a_doua["pereche"] = {**info, "rol": "b", "altul": _label(a)}
    _semnaturi[s["session_id"]] = {"a": a, "b": b, "ts": ts, "sig_a": None, "sig_b": None}


def atinge(telefon_id: str, acum: float | None = None) -> dict:
    acum = _acum(acum)
    intalniri.amprenta(telefon_id)                       # Eroare dacă telefonul nu există
    with _lock:
        _curata(acum)
        candidati = [v for v in _atingeri.values() if v["pereche"] is None
                     and v["telefon"] != telefon_id and abs(acum - v["t"]) <= FEREASTRA]
        aid = secrets.token_hex(6)
        noua = {"telefon": telefon_id, "t": acum, "pereche": None}
        _atingeri[aid] = noua
        if len(candidati) == 1:
            _imperecheaza(candidati[0], noua)
        elif len(candidati) > 1:
            for v in candidati + [noua]:
                v["pereche"] = {"eroare": "mai multe telefoane s-au atins deodată; încercați din nou, doar doi"}
    return {"atingere_id": aid}


def stare(atingere_id: str, acum: float | None = None) -> dict:
    with _lock:
        v = _atingeri.get(atingere_id)
        if not v:
            raise intalniri.Eroare("atingerea a expirat; încercați din nou")
        if v["pereche"] is None:
            if _acum(acum) - v["t"] > FEREASTRA + 1.5:
                raise intalniri.Eroare("celălalt telefon nu a simțit atingerea; mai încercați o dată")
            return {"stare": "astept"}
        if "eroare" in v["pereche"]:
            raise intalniri.Eroare(v["pereche"]["eroare"])
        return {"stare": "pereche", **v["pereche"]}


def semneaza(session_id: str, telefon_id: str, sig: str) -> dict:
    """Fiecare telefon trimite semnătura lui. Când le avem pe amândouă, trec prin verificarea obișnuită."""
    with _lock:
        s = _semnaturi.get(session_id)
        if not s or telefon_id not in (s["a"], s["b"]):
            raise intalniri.Eroare("sesiune de atingere necunoscută")
        s["sig_a" if telefon_id == s["a"] else "sig_b"] = sig
        if not (s["sig_a"] and s["sig_b"]):
            return {"stare": "astept_celalalt"}
        del _semnaturi[session_id]
    intalniri.alatura(session_id, s["b"], s["ts"], s["sig_b"])
    return intalniri.confirma(session_id, s["sig_a"])


def reseteaza() -> None:
    with _lock:
        _atingeri.clear()
        _semnaturi.clear()
