"""Legătura dintre baza de date și motorul de reguli.

Folosește motorul lui Tibi (app/rules/engine.py + model.py) dacă există, altfel motorul provizoriu.
Contractul cu motorul lui Tibi (funcție pură, nu citește baza de date):
  intrare  Stare(telefoane=[Telefon], intalniri=[Intalnire], liste_auz=[ListaAuz], radacini=set,
                 sponsorizari=[Sponsorizare] (registrul complet), verificati_din={id: zi},
                 fara_continuitate_zile={id: n}, grupuri_provocare_esuata=[set])
  ieșire   Rezultat(status, cod, identitate_a, sponsorizari_noi, verificati_noi, fara_continuitate_zile)
După fiecare apel salvăm: sponsorizari_noi (nu se mai returnează, decizia 1), verificati_noi (decizia 2),
fara_continuitate_zile (înlocuiește contorul), plus statusul fiecărui telefon pentru /admin, /graf.json, /phone.
"""
import asyncio
import json
import threading
import time

from app import clock, config, db, provocare

_lacat = threading.Lock()          # o singură recalculare odată
_cerut = threading.Event()         # cineva (o întâlnire nouă) a cerut o recalculare
ultima_durata_ms = 0.0             # cât a durat ultima recalculare (apare în /health)

try:
    from app.rules.engine import evaluate as _evaluate          # motorul real (Tibi)
    from app.rules.model import Intalnire, ListaAuz, Sponsorizare, Stare, Telefon
    MOTOR = "tibi"
except ImportError:
    from app.rules_provizoriu import Stare, evaluate as _evaluate_provizoriu
    MOTOR = "provizoriu"

    def Telefon(id_, buletin):                 # motorul provizoriu lucrează cu tupluri
        return (id_, buletin)

    def Intalnire(a, b, zi, ora):
        return (a, b, zi, ora)

    def ListaAuz(martor, zi, ora, telefoane):
        return (martor, zi, ora, telefoane)

    def Sponsorizare(martor, fin, zi):
        return (martor, fin, zi)

    def _evaluate(stare, zi):
        return _evaluate_provizoriu(stare, zi, proba=config.proba_zile())


def _are_camp(nume: str) -> bool:
    """Motorul lui Tibi primește un câmp nou doar după ce îl adaugă în Stare (altfel nu-l trimitem)."""
    return nume in getattr(Stare, "__dataclass_fields__", {})


def construieste_stare() -> "Stare":
    telefoane = db.toate_telefoanele()
    verif = db.toti_verificatii()
    return Stare(
        telefoane=[Telefon(t["id"], bool(t["buletin"])) for t in telefoane],
        intalniri=[Intalnire(i["a"], i["b"], i["zi"], i["ora"]) for i in db.toate_intalnirile()],
        liste_auz=[ListaAuz(l["martor"], l["zi"], l["ora"], tuple(l["telefoane"])) for l in db.toate_listele_auz()],
        radacini={t["id"] for t in telefoane if t["radacina"]},
        sponsorizari=[Sponsorizare(m, f, z) for m, f, z in db.toate_sponsorizarile()],
        verificati_din={k: v["din_zi"] for k, v in verif.items() if v["din_zi"] >= 0 and v["nivel"] != "respins"},
        fara_continuitate_zile={k: v["fara_continuitate"] for k, v in verif.items() if v["fara_continuitate"]},
        grupuri_provocare_esuata=db.grupuri_provocare_esuata(),
        **({"pastrati": db.pastrati_provocari()} if MOTOR == "provizoriu" else {}),
        **({"garantii_nas": db.garantii_nas()} if _are_camp("garantii_nas") else {}),
    )


def _camp(x, nume, poz):
    """Citește un câmp dintr-un obiect al lui Tibi sau dintr-un tuplu al motorului provizoriu."""
    return getattr(x, nume) if hasattr(x, nume) else x[poz]


def cere_recalculare() -> None:
    """Pentru rutele rapide (întâlnire nouă): recalcularea se face în fundal, în cel mult o secundă."""
    _cerut.set()


def recalculeaza() -> dict:
    """Rulează regulile, salvează ce cere motorul și statusul fiecărui telefon; jurnalul primește doar schimbările."""
    global ultima_durata_ms
    with _lacat:
        t0 = time.time()
        _cerut.clear()
        zi = clock.zi_curenta()
        provocare.evalueaza()            # închide provocările gata sau expirate
        provocare.detecteaza()           # pornește singur provocări pentru perechile suspecte
        rez = _evaluate(construieste_stare(), zi)

        for s in rez.sponsorizari_noi:
            db.adauga_sponsorizare(_camp(s, "martor", 0), _camp(s, "fin", 1), _camp(s, "zi", 2))
        for ident, z in rez.verificati_noi.items():
            db.marcheaza_verificat_din(ident, z)
        if hasattr(rez, "fara_continuitate_zile"):
            db.seteaza_fara_continuitate(rez.fara_continuitate_zile)

        harta = {p: rez.identitate_a.get(p, p) for p in rez.identitate_a}
        if db.get_meta("identitate_a") != json.dumps(harta, sort_keys=True):
            db.seteaza_identitati(harta)          # pentru atestare: un om = o identitate, oricâte telefoane
        verif = db.toti_verificatii()
        coduri_vechi = db.coduri_reguli()
        status_tel, statusuri, coduri_noi, decizii = {}, {}, {}, []
        for t in db.toate_telefoanele():
            p = t["id"]
            ident = rez.identitate_a.get(p, p)
            status = rez.status.get(p, rez.status.get(ident, "gri"))
            status_tel[p] = status
            if verif.get(p, {}).get("nivel") != status:
                statusuri[p] = status
            cod = rez.cod.get(p) or rez.cod.get(ident)
            if cod and coduri_vechi.get(p) != cod:
                coduri_noi[p] = cod
                decizii.append((cod, p, f"status {status} (motor {MOTOR})", zi))
        db.salveaza_rezultat(statusuri, coduri_noi, decizii)
        ultima_durata_ms = (time.time() - t0) * 1000
        if ultima_durata_ms > 1000:
            print(f"[reguli] recalcularea a durat {ultima_durata_ms:.0f} ms pentru {len(status_tel)} telefoane")
        return status_tel


async def bucla_fundal() -> None:
    """Recalculează în fundal, pe alt fir (nu blochează serverul): imediat după o întâlnire nouă (≤1 s),
    la fiecare secundă cât timp e o provocare activă, altfel de 4 ori pe zi de demo."""
    ultima = 0.0
    while True:
        try:
            interval = max(2, config.demo_zi_secunde() / 4)
            if _cerut.is_set() or time.time() - ultima >= interval or db.provocari("activa"):
                await asyncio.to_thread(recalculeaza)
                ultima = time.time()
        except Exception as e:      # nu oprim serverul din cauza unei erori în reguli
            print("[reguli] eroare:", e)
        await asyncio.sleep(1)
