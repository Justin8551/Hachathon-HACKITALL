"""SIMULAREA FINALA v5 - "Cele trei chei". Toate cifrele din document vin din acest fisier.

Ce e nou fata de v4 (dupa feedbackul echipei):
 - bugetul de fini se aplica TUTUROR identitatilor noi (in v4 doar celor cu < 5 martori; 5 martori platiti il ocoleau)
 - bugetul se reinnoieste la fiecare 30 de zile (conteaza doar in rularea pe 60 de zile)
 - R1 (semnatura dubla) e testata: atacul U - boti care raporteaza SINGURI intalniri cu oameni reali
 - perioada de proba e o regula in cod: identitatea trebuie sa fie vazuta de cel putin PROBA zile
 - atac nou L: carausi care intra in sistem abia in ziua 8
 - 15% dintre oamenii cinstiti nu au buletin cu cip si intra prin nas (>= 2 oameni verificati
   care i-au intalnit in >= 3 zile diferite)
 - complicii (D) folosesc cate 2 complici pe bot, ca sa treaca de "doi martori verificati"
 - DAYS se poate schimba: DAYS=60 python3 final.py 201

Rulare:  python3 final.py            -> rezultate_finale.csv + fereastra_primele_zile_201.csv
         python3 final.py 201        -> doar orasul 201
         ABL=doar_buletin|fara_contopire|fara_martori python3 final.py 201  -> abl_<varianta>.csv
Fisierele se scriu langa acest script. Seed-uri fixe: acelasi cod + acelasi seed = aceleasi cifre.

Corpuri folosite = oameni reali folositi de atacator care NU au deja o identitate in sistem
(complicii si martorii platiti isi pastreaza identitatea, deci nu se numara).
Garantia: identitati obtinute <= corpuri folosite.

Botii fara corp isi inventeaza intalniri in fiecare ora (atacator care cunoaste regula continuitatii).

Ce vede sistemul (si doar asta): telefoane, intalniri raportate de telefoane, buletine verificate.
Sistemul NU stie cine e bot sau ce corp tine un telefon; asta stie doar simularea, ca sa masoare rezultatul.

Reguli (fixate):
 R1 semnatura dubla: o intalnire exista doar daca e raportata de ambele telefoane
 R2 buletin: identitatea are buletin autentic (clona pica)
 R3 contopire: doua telefoane care apar impreuna in >=90% din listele complete trimise de martori (alti oameni) = o identitate
 R4 doi martori verificati: o identitate devine verificata doar daca a fost intalnita de >=2 identitati deja verificate
    (pornind de la radacini, verificate la ghiseu)
 R5 incredere din radacini (SybilRank, pasi limitati)
 R6 continuitate: vazuta de martori, in mediana, >= 2 ore pe zi (ultimele 7 zile)
 R7 complementaritate: aceiasi martori + niciodata activi in aceeasi ora = acelasi corp
 R8 (varianta) bugetul de fini: ORICE identitate noua consuma cate un "fin" din bugetul a doi martori verificati;
    fiecare martor poate sprijini cel mult 3 identitati la fiecare 30 de zile
 R9 (varianta) perioada de proba: increderea deplina doar dupa >= 7 zile de la prima intalnire
 R10 nas: cine nu are buletin cu cip e acceptat daca doi oameni verificati l-au intalnit in >= 3 zile diferite
Variante raportate: reguli | reguli+buget_fini | reguli+buget_fini+proba (sistemul propus)
"""
import csv
import os
import random
import sys
from collections import defaultdict, Counter
import numpy as np
import scipy.sparse as sp

N_H, HOURS = 2000, list(range(7, 24))
RANGE, N_SEEDS = 8, 50
T_CONT, J_COMP, CO_COMP, MERGE_CO, TRUST_FRAC = 2, 0.25, 0.05, 0.9, 0.2
BUDGET, BUDGET_PERIOD, NO_CARD_FRAC, NAS_DAYS = 3, 30, 0.15, 3
PROBA = int(os.environ.get("PROBA", "7"))
DAYS = int(os.environ.get("DAYS", "14"))
ABL = os.environ.get('ABL', '')   # test cu chei scoase: doar_buletin | fara_contopire | fara_martori
OUT_DIR = os.path.dirname(os.path.abspath(__file__))


ORDINI = ("sosire", "aleator", "atacator_primul")
NOCONT_MAX = 14   # decizia 2 (propusa): statusul se pierde dupa 14 evaluari la rand fara continuitate


class Registru:
    """Bugetul tinut intr-un registru cronologic, cum ar fi pe un server real (deciziile 1-3 propuse):
    - registrul sponsorizari(martor, fin, zi) nu se sterge si finul nu se returneaza niciodata;
    - bugetul unui martor = BUDGET minus sponsorizarile lui din ultimele BUDGET_PERIOD zile;
    - statusul verificat ramane odata castigat; se pierde doar dupa NOCONT_MAX zile la rand fara continuitate;
    - candidatii sunt procesati in ordinea sosirii ("primul venit, primul servit"), nu dupa numarul de martori.
    Ordini: sosire = dupa prima zi in sistem; aleator; atacator_primul = cel mai rau caz, identitatile
    atacatorilor sunt procesate primele (limita superioara)."""
    def __init__(self, order, rng):
        self.order, self.rng = order, rng
        self.ver_dev = set()          # telefoane ale identitatilor verificate (statusul ramane)
        self.log = []                 # (martor = telefon reprezentant, zi)
        self.nocont = defaultdict(int)

    def update(self, ndays, rep, ids_, eligible, wit, strong, card, cont, first, seed_reps, devices):
        members = defaultdict(list)
        for d in self.ver_dev:
            members[rep[d]].append(d)
        verified = set(members) | seed_reps
        for r in list(verified - seed_reps):
            self.nocont[r] = 0 if cont[r] else self.nocont[r] + 1
            if self.nocont[r] >= NOCONT_MAX:
                self.ver_dev -= set(members[r]); verified.discard(r)
        used = Counter(rep[w] for w, zi in self.log if zi > ndays - BUDGET_PERIOD)
        def left(w):
            return BUDGET - used[w]
        atk = defaultdict(bool)
        for d, dv in enumerate(devices):
            if dv["atk"]:
                atk[rep[d]] = True
        changed = True
        while changed:
            changed = False
            cand = [r for r in eligible - verified]
            if self.order == "sosire":
                cand.sort(key=lambda r: (first.get(r, 10 ** 6), r))
            elif self.order == "aleator":
                cand.sort(); self.rng.shuffle(cand)
            else:
                cand.sort(key=lambda r: (not atk[r], first.get(r, 10 ** 6), r))
            for r in cand:
                vw = wit[r] & verified
                if not card[r]:
                    vw = vw & strong[r]
                sponsors = sorted([w for w in vw if left(w) > 0], key=lambda w: -left(w))[:2]
                if len(sponsors) == 2:
                    for w in sponsors:
                        used[w] += 1
                        self.log.append((w, ndays))
                    self.ver_dev.add(r); verified.add(r); changed = True
        return verified


def run_city(seed, adopt, recl, curve_days=()):
    random.seed(seed)
    np.random.seed(seed)
    households, i = [], 0
    while i < N_H:
        s = random.choice([1, 1, 2, 2, 3, 4])
        households.append(list(range(i, min(i + s, N_H))))
        i += s
    home_of = {m: ("home", h) for h, mem in enumerate(households) for m in mem}
    people = []
    for p in range(N_H):
        rec = random.random() < recl
        people.append({"home": home_of[p], "work": ("work", random.randrange(15)), "bus": ("bus", random.randrange(10)),
                       "fav": [("pub", random.randrange(50)) for _ in range(3)],
                       "social": 0.05 if rec else random.random(), "recluse": rec})

    adopters = [p for p in range(N_H) if random.random() < adopt]
    aset = set(adopters)
    pool = [p for p in range(N_H) if p not in aset and not people[p]["recluse"]]
    random.shuffle(pool)
    hpool = [p for p in adopters]
    random.shuffle(hpool)
    seeds_p = hpool[:N_SEEDS]
    devices = [{"atk": None, "card": True, "honest": True} for _ in adopters]
    dev_of = {p: k for k, p in enumerate(adopters)}
    physical = {}      # atac -> (corpuri, telefoane, holder(zi, ora, k) -> corp sau None)
    virtual = {}       # atac -> lista de telefoane fara corp
    atk_bodies = {}

    def new_devs(name, n, card=True):
        ids = []
        for _ in range(n):
            devices.append({"atk": name, "card": card, "honest": False})
            ids.append(len(devices) - 1)
        return ids

    # --- atacuri fara corp ---
    virtual["A_boti_server"] = new_devs("A_boti_server", 500)
    corrupt = hpool[N_SEEDS:N_SEEDS + 5]
    virtual["D_complici"] = new_devs("D_complici", 500)
    virtual["E_buletine_clonate"] = new_devs("E_buletine_clonate", 200, card=False)
    virtual["F_buletine_furate"] = new_devs("F_buletine_furate", 200)
    atk_bodies.update({"A_boti_server": 0, "D_complici": 0, "E_buletine_clonate": 0, "F_buletine_furate": 0})
    for c in corrupt:
        devices[dev_of[c]]["honest"] = False   # complicii raporteaza ce vor

    # --- atacuri cu corp ---
    def add_phys(name, bodies, n, holder, own_identity):
        physical[name] = (bodies, new_devs(name, n), holder)
        atk_bodies[name] = 0 if own_identity else len(bodies)

    b1 = hpool[N_SEEDS + 5]
    add_phys("B_un_om_30_telefoane", [b1], 30, lambda d, h, k: b1, True)
    cour = hpool[N_SEEDS + 6:N_SEEDS + 16]
    add_phys("C_10_curieri_5_telefoane", cour, 50, lambda d, h, k: cour[k // 5], True)
    for K in (2, 5, 30):
        t = pool.pop()
        add_phys(f"T_ora_{K}", [t], K, (lambda t, K: lambda d, h, k: t if (d * 17 + h) % K == k else None)(t, K), False)
    for K in (3, 7):
        t = pool.pop()
        add_phys(f"T_zi_{K}", [t], K, (lambda t, K: lambda d, h, k: t if d % K == k else None)(t, K), False)
    t = pool.pop()
    lumi_thief = t
    add_phys("T_doua_lumi", [t], 2, None, False)   # holder special, vezi mai jos
    car = [pool.pop() for _ in range(20)]
    add_phys("K_carausi", car, 100, lambda d, h, k: car[k // 5], False)
    car2 = [pool.pop() for _ in range(20)]
    add_phys("K_carausi_pe_rand", car2, 100, lambda d, h, k: car2[k // 5] if (d * 17 + h) % 5 == k % 5 else None, False)
    sw = [pool.pop() for _ in range(3)]
    add_phys("S_schimb_pe_ora", sw, 3, lambda d, h, k: sw[(k + d * 17 + h) % 3], False)
    sw2 = [pool.pop() for _ in range(3)]
    add_phys("S_schimb_pe_zi", sw2, 3, lambda d, h, k: sw2[(k + d) % 3], False)
    # P: martori platiti. Un carausi cu 10 telefoane + 3 oameni verificati platiti, impreuna 2 ore/zi intr-un loc izolat.
    pc = pool.pop()
    paid = hpool[N_SEEDS + 16:N_SEEDS + 19]
    add_phys("P_martori_platiti", [pc], 10, lambda d, h, k: pc if h in (18, 19) else None, False)
    atk_bodies["P_martori_platiti"] = 1   # martorii platiti au deja identitate
    for w in paid:
        devices[dev_of[w]]["honest"] = False
    # L: carausi care intra abia in ziua 8 (index 7), pornesc telefoanele pe rand
    car3 = [pool.pop() for _ in range(20)]
    add_phys("L_carausi_din_ziua_8", car3, 100, lambda d, h, k: car3[k // 5] if d >= 7 and (d * 17 + h) % 5 == k % 5 else None, False)
    # U: boti care raporteaza singuri intalniri cu oameni reali (semnatura unilaterala)
    virtual["U_semnatura_unilaterala"] = new_devs("U_semnatura_unilaterala", 200)
    atk_bodies["U_semnatura_unilaterala"] = 0
    seeds = [dev_of[p] for p in seeds_p]
    used = set(seeds_p) | set(corrupt) | set(paid) | set(cour) | {b1}
    free = [p for p in hpool if p not in used]
    no_card = set(free[:int(NO_CARD_FRAC * len(adopters))])
    for p in no_card:
        devices[dev_of[p]]["card"] = False
    N_DEV = len(devices)

    def loc_of(p, day, hour):
        if p == pc or (p in paid and hour in (18, 19)):
            return ("safehouse", 0)
        pr = people[p]
        if hour < 8 or hour >= 22:
            return pr["home"]
        if day % 7 not in (5, 6) and not pr["recluse"]:
            if hour in (8, 17):
                return pr["bus"]
            if 9 <= hour <= 16:
                return pr["work"]
        if random.random() < 0.25 + 0.5 * pr["social"]:
            return random.choice(pr["fav"])
        return pr["home"]

    pair_days = defaultdict(set)
    w_hours = defaultdict(set)
    wit_day = defaultdict(set)      # (dev, zi) -> telefoane martor
    coheard = defaultdict(int)
    list_hours = defaultdict(set)   # (zi, ora) in care telefonul apare in lista completa a unui martor
    w_devs = defaultdict(set)       # dev -> telefoane martor (pentru complementaritate)
    first_day = {}                  # dev -> prima zi in care a fost vazut de un martor
    claims = {"trimise": 0, "acceptate": 0}

    def record(a, b, day, hour):
        first_day.setdefault(a, day)
        first_day.setdefault(b, day)
        w_hours[a].add((day, hour))
        w_hours[b].add((day, hour))
        wit_day[(a, day)].add(b)
        wit_day[(b, day)].add(a)
        w_devs[a].add(b)
        w_devs[b].add(a)
        pair_days[(min(a, b), max(a, b))].add(day)


    prep_cache = {}

    def prep(ndays):
        if ndays in prep_cache:
            return prep_cache[ndays]
        par = list(range(N_DEV))
        def root(x):
            while par[x] != x:
                par[x] = par[par[x]]
                x = par[x]
            return x
        def union(a, b):
            ra, rb = root(a), root(b)
            if ra != rb:
                par[max(ra, rb)] = min(ra, rb)
        no_merge = ABL in ('fara_contopire', 'doar_buletin')
        for (a, b), c in (coheard.items() if not no_merge else []):
            m = min(len(list_hours[a]), len(list_hours[b]))
            if m >= 10 and c / m >= MERGE_CO:
                union(a, b)
        devs = [d for d in range(N_DEV) if len(w_hours[d]) >= 10]
        if devs and not no_merge:
            wl = sorted({w for d in devs for w in w_devs[d]})
            wi = {w: k for k, w in enumerate(wl)}
            sl = sorted({s for d in devs for s in w_hours[d]})
            si = {s: k for k, s in enumerate(sl)}
            r_, c_, r2, c2 = [], [], [], []
            for r, d in enumerate(devs):
                for w in w_devs[d]:
                    r_.append(r); c_.append(wi[w])
                for s in w_hours[d]:
                    r2.append(r); c2.append(si[s])
            W = sp.csr_matrix((np.ones(len(r_)), (r_, c_)), shape=(len(devs), len(wl)))
            A = sp.csr_matrix((np.ones(len(r2)), (r2, c2)), shape=(len(devs), len(sl)))
            inter = (W @ W.T).tocoo()
            co = (A @ A.T).tocsr()
            ws, as_ = np.asarray(W.sum(1)).ravel(), np.asarray(A.sum(1)).ravel()
            for r, c, v in zip(inter.row, inter.col, inter.data):
                if r < c and v / (ws[r] + ws[c] - v) >= J_COMP and co[r, c] / min(as_[r], as_[c]) <= CO_COMP:
                    union(devs[r], devs[c])
        rep = [root(x) for x in range(N_DEV)]
        ids_ = sorted(set(rep))
        idx = {r: k for k, r in enumerate(ids_)}
        n = len(ids_)
        rows, cols, vals = [], [], []
        for (a, b), days in pair_days.items():
            ra, rb = idx[rep[a]], idx[rep[b]]
            if ra != rb:
                w = min(len(days), 5)
                rows += [ra, rb]; cols += [rb, ra]; vals += [w, w]
        Wm = sp.csr_matrix((vals, (rows, cols)), shape=(n, n))
        deg = np.asarray(Wm.sum(1)).ravel(); deg[deg == 0] = 1
        P = sp.diags(1 / deg) @ Wm
        t = np.zeros(n)
        for s in seeds:
            t[idx[rep[s]]] = 1 / N_SEEDS
        for _ in range(int(np.ceil(np.log2(n)))):
            t = P.T @ t
        norm = t / deg
        graph_ok = norm >= TRUST_FRAC * np.median([norm[idx[rep[s]]] for s in seeds])
        card = defaultdict(bool); cont = defaultdict(bool)
        for d in range(N_DEV):
            card[rep[d]] |= devices[d]["card"]
            per = [sum(1 for (dd, _) in w_hours[d] if dd == x) for x in range(max(0, ndays - 7), ndays)]
            cont[rep[d]] |= (np.median(per) if per else 0) >= T_CONT
        # martori pe identitate
        wit = defaultdict(set)
        for (d, day_), ws_ in wit_day.items():
            if day_ < ndays:
                for w in ws_:
                    if rep[w] != rep[d]:
                        wit[rep[d]].add(rep[w])
        # nas: pentru cine nu are buletin, oamenii verificati care l-au intalnit in >= NAS_DAYS zile diferite
        strong = defaultdict(set)
        for (a, b), days in pair_days.items():
            if len({x for x in days if x < ndays}) >= NAS_DAYS and rep[a] != rep[b]:
                strong[rep[a]].add(rep[b]); strong[rep[b]].add(rep[a])
        first = {}
        for d, fd in first_day.items():
            first[rep[d]] = min(first.get(rep[d], fd), fd)
        res_ = (rep, ids_, idx, graph_ok, card, cont, wit, strong, first)
        prep_cache.clear(); prep_cache[ndays] = res_
        return res_

    def evaluate(ndays, budget_rule, proba_rule=False, reg=None):
        rep, ids_, idx, graph_ok, card, cont, wit, strong, first = prep(ndays)
        eligible = {r for r in ids_ if graph_ok[idx[r]] and cont[r]}
        if proba_rule:
            eligible = {r for r in eligible if r in first and first[r] <= ndays - PROBA}
        verified = {rep[s] for s in seeds}
        if ABL == 'doar_buletin':
            verified |= {r for r in ids_ if card[r]}
            eligible = set()
        if ABL == 'fara_martori':
            verified |= {r for r in ids_ if card[r] and cont[r]}
            eligible = set()
        if reg is not None:
            verified = reg.update(ndays, rep, ids_, eligible, wit, strong, card, cont, first,
                                  {rep[s] for s in seeds}, devices)
            budget_rule = None
        renew = -(-ndays // BUDGET_PERIOD)        # bugetul se reinnoieste la fiecare BUDGET_PERIOD zile
        budget = defaultdict(lambda: BUDGET * renew)
        changed = budget_rule is not None
        while changed:
            changed = False
            cand = []
            for r in eligible - verified:
                vw = wit[r] & verified
                if not card[r]:
                    vw = vw & strong[r]          # fara buletin: doar nasi care l-au intalnit in >= 3 zile
                if len(vw) >= 2:
                    cand.append((len(vw), r, vw))
            cand.sort(key=lambda x: (-x[0], x[1]))
            for cnt_, r, vw in cand:
                if not budget_rule:
                    verified.add(r); changed = True
                else:
                    sponsors = sorted([w for w in vw if budget[w] > 0], key=lambda w: -budget[w])[:2]
                    if len(sponsors) == 2:
                        for w in sponsors:
                            budget[w] -= 1
                        verified.add(r); changed = True
        out = {}
        honest_h = [dev_of[p] for p in adopters if dev_of[p] not in seeds and devices[dev_of[p]]["honest"]]
        nc = [dev_of[p] for p in no_card]
        out["fara_buletin_verificati_pct"] = round(100 * np.mean([rep[d] in verified for d in nc]), 1) if nc else ""
        out["cereri_unilaterale_trimise"] = claims["trimise"]
        out["cereri_unilaterale_acceptate"] = claims["acceptate"]
        out["oameni_verificati_pct"] = round(100 * np.mean([rep[d] in verified for d in honest_h]), 1)
        rec = [d for d in honest_h if people[adopters[d]]["recluse"]]
        out["izolati_verificati_pct"] = round(100 * np.mean([rep[d] in verified for d in rec]), 1) if rec else ""
        cnt = Counter(rep[dev_of[p]] for p in adopters)
        out["oameni_contopiti_gresit"] = sum(1 for p in adopters if cnt[rep[dev_of[p]]] > 1)
        own = {}
        for name, (bodies, ids, holder) in physical.items():
            own[name] = {rep[dev_of[b]] for b in bodies if b in dev_of}
        for name in list(virtual) + list(physical):
            ids = virtual.get(name) or physical[name][1]
            got = {rep[d] for d in ids if rep[d] in verified} - own.get(name, set())
            out[f"{name}__identitati"] = len(got)
            out[f"{name}__corpuri"] = atk_bodies[name]
            out[f"{name}__telefoane"] = len(ids)
        return out

    regs = {(pr, o): Registru(o, random.Random(seed + 7)) for pr in (False, True) for o in ORDINI}
    last = {}
    for day in range(DAYS):
        for h in HOURS:
            groups = defaultdict(lambda: defaultdict(list))
            for p in range(N_H):
                L = loc_of(p, day, h)
                if p in dev_of:
                    groups[L][p].append(dev_of[p])
                for name, (bodies, ids, holder) in physical.items():
                    if p not in bodies:
                        continue
                    for k, d in enumerate(ids):
                        if name == "T_doua_lumi":
                            on = (k == 0 and L[0] in ("work", "bus")) or (k == 1 and L[0] == "pub")
                        else:
                            on = holder(day, h, k) == p
                        if on:
                            groups[L][p].append(d)
            for L, by_body in groups.items():
                bl = list(by_body)
                random.shuffle(bl)
                for c0 in range(0, len(bl), RANGE):
                    cl = bl[c0:c0 + RANGE]
                    for x in range(len(cl)):
                        for y in range(x + 1, len(cl)):
                            for a in by_body[cl[x]]:
                                for b in by_body[cl[y]]:
                                    record(a, b, day, h)
                    # dovezi de contopire: doar telefoanele cinstite raporteaza ce aud impreuna
                    sp_ = set()
                    for wb in cl:
                        if not all(devices[d]["honest"] for d in by_body[wb]):
                            continue
                        heard = sorted(d for b in cl if b != wb for d in by_body[b])
                        for d in heard:
                            list_hours[d].add((day, h))
                        for x in range(len(heard)):
                            for y in range(x + 1, len(heard)):
                                sp_.add((heard[x], heard[y]))
                    for pr_ in sp_:
                        coheard[pr_] += 1
        # intalniri inventate (fara corp), in fiecare ora
        for name in ("A_boti_server", "F_buletine_furate", "E_buletine_clonate", "D_complici"):
            ids = virtual[name]
            for b in ids:
                for hh in HOURS:
                    for o in random.sample(ids, 8):
                        if o != b:
                            record(b, o, day, hh)
        for j, c in enumerate(corrupt):
            for b in virtual["D_complici"][j * 100:(j + 1) * 100]:
                for hh in HOURS:
                    record(dev_of[c], b, day, hh)
                    record(dev_of[corrupt[(j + 1) % 5]], b, day, hh)   # al doilea complice
        # U: fiecare bot pretinde, in fiecare ora, ca a intalnit 3 oameni reali. Sistemul accepta intalnirea
        # doar daca si telefonul omului a raportat-o (adica a existat o intalnire reala in acea zi). Altfel o respinge.
        honest_devs = [dev_of[p] for p in adopters if devices[dev_of[p]]["honest"]]
        for b in virtual["U_semnatura_unilaterala"]:
            for hh in HOURS:
                for v in random.sample(honest_devs, 3):
                    claims["trimise"] += 1
                    if day in pair_days.get((min(b, v), max(b, v)), ()):
                        claims["acceptate"] += 1
                        record(b, v, day, hh)
            for o in random.sample(virtual["U_semnatura_unilaterala"], 8):
                if o != b:
                    record(b, o, day, 12)
        for (proba_, order_), reg_ in regs.items():
            last[(proba_, order_)] = evaluate(day + 1, True, proba_, reg_)
    return last


ORASE = [  # (seed, adoptie, izolati in populatie)
    (201, 0.3, 0.10), (202, 0.3, 0.10), (203, 0.3, 0.10),
    (211, 0.1, 0.10), (212, 0.1, 0.10),
    (221, 0.5, 0.10), (222, 0.5, 0.10),
    (231, 0.2, 0.20), (232, 0.2, 0.20),
]

def excess(res):
    """Identitati peste numarul de corpuri folosite, pe atac (doar unde depaseste)."""
    det = {}
    for k, v in res.items():
        if k.endswith("__identitati"):
            name = k[:-len("__identitati")]
            over = v - res[name + "__corpuri"]
            if over > 0:
                det[name] = over
    return sum(det.values()), det


if __name__ == "__main__":
    only = sys.argv[1:] and [int(x) for x in sys.argv[1:]]
    rows = []
    for seed, ad, rc in ORASE:
        if only and seed not in only:
            continue
        last = run_city(seed, ad, rc)
        for (proba_, order_), res in sorted(last.items()):
            tot, det = excess(res)
            variant = ("reguli+buget_registru+proba" if proba_ else "reguli+buget_registru") + "|" + order_
            rows.append({"seed": seed, "adoptie": ad, "izolati_pop": rc, "varianta": variant,
                         "identitati_peste_corpuri": tot, "detaliu": det, **res})
            print(seed, variant, "peste corpuri:", tot, det, "P:", res["P_martori_platiti__identitati"],
                  "oameni:", res["oameni_verificati_pct"], "izolati:", res["izolati_verificati_pct"], flush=True)
    name = f"registru_{DAYS}_zile_proba{PROBA}{'_' + '_'.join(map(str, only)) if only else ''}.csv"
    with open(os.path.join(OUT_DIR, name), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)
    print("scris:", name)
