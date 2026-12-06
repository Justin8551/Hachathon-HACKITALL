# Motorul nostru de rezervă, mai simplu decât al lui Tibi. Îl folosim doar dacă al lui nu e instalat.
# Ce face: rădăcinile sunt de încredere; un om nou e verificat de 2 martori verificați (fără buletin: nași,
# 3 zile cu fiecare sau garanție de acum); fiecare martor are 3 garanții pe lună; după probă devii „deplin”.

from collections import defaultdict
from dataclasses import dataclass, field

BUDGET, BUDGET_PERIOD, NAS_DAYS = 3, 30, 3


# Tot ce primește motorul: telefoanele, întâlnirile, rădăcinile, garanțiile date și cine e deja verificat.
@dataclass
class Stare:
    telefoane: list                      # [(id, buletin: bool)]
    intalniri: list                      # [(a, b, zi, ora)]
    liste_auz: list = field(default_factory=list)
    radacini: set = field(default_factory=set)
    sponsorizari: list = field(default_factory=list)       # [(martor, fin, zi)]
    verificati_din: dict = field(default_factory=dict)     # {id: zi}
    fara_continuitate_zile: dict = field(default_factory=dict)
    grupuri_provocare_esuata: list = field(default_factory=list)
    pastrati: set = field(default_factory=set)       # din fiecare grup picat: cine rămâne (decis la închiderea provocării)
    garantii_nas: set = field(default_factory=set)   # (nas, fin): nașul garantează de acum, fără cele NAS_DAYS zile


# Ce întoarce motorul: statusul și motivul pentru fiecare, plus garanțiile și verificările noi.
@dataclass
class Rezultat:
    status: dict
    cod: dict
    identitate_a: dict
    sponsorizari_noi: list
    verificati_noi: dict


# Aici se decide, pentru fiecare telefon: gri, în probă, deplin sau respins, și de ce.
def evaluate(stare: Stare, zi: int, proba: int = 14) -> Rezultat:
    buletin = dict(stare.telefoane)
    ordine = {t: i for i, (t, _) in enumerate(stare.telefoane)}
    respinsi = set()
    for grup in stare.grupuri_provocare_esuata:
        membri = sorted((t for t in grup if t in buletin), key=lambda t: ordine[t])
        ramane = next((t for t in membri if t in stare.pastrati), membri[0] if membri else None)
        respinsi |= {t for t in membri if t != ramane and t not in stare.radacini}
    martori = defaultdict(set)
    zile_pereche = defaultdict(set)
    prima = {}
    for a, b, z, _ in stare.intalniri:
        if a in respinsi or b in respinsi:
            continue
        martori[a].add(b); martori[b].add(a)
        zile_pereche[frozenset((a, b))].add(z)
        prima[a] = min(prima.get(a, z), z); prima[b] = min(prima.get(b, z), z)

    folosit = defaultdict(int)
    for m, _, z in stare.sponsorizari:
        if z > zi - BUDGET_PERIOD:
            folosit[m] += 1

    # Câte garanții îi mai rămân martorului în luna asta.
    def buget(m):
        return BUDGET - folosit[m]

    verificati = (set(stare.radacini) | set(stare.verificati_din)) - respinsi
    verificati_noi, spons_noi, cod = {}, [], {}
    schimbat = True
    while schimbat:
        schimbat = False
        candidati = sorted((t for t in buletin if t not in verificati and t not in respinsi), key=lambda t: (prima.get(t, 10**9), t))
        for t in candidati:
            vw = martori[t] & verificati
            if not buletin[t]:
                vw = {m for m in vw if len(zile_pereche[frozenset((t, m))]) >= NAS_DAYS or (m, t) in stare.garantii_nas}
            if len(vw) < 2:
                cod[t] = "ASTEAPTA_NASI" if not buletin[t] else "ASTEAPTA_MARTORI"
                continue
            sponsori = sorted((m for m in vw if buget(m) > 0), key=lambda m: (-buget(m), m))[:2]
            if len(sponsori) < 2:
                cod[t] = "ASTEAPTA_BUGET"
                continue
            for m in sponsori:
                folosit[m] += 1
                spons_noi.append((m, t, zi))
            verificati.add(t); verificati_noi[t] = zi; schimbat = True

    status = {}
    for t in buletin:
        if t in stare.radacini:
            status[t], cod[t] = "deplin", "VERIFICAT_RADACINA"
        elif t in respinsi:
            status[t], cod[t] = "respins", "RESPINS_PROVOCARE"
        elif t in verificati:
            if prima.get(t, zi) <= zi - proba:
                status[t], cod[t] = "deplin", "VERIFICAT_DEPLIN"
            else:
                status[t], cod[t] = "partial", "VERIFICAT_PARTIAL_PROBA"
        else:
            status[t] = "gri"
            cod.setdefault(t, "ASTEAPTA_MARTORI")
    return Rezultat(status, cod, {t: t for t in buletin}, spons_noi, verificati_noi)
