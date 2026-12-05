"""Legătura dintre baza de date și motorul de reguli (Pasul 4).

Folosește motorul lui Tibi (app/rules/engine.py) dacă există, altfel motorul provizoriu.
Când Tibi pune motorul în main, nu trebuie schimbat nimic aici.
"""
import asyncio

from app import clock, config, db, provocare

try:
    from app.rules.engine import evaluate as _evaluate          # motorul real (Tibi)
    from app.rules.model import Stare
    MOTOR = "tibi"
except ImportError:
    from app.rules_provizoriu import Stare, evaluate as _evaluate_provizoriu
    MOTOR = "provizoriu"

    def _evaluate(stare, zi):
        return _evaluate_provizoriu(stare, zi, proba=config.proba_zile())


def construieste_stare() -> "Stare":
    telefoane = db.toate_telefoanele()
    verif = db.toti_verificatii()
    return Stare(
        telefoane=[(t["id"], bool(t["buletin"])) for t in telefoane],
        intalniri=[(i["a"], i["b"], i["zi"], i["ora"]) for i in db.toate_intalnirile()],
        liste_auz=[(l["martor"], l["zi"], l["ora"], l["telefoane"]) for l in db.toate_listele_auz()],
        radacini={t["id"] for t in telefoane if t["radacina"]},
        sponsorizari=db.toate_sponsorizarile(),
        verificati_din={k: v["din_zi"] for k, v in verif.items() if v["nivel"] != "respins"},
        fara_continuitate_zile={k: v["fara_continuitate"] for k, v in verif.items()},
        grupuri_provocare_esuata=db.grupuri_provocare_esuata(),
        **({"pastrati": db.pastrati_provocari()} if MOTOR == "provizoriu" else {}),
    )


def recalculeaza() -> dict:
    """Rulează regulile, salvează sponsorizările și statusurile, scrie în jurnal doar schimbările de cod."""
    zi = clock.zi_curenta()
    provocare.evalueaza()            # închide provocările gata sau expirate
    provocare.detecteaza()           # pornește singur provocări pentru perechile suspecte
    rez = _evaluate(construieste_stare(), zi)
    for martor, fin, z in rez.sponsorizari_noi:
        db.adauga_sponsorizare(martor, fin, z)
    verif = db.toti_verificatii()
    for ident, status in rez.status.items():
        if status in ("partial", "deplin", "respins"):
            din = verif.get(ident, {}).get("din_zi", rez.verificati_noi.get(ident, zi))
            db.seteaza_verificat(ident, din, status)
        cod = rez.cod.get(ident)
        if cod and db.ultimul_cod_reguli(ident) != cod:
            db.log_decizie(cod, ident, f"status {status} (motor {MOTOR})", zi)
            db.seteaza_ultimul_cod_reguli(ident, cod)
    return rez.status


async def bucla_fundal() -> None:
    """Recalculează de 4 ori pe zi de demo, ca proba să treacă și fără întâlniri noi."""
    while True:
        try:
            recalculeaza()
        except Exception as e:      # nu oprim serverul din cauza unei erori în reguli
            print("[reguli] eroare:", e)
        await asyncio.sleep(max(2, config.demo_zi_secunde() / 4))
