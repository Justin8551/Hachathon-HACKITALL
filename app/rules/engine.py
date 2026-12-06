"""Motorul de reguli „Cele trei chei”: evaluate(stare, zi) -> Rezultat.

Funcție PURĂ: nu citește baza de date și nu ține stare proprie; totul vine prin `stare`.
Urmează ordinea de evaluare din document („Fiecare regulă, gata de scris în cod”) și deciziile 1–5.

Convenția de timp, aceeași ca în sim/final.py:
  - `zi` = ziua curentă, numărată de la 0; intră în calcul întâlnirile cu zi <= `zi`;
  - evaluarea din ziua `zi` corespunde lui evaluate(ndays = zi + 1) din simulare;
  - R9: încredere deplină dacă prima_zi <= zi + 1 - PROBA
    (exemplul din document: prima întâlnire în ziua 8, indexul 7, dă „deplin” la sfârșitul zilei 21, indexul 20).

Identitatea unui grup de telefoane contopite = telefonul cu cel mai mic id (ordine de text); la o provocare eșuată,
telefonul cu cea mai multă încredere (rădăcină, statut, buletin, primul înscris).
Provocare eșuată: grupul devine O identitate, care nu e respinsă. Backend-ul șterge din `verificati_din` telefoanele
grupului la momentul eșecului (decizia 2: statutul se pierde); identitatea îl câștigă din nou prin martori și buget.
"""
import math
import statistics
from collections import defaultdict

from app.rules import constante as C
from app.rules.model import Rezultat, Sponsorizare

INF = 10 ** 9
_DEBUG = None   # în teste: un dict în care evaluate pune valorile intermediare


class _Uniri:
    def __init__(self, ids):
        self.p = {x: x for x in ids}

    def root(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.root(a), self.root(b)
        if ra != rb:
            if rb < ra:
                ra, rb = rb, ra
            self.p[rb] = ra


def _mediana(xs):
    return statistics.median(xs) if xs else 0


# ---------------------------------------------------------------- R3 contopirea

def contopiri_liste(liste_auz, intalniri_ora, martori_valizi):
    """Perechile de telefoane contopite din listele de auz (R3 + decizia 4).

    O listă a martorului M pentru (zi, ora) contează doar pentru telefoanele cu care M are o întâlnire
    semnată în acea oră (formularea B). Dacă `martori_valizi` nu e None, contează doar listele lor.
    Returnează lista perechilor (a, b) care trec pragurile.
    """
    ore_tel = defaultdict(set)                 # telefon -> {(zi, ora)} în care apare într-o listă validă
    ore_per = defaultdict(set)                 # (a, b) -> {(zi, ora)} în care apar împreună
    martori_per = defaultdict(set)             # (a, b) -> martorii care i-au auzit împreună
    for L in liste_auz:
        if martori_valizi is not None and L.martor not in martori_valizi:
            continue
        cheie = (L.zi, L.ora)
        valide = sorted({t for t in L.telefoane
                         if t != L.martor and frozenset((L.martor, t)) in intalniri_ora.get(cheie, ())})
        for t in valide:
            ore_tel[t].add(cheie)
        for i in range(len(valide)):
            for j in range(i + 1, len(valide)):
                ore_per[(valide[i], valide[j])].add(cheie)
                martori_per[(valide[i], valide[j])].add(L.martor)
    perechi = []
    for (a, b), ore in ore_per.items():
        m = min(len(ore_tel[a]), len(ore_tel[b]))
        if (m >= C.MERGE_MIN_ORE and len(ore) / m >= C.MERGE_CO
                and len(martori_per[(a, b)]) >= C.MERGE_MIN_MARTORI):
            perechi.append((a, b))
    return perechi


# ------------------------------------------------------ R7 complementaritatea

def jaccard(x, y):
    return len(x & y) / len(x | y) if (x or y) else 0.0


def contopiri_complementare(ore_tel, parteneri):
    """Perechile de telefoane cu aceiași martori, dar niciodată active în aceeași oră (R7)."""
    tel = sorted(t for t in ore_tel if len(ore_tel[t]) >= C.COMP_MIN_ORE)
    perechi = []
    for i in range(len(tel)):
        a = tel[i]
        for j in range(i + 1, len(tel)):
            b = tel[j]
            if jaccard(parteneri[a], parteneri[b]) < C.J_COMP:
                continue
            comune = len(ore_tel[a] & ore_tel[b])
            if comune / min(len(ore_tel[a]), len(ore_tel[b])) <= C.CO_COMP:
                perechi.append((a, b))
    return perechi


# ---------------------------------------------------------------- R5 SybilRank

def incredere_radacini(identitati, muchii, radacini_id):
    """R5: scorul SybilRank al fiecărei identități și dacă trece pragul.

    muchii: {(x, y): greutate} cu x < y. Pornește cu 1/len(rădăcini) pe fiecare rădăcină,
    ⌈log2 n⌉ pași, apoi scorul se împarte la grad; trece dacă >= TRUST_FRAC × mediana rădăcinilor.
    """
    vec = defaultdict(dict)
    for (x, y), w in muchii.items():
        vec[x][y] = vec[x].get(y, 0) + w
        vec[y][x] = vec[y].get(x, 0) + w
    grad = {x: (sum(vec[x].values()) or 1) for x in identitati}
    t = {x: 0.0 for x in identitati}
    if not radacini_id:
        return t, {x: False for x in identitati}
    for r in radacini_id:
        t[r] = 1 / len(radacini_id)
    pasi = math.ceil(math.log2(len(identitati))) if len(identitati) > 1 else 0
    for _ in range(pasi):
        nou = {x: 0.0 for x in identitati}
        for x, v in t.items():
            if v:
                for y, w in vec[x].items():
                    nou[y] += v * w / grad[x]
        t = nou
    norm = {x: t[x] / grad[x] for x in identitati}
    prag = C.TRUST_FRAC * _mediana([norm[r] for r in radacini_id])
    return norm, {x: norm[x] >= prag for x in identitati}


# ------------------------------------------------------------- R6 continuitatea

def continuitate(ore_tel_zi, zi):
    """R6 pentru un telefon: mediana orelor distincte cu întâlniri, pe ultimele 7 zile (zilele lipsă = 0)."""
    zile = range(max(0, zi + 1 - C.CONT_FEREASTRA), zi + 1)
    return _mediana([len(ore_tel_zi.get(z, ())) for z in zile]) >= C.T_CONT


# ---------------------------------------------------------- R4 + R8 + R10

def alege_sponsori(martori, buget_ramas):
    """R8: cei 2 martori cu cel mai mare buget rămas (peste 0); egalitate -> id mai mic. None dacă nu sunt 2."""
    ok = sorted((w for w in martori if buget_ramas(w) > 0), key=lambda w: (-buget_ramas(w), w))[:2]
    return ok if len(ok) == 2 else None


def evaluate(stare, zi):
    """Evaluează toate identitățile din `stare` în ziua `zi`. Vezi docstring-ul modulului."""
    telefoane = {t.id: bool(t.buletin) for t in stare.telefoane}
    ids = sorted(telefoane)
    intalniri = [m for m in stare.intalniri if m.zi <= zi and m.a in telefoane and m.b in telefoane and m.a != m.b]

    # indici pe telefon
    ore_tel = defaultdict(set)                 # telefon -> {(zi, ora)} cu întâlniri
    ore_tel_zi = defaultdict(lambda: defaultdict(set))
    parteneri = defaultdict(set)
    zile_pereche = defaultdict(set)
    intalniri_ora = defaultdict(set)
    prima_zi_tel = {}
    for m in intalniri:
        for x, y in ((m.a, m.b), (m.b, m.a)):
            ore_tel[x].add((m.zi, m.ora))
            ore_tel_zi[x][m.zi].add(m.ora)
            parteneri[x].add(y)
            prima_zi_tel[x] = min(prima_zi_tel.get(x, INF), m.zi)
        zile_pereche[frozenset((m.a, m.b))].add(m.zi)
        intalniri_ora[(m.zi, m.ora)].add(frozenset((m.a, m.b)))

    # ---- R3, R7 și provocările eșuate: telefoane -> identități
    uf = _Uniri(ids)
    martori_valizi = None
    if C.MERGE_DOAR_MARTORI_VERIFICATI:
        martori_valizi = set(stare.verificati_din) | set(stare.radacini)
    liste = [L for L in stare.liste_auz if L.zi <= zi]
    for a, b in contopiri_liste(liste, intalniri_ora, martori_valizi):
        if a in telefoane and b in telefoane:
            uf.union(a, b)
    for a, b in ([] if C.MOD_DEMO else contopiri_complementare(ore_tel, parteneri)):   # R7 oprit în MOD_DEMO
        uf.union(a, b)
    esuat_tel = set()
    for grup in stare.grupuri_provocare_esuata:
        grup = [t for t in grup if t in telefoane]
        esuat_tel |= set(grup)
        for t in grup[1:]:
            uf.union(grup[0], t)
    identitate_a = {t: uf.root(t) for t in ids}
    # Provocare eșuată: grupul e un singur corp, deci o singură identitate. Reprezentantul NU e simplu cel cu id-ul
    # cel mai mic, ci telefonul cu cea mai multă încredere: rădăcină, apoi statut deja verificat, apoi buletin,
    # apoi cine s-a înscris primul; la egalitate, id-ul mai mic. Așa omul real rămâne cu un cont folosibil.
    if esuat_tel:
        grupe = defaultdict(list)
        for t, r in identitate_a.items():
            grupe[r].append(t)
        for r, tels in grupe.items():
            if not (set(tels) & esuat_tel):
                continue
            rep = min(tels, key=lambda t: (t not in stare.radacini, t not in stare.verificati_din, not telefoane[t],
                                           prima_zi_tel.get(t, INF), t))
            for t in tels:
                identitate_a[t] = rep
    membri = defaultdict(list)
    for t, r in identitate_a.items():
        membri[r].append(t)
    identitati = sorted(membri)
    esuate = {identitate_a[t] for t in esuat_tel}
    radacini_id = [identitate_a[t] for t in sorted(stare.radacini) if t in telefoane]
    radacini_set = set(radacini_id)

    # ---- R5 încrederea din rădăcini
    muchii = defaultdict(int)
    for pereche, zile in zile_pereche.items():
        a, b = sorted(pereche)
        ra, rb = identitate_a[a], identitate_a[b]
        if ra != rb:
            muchii[(min(ra, rb), max(ra, rb))] += min(len(zile), C.GREUTATE_MAX)
    _, graf_ok = incredere_radacini(identitati, muchii, radacini_id)
    if C.MOD_DEMO:   # în sală sunt 3-4 telefoane: SybilRank (R5) nu are destulă masă de încredere
        graf_ok = {r: True for r in identitati}

    # ---- R6 continuitatea și R2 buletinul: pe telefon, apoi SAU în identitate
    # MOD_DEMO: R6 nu se cere (oamenii din sală nu pot acumula 7 zile de întâlniri)
    cont = {r: C.MOD_DEMO or any(continuitate(ore_tel_zi[t], zi) for t in membri[r]) for r in identitati}
    buletin = {r: any(telefoane[t] for t in membri[r]) for r in identitati}
    prima = {r: min((prima_zi_tel[t] for t in membri[r] if t in prima_zi_tel), default=INF) for r in identitati}

    # martori pe identitate (R4), nași (R10: zile numărate pe perechi de telefoane), martori recenți (decizia 5)
    martori = defaultdict(set)
    nasi = defaultdict(set)
    recenti = defaultdict(set)
    # garanția de naș (perechi de telefoane -> perechi de identități); are efect doar între telefoane care s-au întâlnit
    garantate = {(identitate_a[n], identitate_a[f]) for n, f in stare.garantii_nas
                 if n in identitate_a and f in identitate_a}
    for pereche, zile in zile_pereche.items():
        a, b = sorted(pereche)
        ra, rb = identitate_a[a], identitate_a[b]
        if ra == rb:
            continue
        martori[ra].add(rb); martori[rb].add(ra)
        if len(zile) >= C.NAS_DAYS:
            nasi[ra].add(rb); nasi[rb].add(ra)
        else:                                   # garanția merge într-o singură direcție: nas -> fin
            if (ra, rb) in garantate:
                nasi[rb].add(ra)
            if (rb, ra) in garantate:
                nasi[ra].add(rb)
        if max(zile) > zi - C.SPONSOR_FEREASTRA:
            recenti[ra].add(rb); recenti[rb].add(ra)

    # ---- decizia 2: statusul păstrat
    fara_cont = {}
    verificati = set(radacini_set)
    for r in identitati:
        if r in radacini_set:
            continue
        era = any(t in stare.verificati_din for t in membri[r])
        if not era:
            continue
        n = 0 if cont[r] else stare.fara_continuitate_zile.get(r, 0) + 1
        fara_cont[r] = n
        if n < C.NOCONT_MAX:
            verificati.add(r)

    # ---- R4 + R8 + R10 cu registru (deciziile 1, 3, 5): încrederea parțială
    folosit = defaultdict(int)
    for s in stare.sponsorizari:
        if s.martor in identitate_a and s.zi > zi - C.BUDGET_PERIOD:
            folosit[identitate_a[s.martor]] += 1

    def buget_ramas(w):
        return C.BUDGET - folosit[w]

    def poate_sponsoriza(w, candidat, ver):
        if (C.RADACINI_SCUTITE_SPONSOR or C.MOD_DEMO) and w in radacini_set:   # în sală rădăcinile sunt doar 3
            return True
        return len((recenti[w] & ver) - {candidat, w}) >= C.MIN_MARTORI_SPONSOR

    eligibil = {r for r in identitati if graf_ok[r] and cont[r]}
    sponsorizari_noi, verificati_noi = [], {}
    schimbat = True
    while schimbat:
        schimbat = False
        candidati = sorted(eligibil - verificati, key=lambda r: (prima[r], r))   # ordinea sosirii
        for r in candidati:
            vw = martori[r] & verificati
            if not buletin[r]:
                vw &= nasi[r]
            vw = {w for w in vw if poate_sponsoriza(w, r, verificati)}
            sponsori = alege_sponsori(vw, buget_ramas)
            if sponsori:
                for w in sponsori:
                    folosit[w] += 1
                    sponsorizari_noi.append(Sponsorizare(w, r, zi))
                verificati.add(r)
                verificati_noi[r] = zi
                fara_cont[r] = 0
                schimbat = True

    # ---- R9: încrederea deplină; doar identitățile „deplin” pot fi martori și nași aici
    deplin = set(radacini_set)
    trece_proba = {r for r in verificati if graf_ok[r] and cont[r] and prima[r] <= zi + 1 - C.PROBA}
    schimbat = True
    while schimbat:
        schimbat = False
        for r in sorted(trece_proba - deplin):
            vw = martori[r] & deplin
            if not buletin[r]:
                vw &= nasi[r]
            if len(vw) >= 2:
                deplin.add(r)
                schimbat = True

    if _DEBUG is not None:
        _DEBUG.update(graf_ok=graf_ok, cont=cont, buletin=buletin, martori=martori, prima=prima, verificati=set(verificati))

    # ---- status și codul de motiv (prima regulă care pică)
    status, cod = {}, {}
    for t in ids:
        r = identitate_a[t]
        if t != r:
            status[t] = "respins"
            cod[t] = f"CONTOPIT_CU:{r}"
    for r in identitati:
        if r in radacini_set:
            status[r], cod[r] = "deplin", "VERIFICAT_RADACINA"
        elif r in deplin:
            status[r], cod[r] = "deplin", "VERIFICAT_DEPLIN"
        elif r in verificati:
            status[r], cod[r] = "partial", "VERIFICAT_PARTIAL_PROBA"
        elif r in esuate:   # provocare eșuată: un singur cont, statutul se câștigă din nou prin martori și buget
            status[r], cod[r] = "gri", "PROVOCARE_ESUATA"
        elif not graf_ok[r]:
            status[r], cod[r] = "gri", "FARA_INCREDERE_RADACINI"
        elif not cont[r]:
            status[r], cod[r] = "gri", "SUB_CONTINUITATE"
        else:
            vw = martori[r] & verificati
            if len(vw) < 2:
                status[r], cod[r] = "gri", "ASTEAPTA_MARTORI"
            elif not buletin[r] and len(vw & nasi[r]) < 2:
                status[r], cod[r] = "gri", "ASTEAPTA_NASI"
            else:
                status[r], cod[r] = "gri", "ASTEAPTA_BUGET"
    return Rezultat(status=status, cod=cod, identitate_a=identitate_a,
                    sponsorizari_noi=sponsorizari_noi, verificati_noi=verificati_noi,
                    fara_continuitate_zile=fara_cont)
