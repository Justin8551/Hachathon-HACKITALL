"""„Ciocnirea”: două telefoane care se lovesc unul de altul devin o întâlnire. Merge și într-o sală plină.

Cum se împerechează (ca la aplicația Bump):
  - fiecare telefon își sincronizează ceasul cu serverul (GET /api/timp) și trimite MOMENTUL ȘOCULUI
    măsurat de accelerometru, deja în timpul serverului (t_lovire, în ms);
  - două atingeri se împerechează doar dacă șocurile sunt la cel mult FEREASTRA_SENZOR una de alta
    și fiecare e SINGURUL candidat al celeilalte;
  - decizia se ia abia după ASTEAPTA secunde de la ultima dintre ele, ca să apuce să sosească și alte
    atingeri care ar putea face perechea ambiguă;
  - la orice dubiu (3 șocuri prea apropiate) nu se împerechează nimeni: telefoanele zic „mai loviți o dată”.
    Niciodată o pereche greșită.
Fără senzor (butonul „Atinge manual”), contează momentul sosirii, cu FEREASTRA_MANUAL (doar pentru scenă).

După împerechere, ambele telefoane semnează ACELAȘI mesaj (contractul 6), iar întâlnirea trece prin
exact aceleași verificări ca la QR (intalniri.alatura + intalniri.confirma).
Atingerea dovedește că telefoanele au fost împreună în aceeași clipă, nu distanța exactă (la lansare: UWB).
Starea e în memorie (suficient pentru demo; se pierde la repornirea serverului).
"""
import secrets
import threading
import time

from app import db, intalniri

FEREASTRA_SENZOR = 0.15   # s între cele două șocuri măsurate de senzori (ceasuri sincronizate)
FEREASTRA_MANUAL = 1.5    # s între sosiri, când un telefon n-are senzor
FEREASTRA = FEREASTRA_MANUAL   # compatibilitate cu numele vechi
ASTEAPTA = 0.6            # s de așteptat după ultima atingere înainte de decizie
EXPIRA = 8.0              # o atingere neîmperecheată dispare după atâtea secunde
DECALAJ_MAX = 5.0         # un t_lovire mai departe de atât de ora serverului e ignorat (ceas greșit)

_lock = threading.Lock()
_atingeri: dict = {}     # atingere_id -> {telefon, t (sosire), lovire (s, sau None), pereche}
_semnaturi: dict = {}    # session_id -> {a, b, ts, sig_a, sig_b}

MESAJ_AMBIGUU = "mai multe telefoane s-au lovit în același moment; mai loviți o dată"


def _acum(acum):
    return time.time() if acum is None else acum


def _curata(acum: float) -> None:
    for k in [k for k, v in _atingeri.items() if acum - v["t"] > EXPIRA]:
        del _atingeri[k]


def _label(telefon_id: str) -> str:
    return db.get_telefon(telefon_id)["label"]


def _moment(v: dict) -> float:
    return v["lovire"] if v["lovire"] is not None else v["t"]


def _compatibile(x: dict, y: dict) -> bool:
    if x["telefon"] == y["telefon"]:
        return False
    fer = FEREASTRA_SENZOR if (x["lovire"] is not None and y["lovire"] is not None) else FEREASTRA_MANUAL
    return abs(_moment(x) - _moment(y)) <= fer


def _imperecheaza(prima: dict, a_doua: dict) -> None:
    if _moment(a_doua) < _moment(prima):
        prima, a_doua = a_doua, prima
    a, b = prima["telefon"], a_doua["telefon"]            # A = cine a lovit primul
    s = intalniri.start(a)
    ts = str(int(a_doua["t"] * 1000))
    info = {"session_id": s["session_id"], "nonce": s["nonce"], "pk_a": s["pk_a"],
            "pk_b": intalniri.amprenta(b), "ts": ts}
    prima["pereche"] = {**info, "rol": "a", "altul": _label(b)}
    a_doua["pereche"] = {**info, "rol": "b", "altul": _label(a)}
    _semnaturi[s["session_id"]] = {"a": a, "b": b, "ts": ts, "sig_a": None, "sig_b": None}


def _rezolva(acum: float) -> None:
    """Împerechează perechile sigure, marchează ambiguitățile. Se cheamă sub _lock."""
    libere = [v for v in _atingeri.values() if v["pereche"] is None]
    cand = {id(v): [w for w in libere if w is not v and _compatibile(v, w)] for v in libere}
    for v in libere:
        if v["pereche"] is not None:
            continue
        cv = cand[id(v)]
        if not cv:
            continue
        grup = [v] + cv
        if acum - max(x["t"] for x in grup) < ASTEAPTA:
            continue                                   # mai așteptăm: poate vine o a treia atingere
        if len(cv) == 1 and cand[id(cv[0])] == [v]:
            _imperecheaza(v, cv[0])
        else:
            for x in grup:
                if x["pereche"] is None:
                    x["pereche"] = {"eroare": MESAJ_AMBIGUU}


def atinge(telefon_id: str, acum: float | None = None, t_lovire_ms: float | None = None) -> dict:
    acum = _acum(acum)
    intalniri.amprenta(telefon_id)                       # Eroare dacă telefonul nu există
    intalniri.verifica_nu_e_respins(telefon_id)          # un telefon respins nu mai face întâlniri
    lovire = None
    if t_lovire_ms is not None and abs(t_lovire_ms / 1000 - acum) <= DECALAJ_MAX:
        lovire = t_lovire_ms / 1000
    with _lock:
        _curata(acum)
        aid = secrets.token_hex(6)
        _atingeri[aid] = {"telefon": telefon_id, "t": acum, "lovire": lovire, "pereche": None}
        _rezolva(acum)
    return {"atingere_id": aid}


def stare(atingere_id: str, acum: float | None = None) -> dict:
    acum = _acum(acum)
    with _lock:
        _rezolva(acum)
        v = _atingeri.get(atingere_id)
        if not v:
            raise intalniri.Eroare("atingerea a expirat; încercați din nou")
        if v["pereche"] is None:
            if acum - v["t"] > FEREASTRA_MANUAL + ASTEAPTA + 1.5:
                raise intalniri.Eroare("celălalt telefon nu a simțit atingerea; mai loviți o dată")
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
