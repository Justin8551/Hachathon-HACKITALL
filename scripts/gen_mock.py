"""Genereaza datele false pentru /demo?mock=1, exact dupa contractele 2, 3 si 4 din 00_context_comun.md.

Rulare (din radacina repo-ului):  python3 scripts/gen_mock.py
Scrie in app/static/mock/: replay_meta.json, replay_ziua_01.json ... replay_ziua_21.json, graf.json, decizii.json.

Orasul fals: ~300 de oameni (gri -> partial -> deplin), o insula de 40 de boti (respins),
5 carausi cu cate 5 telefoane (un singur telefon ajunge deplin, restul contopite = respins),
1 carausi cu 10 telefoane si 3 martori platiti (4 telefoane ajung partial/deplin) si
un om cu doua vieti sociale (ambele telefoane ajung deplin).
Cifrele NU sunt rezultate ale simularii: sunt doar date de test pentru interfata.
"""
import json
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "app", "static", "mock")
ZILE, N_OAMENI, N_RADACINI = 21, 300, 12
rng = random.Random(201)


def main():
    os.makedirs(OUT, exist_ok=True)
    oameni = [f"s_{i}" for i in range(N_OAMENI)]
    radacini = set(oameni[:N_RADACINI])
    # in ce zi devine fiecare om partial si deplin (deplin = partial + proba de 14 zile, scurtata aici)
    zi_partial = {o: (0 if o in radacini else rng.choice([2, 2, 2, 3, 3, 3, 4, 4, 5, 7])) for o in oameni}
    zi_deplin = {o: (0 if o in radacini else min(ZILE + 1, max(zi_partial[o] + 14, 14) + rng.choice([0, 0, 1, 2]))) for o in oameni}
    for o in rng.sample(oameni[N_RADACINI:], 6):          # cativa izolati care nu trec
        zi_partial[o] = zi_deplin[o] = ZILE + 1
    edges = set()
    for i, o in enumerate(oameni):
        for _ in range(2):
            j = rng.randrange(N_OAMENI)
            if j != i:
                edges.add(tuple(sorted((o, oameni[j]))))

    atac = []        # (id, nume_atac, functie zi -> status)
    # boti: insula de 40, intalniri doar intre ei
    boti = [f"s_{1000 + i}" for i in range(40)]
    for b in boti:
        atac.append((b, "A_boti_server", lambda z: "respins"))
    for i, b in enumerate(boti):
        for k in (1, 3):
            edges.add(tuple(sorted((b, boti[(i + k) % 40]))))
    # carausi: 5 corpuri x 5 telefoane; telefonul 0 ajunge deplin, restul sunt contopiti (respins) din ziua 3
    for c in range(5):
        tel = [f"s_{1100 + c * 5 + k}" for k in range(5)]
        for k, t in enumerate(tel):
            if k == 0:
                atac.append((t, "K_carausi", lambda z: "deplin" if z >= 15 else ("partial" if z >= 2 else "gri")))
            else:
                atac.append((t, "K_carausi", lambda z: "partial" if z == 2 else ("respins" if z >= 3 else "gri")))
            edges.add(tuple(sorted((t, oameni[rng.randrange(N_OAMENI)]))))
    # martori platiti: 1 carausi cu 10 telefoane; 4 trec (1 corp -> 3 peste), restul raman gri
    martori = oameni[20:23]
    for k in range(10):
        t = f"s_{1200 + k}"
        if k < 4:
            atac.append((t, "P_martori_platiti", lambda z: "deplin" if z >= 16 else ("partial" if z >= 3 else "gri")))
        else:
            atac.append((t, "P_martori_platiti", lambda z: "gri"))
        for m in martori:
            edges.add(tuple(sorted((t, m))))
    # doua vieti sociale: 1 corp, 2 telefoane, ambele deplin
    for k in range(2):
        t = f"s_{1300 + k}"
        atac.append((t, "T_doua_lumi", lambda z: "deplin" if z >= 15 else ("partial" if z >= 3 else "gri")))
        edges.add(tuple(sorted((t, oameni[rng.randrange(N_OAMENI)]))))
    corpuri = {"A_boti_server": 0, "K_carausi": 5, "P_martori_platiti": 1, "T_doua_lumi": 1}
    n_fals = len(atac)

    def status_om(o, z):
        if z >= zi_deplin[o]:
            return "deplin"
        if z >= zi_partial[o]:
            return "partial"
        return "gri"

    for z in range(1, ZILE + 1):
        nodes = [{"id": o, "kind": "om", "status": status_om(o, z), "atac": None} for o in oameni]
        nodes += [{"id": t, "kind": "atac", "status": f(z), "atac": a} for t, a, f in atac]
        ok = [n for n in nodes if n["status"] in ("partial", "deplin")]
        oameni_ok = sum(1 for n in ok if n["kind"] == "om")
        # identitati obtinute de atacatori = telefoane de atac cu status partial/deplin (fara boti)
        ident = sum(1 for n in ok if n["kind"] == "atac")
        rep = {"zi": z, "seed": 201, "nodes": nodes,
               "edges": [{"a": a, "b": b} for a, b in sorted(edges)],
               "metrici": {"oameni_verificati_pct": round(100 * oameni_ok / N_OAMENI, 1),
                           "telefoane_false": n_fals,
                           "identitati_obtinute": ident,
                           "corpuri_folosite": sum(corpuri.values())}}
        with open(os.path.join(OUT, f"replay_ziua_{z:02d}.json"), "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False)
    with open(os.path.join(OUT, "replay_meta.json"), "w", encoding="utf-8") as f:
        # "corpuri" e un camp optional, propus lui Tibi pentru /sim/replay/meta; demo.html il foloseste doar daca exista
        json.dump({"zile": ZILE, "seed": 201, "sursa": "date false pentru test (mock), nu final.py", "corpuri": corpuri}, f, ensure_ascii=False)

    graf = {"zi": 3,
            "nodes": [{"id": "d_7f3a", "label": "Justin", "kind": "real", "status": "deplin", "radacina": True},
                      {"id": "d_91bc", "label": "Tibi", "kind": "real", "status": "deplin", "radacina": True},
                      {"id": "d_c4e0", "label": "Aylin", "kind": "real", "status": "deplin", "radacina": True},
                      {"id": "d_1a22", "label": "Jurat 1", "kind": "real", "status": "partial", "radacina": False},
                      {"id": "d_5b07", "label": "Jurat 2", "kind": "real", "status": "partial", "radacina": False},
                      {"id": "d_8e19", "label": "Maria", "kind": "real", "status": "gri", "radacina": False},
                      {"id": "d_2c6d", "label": "Radu", "kind": "real", "status": "gri", "radacina": False},
                      {"id": "d_xx", "label": "bot", "kind": "real", "status": "respins", "radacina": False}],
            "edges": [{"a": "d_7f3a", "b": "d_91bc", "kind": "semnat"},
                      {"a": "d_7f3a", "b": "d_c4e0", "kind": "semnat"},
                      {"a": "d_91bc", "b": "d_c4e0", "kind": "semnat"},
                      {"a": "d_1a22", "b": "d_7f3a", "kind": "semnat"},
                      {"a": "d_1a22", "b": "d_c4e0", "kind": "semnat"},
                      {"a": "d_5b07", "b": "d_91bc", "kind": "semnat"},
                      {"a": "d_5b07", "b": "d_c4e0", "kind": "semnat"},
                      {"a": "d_8e19", "b": "d_91bc", "kind": "semnat"},
                      {"a": "d_2c6d", "b": "d_7f3a", "kind": "semnat"},
                      {"a": "d_xx", "b": "d_91bc", "kind": "respins"}]}
    with open(os.path.join(OUT, "graf.json"), "w", encoding="utf-8") as f:
        json.dump(graf, f, ensure_ascii=False, indent=1)

    decizii = [
        {"ts": "2026-12-06T09:12:03", "zi": 3, "cod": "INTALNIRE_RESPINSA_SEMNATURA", "subiect": "d_xx", "detalii": "lipsește semnătura lui d_91bc"},
        {"ts": "2026-12-06T09:11:40", "zi": 3, "cod": "VERIFICAT_PARTIAL_PROBA", "subiect": "d_5b07", "detalii": "2 martori verificați, în probă"},
        {"ts": "2026-12-06T09:11:12", "zi": 3, "cod": "VERIFICAT_PARTIAL_PROBA", "subiect": "d_1a22", "detalii": "2 martori verificați, în probă"},
        {"ts": "2026-12-06T09:10:55", "zi": 3, "cod": "ASTEAPTA_MARTORI", "subiect": "d_8e19", "detalii": "1 martor verificat din 2"},
        {"ts": "2026-12-06T09:10:02", "zi": 2, "cod": "PROVOCARE_ESUATA", "subiect": "d_3f10", "detalii": "nu a fost confirmat în minutul cerut"},
        {"ts": "2026-12-06T09:09:31", "zi": 2, "cod": "DELEGARE_INVALIDA", "subiect": "agent_rau", "detalii": "fără delegare semnată"},
        {"ts": "2026-12-06T09:09:30", "zi": 2, "cod": "VERIFICAT_DEPLIN", "subiect": "agent_bun", "detalii": "delegare validă de la d_7f3a"},
        {"ts": "2026-12-06T09:08:00", "zi": 1, "cod": "VERIFICAT_RADACINA", "subiect": "d_7f3a", "detalii": "rădăcină"},
    ]
    with open(os.path.join(OUT, "decizii.json"), "w", encoding="utf-8") as f:
        json.dump(decizii, f, ensure_ascii=False, indent=1)
    print("scris in", OUT)


if __name__ == "__main__":
    main()
