# Garanția de naș, pentru cine n-are buletin. De obicei nașul trebuie să te fi întâlnit în 3 zile diferite;
# aici poate spune „garantez de acum”. Răspunde pentru tine ca orice martor (buget și încredere).

import json

from app import clock, crypto, db, graf


# Eroare cu mesaj pe înțeles, pentru telefon.
class Eroare(Exception):
    pass


# Mesajul exact pe care îl semnează nașul când răspunde.
def mesaj(cerere_id: int, nas: str, fin: str, raspuns: str) -> bytes:
    return crypto.mesaj_canonic({"cerere": str(cerere_id), "fin": fin, "nas": nas, "raspuns": raspuns})


# Nașul trebuie să fie el însuși verificat.
def _verificat(telefon_id: str) -> bool:
    t = db.get_telefon(telefon_id)
    return bool(t) and graf.status_telefon(t, db.toti_verificatii()) in ("partial", "deplin")


# Garanția are sens doar dacă cei doi s-au văzut față în față măcar o dată.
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


# Omul fără buletin cere garanția cuiva verificat pe care l-a întâlnit deja.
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


# Cererile care așteaptă răspunsul nașului (îi apar pe telefon).
def cereri_pentru(nas: str) -> list:
    rez = []
    for c in db.cereri_nas_pentru(nas):
        t = db.get_telefon(c["fin"])
        rez.append({"cerere": c["id"], "fin": c["fin"], "label": t["label"] if t else c["fin"]})
    return rez


# Nașul răspunde: garantează de acum sau lasă regula de 3 zile. Răspunsul e semnat de el.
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
