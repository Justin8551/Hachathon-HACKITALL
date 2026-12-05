"""TEST ORB: regulile sunt FIXATE exact ca in document (nu le mai ajustam dupa rezultate).
Orase noi (alte seed-uri) si alte presupuneri: adoptie, frecventa intalnirilor, procent de izolati.
Atacuri pe care regulile NU au fost construite sa le prinda:
  carausi       - 20 de oameni platiti (fara identitate proprie), fiecare cu 5 telefoane cu buletine furate, toate pornite
  carausi_rand  - 20 de oameni platiti, fiecare cu 5 telefoane, pornite pe rand (unul pe ora)
  schimb        - 3 hoti care isi paseaza 3 telefoane intre ei in fiecare ora
  schimb_zi     - 3 hoti care isi paseaza 3 telefoane in fiecare zi
Masuram: identitati false verificate per corp folosit de atacator, si oameni reali verificati.
"""
import os
import random
from collections import defaultdict, Counter
import numpy as np
import scipy.sparse as sp

SEED = int(os.environ.get("SEED", "101"))
ADOPT = float(os.environ.get("ADOPT", "0.3"))
MEET = int(os.environ.get("MEET", "3"))
RECL = float(os.environ.get("RECL", "0.10"))
random.seed(SEED)
np.random.seed(SEED)

# ---- reguli FIXATE (din document) ----
T_CONT, J_COMP, CO_COMP, MERGE_CONT, TRUST_FRAC, N_SEEDS = 2, 0.25, 0.05, 0.9, 0.2, 50

N_H, DAYS, HOURS = 2000, 14, list(range(7, 24))
households, i = [], 0
while i < N_H:
    s = random.choice([1, 1, 2, 2, 3, 4])
    households.append(list(range(i, min(i + s, N_H))))
    i += s
home_of = {m: ("home", h) for h, mem in enumerate(households) for m in mem}
people = []
for p in range(N_H):
    rec = random.random() < RECL
    people.append({"home": home_of[p], "work": ("work", random.randrange(15)), "bus": ("bus", random.randrange(10)),
                   "fav": [("pub", random.randrange(50)) for _ in range(3)],
                   "social": 0.05 if rec else random.random(), "recluse": rec})


def location(p, day, hour):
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


adopters = [p for p in range(N_H) if random.random() < ADOPT]
aset = set(adopters)
pool = [p for p in range(N_H) if p not in aset and not people[p]["recluse"]]
random.shuffle(pool)
devices = [{"kind": "om", "card": True} for _ in adopters]
dev_of = {p: k for k, p in enumerate(adopters)}

attacks = {}   # nume -> (corpuri, telefoane, functie (zi, ora, k) -> corpul care tine telefonul k sau None)


def add_attack(name, bodies, n_phones, holder):
    ids = []
    for _ in range(n_phones):
        devices.append({"kind": name, "card": True})
        ids.append(len(devices) - 1)
    attacks[name] = (bodies, ids, holder)


car = [pool.pop() for _ in range(20)]
add_attack("carausi", car, 100, lambda d, h, k: car[k // 5])
car2 = [pool.pop() for _ in range(20)]
add_attack("carausi_rand", car2, 100, lambda d, h, k: car2[k // 5] if (d * 17 + h) % 5 == k % 5 else None)
sw = [pool.pop() for _ in range(3)]
add_attack("schimb", sw, 3, lambda d, h, k: sw[(k + d * 17 + h) % 3])
sw2 = [pool.pop() for _ in range(3)]
add_attack("schimb_zi", sw2, 3, lambda d, h, k: sw2[(k + d) % 3])
N_DEV = len(devices)
seeds = [dev_of[p] for p in random.sample(adopters, N_SEEDS)]

pair_days = defaultdict(set)
bodies_day = defaultdict(set)
w_hours = defaultdict(set)
w_bodies = defaultdict(set)
trace = defaultdict(set)


def record(a, ba, b, bb, day, hour):
    if ba == bb:
        return
    bodies_day[(a, day)].add(bb)
    bodies_day[(b, day)].add(ba)
    w_hours[a].add((day, hour))
    w_hours[b].add((day, hour))
    w_bodies[a].add(bb)
    w_bodies[b].add(ba)
    pair_days[(min(a, b), max(a, b))].add(day)


for day in range(DAYS):
    for h in HOURS:
        loc = {p: location(p, day, h) for p in range(N_H)}
        groups = defaultdict(list)
        for p in adopters:
            groups[loc[p]].append((dev_of[p], p))
        for name, (bodies, ids, holder) in attacks.items():
            for k, d in enumerate(ids):
                b = holder(day, h, k)
                if b is not None:
                    groups[loc[b]].append((d, b))
                    trace[d].add((day, h, loc[b]))
        for p in adopters:
            trace[dev_of[p]].add((day, h, loc[p]))
        for g, members in groups.items():
            if len(members) < 2:
                continue
            for a, ba in members:
                for j in np.random.choice(len(members), min(MEET, len(members) - 1) + 1, replace=False):
                    b, bb = members[j]
                    if b != a:
                        record(a, ba, b, bb, day, h)


def root(par, x):
    while par[x] != x:
        par[x] = par[par[x]]
        x = par[x]
    return x


def merge():
    par = list(range(N_DEV))

    def union(a, b):
        ra, rb = root(par, a), root(par, b)
        if ra != rb:
            par[max(ra, rb)] = min(ra, rb)
    for (a, b), days in pair_days.items():
        ta, tb = trace[a], trace[b]
        if ta and tb and len(ta & tb) / min(len(ta), len(tb)) >= MERGE_CONT and len(days) >= DAYS * 0.8:
            union(a, b)
    devs = [d for d in range(N_DEV) if len(w_hours[d]) >= 10]
    bl = sorted({b for d in devs for b in w_bodies[d]})
    bi = {b: k for k, b in enumerate(bl)}
    sl = sorted({s for d in devs for s in w_hours[d]})
    si = {s: k for k, s in enumerate(sl)}
    W = sp.lil_matrix((len(devs), len(bl)), dtype=np.float32)
    A = sp.lil_matrix((len(devs), len(sl)), dtype=np.float32)
    for r, d in enumerate(devs):
        for b in w_bodies[d]:
            W[r, bi[b]] = 1
        for s in w_hours[d]:
            A[r, si[s]] = 1
    W, A = W.tocsr(), A.tocsr()
    inter = (W @ W.T).tocoo()
    co = (A @ A.T).tocsr()
    ws, as_ = np.asarray(W.sum(1)).ravel(), np.asarray(A.sum(1)).ravel()
    for r, c, v in zip(inter.row, inter.col, inter.data):
        if r < c and v / (ws[r] + ws[c] - v) >= J_COMP and co[r, c] / min(as_[r], as_[c]) <= CO_COMP:
            union(devs[r], devs[c])
    return [root(par, x) for x in range(N_DEV)]


rep = merge()
idx = {r: k for k, r in enumerate(sorted(set(rep)))}
rows, cols, vals = [], [], []
for (a, b), days in pair_days.items():
    ra, rb = idx[rep[a]], idx[rep[b]]
    if ra == rb:
        continue
    days = {d for d in days if len(bodies_day[(a, d)]) >= 2 and len(bodies_day[(b, d)]) >= 2}
    if days:
        w = min(len(days), 5)
        rows += [ra, rb]
        cols += [rb, ra]
        vals += [w, w]
n = len(idx)
Wm = sp.csr_matrix((vals, (rows, cols)), shape=(n, n))
deg = np.asarray(Wm.sum(1)).ravel()
deg[deg == 0] = 1
P = sp.diags(1 / deg) @ Wm
t = np.zeros(n)
for s in seeds:
    t[idx[rep[s]]] = 1 / N_SEEDS
for _ in range(int(np.ceil(np.log2(n)))):
    t = P.T @ t
norm = t / deg
graph_ok = norm >= TRUST_FRAC * np.median([norm[idx[rep[s]]] for s in seeds])
cont = defaultdict(bool)
for d in range(N_DEV):
    per = [sum(1 for (dd, _) in w_hours[d] if dd == x) for x in range(DAYS - 7, DAYS)]
    cont[rep[d]] |= np.median(per) >= T_CONT
ok = lambda d: graph_ok[idx[rep[d]]] and cont[rep[d]] and devices[d]["card"]

humans = [dev_of[p] for p in adopters if dev_of[p] not in seeds]
cnt = Counter(rep[d] for d in range(len(adopters)))
out = {"seed": SEED, "adoptie": ADOPT, "intalniri_ora": MEET, "izolati_pop": RECL,
       "oameni_%": round(100 * np.mean([ok(d) for d in humans]), 1),
       "izolati_%": round(100 * np.mean([ok(d) for d in humans if people[adopters[d]]["recluse"]]), 1),
       "contopiti_gresit": sum(1 for d in range(len(adopters)) if cnt[rep[d]] > 1)}
for name, (bodies, ids, holder) in attacks.items():
    out[name] = f"{len({rep[d] for d in ids if ok(d)})} identitati / {len(bodies)} corpuri"
print(out, flush=True)
