"""Exportă un oraș mic din final_registru.py, pentru testul de echivalență al motorului de reguli.

Rulează simularea cu registru pe un oraș redus (300 de oameni, 10 rădăcini, boți fără corp mai puțini) și salvează:
telefoanele (cu buletin), toate întâlnirile, listele de auz ale telefoanelor cinstite, rădăcinile și,
pentru fiecare zi, telefoanele verificate de registrul simulării (ordinea „sosire”, fără probă).

    python3 sim/export_echivalenta.py            -> tests/data/oras_mic.json.gz

Regulile și pragurile NU se schimbă; se schimbă doar mărimea orașului, prin înlocuiri în textul sursei.
"""
import gzip
import json
import os
import sys

AICI = os.path.dirname(os.path.abspath(__file__))
SEED, ADOPT, RECL = 201, 0.3, 0.10

INLOCUIRI = [
    ("N_H, HOURS = 2000,", "N_H, HOURS = 300,"),
    ("RANGE, N_SEEDS = 8, 50", "RANGE, N_SEEDS = 8, 10"),
    ('new_devs("A_boti_server", 500)', 'new_devs("A_boti_server", 20)'),
    ('new_devs("D_complici", 500)', 'new_devs("D_complici", 20)'),
    ('new_devs("E_buletine_clonate", 200, card=False)', 'new_devs("E_buletine_clonate", 10, card=False)'),
    ('new_devs("F_buletine_furate", 200)', 'new_devs("F_buletine_furate", 10)'),
    ('new_devs("U_semnatura_unilaterala", 200)', 'new_devs("U_semnatura_unilaterala", 10)'),
    ('virtual["D_complici"][j * 100:(j + 1) * 100]', 'virtual["D_complici"][j * 4:(j + 1) * 4]'),
    ('ORDINI = ("sosire", "aleator", "atacator_primul")', 'ORDINI = ("sosire",)'),
    # la egalitate de buget, simularea alege sponsorii în ordinea arbitrară a unui set; motorul alege id-ul mai mic
    ("key=lambda w: -left(w))[:2]", "key=lambda w: (-left(w), w))[:2]"),
    # jurnalul: întâlniri, liste de auz, verificații
    ("    def record(a, b, day, hour):\n", "    def record(a, b, day, hour):\n        LOG_M.append((a, b, day, hour))\n"),
    ("                        heard = sorted(d for b in cl if b != wb for d in by_body[b])\n",
     "                        heard = sorted(d for b in cl if b != wb for d in by_body[b])\n"
     "                        LOG_L.append((by_body[wb][0], day, h, heard))\n"),
    ("            budget_rule = None\n",
     "            budget_rule = None\n"
     "            if not proba_rule:\n"
     "                LOG_V[ndays - 1] = sorted(d for d in range(N_DEV) if rep[d] in verified)\n"),
    ("    seeds = [dev_of[p] for p in seeds_p]\n",
     "    seeds = [dev_of[p] for p in seeds_p]\n    LOG_S.extend(seeds)\n"),
    ("    N_DEV = len(devices)\n", "    N_DEV = len(devices)\n    LOG_D.extend(dv['card'] for dv in devices)\n"),
]


def main(out):
    src = open(os.path.join(AICI, "final_registru.py")).read()
    for a, b in INLOCUIRI:
        assert a in src, a
        src = src.replace(a, b)
    src = src[:src.index('if __name__ == "__main__":')]
    g = {"__file__": os.path.join(AICI, "final_registru.py"), "__name__": "sim_mic",
         "LOG_M": [], "LOG_L": [], "LOG_V": {}, "LOG_S": [], "LOG_D": []}
    os.environ.setdefault("DAYS", "21")
    os.environ.setdefault("PROBA", "14")
    exec(compile(src, "final_registru_mic", "exec"), g)
    g["run_city"](SEED, ADOPT, RECL)
    date = {"seed": SEED, "zile": int(os.environ["DAYS"]),
            "buletin": g["LOG_D"], "radacini": g["LOG_S"],
            "intalniri": g["LOG_M"], "liste": g["LOG_L"],
            "verificati_sim": {str(k): v for k, v in g["LOG_V"].items()}}
    with gzip.open(out, "wt") as f:
        json.dump(date, f)
    print("scris:", out, "telefoane:", len(date["buletin"]), "intalniri:", len(date["intalniri"]),
          "liste:", len(date["liste"]))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(AICI, "..", "tests", "data", "oras_mic.json.gz"))
