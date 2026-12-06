"""Garanția de naș, pentru un om nou FĂRĂ buletin (regula R10 cere de obicei 3 zile de întâlniri cu fiecare naș).

1. Omul nou se atinge cu cineva verificat (întâlnire semnată de amândoi, ca de obicei).
2. Pe telefon îi cere acestuia garanția: POST /api/nas/cerere {fin, nas}.
3. Nașul primește cererea pe telefon (în profil) și alege, semnând cu cheia lui:
     „Garantez de acum” -> întâlnirea lor contează ca naș imediat (fără cele 3 zile);
     „Să mai aștepte”   -> regula normală (3 zile diferite).
   Nașul răspunde pentru el ca orice martor: îi consumă o garanție din buget și își pune încrederea în joc.
"""
import json

from app import clock, crypto, db, graf


class Eroare(Exception):
    pass


def mesaj(cerere_id: int, nas: str, fin: str, raspuns: str) -> bytes:
    return crypto.mesaj_canonic({"cerere": str(cerere_id), "fin": fin, "nas": nas, "raspuns": raspuns})


def _verificat(telefon_id: str) -> bool:
    t = db.get_telefon(telefon_id)
    return bool(t) and graf.status_telefon(t, db.toti_verificatii()) in ("partial", "deplin")


def _s_au_intalnit(a: str, b: str) -> bool:
    return any({i["a"], i["b"]} == {a, b} for i in db.toate_intalnirile())


def posibili(fin: str) -> list:
    """Oamenii verificați pe care omul nou i-a întâlnit deja: cui poate cere garanția."""
    t = db.get_telefon(fin)
    if not t:
        raise Eroare("telefon necunoscut")
    if t["buletin"]:
        return []
    deja = {c["nas"]: c["stare"] for c in db.cereri_nas_ale(fin)}
    intalniti = {i["b"] if i["a"] == fin else i["a"] for i in db.toate_intalnirile() if fin in (i["a"], i["b"])}
    rez = []
    for n in sorted(intalniti):
        tn = db.get_telefon(n)
        if tn and _verificat(n):
            rez.append({"id": n, "label": tn["label"], "stare": deja.get(n)})
    return rez


def cere(fin: str, nas: str) -> dict:
    tf, tn = db.get_telefon(fin), db.get_telefon(nas)
    if not tf or not tn:
        raise Eroare("telefon necunoscut")
    if tf["buletin"]:
        raise Eroare("ai buletin: nu ai nevoie de naș")
    if not _verificat(nas):
        raise Eroare("nașul trebuie să fie deja verificat")
    if not _s_au_intalnit(fin, nas):
        raise Eroare("întâi atinge-te cu el: garanția vine după o întâlnire față în față")
    cid = db.adauga_cerere_nas(nas, fin, clock.zi_curenta())
    db.log_decizie("NAS_CERERE", fin, f"{fin} îi cere lui {nas} garanția de naș", clock.zi_curenta())
    return {"ok": True, "cerere": cid}


def cereri_pentru(nas: str) -> list:
    rez = []
    for c in db.cereri_nas_pentru(nas):
        t = db.get_telefon(c["fin"])
        rez.append({"cerere": c["id"], "fin": c["fin"], "label": t["label"] if t else c["fin"]})
    return rez


def raspunde(cerere_id: int, nas: str, raspuns: str, sig: str) -> dict:
    c = db.cerere_nas(cerere_id)
    if not c or c["nas"] != nas:
        raise Eroare("cerere necunoscută")
    if c["stare"] != "cerut":
        raise Eroare("cererea are deja un răspuns")
    if raspuns not in ("garantez", "asteapta"):
        raise Eroare("răspunsul e „garantez” sau „asteapta”")
    tn = db.get_telefon(nas)
    if not crypto.verifica(json.loads(tn["pubkey_jwk"]), mesaj(cerere_id, nas, c["fin"], raspuns), sig):
        raise Eroare("semnătura nu e validă")
    if raspuns == "garantez" and not _verificat(nas):
        raise Eroare("nu mai ești verificat, nu poți garanta")
    stare = "garantat" if raspuns == "garantez" else "amanat"
    db.raspunde_cerere_nas(cerere_id, stare, sig)
    zi = clock.zi_curenta()
    if stare == "garantat":
        db.log_decizie("NAS_GARANTIE", nas, f"{nas} garantează de acum pentru {c['fin']} (fără buletin)", zi)
    else:
        db.log_decizie("NAS_AMANAT", nas, f"{nas} preferă să-l mai cunoască pe {c['fin']} (regula de 3 zile)", zi)
    return {"ok": True, "stare": stare}
