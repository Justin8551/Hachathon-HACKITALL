"""Exportă replay-ul orașului pentru /demo (contractul 3): sim/replay/ziua_01.json ... ziua_21.json + meta.json.

Rulează final.py v5 NESCHIMBAT (orașul 201, 21 de zile, proba 14) și, la sfârșitul fiecărei zile, salvează:
  - toți oamenii din aplicație și toate telefoanele atacatorilor, cu status:
      deplin  = verificat în sistemul propus (reguli + buget de fini + proba de 14 zile)
      partial = verificat doar cu regulile și bugetul (încă în probă)
      gri     = om real neverificat încă
      respins = telefon de atacator neverificat, sau contopit în identitatea altui telefon
  - muchiile din acea zi: cel mult MAX_MUCHII, eșantionate; muchiile dintre atacatori și oameni se păstrează toate,
    iar restul se împart proporțional între muchiile oamenilor și cele ale atacatorilor;
  - metrici: oameni_verificati_pct (sistemul propus), telefoane_false, identitati_obtinute, corpuri_folosite.

Cifrele din ziua 21 sunt aceleași ca în rezultate_21_zile_proba14.csv pentru orașul 201.

    DAYS=21 PROBA=14 python3 sim/export_replay.py      (~5 minute)
"""
import json
import os
import random

AICI = os.path.dirname(os.path.abspath(__file__))
SEED, ADOPT, RECL = 201, 0.3, 0.10
MAX_MUCHII = 3000

HOOK = """
        if REPLAY is not None and budget_rule:
            REPLAY.setdefault(ndays, {})["proba" if proba_rule else "buget"] = (list(rep), set(verified))
            if not proba_rule:
                REPLAY[ndays]["muchii"] = [(a, b) for (a, b), zz in pair_days.items() if ndays - 1 in zz]
                REPLAY["_dev"] = devices
                REPLAY["_adopters"] = [dev_of[p] for p in adopters]
                REPLAY["_physical"] = {k: (v[0], v[1]) for k, v in physical.items()}
                REPLAY["_virtual"] = dict(virtual)
                REPLAY["_bodies"] = dict(atk_bodies)
                REPLAY["_dev_of"] = dict(dev_of)
                REPLAY["_seeds"] = list(seeds)
"""


def ruleaza():
    src = open(os.path.join(AICI, "final.py")).read()
    a = "        out = {}\n        honest_h"
    assert a in src
    src = src.replace(a, HOOK + a, 1)
    b = "            results_by_day[day + 1] = (evaluate(day + 1, False), evaluate(day + 1, True), evaluate(day + 1, True, True))"
    assert b in src
    src = src.replace(b, "            results_by_day[day + 1] = (None, evaluate(day + 1, True), evaluate(day + 1, True, True))", 1)
    src = src[:src.index('if __name__ == "__main__":')]
    g = {"__file__": os.path.join(AICI, "final.py"), "__name__": "replay", "REPLAY": {}}
    exec(compile(src, "final_replay", "exec"), g)
    zile = int(os.environ.get("DAYS", "21"))
    g["run_city"](SEED, ADOPT, RECL, tuple(range(1, zile + 1)))
    return g["REPLAY"], zile


def scrie(R, zile, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    dev, adopters = R["_dev"], R["_adopters"]
    fizice, virtuale, corpuri, dev_of = R["_physical"], R["_virtual"], R["_bodies"], R["_dev_of"]
    atac_de = {}
    for nume, ids in virtuale.items():
        for d in ids:
            atac_de[d] = nume
    for nume, (bodies, ids) in fizice.items():
        for d in ids:
            atac_de[d] = nume
    noduri = sorted(set(adopters) | set(atac_de))
    radacini = set(R["_seeds"])
    oameni = [d for d in adopters if dev[d]["honest"] and d not in radacini]   # ca în final.py: fără rădăcini
    rng = random.Random(SEED)
    for zi in range(1, zile + 1):
        rep, ver_b = R[zi]["buget"]
        _, ver_p = R[zi]["proba"]
        noduri_json = []
        for d in noduri:
            r = rep[d]
            atac = atac_de.get(d)
            if r != d and d in atac_de:
                st = "respins"                      # contopit în identitatea altui telefon
            elif r in ver_p:
                st = "deplin"
            elif r in ver_b:
                st = "partial"
            else:
                st = "respins" if atac else "gri"
            noduri_json.append({"id": f"s_{d}", "kind": "atac" if atac else "om", "status": st, "atac": atac})
        muchii = R[zi]["muchii"]
        mixte = [m for m in muchii if (m[0] in atac_de) != (m[1] in atac_de)]
        rest = [m for m in muchii if (m[0] in atac_de) == (m[1] in atac_de)]
        loc = max(0, MAX_MUCHII - len(mixte))
        ales = mixte[:MAX_MUCHII] + (rng.sample(rest, loc) if len(rest) > loc else rest)
        # metrici, sistemul propus
        obtinute = peste = 0
        for nume, ids in list(virtuale.items()) + [(k, v[1]) for k, v in fizice.items()]:
            proprii = {rep[dev_of[b]] for b in fizice[nume][0] if b in dev_of} if nume in fizice else set()
            n = len({rep[d] for d in ids if rep[d] in ver_p} - proprii)
            obtinute += n
            peste += max(0, n - corpuri[nume])
        pct = round(100 * sum(rep[d] in ver_p for d in oameni) / len(oameni), 1)
        pct_partial = round(100 * sum(rep[d] in ver_b for d in oameni) / len(oameni), 1)
        doc = {"zi": zi, "seed": SEED,
               "nodes": noduri_json,
               "edges": [{"a": f"s_{a}", "b": f"s_{b}"} for a, b in ales],
               "metrici": {"oameni_verificati_pct": pct, "telefoane_false": len(atac_de),
                           "identitati_obtinute": obtinute, "corpuri_folosite": sum(corpuri.values()),
                           "oameni_partial_pct": pct_partial, "identitati_peste_corpuri": peste}}
        with open(os.path.join(out_dir, f"ziua_{zi:02d}.json"), "w") as f:
            json.dump(doc, f, separators=(",", ":"), ensure_ascii=False)
        print(zi, doc["metrici"], "noduri", len(noduri_json), "muchii", len(doc["edges"]), flush=True)
    meta = {"zile": zile, "seed": SEED,
            "sursa": "final.py v5, orașul 201 din document (2.000 de oameni, 21 de zile, proba 14); "
                     "cifrele din ziua 21 = rezultate_21_zile_proba14.csv",
            "status": {"deplin": "verificat în sistemul propus", "partial": "verificat, încă în probă",
                       "gri": "om neverificat încă", "respins": "telefon de atacator neverificat sau contopit"}}
    with open(os.path.join(out_dir, "meta.json"), "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    os.environ.setdefault("DAYS", "21")
    os.environ.setdefault("PROBA", "14")
    R, zile = ruleaza()
    scrie(R, zile, os.path.join(AICI, "replay"))
