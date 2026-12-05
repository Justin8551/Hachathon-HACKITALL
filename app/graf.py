"""Construiește /graf.json (contractul 2): oamenii reali din sală, pentru pagina /demo a Aylinei."""
from app import clock, db


def status_telefon(t: dict, verif: dict) -> str:
    if t["radacina"]:
        return "deplin"
    v = verif.get(t["id"])
    return v["nivel"] if v else "gri"


def graf() -> dict:
    telefoane = db.toate_telefoanele()
    ids = {t["id"] for t in telefoane}
    verif = db.toti_verificatii()
    noduri = [{"id": t["id"], "label": t["label"], "kind": "real",
               "status": status_telefon(t, verif), "radacina": bool(t["radacina"])} for t in telefoane]
    vazute, muchii = set(), []
    for i in db.toate_intalnirile():
        pereche = tuple(sorted((i["a"], i["b"])))
        if pereche not in vazute:
            vazute.add(pereche)
            muchii.append({"a": pereche[0], "b": pereche[1], "kind": "semnat"})
    for r in db.intalniri_respinse(20):
        if r["a"] in ids and r["b"] in ids:
            muchii.append({"a": r["a"], "b": r["b"], "kind": "respins"})
    return {"zi": clock.zi_curenta(), "nodes": noduri, "edges": muchii}
